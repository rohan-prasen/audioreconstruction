use super::*;
use std::io::BufRead;
use std::net::TcpListener;
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

fn sha256_hex(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

fn spawn_mock_http(
    responses: Vec<(u16, Vec<u8>)>,
) -> (String, Arc<AtomicUsize>, thread::JoinHandle<()>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let addr = listener.local_addr().unwrap();
    let hits = Arc::new(AtomicUsize::new(0));
    let hits_clone = Arc::clone(&hits);
    let handle = thread::spawn(move || {
        for (status, body) in responses {
            let Ok((mut stream, _)) = listener.accept() else {
                break;
            };
            hits_clone.fetch_add(1, Ordering::SeqCst);
            let mut reader = io::BufReader::new(stream.try_clone().unwrap());
            let mut line = String::new();
            while reader.read_line(&mut line).unwrap_or(0) > 0 {
                if line == "\r\n" || line == "\n" {
                    break;
                }
                line.clear();
            }
            let reason = match status {
                200 => "OK",
                404 => "Not Found",
                500 => "Internal Server Error",
                _ => "Status",
            };
            let header = format!(
                "HTTP/1.1 {status} {reason}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                body.len()
            );
            let _ = stream.write_all(header.as_bytes());
            let _ = stream.write_all(&body);
            let _ = stream.flush();
        }
    });
    (format!("http://{addr}"), hits, handle)
}

#[test]
fn target_detection_covers_supported_platforms_and_rejects_others() {
    assert_eq!(
        Target::from_os_arch("macos", "aarch64")
            .unwrap()
            .ort_local_name,
        "libonnxruntime.dylib"
    );
    assert_eq!(
        Target::from_os_arch("macos", "x86_64").unwrap().ort_asset,
        "libonnxruntime-macos-universal2.dylib"
    );
    assert_eq!(
        Target::from_os_arch("linux", "x86_64")
            .unwrap()
            .ort_local_name,
        "libonnxruntime.so"
    );
    assert_eq!(
        Target::from_os_arch("windows", "x86_64")
            .unwrap()
            .ort_local_name,
        "onnxruntime.dll"
    );
    assert!(Target::from_os_arch("linux", "aarch64").is_err());
    assert!(Target::from_os_arch("freebsd", "x86_64").is_err());
}

#[test]
fn cache_root_and_override_precedence_match_os_conventions() {
    let linux_xdg = resolve_cache_root_with_env(None, "linux", |k| match k {
        "XDG_CACHE_HOME" => Some(PathBuf::from("/xdg")),
        _ => None,
    })
    .unwrap();
    assert_eq!(linux_xdg, PathBuf::from("/xdg/audioreconstructor"));

    let linux_home = resolve_cache_root_with_env(None, "linux", |k| match k {
        "HOME" => Some(PathBuf::from("/home/u")),
        _ => None,
    })
    .unwrap();
    assert_eq!(
        linux_home,
        PathBuf::from("/home/u/.cache/audioreconstructor")
    );

    let mac = resolve_cache_root_with_env(None, "macos", |k| match k {
        "HOME" => Some(PathBuf::from("/Users/u")),
        _ => None,
    })
    .unwrap();
    assert_eq!(
        mac,
        PathBuf::from("/Users/u/Library/Caches/audioreconstructor")
    );

    let win = resolve_cache_root_with_env(None, "windows", |k| match k {
        "LOCALAPPDATA" => Some(PathBuf::from(r"C:\Users\u\AppData\Local")),
        _ => None,
    })
    .unwrap();
    assert_eq!(
        win,
        PathBuf::from(r"C:\Users\u\AppData\Local")
            .join("audioreconstructor")
            .join("Cache")
    );

    let target = Target::from_os_arch("linux", "x86_64").unwrap();
    let paths = CachePaths::new(PathBuf::from("/cache"), "2.0.0", &target);
    let resolved = resolve_assets_with_env(
        &AssetOverrideArgs {
            model: Some(PathBuf::from("/flag/model.onnx")),
            ..AssetOverrideArgs::default()
        },
        &paths,
        |k| match k {
            ENV_MODEL => Some(PathBuf::from("/env/model.onnx")),
            ENV_CONFIG => Some(PathBuf::from("/env/config.json")),
            _ => None,
        },
    );
    assert_eq!(resolved.model, PathBuf::from("/flag/model.onnx"));
    assert!(resolved.model_overridden);
    assert_eq!(resolved.config, PathBuf::from("/env/config.json"));
    assert!(resolved.config_overridden);
    assert_eq!(
        resolved.ort,
        PathBuf::from("/cache/2.0.0/libonnxruntime.so")
    );
    assert!(!resolved.ort_overridden);
}

#[test]
fn manifest_validation_accepts_valid_and_rejects_malformed() {
    let model_sha = sha256_hex(b"model");
    let cfg_sha = sha256_hex(b"cfg");
    let valid = serde_json::json!({
        "schemaVersion": 1,
        "version": "2.0.0",
        "releaseTag": "audioreconstructor-v2.0.0",
        "files": {
            "model.onnx": { "sha256": model_sha, "bytes": 5 },
            "config.json": { "sha256": cfg_sha, "bytes": 3 }
        }
    })
    .to_string();

    let parsed = parse_manifest_str(&valid, "2.0.0", &[MODEL_NAME, CONFIG_NAME]).unwrap();
    assert_eq!(parsed[MODEL_NAME].bytes, 5);
    assert_eq!(parsed[CONFIG_NAME].sha256, cfg_sha);

    // Wrong version
    assert!(parse_manifest_str(&valid, "1.3.0", &[MODEL_NAME]).is_err());
    // Missing asset
    assert!(parse_manifest_str(&valid, "2.0.0", &["missing.dll"]).is_err());
    // Bad schema
    assert!(parse_manifest_str(r#"{"schemaVersion":2,"version":"2.0.0"}"#, "2.0.0", &[]).is_err());
}

#[test]
fn download_retries_500_fails_fast_on_404_and_preserves_existing_on_corrupt_checksum() {
    let temp = tempfile::tempdir().unwrap();
    let payload = b"verified-model-bytes".to_vec();
    let spec = ArtifactSpec {
        name: MODEL_NAME.into(),
        sha256: sha256_hex(&payload),
        bytes: payload.len() as u64,
    };

    // 1. 500 then 200 -> succeeds on retry and reports progress
    let (base, hits, server) =
        spawn_mock_http(vec![(500, b"boom".to_vec()), (200, payload.clone())]);
    let dest = temp.path().join("model.onnx");
    let cfg = DownloadConfig {
        base_url: base.clone(),
        timeout: Duration::from_secs(5),
        retries: 3,
        backoff_base: Duration::from_millis(5),
    };
    let mut seen = Vec::new();
    download_file(
        &format!("{base}/model.onnx"),
        &dest,
        Some(&spec),
        &cfg,
        |dl, tot| {
            seen.push((dl, tot));
        },
    )
    .unwrap();
    server.join().unwrap();
    assert_eq!(hits.load(Ordering::SeqCst), 2);
    assert_eq!(fs::read(&dest).unwrap(), payload);
    assert_eq!(
        seen.last(),
        Some(&(payload.len() as u64, Some(payload.len() as u64)))
    );
    assert!(verify_file(&dest, &spec).is_valid());

    // 2. 404 -> fails fast on attempt 1
    let (base404, hits404, server404) = spawn_mock_http(vec![(404, b"nope".to_vec())]);
    let dest404 = temp.path().join("missing.onnx");
    let err = download_file(
        &format!("{base404}/missing"),
        &dest404,
        None,
        &cfg,
        |_, _| {},
    )
    .unwrap_err();
    server404.join().unwrap();
    assert_eq!(hits404.load(Ordering::SeqCst), 1);
    assert!(err.to_string().contains("404"));
    assert!(!dest404.exists());

    // 3. Corrupt checksum -> fails and preserves existing valid file + leaves no .part
    let (base_bad, _hits_bad, server_bad) =
        spawn_mock_http(vec![(200, b"corrupt-model-bytes!".to_vec())]);
    let err = download_file(
        &format!("{base_bad}/model.onnx"),
        &dest,
        Some(&spec),
        &cfg,
        |_, _| {},
    )
    .unwrap_err();
    server_bad.join().unwrap();
    assert!(err.to_string().contains("SHA-256"));
    assert_eq!(fs::read(&dest).unwrap(), payload);
    let leftovers: Vec<_> = fs::read_dir(temp.path())
        .unwrap()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_name().to_string_lossy().ends_with(".part"))
        .collect();
    assert!(leftovers.is_empty());
}

#[test]
fn prune_old_versions_removes_old_dirs_and_unlinks_symlinks_without_following() {
    let temp = tempfile::tempdir().unwrap();
    let cache = temp.path().join("cache");
    let external = temp.path().join("external");
    fs::create_dir_all(cache.join("2.0.0")).unwrap();
    fs::create_dir_all(cache.join("1.3.0")).unwrap();
    fs::create_dir_all(cache.join("notes")).unwrap();
    fs::create_dir_all(&external).unwrap();
    fs::write(external.join("keep.txt"), b"safe").unwrap();

    #[cfg(unix)]
    std::os::unix::fs::symlink(&external, cache.join("1.2.0")).unwrap();

    let warnings = prune_old_versions(&cache, "2.0.0");
    assert!(warnings.is_empty());
    assert!(cache.join("2.0.0").is_dir());
    assert!(cache.join("notes").is_dir());
    assert!(!cache.join("1.3.0").exists());
    #[cfg(unix)]
    {
        assert!(!cache.join("1.2.0").exists());
        assert_eq!(fs::read(external.join("keep.txt")).unwrap(), b"safe");
    }
}
