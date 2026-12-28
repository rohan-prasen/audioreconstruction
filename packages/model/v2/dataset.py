from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

import torch
from torch.utils.data import Dataset

from model.utils import load_audio
from model.v2.config import DataV2Config, ModelV2Config


def shared_gain_normalize(
    lossy: torch.Tensor, lossless: torch.Tensor, eps: float = 1e-6
) -> tuple[torch.Tensor, torch.Tensor]:
    """Scale both waveforms by the lossy peak so the residual ratio is preserved."""
    peak = lossy.abs().max()
    if peak <= eps:
        return lossy.clone(), lossless.clone()
    scale = 1.0 / peak
    return lossy * scale, lossless * scale


def _artist_key(stem: str, artist_map: dict[str, str]) -> str:
    if stem in artist_map:
        return artist_map[stem]
    parts = stem.split("__")
    if len(parts) >= 3:
        return f"{parts[0]}__{parts[1]}"
    return stem


def split_stems_by_artist(
    stems: list[str],
    meta_path: Path | None = None,
    val_split: float = 0.2,
    seed: int = 42,
) -> tuple[list[str], list[str]]:
    artist_map: dict[str, str] = {}
    if meta_path is not None and meta_path.exists():
        for entry in json.loads(meta_path.read_text()):
            if "stem" in entry and "artist" in entry:
                artist_map[entry["stem"]] = str(entry["artist"])

    groups: dict[str, list[str]] = defaultdict(list)
    for stem in sorted(stems):
        groups[_artist_key(stem, artist_map)].append(stem)

    keys = sorted(groups)
    rng = random.Random(seed)
    rng.shuffle(keys)

    if len(keys) == 1:
        only = groups[keys[0]]
        return list(only), list(only[-1:])

    target_val = max(1, round(len(stems) * val_split))
    val_stems: list[str] = []
    train_stems: list[str] = []
    for key in keys:
        group = groups[key]
        fits_val = len(val_stems) + len(group) <= target_val or not val_stems
        leaves_train = len(stems) - (len(val_stems) + len(group)) >= 1
        if fits_val and leaves_train:
            val_stems.extend(group)
        else:
            train_stems.extend(group)

    if not train_stems:
        train_stems, val_stems = val_stems[:-1], val_stems[-1:]
    return sorted(train_stems), sorted(val_stems)


class AudioPairV2Dataset(Dataset):
    """Aligned stereo (lossy, lossless, bitrate_idx) dataset with shared gain normalization."""

    def __init__(
        self,
        model_cfg: ModelV2Config,
        data_cfg: DataV2Config,
        file_stems: list[str],
        *,
        crops_per_track: int = 1,
        val_mode: bool = False,
    ) -> None:
        self.model_cfg = model_cfg
        self.data_cfg = data_cfg
        self.file_stems = list(file_stems)
        self.crops_per_track = max(1, crops_per_track)
        self.val_mode = val_mode
        self._validate_pairs()

        if val_mode:
            self._items: list[tuple[str, int]] = [
                (stem, br) for stem in self.file_stems for br in self.data_cfg.bitrates
            ]
        else:
            self._items = []

    def _validate_pairs(self) -> None:
        missing = []
        for stem in self.file_stems:
            lossless = self.data_cfg.lossless_dir / f"{stem}.flac"
            if not lossless.exists():
                missing.append(str(lossless))
            for br in self.data_cfg.bitrates:
                lossy = self.data_cfg.lossy_dir / str(br) / f"{stem}.mp3"
                if not lossy.exists():
                    missing.append(str(lossy))
        if missing:
            raise FileNotFoundError(
                f"Missing {len(missing)} files. First 5: {missing[:5]}"
            )

    def __len__(self) -> int:
        if self.val_mode:
            return len(self._items)
        return len(self.file_stems) * self.crops_per_track

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        if self.val_mode:
            stem, bitrate = self._items[idx]
        else:
            stem = self.file_stems[idx % len(self.file_stems)]
            bitrate = random.choice(self.data_cfg.bitrates)

        sr = self.model_cfg.sample_rate
        ch = self.model_cfg.in_channels
        seg_len = self.model_cfg.segment_length

        lossless = load_audio(
            self.data_cfg.lossless_dir / f"{stem}.flac", target_sr=sr, channels=ch
        )
        lossy = load_audio(
            self.data_cfg.lossy_dir / str(bitrate) / f"{stem}.mp3",
            target_sr=sr,
            channels=ch,
        )

        min_len = min(lossless.shape[-1], lossy.shape[-1])
        if min_len < seg_len:
            pad = seg_len - min_len
            lossless = torch.nn.functional.pad(lossless, (0, pad))
            lossy = torch.nn.functional.pad(lossy, (0, pad))
            min_len = seg_len

        start = (
            (min_len - seg_len) // 2
            if self.val_mode
            else random.randint(0, min_len - seg_len)
        )
        lossless = lossless[:, start : start + seg_len]
        lossy = lossy[:, start : start + seg_len]

        lossy, lossless = shared_gain_normalize(lossy, lossless)
        br_idx = torch.tensor(
            self.model_cfg.bitrate_to_index(bitrate), dtype=torch.long
        )
        return lossy, lossless, br_idx


def build_v2_splits(
    model_cfg: ModelV2Config,
    data_cfg: DataV2Config,
    val_split: float = 0.2,
    seed: int = 42,
    crops_per_track: int = 8,
) -> tuple[AudioPairV2Dataset, AudioPairV2Dataset]:
    stems = sorted(p.stem for p in data_cfg.lossless_dir.glob("*.flac"))
    if not stems:
        raise FileNotFoundError(f"No .flac files in {data_cfg.lossless_dir}")

    train_stems, val_stems = split_stems_by_artist(
        stems,
        meta_path=data_cfg.resolved_metadata_path(),
        val_split=val_split,
        seed=seed,
    )
    train_ds = AudioPairV2Dataset(
        model_cfg,
        data_cfg,
        train_stems,
        crops_per_track=crops_per_track,
        val_mode=False,
    )
    val_ds = AudioPairV2Dataset(model_cfg, data_cfg, val_stems, val_mode=True)
    return train_ds, val_ds
