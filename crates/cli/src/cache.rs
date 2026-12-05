//! Versioned local asset cache, manifest v1 validation, streaming downloads, and pruning.

use std::collections::HashMap;
use std::env;
use std::fs::{self, File};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::thread;
use std::time::Duration;

use serde::Deserialize;
use sha2::{Digest, Sha256};
use tempfile::NamedTempFile;

use crate::args::AssetOverrideArgs;
use crate::{CLI_VERSION, CliError};

pub const PACKAGE_NAME: &str = "audioreconstructor";
pub const DEFAULT_RELEASE_BASE_URL: &str =
    "https://github.com/rohan-prasen/audioreconstruction/releases/download";
pub const MANIFEST_NAME: &str = "manifest.json";
pub const MODEL_NAME: &str = "model.onnx";
pub const CONFIG_NAME: &str = "config.json";

/// Environment variable names for local asset/cache overrides.
pub const ENV_CACHE_DIR: &str = "AUDIORECONSTRUCTOR_CACHE_DIR";
pub const ENV_MODEL: &str = "AUDIORECONSTRUCTOR_MODEL";
pub const ENV_CONFIG: &str = "AUDIORECONSTRUCTOR_CONFIG";
pub const ENV_ORT: &str = "AUDIORECONSTRUCTOR_ORT";
pub const ENV_RELEASE_BASE_URL: &str = "AUDIORECONSTRUCTOR_RELEASE_BASE_URL";

/// Supported host platform and its corresponding ONNX Runtime release asset.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Target {
    pub os: &'static str,
    pub arch: &'static str,
    pub ort_asset: &'static str,
    pub ort_local_name: &'static str,
}

impl Target {
    /// Detects the current host target.
    pub fn detect() -> Result<Self, CliError> {
        Self::from_os_arch(env::consts::OS, env::consts::ARCH)
    }

    /// Resolves a target from explicit Rust `OS` and `ARCH` constants.
    pub fn from_os_arch(os: &str, arch: &str) -> Result<Self, CliError> {
        match (os, arch) {
            ("macos", "aarch64") => Ok(Self {
                os: "macOS",
                arch: "arm64",
                ort_asset: "libonnxruntime-macos-universal2.dylib",
                ort_local_name: "libonnxruntime.dylib",
            }),
            ("macos", "x86_64") => Ok(Self {
                os: "macOS",
                arch: "x86-64",
                ort_asset: "libonnxruntime-macos-universal2.dylib",
                ort_local_name: "libonnxruntime.dylib",
            }),
            ("linux", "x86_64") => Ok(Self {
                os: "Linux",
                arch: "x86-64",
                ort_asset: "libonnxruntime-linux-amd64.so",
                ort_local_name: "libonnxruntime.so",
            }),
            ("windows", "x86_64") => Ok(Self {
                os: "Windows",
                arch: "x86-64",
                ort_asset: "onnxruntime-windows-amd64.dll",
                ort_local_name: "onnxruntime.dll",
            }),
            _ => Err(CliError::Runtime(format!(
                "Unsupported platform: {os}/{arch}. Supported targets: Linux x86-64, Windows x86-64, macOS arm64, macOS x86-64."
            ))),
        }
    }
}

/// Versioned local file paths inside the user cache directory.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct CachePaths {
    pub root: PathBuf,
    pub version_dir: PathBuf,
    pub manifest: PathBuf,
    pub model: PathBuf,
    pub config: PathBuf,
    pub ort: PathBuf,
}

impl CachePaths {
    /// Builds versioned cache paths for `version` and `target`.
    pub fn new(cache_root: PathBuf, version: &str, target: &Target) -> Self {
        let version_dir = cache_root.join(version);
        Self {
            root: cache_root,
            manifest: version_dir.join(MANIFEST_NAME),
            model: version_dir.join(MODEL_NAME),
            config: version_dir.join(CONFIG_NAME),
            ort: version_dir.join(target.ort_local_name),
            version_dir,
        }
    }

    /// Maps a release manifest asset name to its local cached destination.
    pub fn local_path_for(&self, asset_name: &str, target: &Target) -> Option<&Path> {
        if asset_name == MODEL_NAME {
            Some(&self.model)
        } else if asset_name == CONFIG_NAME {
            Some(&self.config)
        } else if asset_name == target.ort_asset {
            Some(&self.ort)
        } else {
            None
        }
    }
}

