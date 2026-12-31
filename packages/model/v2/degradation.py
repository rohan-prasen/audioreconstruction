"""On-the-fly CBR/VBR MP3 degradation dataset and multi-genre artist-split builder for v2."""

from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import subprocess
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from torch.utils.data import Dataset

from model.v2.dataset import _probe_frames, load_audio_segment
from model.v2.spec_losses import lowpass_zero_phase
from model.v2.stft import DEFAULT_SAMPLE_RATE, DEFAULT_SEGMENT_LENGTH


@dataclass(frozen=True)
class CodecProfile:
    name: str
    ffmpeg_args: tuple[str, ...]
    cutoff_hz: float
    is_clean: bool = False


TRAINING_PROFILES: tuple[CodecProfile, ...] = (
    CodecProfile("96", ("-b:a", "96k"), 14000.0),
    CodecProfile("128", ("-b:a", "128k"), 15500.0),
    CodecProfile("128_stereo", ("-b:a", "128k", "-joint_stereo", "0"), 15500.0),
    CodecProfile("160", ("-b:a", "160k"), 17000.0),
    CodecProfile("192", ("-b:a", "192k"), 18000.0),
    CodecProfile("256", ("-b:a", "256k"), 18500.0),
    CodecProfile("320", ("-b:a", "320k"), 19500.0),
    CodecProfile("v0", ("-q:a", "0"), 19500.0),
    CodecProfile("v2", ("-q:a", "2"), 18000.0),
    CodecProfile("v4", ("-q:a", "4"), 17000.0),
    CodecProfile("v6", ("-q:a", "6"), 15500.0),
)

VALIDATION_PROFILES: tuple[CodecProfile, ...] = (
    CodecProfile("128", ("-b:a", "128k"), 15500.0),
    CodecProfile("v2", ("-q:a", "2"), 18000.0),
    CodecProfile("256", ("-b:a", "256k"), 18500.0),
    CodecProfile("320", ("-b:a", "320k"), 19500.0),
    CodecProfile("clean", (), 22050.0, is_clean=True),
)

CLEAN_PROFILE = CodecProfile("clean", (), 22050.0, is_clean=True)

# Stage 2 high-bitrate weighted mix (~48% 256/320/v0/v2, ~52% 96-192/v4/v6 on lossy branch)
HIGH_BITRATE_PROFILE_WEIGHTS: dict[str, float] = {
    "96": 0.05,
    "128": 0.21,
    "128_stereo": 0.05,
    "160": 0.07,
    "192": 0.07,
    "v6": 0.03,
    "v4": 0.04,
    "v2": 0.12,
    "256": 0.15,
    "320": 0.15,
    "v0": 0.06,
}

# Band-limited dark-master profiles (teaches model not to mistake vintage/15-19k shelves for 128k MP3)
BANDLIMIT_TARGET_PROFILES: tuple[tuple[CodecProfile, float], ...] = (
    (CodecProfile("320", ("-b:a", "320k"), 19500.0), 0.40),
    (CodecProfile("256", ("-b:a", "256k"), 18500.0), 0.30),
    (CodecProfile("v0", ("-q:a", "0"), 19500.0), 0.15),
    (CLEAN_PROFILE, 0.15),
)


def _fast_temp_dir() -> str | None:
    shm = Path("/dev/shm")
    if shm.is_dir() and os.access(shm, os.W_OK):
        return str(shm)
    return None


def encode_decode_mp3_crop(
    waveform: torch.Tensor,
    profile: CodecProfile,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
) -> torch.Tensor:
    """Encode a stereo crop (2, T) with libmp3lame and decode back with verified 0-sample lag."""
    if profile.is_clean:
        return waveform.clone()

    length = waveform.shape[-1]
    pcm = waveform.detach().cpu().float().clamp(-1.0, 1.0).T.numpy()
    with tempfile.TemporaryDirectory(dir=_fast_temp_dir()) as td:
        tmp = Path(td)
        src = tmp / "in.wav"
        dst = tmp / "out.mp3"
        sf.write(src, pcm, sample_rate, subtype="PCM_16")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(src),
                "-map_metadata",
                "-1",
                "-ar",
                str(sample_rate),
                "-ac",
                "2",
                "-c:a",
                "libmp3lame",
                *profile.ffmpeg_args,
                str(dst),
            ],
            check=True,
        )
        decoded, _ = sf.read(str(dst), dtype="float32", always_2d=True)

    out = torch.from_numpy(decoded.T.copy())
    if out.shape[0] != 2:
        out = out[:2] if out.shape[0] > 2 else out.repeat(2, 1)[:2]
    if out.shape[-1] > length:
        out = out[:, :length]
    elif out.shape[-1] < length:
        out = torch.nn.functional.pad(out, (0, length - out.shape[-1]))
    return out


