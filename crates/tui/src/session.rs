//! Inline Ratatui live session handles, background shimmer ticker, and RAII cleanup.

use std::io::{self, IsTerminal, Write};
use std::sync::{Arc, Mutex, mpsc};
use std::thread::{self, JoinHandle};
use std::time::Duration;

use ratatui::backend::{Backend, CrosstermBackend};
use ratatui::buffer::Buffer;
use ratatui::layout::Rect;
use ratatui::{Terminal, TerminalOptions, Viewport};

use crate::model::{
    BatchFailure, CheckRow, FallbackNotice, FileProgress, FileSummary, HealthStatus, ProviderLabel,
    RenderConfig,
};
use crate::plain;
use crate::render::{
    EnhanceLiveState, banner_height, banner_shimmer_columns, batch_summary_height, error_height,
    note_height, render_banner_frame, render_batch_summary, render_check_row, render_enhance_live,
    render_error, render_file_done_row, render_file_failed_row, render_health_line, render_note,
    render_single_result, render_warning_subline, single_result_height,
};
use crate::shimmer::banner_shimmer_frame_count;
use crate::theme::Theme;

/// Frame pacing for the one-shot startup banner shimmer sweep (~588ms for 21 frames).
const BANNER_INTRO_FRAME_DELAY: Duration = Duration::from_millis(28);

type SharedPlainWriter = Arc<Mutex<Box<dyn Write + Send>>>;

enum OutputTarget {
    InteractiveStdout,
    PlainStdout,
    PlainCustom(SharedPlainWriter),
}

/// Top-level inline terminal UI facade for `audioreconstructor` commands.
pub struct Tui {
    target: OutputTarget,
    theme: Theme,
    tick_interval: Duration,
}

impl Tui {
    /// Creates a `Tui` bound to stdout, automatically detecting TTY, `NO_COLOR`, and motion.
    pub fn stdout(config: RenderConfig) -> Self {
        let is_tty = io::stdout().is_terminal();
        let theme = Theme::resolve(config.color, config.motion, is_tty);
        let target = if is_tty {
            OutputTarget::InteractiveStdout
        } else {
            OutputTarget::PlainStdout
        };
        Self {
            target,
            theme,
            tick_interval: config.tick_interval.max(Duration::from_millis(16)),
        }
    }

    /// Creates a non-interactive plain-text `Tui` writing into `writer` (useful for pipes/tests).
    pub fn plain(writer: Box<dyn Write + Send>) -> Self {
        Self {
            target: OutputTarget::PlainCustom(Arc::new(Mutex::new(writer))),
            theme: Theme::new(false, false),
            tick_interval: Duration::from_millis(75),
        }
    }

    /// Returns true when attached to an interactive terminal.
    pub fn is_interactive(&self) -> bool {
        matches!(self.target, OutputTarget::InteractiveStdout)
    }

    /// Returns the resolved visual theme.
    pub fn theme(&self) -> Theme {
        self.theme
    }

    /// Renders the versioned header banner (e.g. `version = "2.0.0"`).
    ///
    /// On motion-capable interactive TTYs, plays a brief one-shot intro shimmer sweep across the
    /// Braille emblem and title before committing the settled banner to scrollback. Skips
    /// animation with zero delay when `NO_COLOR`, `REDUCED_MOTION`, or non-TTY output is active.
    pub fn banner(&self, version: &str) -> io::Result<()> {
        match &self.target {
            OutputTarget::InteractiveStdout => {
                let theme = self.theme;
                let width = current_terminal_width();
                let height = banner_height(width);
                if theme.motion_enabled {
                    let backend = CrosstermBackend::new(io::stdout());
                    let mut guard = InlineTerminalGuard::new(backend, height)?;
                    play_banner_intro(
                        &mut guard.terminal,
                        version,
                        height,
                        width,
                        theme,
                        BANNER_INTRO_FRAME_DELAY,
                    )?;
                    Ok(())
                } else {
                    commit_inline_block(height + 1, |area, buf| {
                        render_banner_frame(area, buf, version, None, &theme);
                    })
                }
            }
            OutputTarget::PlainStdout => plain::write_banner(&mut io::stdout().lock(), version),
            OutputTarget::PlainCustom(writer) => {
                let mut guard = lock_writer(writer);
                plain::write_banner(guard.as_mut(), version)
            }
        }
    }