/// Concrete asset paths used by `doctor` and `enhance`.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct ResolvedAssets {
    pub model: PathBuf,
    pub config: PathBuf,
    pub ort: PathBuf,
    pub model_overridden: bool,
    pub config_overridden: bool,
    pub ort_overridden: bool,
}

impl ResolvedAssets {
    /// Returns true if every required asset was explicitly provided via flag or env var.
    pub fn all_overridden(&self) -> bool {
        self.model_overridden && self.config_overridden && self.ort_overridden
    }
}

/// Validated metadata for a single release artifact from `manifest.json`.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct ArtifactSpec {
    pub name: String,
    pub sha256: String,
    pub bytes: u64,
}

/// Outcome of verifying a local file against its expected `ArtifactSpec`.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum FileCheck {
    Valid,
    Missing,
    SizeMismatch { actual: u64, expected: u64 },
    Sha256Mismatch,
    IoError(String),
}

impl FileCheck {
    pub fn is_valid(&self) -> bool {
        matches!(self, Self::Valid)
    }

    pub fn detail(&self) -> String {
        match self {
            Self::Valid => "sha256 verified".into(),
            Self::Missing => "missing".into(),
            Self::SizeMismatch { actual, expected } => {
                format!("size is {actual} bytes; expected {expected}")
            }
            Self::Sha256Mismatch => "SHA-256 mismatch".into(),
            Self::IoError(err) => err.clone(),
        }
    }
}

/// HTTP download tuning (overridable in unit tests for instant retries).
#[derive(Clone, Debug)]
pub struct DownloadConfig {
    pub base_url: String,
    pub timeout: Duration,
    pub retries: usize,
    pub backoff_base: Duration,
}

impl Default for DownloadConfig {
    fn default() -> Self {
        let base_url = env::var(ENV_RELEASE_BASE_URL)
            .ok()
            .filter(|v| !v.trim().is_empty())
            .unwrap_or_else(|| DEFAULT_RELEASE_BASE_URL.to_owned());
        Self {
            base_url,
            timeout: Duration::from_secs(30),
            retries: 3,
            backoff_base: Duration::from_secs(1),
        }
    }
}

/// Release tag string for `version` (e.g. `audioreconstructor-v2.0.0`).
pub fn release_tag(version: &str) -> String {
    format!("{PACKAGE_NAME}-v{version}")
}

/// Full asset download URL for `version` and `asset_name`.
pub fn release_url(base_url: &str, version: &str, asset_name: &str) -> String {
    let base = base_url.trim_end_matches('/');
    format!("{base}/{}/{asset_name}", release_tag(version))
}

/// Resolves the OS-standard cache root directory, honoring CLI and environment overrides.
pub fn resolve_cache_root(override_dir: Option<&Path>) -> Result<PathBuf, CliError> {
    resolve_cache_root_with_env(override_dir, env::consts::OS, |key| {
        env::var_os(key).map(PathBuf::from)
    })
}

pub(crate) fn resolve_cache_root_with_env(
    override_dir: Option<&Path>,
    os: &str,
    mut env_get: impl FnMut(&str) -> Option<PathBuf>,
) -> Result<PathBuf, CliError> {
    if let Some(dir) = override_dir {
        return Ok(dir.to_path_buf());
    }
    if let Some(env_dir) = env_get(ENV_CACHE_DIR).filter(|p| !p.as_os_str().is_empty()) {
        return Ok(env_dir);
    }

    match os {
        "linux" => {
            if let Some(xdg) = env_get("XDG_CACHE_HOME").filter(|p| !p.as_os_str().is_empty()) {
                return Ok(xdg.join(PACKAGE_NAME));
            }
            let home = env_get("HOME").ok_or_else(|| {
                CliError::Cache("Could not determine cache directory: HOME is not set.".into())
            })?;
            Ok(home.join(".cache").join(PACKAGE_NAME))
        }
        "macos" => {
            let home = env_get("HOME").ok_or_else(|| {
                CliError::Cache("Could not determine cache directory: HOME is not set.".into())
            })?;
            Ok(home.join("Library").join("Caches").join(PACKAGE_NAME))
        }
        "windows" => {
            if let Some(local) = env_get("LOCALAPPDATA").filter(|p| !p.as_os_str().is_empty()) {
                return Ok(local.join(PACKAGE_NAME).join("Cache"));
            }
            let home = env_get("USERPROFILE").ok_or_else(|| {
                CliError::Cache(
                    "Could not determine cache directory: LOCALAPPDATA and USERPROFILE are not set."
                        .into(),
                )
            })?;
            Ok(home
                .join("AppData")
                .join("Local")
                .join(PACKAGE_NAME)
                .join("Cache"))
        }
        other => Err(CliError::Runtime(format!(
            "Unsupported operating system: {other}"
        ))),
    }
}