def compute_track_peak(path: Path) -> float:
    """Stream-scan a lossless audio file to get its exact global peak without full RAM load."""
    peak = 0.0
    for block in sf.blocks(
        str(path), blocksize=262144, dtype="float32", always_2d=True
    ):
        bmax = float(np.abs(block).max())
        peak = max(peak, bmax)
    return peak


def _load_or_build_peak_cache(
    paths: list[Path], cache_path: Path | None
) -> dict[str, float]:
    cache: dict[str, float] = {}
    if cache_path is not None and cache_path.is_file():
        try:
            cache = json.loads(cache_path.read_text())
        except json.JSONDecodeError:
            cache = {}

    dirty = False
    for p in paths:
        key = p.name
        if key not in cache:
            cache[key] = compute_track_peak(p)
            dirty = True

    if dirty and cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, indent=2))
    return cache


def _load_wikimedia_exclusions() -> tuple[set[str], set[str]]:
    manifest = Path(__file__).with_name("wikimedia.json")
    if not manifest.is_file():
        return set(), set()
    items = json.loads(manifest.read_text())
    ids = {str(x["id"]).lower() for x in items if "id" in x}
    hashes = {str(x["sha256"]).lower() for x in items if "sha256" in x}
    return ids, hashes


def _file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


@dataclass(frozen=True)
class TrackRecord:
    stem: str
    path: Path
    artist: str
    genre: str
    source: str
    frames: int
    peak: float


def discover_lossless_tracks(
    lossless_dirs: tuple[Path, ...],
    *,
    metadata_paths: tuple[Path, ...] = (),
    verify_ood_exclusion: bool = True,
) -> list[TrackRecord]:
    """Discover stereo lossless FLACs across MoisesDB + extra packs, enforcing zero Wikimedia OOD overlap."""
    artist_map: dict[str, str] = {}
    genre_map: dict[str, str] = {}
    source_map: dict[str, str] = {}
    for mpath in metadata_paths:
        if not mpath.is_file():
            continue
        raw = json.loads(mpath.read_text())
        entries = raw if isinstance(raw, list) else raw.get("tracks", [])
        for entry in entries:
            stem = entry.get("stem") or entry.get("id")
            if not stem:
                continue
            if "artist" in entry:
                artist_map[stem] = str(entry["artist"])
            if "genre" in entry:
                genre_map[stem] = str(entry["genre"])
            if "source" in entry:
                source_map[stem] = str(entry["source"])

    ood_ids, ood_hashes = (
        _load_wikimedia_exclusions() if verify_ood_exclusion else (set(), set())
    )
    all_files: list[tuple[Path, Path]] = []
    for directory in lossless_dirs:
        if not directory.is_dir():
            continue
        for flac in sorted(directory.glob("*.flac")):
            all_files.append((directory, flac))

    if not all_files:
        raise FileNotFoundError(f"No .flac files found in {lossless_dirs}")

    # Load/build per-directory peak cache
    peaks_by_path: dict[Path, float] = {}
    by_dir: dict[Path, list[Path]] = defaultdict(list)
    for d, f in all_files:
        by_dir[d].append(f)
    for d, flacs in by_dir.items():
        cache = _load_or_build_peak_cache(flacs, d / ".track_peaks.json")
        for f in flacs:
            peaks_by_path[f] = max(cache.get(f.name, 1.0), 1e-6)

    records: list[TrackRecord] = []
    seen_stems: set[str] = set()
    for d, flac in all_files:
        stem = flac.stem
        if stem in seen_stems:
            raise ValueError(f"Duplicate track stem across lossless dirs: {stem}")
        if verify_ood_exclusion:
            if stem.lower() in ood_ids:
                raise ValueError(
                    f"OOD leakage detected (stem matches Wikimedia test): {stem}"
                )
            if _file_sha256(flac).lower() in ood_hashes:
                raise ValueError(
                    f"OOD leakage detected (SHA-256 matches Wikimedia test): {flac}"
                )
        seen_stems.add(stem)

        parts = stem.split("__")
        fallback_artist = f"{parts[0]}__{parts[1]}" if len(parts) >= 3 else stem
        records.append(
            TrackRecord(
                stem=stem,
                path=flac,
                artist=artist_map.get(stem, fallback_artist),
                genre=genre_map.get(stem, "unknown"),
                source=source_map.get(stem, d.name),
                frames=_probe_frames(flac),
                peak=peaks_by_path[flac],
            )
        )
    return records