    /// Renders a calm informational note.
    pub fn note(&self, message: &str) -> io::Result<()> {
        match &self.target {
            OutputTarget::InteractiveStdout => {
                let theme = self.theme;
                let width = current_terminal_width();
                let height = note_height(message, width);
                commit_inline_block(height, |area, buf| {
                    render_note(area, buf, message, &theme);
                })
            }
            OutputTarget::PlainStdout => plain::write_note(&mut io::stdout().lock(), message),
            OutputTarget::PlainCustom(writer) => {
                let mut guard = lock_writer(writer);
                plain::write_note(guard.as_mut(), message)
            }
        }
    }

    /// Renders a standalone error panel.
    pub fn error(&self, message: &str) -> io::Result<()> {
        match &self.target {
            OutputTarget::InteractiveStdout => {
                let theme = self.theme;
                let width = current_terminal_width();
                let height = error_height(message, width);
                commit_inline_block(height, |area, buf| {
                    render_error(area, buf, message, &theme);
                })
            }
            OutputTarget::PlainStdout => plain::write_error(&mut io::stdout().lock(), message),
            OutputTarget::PlainCustom(writer) => {
                let mut guard = lock_writer(writer);
                plain::write_error(guard.as_mut(), message)
            }
        }
    }

    /// Starts a live inline `setup` or `doctor` status checklist session.
    pub fn start_checklist(&self) -> io::Result<LiveChecklist> {
        match &self.target {
            OutputTarget::InteractiveStdout => {
                let (tx, rx) = mpsc::channel();
                let theme = self.theme;
                let tick = self.tick_interval;
                let handle = thread::Builder::new()
                    .name("audioreconstructor-tui-checklist".into())
                    .spawn(move || {
                        let backend = CrosstermBackend::new(io::stdout());
                        if let Ok(mut guard) = InlineTerminalGuard::new(backend, 1) {
                            run_checklist_loop(&mut guard.terminal, rx, theme, tick);
                        }
                    })?;
                Ok(LiveChecklist {
                    inner: ChecklistDriver::Interactive {
                        tx: Some(tx),
                        handle: Some(handle),
                    },
                })
            }
            OutputTarget::PlainStdout => Ok(LiveChecklist {
                inner: ChecklistDriver::PlainStdout { finished: false },
            }),
            OutputTarget::PlainCustom(writer) => Ok(LiveChecklist {
                inner: ChecklistDriver::PlainCustom {
                    writer: Arc::clone(writer),
                    finished: false,
                },
            }),
        }
    }

    /// Starts a live inline single-file (`total_files <= 1`) or batch enhancement session.
    pub fn start_enhance(&self, total_files: usize) -> io::Result<LiveEnhance> {
        let total_files = total_files.max(1);
        match &self.target {
            OutputTarget::InteractiveStdout => {
                let (tx, rx) = mpsc::channel();
                let theme = self.theme;
                let tick = self.tick_interval;
                let initial = EnhanceLiveState {
                    total_files,
                    ..EnhanceLiveState::default()
                };
                let height = initial.viewport_height();
                let handle = thread::Builder::new()
                    .name("audioreconstructor-tui-enhance".into())
                    .spawn(move || {
                        let backend = CrosstermBackend::new(io::stdout());
                        if let Ok(mut guard) = InlineTerminalGuard::new(backend, height) {
                            run_enhance_loop(&mut guard.terminal, initial, rx, theme, tick);
                        }
                    })?;
                Ok(LiveEnhance {
                    inner: EnhanceDriver::Interactive {
                        tx: Some(tx),
                        handle: Some(handle),
                    },
                })
            }
            OutputTarget::PlainStdout => Ok(LiveEnhance {
                inner: EnhanceDriver::Plain {
                    writer: None,
                    state: PlainEnhanceState::new(total_files),
                    finished: false,
                },
            }),
            OutputTarget::PlainCustom(writer) => Ok(LiveEnhance {
                inner: EnhanceDriver::Plain {
                    writer: Some(Arc::clone(writer)),
                    state: PlainEnhanceState::new(total_files),
                    finished: false,
                },
            }),
        }
    }
}