/// Resolves concrete model, config, and ORT paths from flags -> env vars -> versioned cache.
pub fn resolve_assets(overrides: &AssetOverrideArgs, cache_paths: &CachePaths) -> ResolvedAssets {
    resolve_assets_with_env(overrides, cache_paths, |key| {
        env::var_os(key).map(PathBuf::from)
    })
}

pub(crate) fn resolve_assets_with_env(
    overrides: &AssetOverrideArgs,
    cache_paths: &CachePaths,
    mut env_get: impl FnMut(&str) -> Option<PathBuf>,
) -> ResolvedAssets {
    let pick = |flag: Option<&Path>,
                env_key: &str,
                fallback: &Path,
                env_get: &mut dyn FnMut(&str) -> Option<PathBuf>| {
        if let Some(p) = flag {
            (p.to_path_buf(), true)
        } else if let Some(p) = env_get(env_key).filter(|p| !p.as_os_str().is_empty()) {
            (p, true)
        } else {
            (fallback.to_path_buf(), false)
        }
    };

    let (model, model_overridden) = pick(
        overrides.model.as_deref(),
        ENV_MODEL,
        &cache_paths.model,
        &mut env_get,
    );
    let (config, config_overridden) = pick(
        overrides.config.as_deref(),
        ENV_CONFIG,
        &cache_paths.config,
        &mut env_get,
    );
    let (ort, ort_overridden) = pick(
        overrides.ort.as_deref(),
        ENV_ORT,
        &cache_paths.ort,
        &mut env_get,
    );

    ResolvedAssets {
        model,
        config,
        ort,
        model_overridden,
        config_overridden,
        ort_overridden,
    }
}

#[derive(Deserialize)]
struct RawManifest {
    #[serde(rename = "schemaVersion")]
    schema_version: Option<u32>,
    version: Option<String>,
    #[serde(rename = "releaseTag")]
    release_tag: Option<String>,
    files: Option<HashMap<String, RawArtifact>>,
}

#[derive(Deserialize)]
struct RawArtifact {
    sha256: Option<String>,
    bytes: Option<u64>,
}

/// Reads and validates a schema-v1 `manifest.json` against `expected_version` and `required_assets`.
pub fn read_manifest(
    path: &Path,
    expected_version: &str,
    required_assets: &[&str],
) -> Result<HashMap<String, ArtifactSpec>, CliError> {
    let raw_text = fs::read_to_string(path)
        .map_err(|err| CliError::Cache(format!("Could not read {}: {err}", path.display())))?;
    parse_manifest_str(&raw_text, expected_version, required_assets)
}

