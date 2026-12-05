use super::*;

#[test]
fn version_and_help_return_zero_without_exiting_process() {
    assert_eq!(run_cli_from_args(["audioreconstructor", "--version"]), 0);
    assert_eq!(run_cli_from_args(["audioreconstructor", "-V"]), 0);
    assert_eq!(run_cli_from_args(["audioreconstructor", "--help"]), 0);
    assert_eq!(run_cli_from_args(["audioreconstructor", "version"]), 0);
    assert_eq!(audioreconstructor::CLI_VERSION, "2.0.1");
}

#[test]
fn invalid_flags_and_missing_targets_return_nonzero_codes() {
    assert_eq!(
        run_cli_from_args(["audioreconstructor", "--not-a-real-flag"]),
        2
    );
    assert_eq!(run_cli_from_args(["audioreconstructor", "enhance"]), 1);
}

#[test]
fn positional_directory_and_empty_doctor_cache_return_nonzero() {
    let dir = tempfile::tempdir().unwrap();
    let dir_str = dir.path().to_str().unwrap();

    assert_eq!(
        run_cli_from_args(["audioreconstructor", "enhance", dir_str]),
        1
    );
    assert_eq!(
        run_cli_from_args(["audioreconstructor", "doctor", "--cache-dir", dir_str]),
        1
    );
}
