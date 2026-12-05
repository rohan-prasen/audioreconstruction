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
        let genre = genre_name(legacy.genre_id).unwrap_or_default();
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
    if let Some(values) = tag
        .get("TCON")
        .and_then(|frame| frame.content().text_values())
    {
        let genres = values.flat_map(parse_genres).collect::<Vec<_>>();
        if !genres.is_empty() {
            fields.insert("GENRE", genres.join("\0"));
        }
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

fn parse_genres(value: &str) -> Vec<String> {
    fn reference(code: &str) -> Option<String> {
        match code {
            "CR" => Some("Cover".into()),
            "RX" => Some("Remix".into()),
            code if !code.is_empty() && code.bytes().all(|byte| byte.is_ascii_digit()) => Some(
                code.parse()
                    .ok()
                    .and_then(genre_name)
                    .unwrap_or_else(|| "Unknown".into()),
            ),
            _ => None,
        }
    }

    if value == "CR"
        || value == "RX"
        || (value.bytes().all(|byte| byte.is_ascii_digit()) && value.parse::<u8>().is_ok())
    {
        return reference(value).into_iter().collect();
    }
    let mut remainder = value;
    let mut genres = Vec::new();
    while let Some((code, rest)) = remainder
        .strip_prefix('(')
        .and_then(|text| text.split_once(')'))
        && let Some(genre) = reference(code)
    {
        genres.push(genre);
        remainder = rest;
    }
    let name = if remainder.starts_with("((") {
        &remainder[1..]
    } else {
        remainder
    };
    if !name.is_empty() && !genres.iter().any(|genre| genre == name) {
        genres.push(name.to_owned());
    }
    genres
}

fn genre_name(index: u8) -> Option<String> {
    // The reference recognizes Winamp's extended indices and updated spellings.
    const EXTENDED: [&str; 44] = [
        "Abstract",
        "Art Rock",
        "Baroque",
        "Bhangra",
        "Big Beat",
        "Breakbeat",
        "Chillout",
        "Downtempo",
        "Dub",
        "EBM",
        "Eclectic",
        "Electro",
        "Electroclash",
        "Emo",
        "Experimental",
        "Garage",
        "Global",
        "IDM",
        "Illbient",
        "Industro-Goth",
        "Jam Band",
        "Krautrock",
        "Leftfield",
        "Lounge",
        "Math Rock",
        "New Romantic",
        "Nu-Breakz",
        "Post-Punk",
        "Post-Rock",
        "Psytrance",
        "Shoegaze",
        "Space Rock",
        "Trop Rock",
        "World Music",
        "Neoclassical",
        "Audiobook",
        "Audio Theatre",
        "Neue Deutsche Welle",
        "Podcast",
        "Indie Rock",
        "G-Funk",
        "Dubstep",
        "Garage Rock",
        "Psybient",
    ];
    let label = match index {
        40 => Some("Alt. Rock"),
        59 => Some("Gangsta Rap"),
        64 => Some("Native American"),
        67 => Some("Psychedelic"),
        84 => Some("Fast-Fusion"),
        85 => Some("Bebop"),
        118 => Some("Rhythmic Soul"),
        123 => Some("A Cappella"),
        133 => Some("Afro-Punk"),
        136 => Some("Christian Gangsta Rap"),
        140 => Some("Contemporary Christian"),
        147 => Some("Synthpop"),
        148.. => EXTENDED.get(usize::from(index - 148)).copied(),
        _ => {
            return id3::v1::Tag {
                genre_id: index,
                ..Default::default()
            }
            .genre()
            .map(str::to_owned);
        }
    };
    label.map(str::to_owned)
}

#[cfg(test)]
#[path = "../tests/unit/metadata.rs"]
mod tests;
