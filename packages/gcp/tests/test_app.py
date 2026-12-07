import base64
import json
import shutil
from pathlib import Path

import numpy as np
import onnx
import pytest
import soundfile as sf
from fastapi.testclient import TestClient
from gcp import app as api_app
from gcp.uploads import BlobStorageError, UploadStore
from mutagen.flac import FLAC
from mutagen.id3 import APIC, COMM, ID3, TIT2
from onnx import TensorProto, helper

BLOB_NAME = "a" * 32 + ".mp3"
COVER = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jQioAAAAASUVORK5CYII="
)


class FakeBackend:
    """In-memory adapter: the second adapter that makes the seam real."""

    def __init__(self, src: Path, dst: Path) -> None:
        self.src, self.dst = src, dst
        self.deleted: list[str] = []
        self.downloaded: list[Path] = []
        self.size_value = src.stat().st_size
        self.missing = False

    def upload_url(self, blob_name):
        return f"https://blob.test/{blob_name}"

    def download_url(self, blob_name, filename):
        return f"https://blob.test/{blob_name}"

    def size(self, blob_name):
        if self.missing:
            raise BlobStorageError("Missing")
        return self.size_value

    def download(self, blob_name, dest):
        assert blob_name == BLOB_NAME
        self.downloaded.append(dest)
        shutil.copyfile(self.src, dest)

    def put_output(self, src, blob_name):
        shutil.copyfile(src, self.dst)

    def delete(self, blob_name):
        self.deleted.append(blob_name)


@pytest.fixture(autouse=True)
def limit_storage():
    storage = api_app.limiter.limiter.storage
    storage.reset()
    yield
    storage.reset()


@pytest.fixture
def model_path(tmp_path, monkeypatch):
    path = tmp_path / "model.onnx"
    shape = ["batch", 2, 1024]
    graph = helper.make_graph(
        [helper.make_node("Identity", ["audio"], ["audio_out"])],
        "test",
        [helper.make_tensor_value_info("audio", TensorProto.FLOAT, shape)],
        [helper.make_tensor_value_info("audio_out", TensorProto.FLOAT, shape)],
    )
    onnx.save(
        helper.make_model(
            graph, opset_imports=[helper.make_opsetid("", 18)], ir_version=9
        ),
        path,
    )
    path.with_name("config.json").write_text(
        json.dumps({"sample_rate": 44100, "segment_length": 1024, "in_channels": 2})
    )
    monkeypatch.setenv("MODEL_PATH", str(path))
    monkeypatch.delenv("CONFIG_PATH", raising=False)
    monkeypatch.delenv("REQUIRE_CUDA", raising=False)
    return path


@pytest.fixture
def stored_mp3(tmp_path, monkeypatch):
    src = tmp_path / "source.mp3"
    dst = tmp_path / "uploaded.flac"
    audio = np.sin(np.arange(2400, dtype=np.float32) * 0.15) * 0.5
    sf.write(src, audio, 24000, format="MP3")
    tags = ID3()
    tags.add(TIT2(encoding=3, text=["Test title"]))
    tags.add(COMM(encoding=3, lang="eng", desc="comment", text=["Test comment"]))
    tags.add(APIC(encoding=3, mime="image/png", type=3, data=COVER))
    tags.save(src)

    backend = FakeBackend(src, dst)
    monkeypatch.setattr(api_app, "uploads", UploadStore(backend))
    return src, dst, backend.deleted, backend.downloaded


def test_health_upload_and_reconstruction(model_path, stored_mp3, monkeypatch):
    src, dst, deleted, downloaded = stored_mp3
    with TestClient(api_app.app) as client:
        response = client.get("/health-check")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "model_loaded": True}

        response = client.post("/upload-url")
        assert response.status_code == 200
        blob = response.json()["blobName"]
        assert blob.endswith(".mp3")
        assert response.json()["uploadUrl"] == f"https://blob.test/{blob}"

        response = client.post(
            "/model-serve", json={"blobName": BLOB_NAME, "filename": "Track #1.mp3"}
        )
        assert response.status_code == 200
        assert response.json()["filename"] == "Track _1_reconstructed.flac"
        assert response.json()["downloadUrl"].endswith(".flac")
        assert response.json()["size"] == dst.stat().st_size

    flac = FLAC(dst)
    assert flac["title"] == ["Test title"]
    assert flac["comment"] == ["Test comment"]
    assert flac.pictures[0].data == COVER
    audio, rate = sf.read(dst)
    assert rate == 44100
    expected_frames = (sf.info(src).frames * 44100 + 24000 - 1) // 24000
    assert audio.shape == (expected_frames, 2)
    np.testing.assert_array_equal(audio[:, 0], audio[:, 1])
    assert np.abs(audio).max() >= 0.99
    assert deleted == [BLOB_NAME]
    assert not downloaded[0].parent.exists()


def test_health_is_unavailable_when_startup_fails(model_path: Path):
    model_path.unlink()
    with TestClient(api_app.app) as client:
        response = client.get("/health-check")
        assert response.status_code == 503
        assert response.json() == {"status": "degraded", "model_loaded": False}
        assert (
            client.post("/model-serve", json={"blobName": BLOB_NAME}).status_code == 503
        )


@pytest.mark.parametrize(
    "case, expected",
    [
        ("invalid", 400),
        ("missing", 404),
        ("size", 413),
        ("duration", 413),
        ("timeout", 504),
    ],
)
def test_reconstruction_rejects_invalid_inputs_and_cleans_up(
    model_path, stored_mp3, monkeypatch, case, expected
):
    src, dst, deleted, downloaded = stored_mp3
    blob = BLOB_NAME
    if case == "invalid":
        blob += "\n"
    elif case == "missing":
        api_app.uploads._backend.missing = True
    elif case == "size":
        api_app.uploads._backend.size_value = api_app.uploads._max_bytes + 1
    elif case == "duration":
        sf.write(src, np.zeros(361 * 8000, dtype=np.float32), 8000, format="MP3")
    elif case == "timeout":
        monkeypatch.setattr(api_app, "INFERENCE_TIMEOUT", 0)

    with TestClient(api_app.app) as client:
        response = client.post("/model-serve", json={"blobName": blob})
    assert response.status_code == expected
    assert not dst.exists()
    if case in {"duration", "timeout"}:
        assert len(downloaded) == 1
        assert not downloaded[0].parent.exists()
    else:
        assert not downloaded
    assert deleted == ([BLOB_NAME] if case in {"size", "duration", "timeout"} else [])