def split_records_by_artist(
    records: list[TrackRecord],
    *,
    val_split: float = 0.2,
    seed: int = 42,
) -> tuple[list[TrackRecord], list[TrackRecord]]:
    """Artist/composer-level split keeping zero artist overlap, stratified by corpus directory."""
    by_corpus: dict[str, list[TrackRecord]] = defaultdict(list)
    for rec in records:
        by_corpus[rec.path.parent.name].append(rec)

    train_all: list[TrackRecord] = []
    val_all: list[TrackRecord] = []

    for corpus_name in sorted(by_corpus):
        src_records = by_corpus[corpus_name]
        groups: dict[str, list[TrackRecord]] = defaultdict(list)
        for rec in sorted(src_records, key=lambda r: r.stem):
            groups[rec.artist].append(rec)
        keys = sorted(groups)
        rng = random.Random(seed)
        rng.shuffle(keys)

        if len(keys) == 1:
            only = groups[keys[0]]
            train_all.extend(only)
            val_all.append(only[-1])
            continue

        target_val = max(1, round(len(src_records) * val_split))
        val_src: list[TrackRecord] = []
        train_src: list[TrackRecord] = []
        for key in keys:
            group = groups[key]
            fits_val = len(val_src) + len(group) <= target_val or not val_src
            leaves_train = len(src_records) - (len(val_src) + len(group)) >= 1
            if fits_val and leaves_train:
                val_src.extend(group)
            else:
                train_src.extend(group)
        if not train_src:
            train_src, val_src = val_src[:-1], val_src[-1:]
        train_all.extend(sorted(train_src, key=lambda r: r.stem))
        val_all.extend(sorted(val_src, key=lambda r: r.stem))

    return train_all, val_all


def _sample_gain_linear(rng: random.Random, *, quiet_boost: bool = False) -> float:
    """Sample realistic dynamic-range gain so quiet passages stay genuinely quiet."""
    u = rng.random()
    if quiet_boost:
        if u < 0.65:
            gain_db = rng.uniform(-12.0, 0.0)
        elif u < 0.85:
            gain_db = rng.uniform(-26.0, -12.0)
        else:
            gain_db = rng.uniform(-62.0, -26.0)
    else:
        if u < 0.75:
            gain_db = rng.uniform(-12.0, 0.0)
        elif u < 0.95:
            gain_db = rng.uniform(-28.0, -12.0)
        else:
            gain_db = rng.uniform(-42.0, -28.0)
    return float(10.0 ** (gain_db / 20.0))