/// Parses and validates manifest JSON text.
pub fn parse_manifest_str(
    raw_text: &str,
    expected_version: &str,
    required_assets: &[&str],
) -> Result<HashMap<String, ArtifactSpec>, CliError> {
    let raw: RawManifest = serde_json::from_str(raw_text)
        .map_err(|err| CliError::Cache(format!("Invalid {MANIFEST_NAME}: {err}")))?;

    if raw.schema_version != Some(1) {
        return Err(CliError::Cache(format!(
            "{MANIFEST_NAME} has an unsupported schema version"
        )));
    }
    if raw.version.as_deref() != Some(expected_version) {
        return Err(CliError::Cache(format!(
            "{MANIFEST_NAME} is for version {:?}, expected {expected_version:?}",
            raw.version
        )));
    }
    let expected_tag = release_tag(expected_version);
    if raw.release_tag.as_deref() != Some(expected_tag.as_str()) {
        return Err(CliError::Cache(format!(
            "{MANIFEST_NAME} does not match release {expected_tag}"
        )));
    }
    let files = raw
        .files
        .ok_or_else(|| CliError::Cache(format!("{MANIFEST_NAME} has no files mapping")))?;

    let mut result = HashMap::with_capacity(required_assets.len());
    for &name in required_assets {
        let entry = files.get(name).ok_or_else(|| {
            CliError::Cache(format!("{MANIFEST_NAME} is missing metadata for {name}"))
        })?;
        let sha256 = entry
            .sha256
            .as_deref()
            .filter(|digest| is_valid_sha256(digest))
            .ok_or_else(|| {
                CliError::Cache(format!("{MANIFEST_NAME} has an invalid SHA-256 for {name}"))
            })?;
        let bytes = entry.bytes.filter(|&n| n > 0).ok_or_else(|| {
            CliError::Cache(format!(
                "{MANIFEST_NAME} has an invalid byte count for {name}"
            ))
        })?;
        result.insert(
            name.to_owned(),
            ArtifactSpec {
                name: name.to_owned(),
                sha256: sha256.to_owned(),
                bytes,
            },
        );
    }
    Ok(result)
}

/// Computes lowercase hex SHA-256 and byte length for `path`.
pub fn hash_file(path: &Path) -> io::Result<(String, u64)> {
    let mut file = File::open(path)?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    let mut size = 0u64;
    loop {
        let n = file.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
        size += n as u64;
    }
    Ok((hex::encode(hasher.finalize()), size))
}

/// Verifies a local file against an expected `ArtifactSpec`.
pub fn verify_file(path: &Path, expected: &ArtifactSpec) -> FileCheck {
    if !path.is_file() {
        return FileCheck::Missing;
    }
    match hash_file(path) {
        Ok((digest, size)) => {
            if size != expected.bytes {
                FileCheck::SizeMismatch {
                    actual: size,
                    expected: expected.bytes,
                }
            } else if digest != expected.sha256 {
                FileCheck::Sha256Mismatch
            } else {
                FileCheck::Valid
            }
        }
        Err(err) => FileCheck::IoError(err.to_string()),
    }
}

