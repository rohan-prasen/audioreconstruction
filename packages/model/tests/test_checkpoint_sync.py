import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from model import checkpoint_sync as sync


class CheckpointTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = self.root / "source"
        self.source.mkdir()
        self.dest = self.root / "checkpoints"
        self.enterContext(patch.object(sync, "REMOTE", self.root))
        self.enterContext(patch.object(sync, "CHUNK", 4))
        self.enterContext(
            patch.object(sync.subprocess, "run", side_effect=self.transfer)
        )

    def transfer(self, command, **kwargs):
        if command[1] == "download":
            shutil.copyfile(command[-2], command[-1])
        else:
            Path(command[-1]).unlink()

    def snapshot(self, kind, epoch):
        for name in sync.FILES:
            (self.source / name).write_bytes(bytes([epoch]) * 9)
        return sync.stage(self.source, kind, epoch)

    def test_keep_only_verified_snapshots(self):
        for kind, epoch in [("best", 1), ("latest", 2), ("latest", 3), ("final", 4)]:
            sync.receive(self.snapshot(kind, epoch), "test", self.dest)
        self.assertEqual(
            {p.name for p in self.dest.iterdir()}, {"best-1", "latest-3", "final-4"}
        )
        data = self.snapshot("best", 5)
        next(self.root.glob("*.bin")).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "checksum"):
            sync.receive(data, "test", self.dest)
        self.assertFalse((self.dest / "best-5").exists())
        for name in sync.FILES:
            self.assertEqual((self.dest / "best-1" / name).read_bytes(), bytes([1]) * 9)

    def test_cleanup_failure_keeps_sync_running(self):
        with (
            patch.object(Path, "unlink", side_effect=OSError),
            self.assertLogs(level="WARNING"),
        ):
            sync.receive(self.snapshot("best", 1), "test", self.dest)
        sync.receive(self.snapshot("best", 2), "test", self.dest)
        self.assertEqual(list(self.dest.iterdir()), [self.dest / "best-2"])

    def test_low_disk_preserves_remote_files(self):
        with patch.object(shutil, "disk_usage") as usage:
            usage.return_value.free = 1
            with self.assertRaisesRegex(OSError, "disk space"):
                self.snapshot("best", 1)
        self.assertFalse(list(self.root.glob("*.bin")))
        self.assertEqual(len(list(self.source.iterdir())), len(sync.FILES))

    def test_invalid_destination(self):
        data = self.snapshot("best", 1)
        data["kind"] = "../escape"
        with self.assertRaises(ValueError):
            sync.receive(data, "test", self.dest)
