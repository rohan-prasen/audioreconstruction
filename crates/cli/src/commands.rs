//! Command handlers orchestrating `setup`, `doctor`, and `enhance` through `audioreconstructor-tui`.

use std::fs;
use std::path::Path;

use audioreconstructor_core::ProviderPreference;
use audioreconstructor_tui::{
    BatchFailure, ByteProgress, CheckKind, CheckRow, FileProgress, FileSummary, HealthStatus,
    ProviderLabel, Tui,
};

use crate::args::{DoctorArgs, EnhanceArgs, EnhanceTarget, SetupArgs, resolve_enhance_target};
use crate::cache::{
    CONFIG_NAME, CachePaths, DownloadConfig, MANIFEST_NAME, MODEL_NAME, ResolvedAssets, Target,
    download_file, prune_old_versions, read_manifest, release_url, resolve_assets,
    resolve_cache_root, verify_file,
};
use crate::engine::Engine;
use crate::paths::{discover_audio_files, folder_output_path};
use crate::{CLI_VERSION, CliError};

/// Runs `audioreconstructor setup`, caching and verifying versioned release assets.
pub fn run_setup(args: &SetupArgs, tui: &Tui, download_cfg: &DownloadConfig) -> i32 {
    let _ = tui.banner(CLI_VERSION);
    match run_setup_inner(args, tui, download_cfg) {
        Ok(cache_dir) => {
            let _ = tui.note(&format!("Cached assets in {}", cache_dir.display()));
            0
        }
        Err(err) => {
            let _ = tui.error(&err.to_string());
            1
        }
    }
}

fn run_setup_inner(
    args: &SetupArgs,
    tui: &Tui,
    download_cfg: &DownloadConfig,
) -> Result<std::path::PathBuf, CliError> {
    let target = Target::detect()?;
    let cache_root = resolve_cache_root(args.cache_dir.as_deref())?;
    let paths = CachePaths::new(cache_root, CLI_VERSION, &target);
    fs::create_dir_all(&paths.version_dir).map_err(|err| {
        CliError::Io(format!(
            "Could not create cache directory '{}': {err}",
            paths.version_dir.display()
        ))
    })?;

    let required = [MODEL_NAME, CONFIG_NAME, target.ort_asset];
    let mut checklist = tui
        .start_checklist()
        .map_err(|err| CliError::Io(err.to_string()))?;

    let artifacts = match read_manifest(&paths.manifest, CLI_VERSION, &required) {
        Ok(parsed) => {
            let _ = checklist.commit(CheckRow::new(
                MANIFEST_NAME,
                MANIFEST_NAME,
                CheckKind::Cached,
                Some("valid manifest".into()),
            ));
            parsed
        }
        Err(_) => {
            let manifest_url = release_url(&download_cfg.base_url, CLI_VERSION, MANIFEST_NAME);
            checklist.set_active(CheckRow::new(
                MANIFEST_NAME,
                format!("Downloading {MANIFEST_NAME}"),
                CheckKind::Active { progress: None },
                None,
            ));
            if let Err(err) = download_file(
                &manifest_url,
                &paths.manifest,
                None,
                download_cfg,
                |_, _| {},
            ) {
                let _ = checklist.commit(CheckRow::new(
                    MANIFEST_NAME,
                    MANIFEST_NAME,
                    CheckKind::Fail,
                    Some(err.to_string()),
                ));
                let _ = checklist.finish(Some(HealthStatus::Unhealthy));
                return Err(err);
            }
            match read_manifest(&paths.manifest, CLI_VERSION, &required) {
                Ok(parsed) => {
                    let _ = checklist.commit(CheckRow::new(
                        MANIFEST_NAME,
                        MANIFEST_NAME,
                        CheckKind::Pass,
                        Some("downloaded & validated".into()),
                    ));
                    parsed
                }
                Err(err) => {
                    let _ = fs::remove_file(&paths.manifest);
                    let _ = checklist.commit(CheckRow::new(
                        MANIFEST_NAME,
                        MANIFEST_NAME,
                        CheckKind::Fail,
                        Some(err.to_string()),
                    ));
                    let _ = checklist.finish(Some(HealthStatus::Unhealthy));
                    return Err(err);
                }
            }
        }
    };

    for asset_name in required {
        let dest = paths
            .local_path_for(asset_name, &target)
            .expect("required asset has local path");
        let spec = &artifacts[asset_name];

        if verify_file(dest, spec).is_valid() {
            let _ = checklist.commit(CheckRow::new(
                asset_name,
                asset_name,
                CheckKind::Cached,
                Some("sha256 verified".into()),
            ));
            continue;
        }

        let url = release_url(&download_cfg.base_url, CLI_VERSION, asset_name);
        checklist.set_active(CheckRow::new(
            asset_name,
            format!("Downloading {asset_name}"),
            CheckKind::Active {
                progress: Some(ByteProgress::new(0, Some(spec.bytes))),
            },
            None,
        ));
        let result = download_file(&url, dest, Some(spec), download_cfg, |dl, total| {
            checklist.set_active(CheckRow::new(
                asset_name,
                format!("Downloading {asset_name}"),
                CheckKind::Active {
                    progress: Some(ByteProgress::new(dl, total)),
                },
                None,
            ));
        });

        match result {
            Ok(()) => {
                let _ = checklist.commit(CheckRow::new(
                    asset_name,
                    asset_name,
                    CheckKind::Pass,
                    Some("downloaded & verified".into()),
                ));
            }
            Err(err) => {
                let _ = checklist.commit(CheckRow::new(
                    asset_name,
                    asset_name,
                    CheckKind::Fail,
                    Some(err.to_string()),
                ));
                let _ = checklist.finish(Some(HealthStatus::Unhealthy));
                return Err(err);
            }
        }
    }

    for warning in prune_old_versions(&paths.root, CLI_VERSION) {
        let _ = checklist.commit(CheckRow::new(
            "prune",
            "Old cache cleanup",
            CheckKind::Warn,
            Some(warning),
        ));
    }

    let _ = checklist.finish(Some(HealthStatus::Healthy));
    Ok(paths.version_dir)
}

