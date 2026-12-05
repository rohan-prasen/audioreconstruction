//! Real-model in-process ONNX end-to-end integration tests for `audioreconstructor`.

use std::fs;
use std::io::{self, Write};
use std::path::Path;
use std::process::Command as ProcessCommand;
use std::sync::{Arc, Mutex};

use audioreconstructor::args::Cli;
use audioreconstructor::cache::DownloadConfig;
use audioreconstructor::engine::{CoreEngine, build_synthetic_pcm16_wav};
use audioreconstructor::run_cli;
use audioreconstructor_tui::Tui;
use clap::Parser;

#[derive(Clone, Default)]
struct SharedBuf(Arc<Mutex<Vec<u8>>>);

impl Write for SharedBuf {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        self.0.lock().unwrap().extend_from_slice(buf);
        Ok(buf.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

impl SharedBuf {
    fn text(&self) -> String {
        String::from_utf8(self.0.lock().unwrap().clone()).unwrap()
    }
}

fn repo_assets() -> (std::path::PathBuf, std::path::PathBuf, std::path::PathBuf) {
    let ort = std::env::var_os("AUDIORECONSTRUCTOR_TEST_ORT")
        .expect("set AUDIORECONSTRUCTOR_TEST_ORT to run real-model CLI integration tests");
    let exported = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../packages/onnx/exported");
    (
        exported.join("model.onnx"),
        exported.join("config.json"),
        std::path::PathBuf::from(ort),
    )
}

#[test]
#[ignore = "requires AUDIORECONSTRUCTOR_TEST_ORT pointing to a local ONNX Runtime shared library"]
fn real_model_doctor_enhance_single_and_nested_folder_end_to_end() {
    let (model, config, ort) = repo_assets();
    let temp = tempfile::tempdir().unwrap();
    let engine = CoreEngine;
    let download_cfg = DownloadConfig::default();

    // 1. In-process `doctor` self-test with real model
    let doctor_sink = SharedBuf::default();
    let doctor_tui = Tui::plain(Box::new(doctor_sink.clone()));
    let doctor_cli = Cli::parse_from([
        "audioreconstructor",
        "doctor",
        "--model",
        model.to_str().unwrap(),
        "--config",
        config.to_str().unwrap(),
        "--ort",
        ort.to_str().unwrap(),
    ]);
    assert_eq!(
        run_cli(doctor_cli, &doctor_tui, &engine, &download_cfg),
        0,
        "doctor failed: {}",
        doctor_sink.text()
    );
    assert!(doctor_sink.text().contains("Status: healthy"));

    // 2. Positional single-file `enhance` writes `<stem>_reconstructed.flac` next to input
    let wav_bytes = build_synthetic_pcm16_wav(44_100, 2, 128);
    let single_dir = temp.path().join("single");
    fs::create_dir_all(&single_dir).unwrap();
    let single_input = single_dir.join("original.wav");
    fs::write(&single_input, &wav_bytes).unwrap();

    let single_sink = SharedBuf::default();
    let single_tui = Tui::plain(Box::new(single_sink.clone()));
    let single_cli = Cli::parse_from([
        "audioreconstructor",
        "enhance",
        single_input.to_str().unwrap(),
        "--model",
        model.to_str().unwrap(),
        "--config",
        config.to_str().unwrap(),
        "--ort",
        ort.to_str().unwrap(),
    ]);
    assert_eq!(
        run_cli(single_cli, &single_tui, &engine, &download_cfg),
        0,
        "single enhance failed: {}",
        single_sink.text()
    );
    let single_out = single_dir.join("original_reconstructed.flac");
    assert_eq!(&fs::read(&single_out).unwrap()[..4], b"fLaC");

    // 3. Explicit `--input` and `--output`
    let custom_out = temp.path().join("custom/renamed.flac");
    let custom_sink = SharedBuf::default();
    let custom_tui = Tui::plain(Box::new(custom_sink.clone()));
    let custom_cli = Cli::parse_from([
        "audioreconstructor",
        "enhance",
        "--input",
        single_input.to_str().unwrap(),
        "--output",
        custom_out.to_str().unwrap(),
        "--model",
        model.to_str().unwrap(),
        "--config",
        config.to_str().unwrap(),
        "--ort",
        ort.to_str().unwrap(),
    ]);
    assert_eq!(
        run_cli(custom_cli, &custom_tui, &engine, &download_cfg),
        0,
        "custom enhance failed: {}",
        custom_sink.text()
    );
    assert_eq!(&fs::read(&custom_out).unwrap()[..4], b"fLaC");

    // 4. Nested `--folder` writes `<folder>_enhanced/<sub_enhanced>/<stem>_reconstructed.flac`
    let folder = temp.path().join("library");
    let nested = folder.join("album/disc1");
    fs::create_dir_all(&nested).unwrap();
    fs::write(folder.join("root.wav"), &wav_bytes).unwrap();
    fs::write(nested.join("nested.wav"), &wav_bytes).unwrap();

    // If ffmpeg is installed, also verify an ID3v2-tagged MP3 preserves metadata into FLAC!
    let tagged_mp3 = nested.join("tagged.mp3");
    let has_ffmpeg = ProcessCommand::new("ffmpeg")
        .args([
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            single_input.to_str().unwrap(),
            "-c:a",
            "libmp3lame",
            "-metadata",
            "title=Golden Hour Test",
            "-metadata",
            "artist=Audiophile Ensemble",
            tagged_mp3.to_str().unwrap(),
        ])
        .status()
        .is_ok_and(|s| s.success());

    let folder_sink = SharedBuf::default();
    let folder_tui = Tui::plain(Box::new(folder_sink.clone()));
    let folder_cli = Cli::parse_from([
        "audioreconstructor",
        "enhance",
        "--folder",
        folder.to_str().unwrap(),
        "--model",
        model.to_str().unwrap(),
        "--config",
        config.to_str().unwrap(),
        "--ort",
        ort.to_str().unwrap(),
    ]);
    assert_eq!(
        run_cli(folder_cli, &folder_tui, &engine, &download_cfg),
        0,
        "folder enhance failed: {}",
        folder_sink.text()
    );

    let out_root = temp.path().join("library_enhanced");
    assert_eq!(
        &fs::read(out_root.join("root_reconstructed.flac")).unwrap()[..4],
        b"fLaC"
    );
    assert_eq!(
        &fs::read(out_root.join("album_enhanced/disc1_enhanced/nested_reconstructed.flac"))
            .unwrap()[..4],
        b"fLaC"
    );

    if has_ffmpeg {
        let tagged_flac =
            fs::read(out_root.join("album_enhanced/disc1_enhanced/tagged_reconstructed.flac"))
                .unwrap();
        assert_eq!(&tagged_flac[..4], b"fLaC");
        let lossy = String::from_utf8_lossy(&tagged_flac);
        assert!(
            lossy.contains("TITLE=Golden Hour Test"),
            "expected preserved TITLE Vorbis comment in reconstructed FLAC"
        );
        assert!(
            lossy.contains("ARTIST=Audiophile Ensemble"),
            "expected preserved ARTIST Vorbis comment in reconstructed FLAC"
        );
    }
}
