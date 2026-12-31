"""Reproducible CC0 / Public Domain / CC-BY lossless multi-genre corpus curator for v2.

Downloads, verifies licenses and audio quality (rejecting silence, clipping, fake MP3-transcoded
FLACs, and any Wikimedia OOD overlap), canonicalizes to 44.1 kHz / 16-bit stereo FLAC segments,
and writes full SHA-256 + license provenance to extra_metadata.json.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import subprocess
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import click
import numpy as np
import soundfile as sf

USER_AGENT = "AudioReconstructionResearchBot/1.0 (https://github.com/rohan-prasen/audioreconstruction)"
WIKIMEDIA_MANIFEST = Path(__file__).with_name("wikimedia.json")

# Hard title/stem exclusion tokens so NO track overlaps Wikimedia OOD benchmarks
OOD_FORBIDDEN_SUBSTRINGS = (
    "goldberg",
    "bwv988",
    "bwv.988",
    "bwv_988",
    "symphonyno.40",
    "symphony_no_40",
    "k.550",
    "k550",
    "palestrina",
    "missa_papae_marcelli",
    "speakeasy",
    "drozerix",
    "song_of_the_forge",
    "songoftheforge",
)

ALLOWED_LICENSES = (
    "publicdomain/zero/1.0",
    "publicdomain/mark/1.0",
    "licenses/by/3.0",
    "licenses/by/4.0",
    "licenses/by-sa/3.0",
    "licenses/by-sa/4.0",
    "CC-BY-3.0",
    "CC-BY-4.0",
    "CC-BY-SA-4.0",
    "CC0",
    "PDM",
)


@dataclass(frozen=True)
class CandidateTrack:
    stem: str
    url: str
    artist: str
    genre: str
    license: str
    source: str
    max_seconds: float = 2400.0


def _http_get_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _download_file(url: str, dest: Path, timeout: int = 180) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
        while chunk := resp.read(1024 * 1024):
            out.write(chunk)


def _slug(text: str, max_len: int = 56) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return s[:max_len] or "track"


def _is_forbidden_ood(text: str) -> bool:
    norm = re.sub(r"[\s\-]+", "_", text.lower())
    return any(tok in norm for tok in OOD_FORBIDDEN_SUBSTRINGS)


def _is_allowed_license(lic: str) -> bool:
    low = lic.lower()
    if "nc" in low or "nd" in low:
        return False
    return any(tok.lower() in low for tok in ALLOWED_LICENSES)


def _load_ood_hashes() -> set[str]:
    if not WIKIMEDIA_MANIFEST.is_file():
        return set()
    return {
        str(x["sha256"]).lower() for x in json.loads(WIKIMEDIA_MANIFEST.read_text())
    }


def _file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _is_fake_flac_or_corrupt(audio: np.ndarray, sr: int) -> tuple[bool, str]:
    """Reject silent, severely clipped, or obvious 16 kHz brickwall MP3-transcoded FLACs."""
    if audio.ndim != 2 or audio.shape[1] != 2 or audio.shape[0] < sr * 20:
        return True, "too_short_or_not_stereo"
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    if rms < 10.0 ** (-42.0 / 20.0):
        return True, "near_silent"
    clip_frac = float(np.mean(np.abs(audio) >= 0.999))
    if clip_frac > 0.02:
        return True, f"clipped({clip_frac:.3f})"

    # Check middle 10s spectrum for brickwall 16 kHz MP3 transcode
    n = min(audio.shape[0], sr * 10)
    start = max(0, (audio.shape[0] - n) // 2)
    seg = audio[start : start + n].mean(axis=1)
    n_fft = 4096
    hop = 2048
    if len(seg) < n_fft:
        return False, "ok"
    n_frames = (len(seg) - n_fft) // hop + 1
    win = np.hanning(n_fft).astype(np.float32)
    psd = np.zeros(n_fft // 2 + 1, dtype=np.float64)
    for i in range(min(n_frames, 80)):
        frame = seg[i * hop : i * hop + n_fft] * win
        psd += np.abs(np.fft.rfft(frame)) ** 2
    psd /= max(1, min(n_frames, 80))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    db = 10.0 * np.log10(psd + 1e-16)
    e_13_15 = float(db[(freqs >= 13000) & (freqs <= 15000)].mean())
    e_16_18 = float(db[(freqs >= 16300) & (freqs <= 18500)].mean())
    # A sharp > 38 dB brickwall cliff right above 15.5 kHz when 13-15 kHz is bright indicates MP3 transcode
    if e_13_15 > -55.0 and (e_13_15 - e_16_18) > 38.0:
        return True, f"brickwall_16k(drop={e_13_15 - e_16_18:.1f}dB)"
    return False, "ok"


def _collect_musopen_candidates(
    *,
    orch_cap_s: float = 4.5 * 3600,
    chamber_cap_s: float = 2.5 * 3600,
    piano_cap_s: float = 3.0 * 3600,
) -> list[CandidateTrack]:
    meta = json.loads(
        _http_get_bytes("https://archive.org/metadata/MusopenCollectionAsFlac").decode()
    )
    lic = str(meta.get("metadata", {}).get("licenseurl", ""))
    if not _is_allowed_license(lic):
        raise ValueError(f"Unexpected Musopen license: {lic}")

    flacs = sorted(
        (
            f
            for f in meta.get("files", [])
            if str(f.get("name", "")).lower().endswith(".flac")
        ),
        key=lambda f: str(f.get("name", "")),
    )
    totals = {
        "classical_orchestra": 0.0,
        "classical_chamber": 0.0,
        "classical_piano": 0.0,
    }
    caps = {
        "classical_orchestra": orch_cap_s,
        "classical_chamber": chamber_cap_s,
        "classical_piano": piano_cap_s,
    }
    out: list[CandidateTrack] = []
    for f in flacs:
        name = str(f["name"])
        if _is_forbidden_ood(name):
            continue
        folder = name.split("/")[0] if "/" in name else name
        composer = folder.split("_")[0]
        low = folder.lower()
        if any(
            k in low
            for k in (
                "sonata",
                "piano",
                "chopin",
                "liszt",
                "debussy",
                "prelude",
                "etude",
                "nocturne",
            )
        ):
            genre = "classical_piano"
        elif any(
            k in low
            for k in ("quartet", "quintet", "trio", "cello", "violin", "chamber")
        ):
            genre = "classical_chamber"
        else:
            genre = "classical_orchestra"

        raw_len = str(f.get("length", "0"))
        dur = float(raw_len) if raw_len.replace(".", "", 1).isdigit() else 240.0
        if totals[genre] >= caps[genre]:
            continue
        totals[genre] += dur
        encoded = urllib.parse.quote(name)
        stem = f"musopen__{_slug(composer, 18)}__{_slug(Path(name).stem, 36)}"
        out.append(
            CandidateTrack(
                stem=stem,
                url=f"https://archive.org/download/MusopenCollectionAsFlac/{encoded}",
                artist=f"Musopen_{composer}",
                genre=genre,
                license=lic,
                source="musopen_ia",
            )
        )
    return out


def _collect_cineaudiodb_candidates(cap_s: float = 2.6 * 3600) -> list[CandidateTrack]:
    raw_csv = _http_get_bytes(
        "https://huggingface.co/datasets/disco-eth/cineaudiodb/raw/main/metadata.csv"
    ).decode()
    out: list[CandidateTrack] = []
    total = 0.0
    for row in csv.DictReader(io.StringIO(raw_csv)):
        if row.get("component") != "music":
            continue
        lic = str(row.get("license", ""))
        if not _is_allowed_license(lic):
            continue
        dur = float(row.get("duration_sec", "0"))
        if total >= cap_s:
            break
        file_name = str(row["file_name"])
        film_id = str(row["film_id"])
        out.append(
            CandidateTrack(
                stem=f"cineaudio__{_slug(film_id, 20)}__music",
                url=f"https://huggingface.co/datasets/disco-eth/cineaudiodb/resolve/main/{file_name}",
                artist=f"CineAudioDB_{film_id}",
                genre="cinematic_orchestral",
                license=lic,
                source="cineaudiodb_hf",
                max_seconds=min(dur, 1800.0),
            )
        )
        total += min(dur, 1800.0)
    return out


def _collect_ia_album_candidates(
    specs: list[tuple[str, str, float]],
) -> list[CandidateTrack]:
    """specs: list of (ia_identifier, genre, max_total_seconds)."""
    out: list[CandidateTrack] = []
    for ident, genre, max_sec in specs:
        meta = json.loads(
            _http_get_bytes(f"https://archive.org/metadata/{ident}").decode()
        )
        lic = str(meta.get("metadata", {}).get("licenseurl", ""))
        if not _is_allowed_license(lic):
            click.echo(f"Skipping {ident}: disallowed license {lic}", err=True)
            continue
        creator = str(meta.get("metadata", {}).get("creator", ident))
        if isinstance(meta.get("metadata", {}).get("creator"), list):
            creator = str(meta["metadata"]["creator"][0])
        flacs = sorted(
            (
                f
                for f in meta.get("files", [])
                if str(f.get("name", "")).lower().endswith(".flac")
            ),
            key=lambda f: str(f.get("name", "")),
        )
        acc = 0.0
        for f in flacs:
            name = str(f["name"])
            if _is_forbidden_ood(name) or _is_forbidden_ood(ident):
                continue
            raw_len = str(f.get("length", "0"))
            dur = float(raw_len) if raw_len.replace(".", "", 1).isdigit() else 240.0
            remaining = max_sec - acc
            if remaining < 30.0:
                break
            take = min(dur, remaining)
            acc += take
            encoded = urllib.parse.quote(name)
            stem = f"ia__{_slug(ident, 22)}__{_slug(Path(name).stem, 32)}"
            out.append(
                CandidateTrack(
                    stem=stem,
                    url=f"https://archive.org/download/{ident}/{encoded}",
                    artist=creator[:48],
                    genre=genre,
                    license=lic,
                    source=f"ia_{ident}",
                    max_seconds=take,
                )
            )
    return out


DEFAULT_IA_SPECS: list[tuple[str, str, float]] = [
    # Choir / Choral (Public Domain Mark 1.0)
    (
        "Mount_Lebanon_Choir__The_Great_Doxologies_In_The_Eight_Modes",
        "classical_choir",
        2800.0,
    ),
    (
        "ByzantineChoir-CostasZorba-ByzantinoiEkklesiastikoiYmnoi-vol",
        "classical_choir",
        2400.0,
    ),
    # Jazz / Brass / Acoustic (CC0 / CC-BY / CC-BY-SA)
    ("breaknorth", "jazz_acoustic", 600.0),
    ("tinear", "jazz_acoustic", 600.0),
    ("weirdandfunny", "jazz_acoustic", 600.0),
    ("gt462TheCirculatorySystem-JazzLoopsMalfunctioning", "jazz_acoustic", 1200.0),
    ("YaelBat-shimonAndArielBurger-Improvisations", "jazz_acoustic", 2400.0),
    ("TromboneImprovisedAmbientWorks", "jazz_acoustic", 2400.0),
    ("GSP-AP_Collection_V1-4", "jazz_acoustic", 2400.0),
    # Electronic / Synth / Percussion (CC0 / CC-BY / CC-BY-SA)
    ("FromZeroToHero", "electronic", 3000.0),
    ("elevatormusic", "electronic", 1800.0),
    ("unfound88", "electronic", 1800.0),
    ("foresthorizon", "electronic", 1800.0),
    ("2003-toyota-corolla", "electronic", 1800.0),
]


def _process_candidate(
    cand: CandidateTrack,
    out_dir: Path,
    ood_hashes: set[str],
    *,
    segment_sec: int = 210,
) -> list[dict[str, object]]:
    """Download, canonicalize to 44.1kHz/16-bit stereo FLAC segments, quality-check, and save."""
    # Idempotency: if segments already exist, keep them
    existing = sorted(out_dir.glob(f"{cand.stem}__seg*.flac"))
    if existing:
        rows = []
        for p in existing:
            info = sf.info(str(p))
            rows.append(
                {
                    "stem": p.stem,
                    "artist": cand.artist,
                    "genre": cand.genre,
                    "license": cand.license,
                    "source": cand.source,
                    "url": cand.url,
                    "duration_sec": round(info.frames / info.samplerate, 2),
                    "sha256": _file_sha256(p),
                }
            )
        return rows

    with TemporaryDirectory() as td:
        tmp = Path(td)
        raw_path = tmp / "raw.flac"
        _download_file(cand.url, raw_path)
        if _file_sha256(raw_path).lower() in ood_hashes:
            raise ValueError(f"OOD hash match rejected: {cand.url}")

        canon = tmp / "canon.flac"
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(raw_path),
            "-t",
            f"{cand.max_seconds:.1f}",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-sample_fmt",
            "s16",
            "-c:a",
            "flac",
            str(canon),
        ]
        subprocess.run(cmd, check=True)
        audio, sr = sf.read(str(canon), dtype="float32", always_2d=True)

        seg_samples = segment_sec * sr
        n_total = audio.shape[0]
        if n_total <= int(seg_samples * 1.4):
            slices = [(0, n_total)]
        else:
            slices = [
                (s, min(s + seg_samples, n_total))
                for s in range(0, n_total, seg_samples)
                if min(s + seg_samples, n_total) - s >= 25 * sr
            ]

        saved_rows: list[dict[str, object]] = []
        for idx, (s, e) in enumerate(slices):
            chunk = audio[s:e]
            bad, _reason = _is_fake_flac_or_corrupt(chunk, sr)
            if bad:
                continue
            seg_stem = f"{cand.stem}__seg{idx:02d}"
            dest = out_dir / f"{seg_stem}.flac"
            staged = tmp / f"{seg_stem}.flac"
            sf.write(staged, chunk, sr, subtype="PCM_16")
            sha = _file_sha256(staged)
            if sha.lower() in ood_hashes:
                continue
            staged.replace(dest)
            saved_rows.append(
                {
                    "stem": seg_stem,
                    "artist": cand.artist,
                    "genre": cand.genre,
                    "license": cand.license,
                    "source": cand.source,
                    "url": cand.url,
                    "duration_sec": round((e - s) / sr, 2),
                    "sha256": sha,
                }
            )
        return saved_rows


@click.command()
@click.option(
    "--output",
    type=click.Path(path_type=Path),
    default=Path(
        "/Users/rohanprasenkedari/Projects/audioreconstruction/data/extra_lossless"
    ),
)
@click.option(
    "--metadata-out",
    type=click.Path(path_type=Path),
    default=Path(
        "/Users/rohanprasenkedari/Projects/audioreconstruction/data/extra_metadata.json"
    ),
)
@click.option("--workers", default=4, type=int)
@click.option("--dry-run", is_flag=True)
def main(output: Path, metadata_out: Path, workers: int, dry_run: bool) -> None:
    """Curate and verify the multi-genre CC0/PD/CC-BY lossless augmentation pack."""
    ood_hashes = _load_ood_hashes()
    candidates: list[CandidateTrack] = []
    click.echo("Discovering Musopen PD classical tracks...")
    candidates.extend(_collect_musopen_candidates())
    click.echo("Discovering CineAudioDB CC-BY/CC-BY-SA music stems...")
    candidates.extend(_collect_cineaudiodb_candidates())
    click.echo(
        "Discovering verified IA CC0/PD/CC-BY choir, jazz, acoustic & electronic tracks..."
    )
    candidates.extend(_collect_ia_album_candidates(DEFAULT_IA_SPECS))

    # Deduplicate by stem
    unique: dict[str, CandidateTrack] = {}
    for c in candidates:
        unique.setdefault(c.stem, c)
    candidates = list(unique.values())
    click.echo(f"Total verified candidate source files: {len(candidates)}")
    if dry_run:
        from collections import Counter

        click.echo(f"By genre: {Counter(c.genre for c in candidates)}")
        return

    output.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict[str, object]] = []
    failures: list[str] = []

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = {
            pool.submit(_process_candidate, c, output, ood_hashes): c
            for c in candidates
        }
        for i, fut in enumerate(as_completed(futs), 1):
            cand = futs[fut]
            try:
                rows = fut.result()
                all_rows.extend(rows)
                if i % 10 == 0 or i == len(candidates):
                    hrs = sum(float(r["duration_sec"]) for r in all_rows) / 3600.0
                    click.echo(
                        f"  [{i}/{len(candidates)}] accepted={len(all_rows)} segments ({hrs:.2f} hrs), failures={len(failures)}"
                    )
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{cand.stem}: {exc}")
                click.echo(f"  WARN failed {cand.stem}: {exc}", err=True)

    all_rows.sort(key=lambda r: str(r["stem"]))
    metadata_out.parent.mkdir(parents=True, exist_ok=True)
    metadata_out.write_text(json.dumps(all_rows, indent=2))
    hrs = sum(float(r["duration_sec"]) for r in all_rows) / 3600.0
    from collections import Counter

    by_genre = Counter()
    for r in all_rows:
        by_genre[str(r["genre"])] += float(r["duration_sec"]) / 3600.0
    click.echo(f"\nCurated {len(all_rows)} FLAC segments ({hrs:.2f} hrs) -> {output}")
    for g, h in sorted(by_genre.items()):
        click.echo(f"  {g:24s}: {h:.2f} hrs")
    click.echo(f"Metadata written to {metadata_out} (failures: {len(failures)})")


if __name__ == "__main__":
    main()
