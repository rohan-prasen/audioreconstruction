use std::{io, path::Path, ptr::NonNull};

use sndfile_sys as sf;

use crate::{ModelConfig, resample};

/// Loads, resamples and peak-normalises input for the model (which was
/// trained on peak-normalised pairs), returning the channels and the
/// original peak so the caller can restore the input level afterwards.
pub(crate) fn prepare(path: &Path, config: ModelConfig) -> io::Result<(Vec<Vec<f32>>, f32)> {
    let mut info = sf::SF_INFO {
        frames: 0,
        samplerate: 0,
        channels: 0,
        format: 0,
        sections: 0,
        seekable: 0,
    };
    let file = SoundFile::open(path, sf::SFM_READ, &mut info)?;
    let channels = usize::try_from(info.channels)
        .ok()
        .filter(|count| *count > 0)
        .ok_or_else(|| invalid("invalid input channel count"))?;
    let rate = u32::try_from(info.samplerate)
        .ok()
        .filter(|rate| *rate > 0)
        .ok_or_else(|| invalid("invalid input sample rate"))?;
    let mut audio = vec![Vec::new(); config.channels()];
    let mut block = vec![0.0; 1024 * channels];
    loop {
        // The buffer holds 1024 complete interleaved frames for this handle.
        let read = unsafe { sf::sf_readf_float(file.pointer(), block.as_mut_ptr(), 1024) };
        file.check()?;
        let frames = usize::try_from(read).map_err(io::Error::other)?;
        if frames == 0 {
            break;
        }
        let samples = &block[..frames * channels];
        if samples.iter().any(|sample| !sample.is_finite()) {
            return Err(invalid("input audio contains a non-finite sample"));
        }
        for (index, channel) in audio.iter_mut().enumerate() {
            channel.try_reserve(frames).map_err(io::Error::other)?;
            channel.extend(
                samples
                    .chunks_exact(channels)
                    .map(|frame| frame[index % channels]),
            );
        }
    }
    if audio[0].is_empty() {
        return Err(invalid("input audio contains no frames"));
    }
    resample::polyphase(&mut audio, rate, config.sample_rate())?;
    let peak = normalize(&mut audio)?;
    Ok((audio, peak))
}

/// Peak-normalises in place, returning the original peak (0.0 for silence).
fn normalize(audio: &mut [Vec<f32>]) -> io::Result<f32> {
    let mut peak = 0.0_f32;
    for sample in audio.iter().flatten() {
        if !sample.is_finite() {
            return Err(invalid("prepared audio contains a non-finite sample"));
        }
        peak = peak.max(sample.abs());
    }
    if peak > 0.0 {
        for sample in audio.iter_mut().flatten() {
            *sample /= peak;
        }
    }
    Ok(peak)
}

/// Scales a reconstruction made from peak-normalised input back to the
/// input's original level. Silence (peak 0) is left untouched. No limiter:
/// if the model overshoots and the input peak was near 1.0, write_flac's
/// libsndfile clipping to PCM16 remains the final guard, as before.
pub(crate) fn restore_level(audio: &mut [Vec<f32>], peak: f32) {
    if peak > 0.0 {
        for sample in audio.iter_mut().flatten() {
            *sample *= peak;
        }
    }
}

pub(crate) fn write_flac(path: &Path, audio: &[Vec<f32>], config: ModelConfig) -> io::Result<()> {
    let mut info = sf::SF_INFO {
        frames: 0,
        samplerate: config.sample_rate() as i32,
        channels: config.channels() as i32,
        format: sf::SF_FORMAT_FLAC | sf::SF_FORMAT_PCM_16,
        sections: 0,
        seekable: 0,
    };
    let file = SoundFile::open(path, sf::SFM_WRITE, &mut info)?;
    let mut buffer = Vec::with_capacity(1024 * audio.len());
    for start in (0..audio[0].len()).step_by(1024) {
        let frames = (audio[0].len() - start).min(1024);
        buffer.clear();
        for index in start..start + frames {
            buffer.extend(audio.iter().map(|channel| channel[index]));
        }
        // The staging buffer holds exactly this many frames for the configured channels.
        let written =
            unsafe { sf::sf_writef_float(file.pointer(), buffer.as_ptr(), frames as i64) };
        file.check()?;
        if written != frames as i64 {
            return Err(io::Error::new(
                io::ErrorKind::WriteZero,
                "incomplete FLAC write",
            ));
        }
    }
    file.finish()
}

