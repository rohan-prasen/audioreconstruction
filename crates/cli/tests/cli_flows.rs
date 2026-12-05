//! End-to-end CLI command flow tests using `MockEngine`, local mock HTTP, and `Tui::plain`.

use std::collections::HashMap;
use std::fs;
use std::io::{self, BufRead, Write};
use std::net::TcpListener;
use std::path::Path;
use std::process::Command as ProcessCommand;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use audioreconstructor::args::Cli;
use audioreconstructor::cache::{
    CONFIG_NAME, CachePaths, DownloadConfig, MANIFEST_NAME, MODEL_NAME, ResolvedAssets, Target,
    release_tag,
};
use audioreconstructor::engine::{
    Engine, FileOutcome, LoadedModel, SegmentProgress, SelfTestOutcome,
};
use audioreconstructor::{CLI_VERSION, CliError, run_cli};
use audioreconstructor_core::ProviderPreference;
use audioreconstructor_tui::{FallbackNotice, ProviderLabel, Tui};
use clap::Parser;
use sha2::{Digest, Sha256};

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

struct MockEngine {
    load_calls: Arc<AtomicUsize>,
    fail_filenames: Vec<String>,
    fallback: Option<FallbackNotice>,
    metadata_warning: Option<String>,
    fail_self_test: bool,
}

impl MockEngine {
    fn new() -> Self {
        Self {
            load_calls: Arc::new(AtomicUsize::new(0)),
            fail_filenames: Vec::new(),
            fallback: None,
            metadata_warning: None,
            fail_self_test: false,
        }
    }

    fn load_count(&self) -> usize {
        self.load_calls.load(Ordering::SeqCst)
    }
}

impl Engine for MockEngine {
    fn load(
        &self,
        _assets: &ResolvedAssets,
        _preference: ProviderPreference,
    ) -> Result<Box<dyn LoadedModel>, CliError> {
        self.load_calls.fetch_add(1, Ordering::SeqCst);
        Ok(Box::new(MockLoadedModel {
            fail_filenames: self.fail_filenames.clone(),
            fallback: self.fallback.clone(),
            metadata_warning: self.metadata_warning.clone(),
            fail_self_test: self.fail_self_test,
        }))
    }
}

struct MockLoadedModel {
    fail_filenames: Vec<String>,
    fallback: Option<FallbackNotice>,
    metadata_warning: Option<String>,
    fail_self_test: bool,
}

impl LoadedModel for MockLoadedModel {
    fn reconstruct_file(
        &mut self,
        input: &Path,
        output: &Path,
        on_progress: &mut dyn FnMut(SegmentProgress),
    ) -> Result<FileOutcome, CliError> {
        let name = input
            .file_name()
            .map(|s| s.to_string_lossy().into_owned())
            .unwrap_or_default();
        if self.fail_filenames.iter().any(|bad| bad == &name) {
            return Err(CliError::Runtime(format!("could not decode {name}")));
        }
        on_progress(SegmentProgress {
            completed: 1,
            total: 2,
        });
        on_progress(SegmentProgress {
            completed: 2,
            total: 2,
        });
        fs::write(output, b"fLaC-mock-reconstructed").unwrap();
        Ok(FileOutcome {
            sample_rate_hz: 44_100,
            channels: 2,
            provider: if self.fallback.is_some() {
                ProviderLabel::Cpu
            } else {
                ProviderLabel::CoreMl
            },
            fallback: self.fallback.clone(),
            metadata_warning: self.metadata_warning.clone(),
            elapsed: Duration::from_millis(250),
        })
    }

    fn self_test(&mut self) -> Result<SelfTestOutcome, CliError> {
        if self.fail_self_test {
            return Err(CliError::Runtime("synthetic self-test failed".into()));
        }
        Ok(SelfTestOutcome {
            provider: if self.fallback.is_some() {
                ProviderLabel::Cpu
            } else {
                ProviderLabel::CoreMl
            },
            fallback: self.fallback.clone(),
        })
    }
}

