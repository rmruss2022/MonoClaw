# mkvplayer

A browser MKV player. Leptos (SSR) + Axum + ffmpeg.

    MKV_ROOTS="$HOME/Movies:$HOME/Downloads" cargo run --release
    open http://127.0.0.1:8788

## Why this is not just a `<video src="x.mkv">`

No browser plays Matroska. Not Chrome, not Safari, not Firefox — `.mkv` is a
container they will not demux. So the file has to be repackaged first.

The whole design turns on keeping **repackage** and **re-encode** apart,
because they differ by two orders of magnitude in cost:

| stream | state | action | cost |
|---|---|---|---|
| H.264 video | already legal in HLS | **copy** | ~free, lossless |
| DTS 5.1 audio | playable in no browser | **re-encode to AAC** | real, but small |

Measured on a 2.5 GB, 101-minute 1080p film: **packaged in ~50 seconds**,
about 120× realtime. Letting ffmpeg pick defaults would have re-encoded the
video too — an hour of CPU and a visibly worse picture, for nothing.

Each card in the library says what it will do before you click, so the cost
is visible rather than mysterious.

## How it streams

`-c:v copy -c:a aac -f hls -hls_playlist_type event`

`event`, not `vod`: the playlist is readable while it is still growing, so
playback starts seconds in instead of after the whole film is packaged. On
completion it is rewritten to `vod` with an `ENDLIST` so seeking to the end
works. A `done` marker means a reload never re-packages a film twice.

Progress comes from ffmpeg's `-progress pipe:1` (`out_time_us`), which is why
the UI can show "packaging 58.5%" rather than a spinner that means nothing.

## Layout

- `src/media.rs` — probing, the copy-vs-encode decision, ffmpeg argv (unit tested)
- `src/main.rs` — Leptos views, Axum routes, job supervision
- `static/player.js` — hls.js, or native HLS on Safari where hls.js would be worse

Leptos runs SSR-only on purpose. Media Source Extensions is a browser API;
wrapping it in WASM would add a compile target and a marshalling layer to
code whose entire job is to call four DOM methods. The Rust does the work
that is actually hard.

## Known limits

- Subtitle tracks are probed but not yet extracted to WebVTT.
- Multi-audio-track selection is probed but not yet exposed.
- The cache is never evicted; an HLS copy is roughly the size of the source.
