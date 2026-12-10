//! Probing MKV files and packaging them into something a browser will accept.
//!
//! THE WHOLE PROBLEM IN ONE PARAGRAPH. No browser plays Matroska. Not Chrome,
//! not Safari, not Firefox - `.mkv` is a container they will not demux, so the
//! file has to be repackaged before a `<video>` element will touch it. But
//! "repackage" and "re-encode" are completely different costs, and the whole
//! design here turns on keeping them apart.
//!
//! The sample on this machine is H.264 video + DTS 5.1 audio:
//!   - H.264 is already legal inside MP4/HLS, so the video is COPIED. No
//!     decode, no encode, no quality loss, and it runs at hundreds of times
//!     real time because it is essentially a file copy with new framing.
//!   - DTS is legal in no browser at all, so the audio MUST be re-encoded,
//!     and that is the only expensive part. Re-encoding the VIDEO too - which
//!     is what you get if you let ffmpeg pick defaults - would turn a
//!     two-minute job into an hour-long one and visibly degrade the picture
//!     for no reason whatsoever.
//!
//! So: `-c:v copy -c:a aac`. That single line is the difference between a
//! player that works and a player that technically works.

use std::path::{Path, PathBuf};
use std::process::Stdio;

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Track {
    pub index: u32,
    pub kind: String,
    pub codec: String,
    pub language: Option<String>,
    pub title: Option<String>,
    pub channels: Option<u32>,
    /// True when a browser could play this stream as-is. Drives whether we
    /// copy or re-encode, and is shown in the UI so the cost is visible
    /// rather than mysterious.
    pub browser_ready: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Movie {
    pub id: String,
    pub title: String,
    pub path: String,
    pub bytes: u64,
    pub duration_s: f64,
    pub width: Option<u32>,
    pub height: Option<u32>,
    pub video_codec: Option<String>,
    pub audio_codec: Option<String>,
    pub tracks: Vec<Track>,
    /// What we will actually have to do to play it, decided once at scan time
    /// so the UI can say "remux" or "transcode audio" before you click.
    pub plan: String,
}

/// Decode %XX escapes in a display name. Deliberately tiny and
/// display-only: this must never touch a path used to open a file.
pub fn percent_decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' && i + 2 < b.len() {
            if let Ok(v) = u8::from_str_radix(&s[i + 1..i + 3], 16) {
                out.push(v);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).to_string()
}

/// Stable id from the absolute path. A hash rather than an index because the
/// library is rescanned on every boot: an index would silently repoint a
/// bookmarked URL at a different film the moment a file is added.
pub fn id_for(path: &Path) -> String {
    let mut h = Sha256::new();
    h.update(path.to_string_lossy().as_bytes());
    format!("{:x}", h.finalize())[..16].to_string()
}

/// Codecs a browser can play inside fMP4/HLS without re-encoding.
fn video_ok(codec: &str) -> bool {
    matches!(codec, "h264" | "hevc" | "av1" | "vp9")
}
fn audio_ok(codec: &str) -> bool {
    matches!(codec, "aac" | "mp3" | "opus" | "flac")
}

pub async fn probe(path: &Path) -> Option<Movie> {
    let out = tokio::process::Command::new("ffprobe")
        .args([
            "-v", "error",
            "-show_entries",
            "stream=index,codec_type,codec_name,channels,width,height:stream_tags=language,title",
            "-show_entries", "format=duration,size",
            "-of", "json",
        ])
        .arg(path)
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .output()
        .await
        .ok()?;
    if !out.status.success() {
        return None;
    }
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).ok()?;

    let mut tracks = Vec::new();
    let (mut w, mut h, mut vcodec, mut acodec) = (None, None, None, None);

    for s in v["streams"].as_array()?.iter() {
        let kind = s["codec_type"].as_str().unwrap_or("").to_string();
        let codec = s["codec_name"].as_str().unwrap_or("?").to_string();
        let tags = &s["tags"];
        let ready = match kind.as_str() {
            "video" => video_ok(&codec),
            "audio" => audio_ok(&codec),
            // Subtitles get converted to WebVTT on extraction, so "ready" is
            // not a meaningful question for them.
            _ => true,
        };
        if kind == "video" && vcodec.is_none() {
            w = s["width"].as_u64().map(|x| x as u32);
            h = s["height"].as_u64().map(|x| x as u32);
            vcodec = Some(codec.clone());
        }
        if kind == "audio" && acodec.is_none() {
            acodec = Some(codec.clone());
        }
        tracks.push(Track {
            index: s["index"].as_u64().unwrap_or(0) as u32,
            kind,
            codec,
            language: tags["language"].as_str().map(|x| x.to_string()),
            title: tags["title"].as_str().map(|x| x.to_string()),
            channels: s["channels"].as_u64().map(|x| x as u32),
            browser_ready: ready,
        });
    }

    let v_ok = vcodec.as_deref().map(video_ok).unwrap_or(false);
    let a_ok = acodec.as_deref().map(audio_ok).unwrap_or(false);
    let plan = match (v_ok, a_ok) {
        (true, true) => "remux only - no re-encoding".to_string(),
        (true, false) => format!(
            "copy video, re-encode {} audio to AAC",
            acodec.clone().unwrap_or_default()
        ),
        (false, true) => format!(
            "re-encode {} video (slow)",
            vcodec.clone().unwrap_or_default()
        ),
        (false, false) => "re-encode both (slow)".to_string(),
    };

    Some(Movie {
        id: id_for(path),
        // Filenames that came off the web arrive percent-encoded, so a title
        // renders as "Calmer isn%27t the same as changed". Decode for display
        // only - the PATH must stay exactly as it is on disk or ffmpeg will
        // not find the file.
        title: percent_decode(
            &path.file_stem().map(|s| s.to_string_lossy().to_string())
                .unwrap_or_else(|| "untitled".into()),
        ),
        path: path.to_string_lossy().to_string(),
        bytes: v["format"]["size"]
            .as_str()
            .and_then(|s| s.parse().ok())
            .unwrap_or(0),
        duration_s: v["format"]["duration"]
            .as_str()
            .and_then(|s| s.parse().ok())
            .unwrap_or(0.0),
        width: w,
        height: h,
        video_codec: vcodec,
        audio_codec: acodec,
        tracks,
        plan,
    })
}