fn sha256_hex(bytes: &[u8]) -> String {
    hex::encode(Sha256::digest(bytes))
}

fn seed_valid_cache(cache_root: &Path) -> CachePaths {
    let target = Target::detect().unwrap();
    let paths = CachePaths::new(cache_root.to_path_buf(), CLI_VERSION, &target);
    fs::create_dir_all(&paths.version_dir).unwrap();

    let model_bytes = b"fake-onnx-model";
    let config_bytes = br#"{"sample_rate":44100,"segment_length":131072,"in_channels":2}"#;
    let ort_bytes = b"fake-ort-library";

    fs::write(&paths.model, model_bytes).unwrap();
    fs::write(&paths.config, config_bytes).unwrap();
    fs::write(&paths.ort, ort_bytes).unwrap();

    let manifest = serde_json::json!({
        "schemaVersion": 1,
        "version": CLI_VERSION,
        "releaseTag": release_tag(CLI_VERSION),
        "files": {
            MODEL_NAME: { "sha256": sha256_hex(model_bytes), "bytes": model_bytes.len() },
            CONFIG_NAME: { "sha256": sha256_hex(config_bytes), "bytes": config_bytes.len() },
            target.ort_asset: { "sha256": sha256_hex(ort_bytes), "bytes": ort_bytes.len() },
        }
    })
    .to_string();
    fs::write(&paths.manifest, manifest).unwrap();
    paths
}

#[test]
fn binary_supports_version_and_help_flags_and_subcommands() {
    let bin = env!("CARGO_BIN_EXE_audioreconstructor");

    for flag in ["--version", "-V", "version"] {
        let out = ProcessCommand::new(bin).arg(flag).output().unwrap();
        assert!(out.status.success(), "{flag} failed: {out:?}");
        let stdout = String::from_utf8_lossy(&out.stdout);
        assert!(
            stdout.contains("audioreconstructor 2.0.1"),
            "{flag} stdout was: {stdout}"
        );
    }

    for flag in ["--help", "-h", "help"] {
        let out = ProcessCommand::new(bin).arg(flag).output().unwrap();
        assert!(out.status.success(), "{flag} failed: {out:?}");
        let stdout = String::from_utf8_lossy(&out.stdout);
        assert!(stdout.contains("setup"), "{flag} missing setup");
        assert!(stdout.contains("doctor"), "{flag} missing doctor");
        assert!(stdout.contains("enhance"), "{flag} missing enhance");
    }

    let enhance_help = ProcessCommand::new(bin)
        .args(["enhance", "--help"])
        .output()
        .unwrap();
    assert!(enhance_help.status.success());
    let help_text = String::from_utf8_lossy(&enhance_help.stdout);
    assert!(help_text.contains("--input"));
    assert!(help_text.contains("--folder"));
    assert!(help_text.contains("--output"));
    assert!(help_text.contains("--provider"));

    // Passing a folder positionally prints a helpful --folder guidance error.
    let temp = tempfile::tempdir().unwrap();
    let folder = temp.path().join("my_album");
    fs::create_dir_all(&folder).unwrap();
    let dir_err = ProcessCommand::new(bin)
        .args(["enhance", folder.to_str().unwrap()])
        .output()
        .unwrap();
    assert!(!dir_err.status.success());
    let combined = format!(
        "{}{}",
        String::from_utf8_lossy(&dir_err.stdout),
        String::from_utf8_lossy(&dir_err.stderr)
    );
    assert!(
        combined.contains("--folder"),
        "expected --folder guidance, got: {combined}"
    );
}