/// Active inline checklist session for `setup` and `doctor`.
pub struct LiveChecklist {
    inner: ChecklistDriver,
}

enum ChecklistDriver {
    Interactive {
        tx: Option<mpsc::Sender<ChecklistEvent>>,
        handle: Option<JoinHandle<()>>,
    },
    PlainStdout {
        finished: bool,
    },
    PlainCustom {
        writer: SharedPlainWriter,
        finished: bool,
    },
}

enum ChecklistEvent {
    SetActive(CheckRow),
    Commit(CheckRow),
    Finish(Option<HealthStatus>),
    Abort,
}

impl LiveChecklist {
    /// Updates the currently active live checklist row (e.g. an in-flight download).
    pub fn set_active(&mut self, row: CheckRow) {
        if let ChecklistDriver::Interactive { tx: Some(tx), .. } = &self.inner {
            let _ = tx.send(ChecklistEvent::SetActive(row));
        }
    }

    /// Commits a completed checklist row into scrollback history.
    pub fn commit(&mut self, row: CheckRow) -> io::Result<()> {
        match &mut self.inner {
            ChecklistDriver::Interactive { tx: Some(tx), .. } => {
                let _ = tx.send(ChecklistEvent::Commit(row));
                Ok(())
            }
            ChecklistDriver::Interactive { tx: None, .. } => Ok(()),
            ChecklistDriver::PlainStdout { .. } => {
                plain::write_check_row(&mut io::stdout().lock(), &row)
            }
            ChecklistDriver::PlainCustom { writer, .. } => {
                let mut guard = lock_writer(writer);
                plain::write_check_row(guard.as_mut(), &row)
            }
        }
    }

    /// Finishes the checklist cleanly, optionally committing a final health status line.
    pub fn finish(mut self, status: Option<HealthStatus>) -> io::Result<()> {
        match &mut self.inner {
            ChecklistDriver::Interactive { tx, handle } => {
                if let Some(sender) = tx.take() {
                    let _ = sender.send(ChecklistEvent::Finish(status));
                }
                if let Some(join) = handle.take() {
                    let _ = join.join();
                }
                Ok(())
            }
            ChecklistDriver::PlainStdout { finished } => {
                *finished = true;
                if let Some(health) = status {
                    plain::write_health(&mut io::stdout().lock(), health)?;
                }
                Ok(())
            }
            ChecklistDriver::PlainCustom { writer, finished } => {
                *finished = true;
                if let Some(health) = status {
                    let mut guard = lock_writer(writer);
                    plain::write_health(guard.as_mut(), health)?;
                }
                Ok(())
            }
        }
    }
}

impl Drop for LiveChecklist {
    fn drop(&mut self) {
        if let ChecklistDriver::Interactive { tx, handle } = &mut self.inner {
            if let Some(sender) = tx.take() {
                let _ = sender.send(ChecklistEvent::Abort);
            }
            if let Some(join) = handle.take() {
                let _ = join.join();
            }
        }
    }
}

/// Active inline enhancement session for single-file or recursive folder runs.
pub struct LiveEnhance {
    inner: EnhanceDriver,
}

enum EnhanceDriver {
    Interactive {
        tx: Option<mpsc::Sender<EnhanceEvent>>,
        handle: Option<JoinHandle<()>>,
    },
    Plain {
        writer: Option<SharedPlainWriter>,
        state: PlainEnhanceState,
        finished: bool,
    },
}

struct PlainEnhanceState {
    total_files: usize,
    succeeded: usize,
    failures: Vec<BatchFailure>,
    single_summary: Option<FileSummary>,
}

impl PlainEnhanceState {
    fn new(total_files: usize) -> Self {
        Self {
            total_files,
            succeeded: 0,
            failures: Vec::new(),
            single_summary: None,
        }
    }

    fn is_batch(&self) -> bool {
        self.total_files > 1
    }
}

enum EnhanceEvent {
    StartFile {
        label: String,
        provider: Option<ProviderLabel>,
    },
    Progress(FileProgress),
    Fallback(FallbackNotice),
    FinishFile(FileSummary),
    FailFile(BatchFailure),
    Finish,
    Abort,
}

