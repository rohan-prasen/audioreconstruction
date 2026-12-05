//! Pre-baked 26×6 Unicode Braille brand emblem derived from `public/dark-logo.svg`.
//!
//! `public/dark-logo.svg` contains an embedded raster mask (`779×358` cropped, `2.18:1`
//! aspect ratio) depicting fragmented lossy blocks on the left flowing into three interwoven
//! lossless soundwave ribbons tapering to points on the right. Downsampling that silhouette
//! onto a `52×24` (`26×6` Braille `2×4`) subpixel grid yields near-square subpixels in standard
//! monospace terminal cells with zero runtime asset decoding or extra dependencies.
//!
//! To regenerate: extract the first embedded PNG mask from `public/dark-logo.svg`, crop to its
//! non-zero bounding box (`779×358`), area-average onto `52×24`, threshold luminance `> 85`,
//! and pack each `2×4` block into Unicode Braille (`U+2800..=U+28FF`, using `' '` for empty cells).

/// Display width in terminal columns of every row in [`LOGO_ROWS`].
pub const LOGO_WIDTH: usize = 26;

/// Height in terminal lines of [`LOGO_ROWS`].
pub const LOGO_HEIGHT: usize = 6;

/// Static 26×6 Unicode Braille emblem rows derived from `public/dark-logo.svg`.
pub const LOGO_ROWS: [&str; LOGO_HEIGHT] = [
    "    ⣤⠘⠿⠿⢶⣤⡀       ⢀⣠⣤⣤⣤⡀  ",
    "⠰ ⠶ ⠶⠰⣶⣶⣤⡉⠻⣦⣀⣴⡶⢶⣄⣴⠿⢋⣀⣀⣀⠉⠢⡀",
    "  ⢠ ⠶⢠⣤⣤⣉⠻⣷⣼⠿⣧⣄⣴⠟⢃⣴⠟⢉⣉⠉⠓⢄ ",
    "⠖ ⠶ ⠖⠈⠉⠉⣻⣷⣿⢻⣷⡾⠛⠻⣶⡿⣡⡾⠟⠛⠛⠦⣄⠁",
    " ⣄⢤ ⣍⠸⠿⠟⠛⣁⣽⢿⣯⡻⠿⠿⣫⣿⠏     ⠈⠂",
    "    ⠒⢠⣶⣶⡾⠛⠁ ⠉⠻⠿⠿⠛⠁        ",
];

#[cfg(test)]
#[path = "../tests/unit/logo.rs"]
mod tests;