#[test]
fn positional_and_custom_single_file_enhance_with_fallback_and_warning() {
    let temp = tempfile::tempdir().unwrap();
    let cache_root = temp.path().join("cache");
    seed_valid_cache(&cache_root);

    let music_dir = temp.path().join("music");
    fs::create_dir_all(&music_dir).unwrap();
    let input = music_dir.join("original.mp3");
    fs::write(&input, b"mp3-data").unwrap();

    let mut engine = MockEngine::new();
    engine.fallback = Some(FallbackNotice::new(
        ProviderLabel::DirectMl,
        ProviderLabel::Cpu,
        "headless VM",
    ));
    engine.metadata_warning = Some("source has no ID3 tags".into());

    // 1. Positional file -> writes next to input as original_reconstructed.flac
    let sink = SharedBuf::default();
    let tui = Tui::plain(Box::new(sink.clone()));
    let cli = Cli::parse_from([
        "audioreconstructor",
        "enhance",
        input.to_str().unwrap(),
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    let code = run_cli(cli, &tui, &engine, &DownloadConfig::default());
    assert_eq!(code, 0);
    let expected_out = music_dir.join("original_reconstructed.flac");
    assert_eq!(fs::read(&expected_out).unwrap(), b"fLaC-mock-reconstructed");

    let transcript = sink.text();
    assert!(transcript.contains("audioreconstructor v2.0.1"));
    assert!(transcript.contains("DirectML unavailable, continuing on CPU"));
    assert!(transcript.contains("Saved:"));
    assert!(transcript.contains("original_reconstructed.flac"));
    assert!(transcript.contains("source has no ID3 tags"));

    // 2. Explicit --input and custom --output
    let custom_out = temp.path().join("exports/master.flac");
    let sink2 = SharedBuf::default();
    let tui2 = Tui::plain(Box::new(sink2.clone()));
    let cli2 = Cli::parse_from([
        "audioreconstructor",
        "enhance",
        "--input",
        input.to_str().unwrap(),
        "--output",
        custom_out.to_str().unwrap(),
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    let code2 = run_cli(cli2, &tui2, &engine, &DownloadConfig::default());
    assert_eq!(code2, 0);
    assert_eq!(fs::read(&custom_out).unwrap(), b"fLaC-mock-reconstructed");
}

#[test]
fn folder_batch_creates_nested_enhanced_tree_reuses_single_model_and_reports_partial_failure() {
    let temp = tempfile::tempdir().unwrap();
    let cache_root = temp.path().join("cache");
    seed_valid_cache(&cache_root);

    let root = temp.path().join("test");
    fs::create_dir_all(root.join("album/disc1")).unwrap();
    fs::create_dir_all(root.join(".hidden")).unwrap();
    fs::create_dir_all(root.join("prior_enhanced")).unwrap();

    fs::write(root.join("intro.mp3"), b"ok1").unwrap();
    fs::write(root.join("album/disc1/01.mp3"), b"ok2").unwrap();
    fs::write(root.join("album/disc1/corrupt.mp3"), b"bad").unwrap();
    fs::write(root.join(".hidden/ignored.mp3"), b"skip").unwrap();
    fs::write(
        root.join("prior_enhanced/ignored_reconstructed.flac"),
        b"skip",
    )
    .unwrap();

    let mut engine = MockEngine::new();
    engine.fail_filenames.push("corrupt.mp3".into());

    let sink = SharedBuf::default();
    let tui = Tui::plain(Box::new(sink.clone()));
    let cli = Cli::parse_from([
        "audioreconstructor",
        "enhance",
        "--folder",
        root.to_str().unwrap(),
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    let code = run_cli(cli, &tui, &engine, &DownloadConfig::default());
    assert_eq!(code, 1, "partial failure must exit with 1");
    assert_eq!(
        engine.load_count(),
        1,
        "folder batch must reuse one loaded model session across all files"
    );

    let out_root = temp.path().join("test_enhanced");
    assert!(out_root.join("intro_reconstructed.flac").is_file());
    assert!(
        out_root
            .join("album_enhanced/disc1_enhanced/01_reconstructed.flac")
            .is_file()
    );
    assert!(
        !out_root
            .join("album_enhanced/disc1_enhanced/corrupt_reconstructed.flac")
            .exists()
    );
    assert!(!out_root.join(".hidden_enhanced").exists());
    assert!(!out_root.join("prior_enhanced_enhanced").exists());

    let transcript = sink.text();
    assert!(transcript.contains("Summary: 2 restored, 1 failed"));
    assert!(transcript.contains("corrupt.mp3"));
}

#[test]
fn doctor_verifies_healthy_corrupt_and_local_override_installations() {
    let temp = tempfile::tempdir().unwrap();
    let cache_root = temp.path().join("cache");
    let paths = seed_valid_cache(&cache_root);

    let mut engine = MockEngine::new();
    engine.fallback = Some(FallbackNotice::new(
        ProviderLabel::DirectMl,
        ProviderLabel::Cpu,
        "no GPU",
    ));

    // 1. Healthy cache -> runs self-test and exits 0
    let sink = SharedBuf::default();
    let tui = Tui::plain(Box::new(sink.clone()));
    let cli = Cli::parse_from([
        "audioreconstructor",
        "doctor",
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    assert_eq!(run_cli(cli, &tui, &engine, &DownloadConfig::default()), 0);
    let out = sink.text();
    assert!(out.contains("[PASS] Self-test — passed (CPU)"));
    assert!(out.contains("[WARN] Accelerator fallback"));
    assert!(out.contains("Status: healthy"));

    // 2. Corrupt cached model -> fails SHA-256, skips self-test, exits 1
    fs::write(&paths.model, b"corrupted-bytes").unwrap();
    let sink_bad = SharedBuf::default();
    let tui_bad = Tui::plain(Box::new(sink_bad.clone()));
    let cli_bad = Cli::parse_from([
        "audioreconstructor",
        "doctor",
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    assert_eq!(
        run_cli(cli_bad, &tui_bad, &engine, &DownloadConfig::default()),
        1
    );
    let bad_out = sink_bad.text();
    assert!(bad_out.contains("[FAIL] model.onnx"));
    assert!(bad_out.contains("[SKIP] Self-test — setup is incomplete"));
    assert!(bad_out.contains("Status: unhealthy"));

    // 3. Explicit local overrides bypass manifest check
    let local_model = temp.path().join("local_model.onnx");
    let local_config = temp.path().join("local_config.json");
    let local_ort = temp.path().join("local_ort.so");
    fs::write(&local_model, b"m").unwrap();
    fs::write(&local_config, b"c").unwrap();
    fs::write(&local_ort, b"o").unwrap();
    let sink_ov = SharedBuf::default();
    let tui_ov = Tui::plain(Box::new(sink_ov.clone()));
    let cli_ov = Cli::parse_from([
        "audioreconstructor",
        "doctor",
        "--model",
        local_model.to_str().unwrap(),
        "--config",
        local_config.to_str().unwrap(),
        "--ort",
        local_ort.to_str().unwrap(),
    ]);
    assert_eq!(
        run_cli(cli_ov, &tui_ov, &engine, &DownloadConfig::default()),
        0
    );
    assert!(sink_ov.text().contains("Status: healthy"));
}

#[test]
fn setup_downloads_verifies_prunes_and_skips_redownload_when_cached() {
    let target = Target::detect().unwrap();
    let model_bytes = b"release-model-payload".to_vec();
    let config_bytes = br#"{"sample_rate":44100,"segment_length":131072,"in_channels":2}"#.to_vec();
    let ort_bytes = b"release-ort-shared-lib".to_vec();

    let manifest_bytes = serde_json::json!({
        "schemaVersion": 1,
        "version": CLI_VERSION,
        "releaseTag": release_tag(CLI_VERSION),
        "files": {
            MODEL_NAME: { "sha256": sha256_hex(&model_bytes), "bytes": model_bytes.len() },
            CONFIG_NAME: { "sha256": sha256_hex(&config_bytes), "bytes": config_bytes.len() },
            target.ort_asset: { "sha256": sha256_hex(&ort_bytes), "bytes": ort_bytes.len() },
        }
    })
    .to_string()
    .into_bytes();

    let tag = release_tag(CLI_VERSION);
    let mut routes: HashMap<String, Vec<u8>> = HashMap::new();
    routes.insert(format!("/{tag}/{MANIFEST_NAME}"), manifest_bytes);
    routes.insert(format!("/{tag}/{MODEL_NAME}"), model_bytes.clone());
    routes.insert(format!("/{tag}/{CONFIG_NAME}"), config_bytes.clone());
    routes.insert(format!("/{tag}/{}", target.ort_asset), ort_bytes.clone());

    let listener = match TcpListener::bind("127.0.0.1:0") {
        Ok(l) => l,
        Err(err) if err.kind() == io::ErrorKind::PermissionDenied => return,
        Err(err) => panic!("unexpected bind error: {err}"),
    };
    let addr = listener.local_addr().unwrap();
    let hits = Arc::new(AtomicUsize::new(0));
    let hits_server = Arc::clone(&hits);
    let server = thread::spawn(move || {
        // Expect exactly 4 GET requests for the first setup run.
        for _ in 0..4 {
            let Ok((mut stream, _)) = listener.accept() else {
                break;
            };
            hits_server.fetch_add(1, Ordering::SeqCst);
            let mut reader = io::BufReader::new(stream.try_clone().unwrap());
            let mut req_line = String::new();
            let _ = reader.read_line(&mut req_line);
            let req_path = req_line.split_whitespace().nth(1).unwrap_or("").to_owned();
            let mut header_line = String::new();
            while reader.read_line(&mut header_line).unwrap_or(0) > 0 {
                if header_line == "\r\n" || header_line == "\n" {
                    break;
                }
                header_line.clear();
            }
            if let Some(body) = routes.get(&req_path) {
                let header = format!(
                    "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                    body.len()
                );
                let _ = stream.write_all(header.as_bytes());
                let _ = stream.write_all(body);
            } else {
                let _ = stream.write_all(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n");
            }
            let _ = stream.flush();
        }
    });

    let temp = tempfile::tempdir().unwrap();
    let cache_root = temp.path().join("cache");
    fs::create_dir_all(cache_root.join("1.3.0")).unwrap();

    let cfg = DownloadConfig {
        base_url: format!("http://{addr}"),
        timeout: Duration::from_secs(5),
        retries: 2,
        backoff_base: Duration::from_millis(5),
    };

    // First setup downloads all 4 artifacts and prunes 1.3.0
    let sink1 = SharedBuf::default();
    let tui1 = Tui::plain(Box::new(sink1.clone()));
    let cli1 = Cli::parse_from([
        "audioreconstructor",
        "setup",
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    let engine = MockEngine::new();
    let code1 = run_cli(cli1, &tui1, &engine, &cfg);
    // In sandboxed runs where loopback connect is denied, skip HTTP assertion cleanly.
    if code1 != 0 && sink1.text().contains("Operation not permitted") {
        return;
    }
    assert_eq!(code1, 0, "setup failed: {}", sink1.text());
    server.join().unwrap();
    assert_eq!(hits.load(Ordering::SeqCst), 4);
    assert!(!cache_root.join("1.3.0").exists());

    // Second setup hits cache only -> 0 HTTP requests!
    let sink2 = SharedBuf::default();
    let tui2 = Tui::plain(Box::new(sink2.clone()));
    let cli2 = Cli::parse_from([
        "audioreconstructor",
        "setup",
        "--cache-dir",
        cache_root.to_str().unwrap(),
    ]);
    assert_eq!(run_cli(cli2, &tui2, &engine, &cfg), 0);
    assert_eq!(hits.load(Ordering::SeqCst), 4);
    assert!(sink2.text().contains("[CACHED] model.onnx"));
    assert!(sink2.text().contains("Status: healthy"));
}