impl LiveEnhance {
    /// Begins tracking a new file in the enhancement session.
    pub fn start_file(&mut self, label: impl Into<String>, provider: Option<ProviderLabel>) {
        if let EnhanceDriver::Interactive { tx: Some(tx), .. } = &self.inner {
            let _ = tx.send(EnhanceEvent::StartFile {
                label: label.into(),
                provider,
            });
        }
    }

    /// Updates live progress for the active file.
    pub fn update_progress(&mut self, progress: FileProgress) {
        if let EnhanceDriver::Interactive { tx: Some(tx), .. } = &self.inner {
            let _ = tx.send(EnhanceEvent::Progress(progress));
        }
    }

    /// Surfaces an honest provider fallback notice (e.g. DirectML -> CPU).
    pub fn report_fallback(&mut self, notice: FallbackNotice) -> io::Result<()> {
        match &mut self.inner {
            EnhanceDriver::Interactive { tx: Some(tx), .. } => {
                let _ = tx.send(EnhanceEvent::Fallback(notice));
                Ok(())
            }
            EnhanceDriver::Interactive { tx: None, .. } => Ok(()),
            EnhanceDriver::Plain { writer, .. } => {
                with_plain_sink(writer, |out| plain::write_fallback(out, &notice))
            }
        }
    }

    /// Marks the active file as successfully restored and commits its row in batch mode.
    pub fn finish_file(&mut self, summary: FileSummary) -> io::Result<()> {
        match &mut self.inner {
            EnhanceDriver::Interactive { tx: Some(tx), .. } => {
                let _ = tx.send(EnhanceEvent::FinishFile(summary));
                Ok(())
            }
            EnhanceDriver::Interactive { tx: None, .. } => Ok(()),
            EnhanceDriver::Plain { writer, state, .. } => {
                state.succeeded += 1;
                if state.is_batch() {
                    with_plain_sink(writer, |out| plain::write_file_done(out, &summary))
                } else {
                    state.single_summary = Some(summary);
                    Ok(())
                }
            }
        }
    }

    /// Marks the active file as failed and records it for the batch summary.
    pub fn fail_file(&mut self, failure: BatchFailure) -> io::Result<()> {
        match &mut self.inner {
            EnhanceDriver::Interactive { tx: Some(tx), .. } => {
                let _ = tx.send(EnhanceEvent::FailFile(failure));
                Ok(())
            }
            EnhanceDriver::Interactive { tx: None, .. } => Ok(()),
            EnhanceDriver::Plain { writer, state, .. } => {
                state.failures.push(failure.clone());
                with_plain_sink(writer, |out| plain::write_file_failed(out, &failure))
            }
        }
    }

    /// Finishes the session, clears the transient live bar, and commits the final result/summary.
    pub fn finish(mut self) -> io::Result<()> {
        match &mut self.inner {
            EnhanceDriver::Interactive { tx, handle } => {
                if let Some(sender) = tx.take() {
                    let _ = sender.send(EnhanceEvent::Finish);
                }
                if let Some(join) = handle.take() {
                    let _ = join.join();
                }
                Ok(())
            }
            EnhanceDriver::Plain {
                writer,
                state,
                finished,
            } => {
                *finished = true;
                if state.is_batch() {
                    with_plain_sink(writer, |out| {
                        plain::write_batch_summary(out, state.succeeded, &state.failures)
                    })
                } else if let Some(summary) = &state.single_summary {
                    with_plain_sink(writer, |out| plain::write_single_result(out, summary))
                } else {
                    Ok(())
                }
            }
        }
    }
}

impl Drop for LiveEnhance {
    fn drop(&mut self) {
        if let EnhanceDriver::Interactive { tx, handle } = &mut self.inner {
            if let Some(sender) = tx.take() {
                let _ = sender.send(EnhanceEvent::Abort);
            }
            if let Some(join) = handle.take() {
                let _ = join.join();
            }
        }
    }
}

/// RAII wrapper around an inline Ratatui terminal that guarantees viewport clear and cursor restore.
struct InlineTerminalGuard<B: Backend> {
    terminal: Terminal<B>,
}