/// Downloads `url` into `destination` via a staged `.part` file, retrying transient errors
/// and verifying optional size/SHA-256 before atomic replacement.
pub fn download_file(
    url: &str,
    destination: &Path,
    expected: Option<&ArtifactSpec>,
    config: &DownloadConfig,
    mut on_progress: impl FnMut(u64, Option<u64>),
) -> Result<(), CliError> {
    let parent = destination.parent().ok_or_else(|| {
        CliError::Io(format!(
            "Destination '{}' has no parent directory",
            destination.display()
        ))
    })?;
    fs::create_dir_all(parent).map_err(|err| {
        CliError::Io(format!(
            "Could not create cache directory '{}': {err}",
            parent.display()
        ))
    })?;

    let agent_config = ureq::Agent::config_builder()
        .timeout_global(Some(config.timeout))
        .http_status_as_error(false)
        .build();
    let agent = ureq::Agent::new_with_config(agent_config);
    let user_agent = format!("{PACKAGE_NAME}/{CLI_VERSION}");
    let max_attempts = config.retries.max(1);

    for attempt in 1..=max_attempts {
        let mut staged = tempfile::Builder::new()
            .prefix(".download-")
            .suffix(".part")
            .tempfile_in(parent)
            .map_err(|err| CliError::Io(format!("Could not create temp file: {err}")))?;

        let response = agent.get(url).header("User-Agent", &user_agent).call();
        match response {
            Ok(mut resp) => {
                let status = resp.status().as_u16();
                if (400..500).contains(&status) {
                    return Err(CliError::Cache(format!(
                        "Download failed ({status}) for {url}"
                    )));
                }
                if !(200..300).contains(&status) {
                    if attempt == max_attempts {
                        return Err(CliError::Cache(format!(
                            "Download failed ({status}) for {url}"
                        )));
                    }
                    thread::sleep(config.backoff_base.saturating_mul(attempt as u32));
                    continue;
                }

                let content_len = resp
                    .headers()
                    .get("content-length")
                    .and_then(|v| v.to_str().ok())
                    .and_then(|v| v.parse::<u64>().ok())
                    .or_else(|| expected.map(|e| e.bytes));

                let mut reader = resp.body_mut().as_reader();
                let mut hasher = Sha256::new();
                let mut buf = [0u8; 64 * 1024];
                let mut downloaded = 0u64;
                let mut stream_err: Option<io::Error> = None;

                loop {
                    match reader.read(&mut buf) {
                        Ok(0) => break,
                        Ok(n) => {
                            if let Err(err) = staged.write_all(&buf[..n]) {
                                stream_err = Some(err);
                                break;
                            }
                            hasher.update(&buf[..n]);
                            downloaded += n as u64;
                            on_progress(downloaded, content_len);
                        }
                        Err(err) => {
                            stream_err = Some(err);
                            break;
                        }
                    }
                }

                if let Some(err) = stream_err {
                    if attempt == max_attempts {
                        return Err(CliError::Cache(format!(
                            "Download interrupted for {url}: {err}"
                        )));
                    }
                    thread::sleep(config.backoff_base.saturating_mul(attempt as u32));
                    continue;
                }

                if let Err(err) = staged.flush() {
                    return Err(CliError::Io(format!("Could not flush download: {err}")));
                }

                if let Some(spec) = expected {
                    if downloaded != spec.bytes {
                        return Err(CliError::Cache(format!(
                            "Downloaded {} has {downloaded} bytes; expected {}",
                            spec.name, spec.bytes
                        )));
                    }
                    let actual_sha = hex::encode(hasher.finalize());
                    if actual_sha != spec.sha256 {
                        return Err(CliError::Cache(format!(
                            "Downloaded {} failed SHA-256 verification",
                            spec.name
                        )));
                    }
                }

                persist_staged(staged, destination)?;
                return Ok(());
            }
            Err(err) => {
                if attempt == max_attempts {
                    return Err(CliError::Cache(format!("Download failed for {url}: {err}")));
                }
                thread::sleep(config.backoff_base.saturating_mul(attempt as u32));
            }
        }
    }

    Err(CliError::Cache(format!("Download failed for {url}")))
}

/// Removes older versioned sibling directories under `cache_root` without following symlinks.
pub fn prune_old_versions(cache_root: &Path, current_version: &str) -> Vec<String> {
    let mut warnings = Vec::new();
    let Ok(entries) = fs::read_dir(cache_root) else {
        return warnings;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        let Some(name) = path.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        if name == current_version || !is_version_dir_name(name) {
            continue;
        }
        match fs::symlink_metadata(&path) {
            Ok(meta) if meta.file_type().is_symlink() => {
                if let Err(err) = fs::remove_file(&path) {
                    warnings.push(format!(
                        "Could not remove old cache symlink {}: {err}",
                        path.display()
                    ));
                }
            }
            Ok(meta) if meta.is_dir() => {
                if let Err(err) = fs::remove_dir_all(&path) {
                    warnings.push(format!(
                        "Could not remove old cache {}: {err}",
                        path.display()
                    ));
                }
            }
            _ => {}
        }
    }
    warnings
}

fn persist_staged(staged: NamedTempFile, destination: &Path) -> Result<(), CliError> {
    staged.persist(destination).map_err(|err| {
        CliError::Io(format!(
            "Could not save '{}': {}",
            destination.display(),
            err.error
        ))
    })?;
    Ok(())
}

fn is_valid_sha256(digest: &str) -> bool {
    digest.len() == 64
        && digest
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

fn is_version_dir_name(name: &str) -> bool {
    let mut parts = name.split('.');
    let Some(major) = parts.next() else {
        return false;
    };
    let Some(minor_and_rest) = parts.next() else {
        return false;
    };
    if major.is_empty() || !major.bytes().all(|b| b.is_ascii_digit()) {
        return false;
    }
    if !minor_and_rest
        .bytes()
        .next()
        .is_some_and(|b| b.is_ascii_digit())
    {
        return false;
    }
    name.bytes()
        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'-'))
}

#[cfg(test)]
#[path = "../tests/unit/cache.rs"]
mod tests;
