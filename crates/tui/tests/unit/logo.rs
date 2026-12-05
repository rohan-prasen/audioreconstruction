use super::*;
use unicode_width::UnicodeWidthStr;

#[test]
fn logo_rows_have_exact_dimensions_and_valid_braille_glyphs() {
    assert_eq!(LOGO_ROWS.len(), LOGO_HEIGHT);
    assert_eq!(LOGO_HEIGHT, 6);
    assert_eq!(LOGO_WIDTH, 26);

    let mut braille_count = 0usize;
    for (idx, row) in LOGO_ROWS.iter().enumerate() {
        assert_eq!(
            UnicodeWidthStr::width(*row),
            LOGO_WIDTH,
            "logo row {idx} display width mismatch"
        );
        assert_eq!(
            row.chars().count(),
            LOGO_WIDTH,
            "logo row {idx} char count mismatch"
        );
        for ch in row.chars() {
            let is_braille = ('\u{2800}'..='\u{28FF}').contains(&ch);
            assert!(
                ch == ' ' || is_braille,
                "unexpected char {ch:?} in logo row {idx}"
            );
            if is_braille {
                braille_count += 1;
            }
        }
    }

    assert!(
        braille_count >= 80,
        "expected dense Braille emblem, got only {braille_count} glyphs"
    );
}