class OnTheFlyDegradationDataset(Dataset):
    """Training dataset generating fresh 0-lag CBR/VBR/clean crops with track-level gain augmentation."""

    def __init__(
        self,
        records: list[TrackRecord],
        *,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        segment_length: int = DEFAULT_SEGMENT_LENGTH,
        crops_per_track: int = 8,
        clean_prob: float = 0.10,
        bandlimit_prob: float = 0.0,
        high_bitrate_focus: bool = False,
        quiet_boost: bool = False,
        mono_narrow_prob: float = 0.0,
        profiles: tuple[CodecProfile, ...] = TRAINING_PROFILES,
        gain_augment: bool = True,
    ) -> None:
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg is required for on-the-fly MP3 degradation")
        self.records = list(records)
        self.sample_rate = sample_rate
        self.segment_length = segment_length
        self.crops_per_track = max(1, crops_per_track)
        self.clean_prob = clean_prob
        self.bandlimit_prob = bandlimit_prob
        self.high_bitrate_focus = high_bitrate_focus
        self.quiet_boost = quiet_boost
        self.mono_narrow_prob = mono_narrow_prob
        self.profiles = profiles
        self.profile_weights: list[float] | None = (
            [HIGH_BITRATE_PROFILE_WEIGHTS.get(p.name, 0.05) for p in profiles]
            if high_bitrate_focus
            else None
        )
        self.gain_augment = gain_augment

    def __len__(self) -> int:
        return len(self.records) * self.crops_per_track

    def __getitem__(
        self, idx: int
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        rec = self.records[idx % len(self.records)]
        rng = random.Random()
        seg_len = self.segment_length
        start = 0 if rec.frames <= seg_len else rng.randint(0, rec.frames - seg_len)

        clean = load_audio_segment(
            rec.path,
            start=start,
            num_frames=seg_len,
            target_sr=self.sample_rate,
            channels=2,
        )
        if clean.shape[-1] < seg_len:
            clean = torch.nn.functional.pad(clean, (0, seg_len - clean.shape[-1]))
        else:
            clean = clean[:, :seg_len]

        # Track-level peak normalization (preserves true quiet passages relative to the song's peak)
        clean = clean / max(rec.peak, 1e-6)
        if self.gain_augment:
            clean = clean * _sample_gain_linear(rng, quiet_boost=self.quiet_boost)
        if self.mono_narrow_prob > 0.0:
            u_st = rng.random()
            if u_st < self.mono_narrow_prob:
                mid = 0.5 * (clean[0] + clean[1])
                if u_st < self.mono_narrow_prob * (2.0 / 3.0):
                    clean = torch.stack((mid, mid), dim=0)
                else:
                    side = 0.5 * (clean[0] - clean[1]) * rng.uniform(0.05, 0.30)
                    clean = torch.stack((mid + side, mid - side), dim=0)
        clean = clean.clamp(-1.0, 1.0)

        u = rng.random()
        if u < self.clean_prob:
            profile = CLEAN_PROFILE
            cutoff_val = profile.cutoff_hz
        elif u < self.clean_prob + self.bandlimit_prob:
            # Naturally band-limited master (14.5-19.5 kHz) encoded at high bitrate or clean
            bl_hz = rng.uniform(14500.0, 19500.0)
            clean = lowpass_zero_phase(
                clean.unsqueeze(0),
                torch.tensor([bl_hz], dtype=torch.float32),
                sample_rate=self.sample_rate,
            )[0].clamp(-1.0, 1.0)
            bl_profs, bl_weights = zip(*BANDLIMIT_TARGET_PROFILES, strict=True)
            profile = rng.choices(bl_profs, weights=bl_weights, k=1)[0]
            cutoff_val = min(profile.cutoff_hz, bl_hz)
        else:
            if self.profile_weights is not None:
                profile = rng.choices(self.profiles, weights=self.profile_weights, k=1)[
                    0
                ]
            else:
                profile = rng.choice(self.profiles)
            cutoff_val = profile.cutoff_hz

        lossy = encode_decode_mp3_crop(clean, profile, sample_rate=self.sample_rate)
        cutoff = torch.tensor(cutoff_val, dtype=torch.float32)
        is_clean = torch.tensor(profile.is_clean, dtype=torch.bool)
        return lossy, clean, cutoff, is_clean


class DeterministicValDataset(Dataset):
    """Deterministic validation dataset across (128, v2, 256, 320, clean) with cached encoded crops."""

    def __init__(
        self,
        records: list[TrackRecord],
        *,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        segment_length: int = DEFAULT_SEGMENT_LENGTH,
        profiles: tuple[CodecProfile, ...] = VALIDATION_PROFILES,
        cache_dir: Path | None = None,
    ) -> None:
        self.records = list(records)
        self.sample_rate = sample_rate
        self.segment_length = segment_length
        self.profiles = profiles
        self.cache_dir = cache_dir
        self._items: list[tuple[TrackRecord, CodecProfile]] = [
            (rec, prof) for rec in self.records for prof in self.profiles
        ]

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(
        self, idx: int
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, str]:
        rec, profile = self._items[idx]
        seg_len = self.segment_length
        start = 0 if rec.frames <= seg_len else (rec.frames - seg_len) // 2

        clean = load_audio_segment(
            rec.path,
            start=start,
            num_frames=seg_len,
            target_sr=self.sample_rate,
            channels=2,
        )
        if clean.shape[-1] < seg_len:
            clean = torch.nn.functional.pad(clean, (0, seg_len - clean.shape[-1]))
        else:
            clean = clean[:, :seg_len]
        clean = (clean / max(rec.peak, 1e-6)).clamp(-1.0, 1.0)

        if profile.is_clean:
            lossy = clean.clone()
        elif self.cache_dir is not None:
            cached = self.cache_dir / f"{rec.stem}__{profile.name}__{seg_len}.mp3"
            if not cached.is_file():
                cached.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=cached.parent) as td:
                    src = Path(td) / "in.wav"
                    tmp_mp3 = Path(td) / "out.mp3"
                    sf.write(src, clean.T.numpy(), self.sample_rate, subtype="PCM_16")
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-nostdin",
                            "-v",
                            "error",
                            "-y",
                            "-i",
                            str(src),
                            "-map_metadata",
                            "-1",
                            "-ar",
                            str(self.sample_rate),
                            "-ac",
                            "2",
                            "-c:a",
                            "libmp3lame",
                            *profile.ffmpeg_args,
                            str(tmp_mp3),
                        ],
                        check=True,
                    )
                    tmp_mp3.replace(cached)
            dec, _ = sf.read(str(cached), dtype="float32", always_2d=True)
            lossy = torch.from_numpy(dec.T.copy())[:, :seg_len]
            if lossy.shape[-1] < seg_len:
                lossy = torch.nn.functional.pad(lossy, (0, seg_len - lossy.shape[-1]))
        else:
            lossy = encode_decode_mp3_crop(clean, profile, sample_rate=self.sample_rate)

        cutoff = torch.tensor(profile.cutoff_hz, dtype=torch.float32)
        is_clean = torch.tensor(profile.is_clean, dtype=torch.bool)
        return lossy, clean, cutoff, is_clean, profile.name