/// Runs `audioreconstructor doctor`, verifying cached/overridden assets and executing an in-process self-test.
pub fn run_doctor(args: &DoctorArgs, tui: &Tui, engine: &dyn Engine) -> i32 {
    let _ = tui.banner(CLI_VERSION);
    let mut checklist = match tui.start_checklist() {
        Ok(c) => c,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let target = match Target::detect() {
        Ok(t) => {
            let _ = checklist.commit(CheckRow::new(
                "platform",
                "Platform",
                CheckKind::Pass,
                Some(format!("{} {}", t.os, t.arch)),
            ));
            t
        }
        Err(err) => {
            let _ = checklist.commit(CheckRow::new(
                "platform",
                "Platform",
                CheckKind::Fail,
                Some(err.to_string()),
            ));
            let _ = checklist.finish(Some(HealthStatus::Unhealthy));
            return 1;
        }
    };

    let mp3_supported = audioreconstructor_core::mp3_decode_supported();
    let _ = checklist.commit(CheckRow::new(
        "mp3-decode",
        "MP3 decode (libsndfile)",
        if mp3_supported {
            CheckKind::Pass
        } else {
            CheckKind::Fail
        },
        Some(if mp3_supported {
            "supported".into()
        } else {
            "not supported by the bundled libsndfile (needs >= 1.1.0)".into()
        }),
    ));

    let cache_root = match resolve_cache_root(args.assets.cache_dir.as_deref()) {
        Ok(root) => root,
        Err(err) => {
            let _ = checklist.commit(CheckRow::new(
                "cache",
                "Cache directory",
                CheckKind::Fail,
                Some(err.to_string()),
            ));
            let _ = checklist.finish(Some(HealthStatus::Unhealthy));
            return 1;
        }
    };
    let paths = CachePaths::new(cache_root, CLI_VERSION, &target);
    let assets = resolve_assets(&args.assets, &paths);
    let required = [MODEL_NAME, CONFIG_NAME, target.ort_asset];
    let mut healthy = mp3_supported;

    if assets.all_overridden() {
        let _ = checklist.commit(CheckRow::new(
            MANIFEST_NAME,
            "Manifest",
            CheckKind::Skip,
            Some("using local asset overrides".into()),
        ));
        for (id, label, path) in [
            (MODEL_NAME, MODEL_NAME, &assets.model),
            (CONFIG_NAME, CONFIG_NAME, &assets.config),
            ("ort", target.ort_local_name, &assets.ort),
        ] {
            if path.is_file() {
                let _ = checklist.commit(CheckRow::new(
                    id,
                    label,
                    CheckKind::Pass,
                    Some(format!("override ({})", path.display())),
                ));
            } else {
                healthy = false;
                let _ = checklist.commit(CheckRow::new(
                    id,
                    label,
                    CheckKind::Fail,
                    Some(format!("missing ({})", path.display())),
                ));
            }
        }
    } else {
        let manifest = match read_manifest(&paths.manifest, CLI_VERSION, &required) {
            Ok(m) => {
                let _ = checklist.commit(CheckRow::new(
                    MANIFEST_NAME,
                    "Manifest",
                    CheckKind::Pass,
                    Some(format!("v{CLI_VERSION}")),
                ));
                Some(m)
            }
            Err(err) => {
                healthy = false;
                let _ = checklist.commit(CheckRow::new(
                    MANIFEST_NAME,
                    "Manifest",
                    CheckKind::Fail,
                    Some(err.to_string()),
                ));
                None
            }
        };

        if let Some(specs) = manifest {
            for (asset_name, path, overridden) in [
                (MODEL_NAME, &assets.model, assets.model_overridden),
                (CONFIG_NAME, &assets.config, assets.config_overridden),
                (target.ort_asset, &assets.ort, assets.ort_overridden),
            ] {
                if overridden {
                    if path.is_file() {
                        let _ = checklist.commit(CheckRow::new(
                            asset_name,
                            asset_name,
                            CheckKind::Pass,
                            Some("local override".into()),
                        ));
                    } else {
                        healthy = false;
                        let _ = checklist.commit(CheckRow::new(
                            asset_name,
                            asset_name,
                            CheckKind::Fail,
                            Some("override file missing".into()),
                        ));
                    }
                } else {
                    let check = verify_file(path, &specs[asset_name]);
                    if check.is_valid() {
                        let _ = checklist.commit(CheckRow::new(
                            asset_name,
                            asset_name,
                            CheckKind::Pass,
                            Some(check.detail()),
                        ));
                    } else {
                        healthy = false;
                        let _ = checklist.commit(CheckRow::new(
                            asset_name,
                            asset_name,
                            CheckKind::Fail,
                            Some(check.detail()),
                        ));
                    }
                }
            }
        }
    }

    if healthy {
        checklist.set_active(CheckRow::new(
            "self-test",
            "Running in-process self-test…",
            CheckKind::Active { progress: None },
            None,
        ));
        match engine
            .load(&assets, ProviderPreference::Auto)
            .and_then(|mut model| model.self_test())
        {
            Ok(outcome) => {
                let _ = checklist.commit(CheckRow::new(
                    "self-test",
                    "Self-test",
                    CheckKind::Pass,
                    Some(format!("passed ({})", outcome.provider)),
                ));
                if let Some(fb) = outcome.fallback {
                    let _ = checklist.commit(CheckRow::new(
                        "fallback",
                        "Accelerator fallback",
                        CheckKind::Warn,
                        Some(fb.headline()),
                    ));
                }
            }
            Err(err) => {
                healthy = false;
                let _ = checklist.commit(CheckRow::new(
                    "self-test",
                    "Self-test",
                    CheckKind::Fail,
                    Some(err.to_string()),
                ));
            }
        }
    } else {
        let _ = checklist.commit(CheckRow::new(
            "self-test",
            "Self-test",
            CheckKind::Skip,
            Some("setup is incomplete".into()),
        ));
    }

    let status = if healthy {
        HealthStatus::Healthy
    } else {
        HealthStatus::Unhealthy
    };
    let _ = checklist.finish(Some(status));
    if healthy { 0 } else { 1 }
}

/// Runs `audioreconstructor enhance` for single-file or recursive `--folder` targets.
pub fn run_enhance(args: &EnhanceArgs, tui: &Tui, engine: &dyn Engine) -> i32 {
    let _ = tui.banner(CLI_VERSION);

    let target = match resolve_enhance_target(args) {
        Ok(t) => t,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let assets = match resolve_ready_assets(args) {
        Ok(a) => a,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let preference: ProviderPreference = args.provider.into();
    let initial_provider: ProviderLabel = args.provider.into();

    match target {
        EnhanceTarget::SingleFile { input, output } => run_enhance_single(
            &input,
            &output,
            &assets,
            preference,
            initial_provider,
            tui,
            engine,
        ),
        EnhanceTarget::Folder {
            input_root,
            output_root,
        } => run_enhance_folder(
            &input_root,
            &output_root,
            &assets,
            preference,
            initial_provider,
            tui,
            engine,
        ),
    }
}

fn resolve_ready_assets(args: &EnhanceArgs) -> Result<ResolvedAssets, CliError> {
    let target = Target::detect()?;
    let cache_root = resolve_cache_root(args.assets.cache_dir.as_deref())?;
    let paths = CachePaths::new(cache_root, CLI_VERSION, &target);
    let assets = resolve_assets(&args.assets, &paths);

    let mut missing = Vec::new();
    if !assets.model.is_file() {
        missing.push(MODEL_NAME);
    }
    if !assets.config.is_file() {
        missing.push(CONFIG_NAME);
    }
    if !assets.ort.is_file() {
        missing.push(target.ort_local_name);
    }
    if !missing.is_empty() {
        return Err(CliError::Cache(format!(
            "Setup is incomplete (missing: {}). Run 'audioreconstructor setup' or pass --model, --config, and --ort.",
            missing.join(", ")
        )));
    }
    Ok(assets)
}

fn run_enhance_single(
    input: &Path,
    output: &Path,
    assets: &ResolvedAssets,
    preference: ProviderPreference,
    initial_provider: ProviderLabel,
    tui: &Tui,
    engine: &dyn Engine,
) -> i32 {
    if let Some(parent) = output.parent().filter(|p| !p.as_os_str().is_empty())
        && let Err(err) = fs::create_dir_all(parent)
    {
        let _ = tui.error(&format!(
            "Could not create output directory '{}': {err}",
            parent.display()
        ));
        return 1;
    }

    let mut model = match engine.load(assets, preference) {
        Ok(m) => m,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let label = input
        .file_name()
        .map(|s| s.to_string_lossy().into_owned())
        .unwrap_or_else(|| input.display().to_string());

    let mut live = match tui.start_enhance(1) {
        Ok(l) => l,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };
    live.start_file(&label, Some(initial_provider.clone()));

    let outcome = model.reconstruct_file(input, output, &mut |seg| {
        live.update_progress(
            FileProgress::new(&label, seg.percent())
                .with_segments(seg.completed, seg.total)
                .with_provider(initial_provider.clone()),
        );
    });

    match outcome {
        Ok(result) => {
            if let Some(fb) = result.fallback {
                let _ = live.report_fallback(fb);
            }
            let mut summary = FileSummary::new(&label, output)
                .with_audio_format(result.sample_rate_hz, result.channels)
                .with_provider(result.provider)
                .with_elapsed(result.elapsed);
            if let Some(warn) = result.metadata_warning {
                summary = summary.with_metadata_warning(warn);
            }
            let _ = live.finish_file(summary);
            let _ = live.finish();
            0
        }
        Err(err) => {
            drop(live);
            let _ = tui.error(&err.to_string());
            1
        }
    }
}

fn run_enhance_folder(
    input_root: &Path,
    output_root: &Path,
    assets: &ResolvedAssets,
    preference: ProviderPreference,
    initial_provider: ProviderLabel,
    tui: &Tui,
    engine: &dyn Engine,
) -> i32 {
    let files = match discover_audio_files(input_root) {
        Ok(list) if !list.is_empty() => list,
        Ok(_) => {
            let _ = tui.error(&format!(
                "No supported audio files found in {}",
                input_root.display()
            ));
            return 1;
        }
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let _ = tui.note(&format!(
        "Enhancing {} file(s) from {} → {}",
        files.len(),
        input_root.display(),
        output_root.display()
    ));

    let mut model = match engine.load(assets, preference) {
        Ok(m) => m,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let mut live = match tui.start_enhance(files.len()) {
        Ok(l) => l,
        Err(err) => {
            let _ = tui.error(&err.to_string());
            return 1;
        }
    };

    let mut active_provider = initial_provider;
    let mut fallback_reported = false;
    let mut failed_count = 0usize;

    for src in &files {
        let rel_label = src
            .strip_prefix(input_root)
            .unwrap_or(src)
            .to_string_lossy()
            .replace('\\', "/");

        let out = match folder_output_path(src, input_root, output_root) {
            Ok(path) => path,
            Err(err) => {
                failed_count += 1;
                let _ = live.fail_file(BatchFailure::new(&rel_label, err.to_string()));
                continue;
            }
        };

        if let Some(parent) = out.parent().filter(|p| !p.as_os_str().is_empty())
            && let Err(err) = fs::create_dir_all(parent)
        {
            failed_count += 1;
            let _ = live.fail_file(BatchFailure::new(
                &rel_label,
                format!("could not create '{}': {err}", parent.display()),
            ));
            continue;
        }

        live.start_file(&rel_label, Some(active_provider.clone()));
        let provider_for_cb = active_provider.clone();
        let outcome = model.reconstruct_file(src, &out, &mut |seg| {
            live.update_progress(
                FileProgress::new(&rel_label, seg.percent())
                    .with_segments(seg.completed, seg.total)
                    .with_provider(provider_for_cb.clone()),
            );
        });

        match outcome {
            Ok(result) => {
                active_provider = result.provider.clone();
                if let Some(fb) = result.fallback
                    && !fallback_reported
                {
                    fallback_reported = true;
                    let _ = live.report_fallback(fb);
                }
                let mut summary = FileSummary::new(&rel_label, &out)
                    .with_audio_format(result.sample_rate_hz, result.channels)
                    .with_provider(result.provider)
                    .with_elapsed(result.elapsed);
                if let Some(warn) = result.metadata_warning {
                    summary = summary.with_metadata_warning(warn);
                }
                let _ = live.finish_file(summary);
            }
            Err(err) => {
                failed_count += 1;
                let _ = live.fail_file(BatchFailure::new(&rel_label, err.to_string()));
            }
        }
    }

    let _ = live.finish();
    if failed_count == 0 { 0 } else { 1 }
}