/// Walk a directory for playable containers.
///
/// MKV is the point, but refusing to list an MP4 sitting beside it would be
/// a player that is pedantic rather than useful.
pub fn find_videos(root: &Path, max_depth: usize) -> Vec<PathBuf> {
    fn walk(dir: &Path, depth: usize, max: usize, out: &mut Vec<PathBuf>) {
        if depth > max {
            return;
        }
        let Ok(rd) = std::fs::read_dir(dir) else { return };
        for e in rd.flatten() {
            let p = e.path();
            if p.is_dir() {
                walk(&p, depth + 1, max, out);
            } else if let Some(ext) = p.extension().and_then(|x| x.to_str()) {
                let ext = ext.to_ascii_lowercase();
                if matches!(ext.as_str(), "mkv" | "mp4" | "webm" | "mov" | "m4v" | "avi") {
                    out.push(p);
                }
            }
        }
    }
    let mut out = Vec::new();
    walk(root, 0, max_depth, &mut out);
    out.sort();
    out
}

/// Build the ffmpeg argument list for HLS packaging.
///
/// Separated from the spawn so it can be asserted in a test. The copy-vs-encode
/// decision is the single most consequential line in this program and it should
/// not only be verifiable by watching a film.
pub fn hls_args(src: &Path, out_dir: &Path, v_copy: bool, a_copy: bool) -> Vec<String> {
    let mut a: Vec<String> = vec![
        "-nostdin".into(),
        "-hide_banner".into(),
        "-loglevel".into(),
        "error".into(),
        "-progress".into(),
        "pipe:1".into(),
        "-i".into(),
        src.to_string_lossy().to_string(),
        "-map".into(),
        "0:v:0".into(),
        "-map".into(),
        "0:a:0".into(),
    ];
    a.push("-c:v".into());
    a.push(if v_copy { "copy".into() } else { "libx264".into() });
    if !v_copy {
        a.extend(["-preset".into(), "veryfast".into(), "-crf".into(), "20".into()]);
    }
    a.push("-c:a".into());
    if a_copy {
        a.push("copy".into());
    } else {
        // Stereo on purpose. A 5.1 AAC track plays in Safari and silently
        // drops to the wrong channels on plenty of laptop setups; downmixing
        // once here is more predictable than debugging someone's centre
        // channel later.
        a.extend([
            "aac".into(),
            "-ac".into(),
            "2".into(),
            "-b:a".into(),
            "192k".into(),
        ]);
    }
    a.extend([
        "-f".into(),
        "hls".into(),
        "-hls_time".into(),
        "6".into(),
        // event, not vod: the playlist is readable while it is still growing,
        // so playback can start seconds in rather than after the whole film is
        // packaged. It is rewritten to vod on completion so seeking to the end
        // works.
        "-hls_playlist_type".into(),
        "event".into(),
        "-hls_segment_filename".into(),
        out_dir.join("seg%05d.ts").to_string_lossy().to_string(),
        out_dir.join("index.m3u8").to_string_lossy().to_string(),
    ]);
    a
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn h264_plus_dts_copies_video_and_encodes_only_audio() {
        let a = hls_args(Path::new("/x.mkv"), Path::new("/out"), true, false);
        let joined = a.join(" ");
        assert!(joined.contains("-c:v copy"), "video must be copied, not re-encoded");
        assert!(joined.contains("-c:a aac"), "DTS must become AAC");
        assert!(!joined.contains("libx264"), "nothing should re-encode the video");
    }

    #[test]
    fn already_browser_ready_copies_both() {
        let a = hls_args(Path::new("/x.mp4"), Path::new("/out"), true, true);
        let joined = a.join(" ");
        assert!(joined.contains("-c:v copy") && joined.contains("-c:a copy"));
    }

    #[test]
    fn codec_tables_match_what_browsers_actually_play() {
        assert!(video_ok("h264") && video_ok("hevc"));
        assert!(!video_ok("mpeg2video"), "mpeg2 is not playable in a browser");
        assert!(audio_ok("aac") && !audio_ok("dts"), "DTS must never be marked ready");
        assert!(!audio_ok("ac3"), "AC3 is not playable in a browser either");
    }

    #[test]
    fn percent_escapes_are_decoded_for_display_only() {
        assert_eq!(percent_decode("Calmer isn%27t"), "Calmer isn't");
        assert_eq!(percent_decode("plain name"), "plain name");
        // A stray % must not panic or eat the rest of the string.
        assert_eq!(percent_decode("100% done"), "100% done");
    }

    #[test]
    fn ids_are_stable_and_path_derived() {
        let a = id_for(Path::new("/movies/a.mkv"));
        assert_eq!(a, id_for(Path::new("/movies/a.mkv")), "id must be stable across scans");
        assert_ne!(a, id_for(Path::new("/movies/b.mkv")));
    }
}