impl<B: Backend> InlineTerminalGuard<B> {
    fn new(backend: B, height: u16) -> io::Result<Self> {
        let mut terminal = Terminal::with_options(
            backend,
            TerminalOptions {
                viewport: Viewport::Inline(height.max(1)),
            },
        )
        .map_err(|err| io::Error::other(err.to_string()))?;
        let _ = terminal.hide_cursor();
        Ok(Self { terminal })
    }
}

impl<B: Backend> Drop for InlineTerminalGuard<B> {
    fn drop(&mut self) {
        let _ = self.terminal.clear();
        let _ = self.terminal.show_cursor();
        let _ = Backend::flush(self.terminal.backend_mut());
    }
}

fn run_checklist_loop<B: Backend>(
    terminal: &mut Terminal<B>,
    rx: mpsc::Receiver<ChecklistEvent>,
    theme: Theme,
    tick: Duration,
) {
    let mut active: Option<CheckRow> = None;
    let mut frame = 0u64;

    loop {
        let _ = terminal.draw(|f| {
            let area = f.area();
            if let Some(row) = &active {
                render_check_row(area, f.buffer_mut(), row, frame, &theme);
            }
        });

        match rx.recv_timeout(tick) {
            Ok(ChecklistEvent::SetActive(row)) => active = Some(row),
            Ok(ChecklistEvent::Commit(row)) => {
                if active.as_ref().is_some_and(|cur| cur.id == row.id) {
                    active = None;
                }
                let _ = terminal.insert_before(1, |buf| {
                    render_check_row(*buf.area(), buf, &row, frame, &theme);
                });
            }
            Ok(ChecklistEvent::Finish(status)) => {
                let _ = terminal.clear();
                if let Some(health) = status {
                    let _ = terminal.insert_before(2, |buf| {
                        let area = *buf.area();
                        if area.height >= 2 {
                            render_health_line(
                                Rect::new(area.x, area.y + 1, area.width, 1),
                                buf,
                                health,
                                &theme,
                            );
                        }
                    });
                }
                break;
            }
            Ok(ChecklistEvent::Abort) | Err(mpsc::RecvTimeoutError::Disconnected) => {
                let _ = terminal.clear();
                break;
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {
                frame = frame.wrapping_add(1);
            }
        }
    }
}

fn run_enhance_loop<B: Backend>(
    terminal: &mut Terminal<B>,
    mut state: EnhanceLiveState,
    rx: mpsc::Receiver<EnhanceEvent>,
    theme: Theme,
    tick: Duration,
) {
    let mut frame = 0u64;
    let mut single_summary: Option<FileSummary> = None;
    let mut failures: Vec<BatchFailure> = Vec::new();

    loop {
        let _ = terminal.draw(|f| {
            render_enhance_live(f.area(), f.buffer_mut(), &state, frame, &theme);
        });

        match rx.recv_timeout(tick) {
            Ok(EnhanceEvent::StartFile { label, provider }) => {
                let mut progress = FileProgress::new(label, 0);
                if let Some(provider) = provider {
                    progress = progress.with_provider(provider);
                }
                state.active = Some(progress);
            }
            Ok(EnhanceEvent::Progress(progress)) => {
                state.active = Some(progress);
            }
            Ok(EnhanceEvent::Fallback(notice)) => {
                let headline = notice.headline();
                state.fallback = Some(notice);
                if state.is_batch() {
                    let _ = terminal.insert_before(1, |buf| {
                        render_warning_subline(*buf.area(), buf, &headline, &theme);
                    });
                }
            }
            Ok(EnhanceEvent::FinishFile(summary)) => {
                state.completed_files += 1;
                state.succeeded += 1;
                state.active = None;
                if state.is_batch() {
                    let height = 1 + u16::from(summary.metadata_warning.is_some());
                    let _ = terminal.insert_before(height, |buf| {
                        let area = *buf.area();
                        render_file_done_row(
                            Rect::new(area.x, area.y, area.width, 1),
                            buf,
                            &summary,
                            &theme,
                        );
                        if let Some(warning) = &summary.metadata_warning
                            && area.height >= 2
                        {
                            render_warning_subline(
                                Rect::new(area.x, area.y + 1, area.width, 1),
                                buf,
                                warning,
                                &theme,
                            );
                        }
                    });
                } else {
                    single_summary = Some(summary);
                }
            }
            Ok(EnhanceEvent::FailFile(failure)) => {
                state.completed_files += 1;
                state.failed += 1;
                state.active = None;
                if state.is_batch() {
                    let _ = terminal.insert_before(1, |buf| {
                        render_file_failed_row(*buf.area(), buf, &failure, &theme);
                    });
                }
                failures.push(failure);
            }
            Ok(EnhanceEvent::Finish) => {
                let _ = terminal.clear();
                if state.is_batch() {
                    let height = batch_summary_height(&failures);
                    let _ = terminal.insert_before(height + 1, |buf| {
                        let area = *buf.area();
                        if area.height > 1 {
                            render_batch_summary(
                                Rect::new(area.x, area.y + 1, area.width, area.height - 1),
                                buf,
                                state.succeeded,
                                &failures,
                                &theme,
                            );
                        }
                    });
                } else if let Some(summary) = &single_summary {
                    let has_fallback = state.fallback.is_some();
                    let height = single_result_height(summary) + u16::from(has_fallback);
                    let fallback_text = state.fallback.as_ref().map(FallbackNotice::headline);
                    let _ = terminal.insert_before(height, |buf| {
                        let area = *buf.area();
                        let mut y = area.y;
                        if let Some(fb) = &fallback_text
                            && y < area.bottom()
                        {
                            render_warning_subline(
                                Rect::new(area.x, y, area.width, 1),
                                buf,
                                fb,
                                &theme,
                            );
                            y += 1;
                        }
                        if y < area.bottom() {
                            render_single_result(
                                Rect::new(area.x, y, area.width, area.bottom() - y),
                                buf,
                                summary,
                                &theme,
                            );
                        }
                    });
                }
                break;
            }
            Ok(EnhanceEvent::Abort) | Err(mpsc::RecvTimeoutError::Disconnected) => {
                let _ = terminal.clear();
                break;
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {
                frame = frame.wrapping_add(1);
            }
        }
    }
}

fn play_banner_intro<B: Backend>(
    terminal: &mut Terminal<B>,
    version: &str,
    height: u16,
    width: u16,
    theme: Theme,
    frame_delay: Duration,
) -> io::Result<u64> {
    let mut rendered_frames = 0u64;
    if theme.motion_enabled {
        let frame_count = banner_shimmer_frame_count(banner_shimmer_columns(width));
        for frame in 0..frame_count {
            terminal
                .draw(|f| {
                    render_banner_frame(f.area(), f.buffer_mut(), version, Some(frame), &theme);
                })
                .map_err(|err| io::Error::other(err.to_string()))?;
            rendered_frames += 1;
            if !frame_delay.is_zero() {
                thread::sleep(frame_delay);
            }
        }
        let _ = terminal.clear();
    }

    terminal
        .insert_before(height.saturating_add(1), |buf| {
            render_banner_frame(*buf.area(), buf, version, None, &theme);
        })
        .map_err(|err| io::Error::other(err.to_string()))?;
    Ok(rendered_frames)
}

fn commit_inline_block(height: u16, draw: impl FnOnce(Rect, &mut Buffer)) -> io::Result<()> {
    let backend = CrosstermBackend::new(io::stdout());
    let mut guard = InlineTerminalGuard::new(backend, 1)?;
    guard
        .terminal
        .insert_before(height.max(1), |buf| {
            draw(*buf.area(), buf);
        })
        .map_err(|err| io::Error::other(err.to_string()))?;
    Ok(())
}

fn current_terminal_width() -> u16 {
    crossterm::terminal::size().map(|(w, _)| w).unwrap_or(80)
}

fn lock_writer(writer: &SharedPlainWriter) -> std::sync::MutexGuard<'_, Box<dyn Write + Send>> {
    writer
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner())
}

fn with_plain_sink(
    writer: &Option<SharedPlainWriter>,
    f: impl FnOnce(&mut dyn Write) -> io::Result<()>,
) -> io::Result<()> {
    match writer {
        Some(custom) => {
            let mut guard = lock_writer(custom);
            f(guard.as_mut())
        }
        None => f(&mut io::stdout().lock()),
    }
}

#[cfg(test)]
#[path = "../tests/unit/session.rs"]
mod tests;
