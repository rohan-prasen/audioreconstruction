use std::{collections::BTreeMap, io, path::Path};

use id3::{Tag, TagLike, frame::PictureType};
use metaflac::block::{Block, Picture};

const TEXT_FIELDS: &[(&str, &str)] = &[
    ("TPE1", "ARTIST"),
    ("TIT2", "TITLE"),
    ("TALB", "ALBUM"),
    ("TDRC", "DATE"),
    ("TRCK", "TRACKNUMBER"),
    ("TPOS", "DISCNUMBER"),
    ("TPE2", "ALBUMARTIST"),
    ("TCOM", "COMPOSER"),
    ("TCOP", "COPYRIGHT"),
];
const MAX_BLOCK_SIZE: usize = 0x00ff_ffff;

pub(crate) fn copy(source: &Path, destination: &Path) -> io::Result<Option<String>> {
    let v2 = Tag::read_from_path(source);
    let v1 = id3::v1::Tag::read_from_path(source).ok();
    let mut fields = BTreeMap::new();
    let fallback = match &v2 {
        Ok(tag) => {
            add_id3v2(tag, &mut fields);
            false
        }
        Err(error) => !matches!(
            error.kind,
            id3::ErrorKind::NoTag | id3::ErrorKind::UnsupportedFeature
        ),
    };
    if let Some(legacy) = v1 {
        let genre = legacy.genre().unwrap_or_default().to_owned();
        let track = legacy
            .track
            .map(|track| track.to_string())
            .unwrap_or_default();
        for (key, value) in [
            ("TITLE", legacy.title),
            ("ARTIST", legacy.artist),
            ("ALBUM", legacy.album),
            ("DATE", legacy.year),
            (
                "COMMENT",
                if fallback {
                    legacy.comment
                } else {
                    String::new()
                },
            ),
            ("TRACKNUMBER", if fallback { String::new() } else { track }),
            ("GENRE", if fallback { String::new() } else { genre }),
        ] {
            let value = value.trim();
            if !value.is_empty() {
                fields.entry(key).or_insert_with(|| value.to_owned());
            }
        }
    } else if let Err(error) = &v2 {
        return Ok(Some(format!(
            "metadata copy skipped for {}: {error}",
            source.display()
        )));
    }
    let picture = v2.as_ref().ok().and_then(chosen_picture);
    if fields.is_empty() && picture.is_none() {
        return Ok(None);
    }
    // Only the freshly encoded staging file is parsed and modified here.
    let mut flac = metaflac::Tag::read_from_path(destination).map_err(io::Error::other)?;
    for (key, value) in fields {
        flac.set_vorbis(key, vec![value]);
    }
    if let Some(comments) = flac.vorbis_comments() {
        let size = comments
            .comments
            .iter()
            .flat_map(|(key, values)| values.iter().map(move |value| key.len() + value.len() + 5))
            .sum::<usize>()
            + 8
            + comments.vendor_string.len();
        check_block_size(size, "Vorbis comments")?;
    }
    if let Some(picture) = picture {
        let mut bytes = Picture {
            mime_type: picture.mime_type.clone(),
            description: picture.description.clone(),
            data: picture.data.clone(),
            ..Picture::new()
        }
        .to_bytes();
        check_block_size(bytes.len(), "cover")?;
        // The original APIC type can be outside metaflac's picture enum.
        bytes[..4].copy_from_slice(&u32::from(u8::from(picture.picture_type)).to_be_bytes());
        flac.push_block(Block::Unknown((6, bytes)));
    }
    flac.write_to_path(destination).map_err(io::Error::other)?;
    Ok(None)
}

fn check_block_size(size: usize, label: &str) -> io::Result<()> {
    if size > MAX_BLOCK_SIZE {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            format!("{label} exceeds the FLAC metadata block limit"),
        ));
    }
    Ok(())
}

fn chosen_picture(tag: &Tag) -> Option<&id3::frame::Picture> {
    let populated = || tag.pictures().filter(|picture| !picture.data.is_empty());
    populated()
        .find(|picture| picture.picture_type == PictureType::CoverFront)
        .or_else(|| populated().next())
}

fn add_id3v2(tag: &Tag, fields: &mut BTreeMap<&'static str, String>) {
    for &(id, name) in TEXT_FIELDS {
        if let Some(text) = tag.get(id).and_then(|frame| frame.content().text())
            && !text.is_empty()
        {
            let value = if id == "TDRC" {
                text.replace('T', " ").replace('\0', ",")
            } else {
                text.to_owned()
            };
            fields.insert(name, value);
        }
    }
    let genres = tag.genres_parsed();
    if !genres.is_empty() {
        fields.insert("GENRE", genres.join("\0"));
    }
    if !fields.contains_key("DATE")
        && let Some(year) = tag.get("TYER").and_then(|frame| frame.content().text())
        && !year.is_empty()
    {
        let day_month = tag.get("TDAT").and_then(|frame| frame.content().text());
        let mut date = year.to_owned();
        if let Some(day_month) = day_month
            .filter(|text| text.len() == 4 && text.bytes().all(|byte| byte.is_ascii_digit()))
        {
            date.push_str(&format!("-{}-{}", &day_month[2..], &day_month[..2]));
            if let Some(time) = tag
                .get("TIME")
                .and_then(|frame| frame.content().text())
                .filter(|text| text.len() == 4 && text.bytes().all(|byte| byte.is_ascii_digit()))
            {
                date.push_str(&format!(" {}:{}:00", &time[..2], &time[2..]));
            }
        }
        fields.insert("DATE", date);
    }
}

#[cfg(test)]
#[path = "../tests/unit/metadata.rs"]
mod tests;