/// Whether the linked libsndfile can decode MP3 (MPEG major format).
///
/// MP3 support arrived in libsndfile 1.1.0; older builds (e.g. the 1.0.28
/// once bundled into the Linux wheel) silently cannot open the headline
/// input format, so `doctor` reports this explicitly.
pub fn mp3_decode_supported() -> bool {
    let mut count: i32 = 0;
    // SFC_GET_FORMAT_MAJOR_COUNT writes the format count into `count`.
    unsafe {
        sf::sf_command(
            std::ptr::null_mut(),
            sf::SFC_GET_FORMAT_MAJOR_COUNT,
            std::ptr::addr_of_mut!(count).cast(),
            std::mem::size_of::<i32>() as i32,
        );
    }
    (0..count).any(|index| {
        let mut info = sf::SF_FORMAT_INFO {
            format: index,
            name: std::ptr::null(),
            extension: std::ptr::null(),
        };
        // SFC_GET_FORMAT_MAJOR fills `info` for the format at `index`.
        unsafe {
            sf::sf_command(
                std::ptr::null_mut(),
                sf::SFC_GET_FORMAT_MAJOR,
                std::ptr::addr_of_mut!(info).cast(),
                std::mem::size_of::<sf::SF_FORMAT_INFO>() as i32,
            );
        }
        info.format == sf::SF_FORMAT_MPEG
    })
}

struct SoundFile(Option<NonNull<sf::SNDFILE>>);

impl SoundFile {
    fn open(path: &Path, mode: i32, info: &mut sf::SF_INFO) -> io::Result<Self> {
        #[cfg(not(windows))]
        let pointer = {
            let native_path = std::ffi::CString::new(path.as_os_str().as_encoded_bytes())
                .map_err(|_| invalid("audio path contains a NUL byte"))?;
            // The path is NUL-terminated and libsndfile initializes the supplied descriptor.
            unsafe { sf::sf_open(native_path.as_ptr(), mode, info) }
        };
        #[cfg(windows)]
        let pointer = {
            use std::os::windows::ffi::OsStrExt;
            let mut native_path: Vec<_> = path.as_os_str().encode_wide().collect();
            if native_path.contains(&0) {
                return Err(invalid("audio path contains a NUL character"));
            }
            native_path.push(0);
            // The UTF-16 path is NUL-terminated and the descriptor is writable.
            unsafe { sf::sf_wchar_open(native_path.as_ptr(), mode, info) }
        };
        let pointer = NonNull::new(pointer).ok_or_else(|| {
            // sf_open failed; libsndfile's own explanation is available via
            // sf_strerror(NULL). Surfacing it distinguishes "unsupported
            // format" (e.g. MP3 on libsndfile < 1.1) from a missing file.
            let detail = unsafe { sf::sf_strerror(std::ptr::null_mut()) };
            let detail = if detail.is_null() {
                "unknown error".to_owned()
            } else {
                unsafe { std::ffi::CStr::from_ptr(detail) }
                    .to_string_lossy()
                    .into_owned()
            };
            io::Error::new(
                io::ErrorKind::InvalidData,
                format!("libsndfile could not open '{}': {detail}", path.display()),
            )
        })?;
        // SoundFile's reference path enables clipping on the open stream.
        unsafe {
            sf::sf_command(
                pointer.as_ptr(),
                sf::SFC_SET_CLIPPING,
                std::ptr::null_mut(),
                sf::SF_TRUE,
            )
        };
        Ok(Self(Some(pointer)))
    }

    fn pointer(&self) -> *mut sf::SNDFILE {
        self.0.expect("open sound file").as_ptr()
    }

    fn check(&self) -> io::Result<()> {
        // The stream is open and has not been handed to another owner.
        let error = unsafe { sf::sf_error(self.pointer()) };
        if error != 0 {
            return Err(io::Error::other(format!("libsndfile error {error}")));
        }
        Ok(())
    }

    fn finish(mut self) -> io::Result<()> {
        // Take ownership of the pointer so Drop cannot close it again.
        let code = unsafe { sf::sf_close(self.0.take().expect("open sound file").as_ptr()) };
        if code == 0 {
            Ok(())
        } else {
            Err(io::Error::other(format!("libsndfile close error {code}")))
        }
    }
}

impl Drop for SoundFile {
    fn drop(&mut self) {
        if let Some(handle) = self.0.take() {
            // The handle is uniquely owned and has not been closed.
            unsafe { sf::sf_close(handle.as_ptr()) };
        }
    }
}

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

#[cfg(test)]
#[path = "../tests/unit/audio.rs"]
mod tests;
