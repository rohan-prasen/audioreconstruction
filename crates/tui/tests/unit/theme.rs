use super::*;

#[test]
fn color_enabled_uses_semantic_palette_and_reset_background() {
    let theme =
        Theme::resolve_with_env(ColorMode::Auto, MotionMode::Auto, true, false, false, false);
    assert!(theme.color_enabled);
    assert!(theme.motion_enabled);
    assert_eq!(theme.success.fg, Some(Color::Green));
    assert_eq!(theme.warning.fg, Some(Color::Yellow));
    assert_eq!(theme.error.fg, Some(Color::Red));
    assert_eq!(theme.progress_fill.fg, Some(Color::Cyan));
    assert_eq!(theme.primary.bg, Some(Color::Reset));
    assert_eq!(theme.body.bg, Some(Color::Reset));
}

#[test]
fn no_color_disables_ansi_colors_and_motion_in_auto_mode() {
    let theme =
        Theme::resolve_with_env(ColorMode::Auto, MotionMode::Auto, true, true, false, false);
    assert!(!theme.color_enabled);
    assert!(!theme.motion_enabled);
    assert_eq!(theme.success.fg, None);
    assert_eq!(theme.warning.fg, None);
    assert_eq!(theme.error.fg, None);
    assert_eq!(theme.progress_fill.fg, None);
}

#[test]
fn reduced_motion_preserves_colors_while_disabling_shimmer() {
    let theme =
        Theme::resolve_with_env(ColorMode::Auto, MotionMode::Auto, true, false, false, true);
    assert!(theme.color_enabled);
    assert!(!theme.motion_enabled);
}

#[test]
fn non_tty_auto_disables_color_and_motion() {
    let theme = Theme::resolve_with_env(
        ColorMode::Auto,
        MotionMode::Auto,
        false,
        false,
        false,
        false,
    );
    assert!(!theme.color_enabled);
    assert!(!theme.motion_enabled);
}
