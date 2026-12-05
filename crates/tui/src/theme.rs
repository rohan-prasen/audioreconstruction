//! Terminal-native Codex-CLI-inspired theme tokens and capability resolution.

use std::env;

use ratatui::style::{Color, Modifier, Style};

/// Controls whether ANSI color styling is emitted.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum ColorMode {
    /// Detect from terminal capability and environment (`NO_COLOR`, `TERM=dumb`).
    #[default]
    Auto,
    /// Always emit semantic ANSI colors.
    Enabled,
    /// Strip colors and rely on weight/symbols only.
    Disabled,
}

/// Controls whether animated spinner and shimmer motion is enabled.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum MotionMode {
    /// Enable motion on interactive terminals unless `NO_COLOR` or `REDUCED_MOTION` is set.
    #[default]
    Auto,
    /// Always animate shimmer and spinner frames.
    Enabled,
    /// Render static, calm text with no shimmer sweep.
    Reduced,
}

/// Centralized token set for every TUI widget.
///
/// Every foreground style leaves the terminal background at `Color::Reset` so
/// output adapts cleanly to both dark and light terminal themes.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Theme {
    pub color_enabled: bool,
    pub motion_enabled: bool,
    pub primary: Style,
    pub body: Style,
    pub muted: Style,
    pub border: Style,
    pub track: Style,
    pub success: Style,
    pub warning: Style,
    pub error: Style,
    pub error_border: Style,
    pub progress_fill: Style,
    pub progress_complete: Style,
    pub shimmer_base: Style,
    pub shimmer_peak: Style,
    pub shimmer_mid: Style,
    pub badge: Style,
}

impl Theme {
    /// Resolves a theme from explicit modes, TTY capability, and environment variables.
    pub fn resolve(color_mode: ColorMode, motion_mode: MotionMode, is_tty: bool) -> Self {
        let no_color = env_flag_present("NO_COLOR");
        let dumb_term = env::var("TERM")
            .map(|term| term.eq_ignore_ascii_case("dumb"))
            .unwrap_or(false);
        let reduced_motion = env_flag_truthy("REDUCED_MOTION");
        Self::resolve_with_env(
            color_mode,
            motion_mode,
            is_tty,
            no_color,
            dumb_term,
            reduced_motion,
        )
    }

    pub(crate) fn resolve_with_env(
        color_mode: ColorMode,
        motion_mode: MotionMode,
        is_tty: bool,
        no_color: bool,
        dumb_term: bool,
        reduced_motion: bool,
    ) -> Self {
        let color_enabled = match color_mode {
            ColorMode::Auto => is_tty && !no_color && !dumb_term,
            ColorMode::Enabled => true,
            ColorMode::Disabled => false,
        };
        let motion_enabled = match motion_mode {
            MotionMode::Auto => is_tty && !no_color && !dumb_term && !reduced_motion,
            MotionMode::Enabled => true,
            MotionMode::Reduced => false,
        };
        Self::new(color_enabled, motion_enabled)
    }

    /// Constructs a theme directly from resolved color and motion flags.
    pub fn new(color_enabled: bool, motion_enabled: bool) -> Self {
        let reset = Style::default().bg(Color::Reset);
        if color_enabled {
            Self {
                color_enabled,
                motion_enabled,
                primary: reset.fg(Color::Reset).add_modifier(Modifier::BOLD),
                body: reset.fg(Color::Reset),
                muted: reset.fg(Color::DarkGray),
                border: reset.fg(Color::DarkGray),
                track: reset.fg(Color::DarkGray),
                success: reset.fg(Color::Green),
                warning: reset.fg(Color::Yellow),
                error: reset.fg(Color::Red),
                error_border: reset.fg(Color::Red),
                progress_fill: reset.fg(Color::Cyan),
                progress_complete: reset.fg(Color::Green),
                shimmer_base: reset.fg(Color::DarkGray),
                shimmer_mid: reset.fg(Color::Reset),
                shimmer_peak: reset.fg(Color::Reset).add_modifier(Modifier::BOLD),
                badge: reset.fg(Color::DarkGray),
            }
        } else {
            Self {
                color_enabled,
                motion_enabled,
                primary: reset.add_modifier(Modifier::BOLD),
                body: reset,
                muted: reset.add_modifier(Modifier::DIM),
                border: reset.add_modifier(Modifier::DIM),
                track: reset.add_modifier(Modifier::DIM),
                success: reset.add_modifier(Modifier::BOLD),
                warning: reset.add_modifier(Modifier::BOLD),
                error: reset.add_modifier(Modifier::BOLD),
                error_border: reset.add_modifier(Modifier::BOLD),
                progress_fill: reset.add_modifier(Modifier::BOLD),
                progress_complete: reset.add_modifier(Modifier::BOLD),
                shimmer_base: reset.add_modifier(Modifier::DIM),
                shimmer_mid: reset,
                shimmer_peak: reset.add_modifier(Modifier::BOLD),
                badge: reset.add_modifier(Modifier::DIM),
            }
        }
    }
}

fn env_flag_present(name: &str) -> bool {
    env::var_os(name).is_some_and(|value| !value.is_empty())
}

fn env_flag_truthy(name: &str) -> bool {
    env::var(name)
        .map(|value| {
            let normalized = value.trim();
            !normalized.is_empty()
                && !matches!(
                    normalized.to_ascii_lowercase().as_str(),
                    "0" | "false" | "no" | "off"
                )
        })
        .unwrap_or(false)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn color_enabled_uses_semantic_palette_and_reset_background() {
        let theme = Theme::resolve_with_env(
            ColorMode::Auto,
            MotionMode::Auto,
            true,
            false,
            false,
            false,
        );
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
        let theme = Theme::resolve_with_env(
            ColorMode::Auto,
            MotionMode::Auto,
            true,
            true,
            false,
            false,
        );
        assert!(!theme.color_enabled);
        assert!(!theme.motion_enabled);
        assert_eq!(theme.success.fg, None);
        assert_eq!(theme.warning.fg, None);
        assert_eq!(theme.error.fg, None);
        assert_eq!(theme.progress_fill.fg, None);
    }

    #[test]
    fn reduced_motion_preserves_colors_while_disabling_shimmer() {
        let theme = Theme::resolve_with_env(
            ColorMode::Auto,
            MotionMode::Auto,
            true,
            false,
            false,
            true,
        );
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
}
