//! mkvplayer - a browser MKV player, in Leptos + Axum.
//!
//! Point it at a directory, open the page, press play. The server probes each
//! file, decides the cheapest legal way to make it playable, packages it to
//! HLS on demand, and streams it.
//!
//! Leptos is used in SSR mode and renders the shell and the library. The
//! player itself is driven by hls.js, deliberately: Media Source Extensions is
//! a browser API, and wrapping it in WASM would add a compile target and a
//! marshalling layer to code whose entire job is to call four DOM methods.
//! The Rust is where the actual work is - probing, the copy-versus-encode
//! decision, process supervision and byte serving.

mod media;

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::Arc;

use axum::{
    extract::{Path as AxPath, State},
    http::{header, StatusCode},
    response::{Html, IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use leptos::prelude::*;
use serde::Serialize;
use tokio::io::AsyncBufReadExt;
use tokio::sync::RwLock;

use media::{find_videos, hls_args, probe, Movie};

#[derive(Clone, Serialize, Default)]
struct Job {
    state: String, // idle | packaging | ready | failed
    /// Seconds of the film packaged so far - the only honest progress signal
    /// available, since ffmpeg reports output time, not percentage.
    out_time_s: f64,
    duration_s: f64,
    error: Option<String>,
}

struct App {
    library: RwLock<Vec<Movie>>,
    jobs: RwLock<HashMap<String, Job>>,
    cache: PathBuf,
}

type Shared = Arc<App>;

// ---------------------------------------------------------------- UI (Leptos)

#[component]
fn Library(movies: Vec<Movie>) -> impl IntoView {
    let count = movies.len();
    view! {
        <div class="wrap">
            <header>
                <h1>"mkvplayer"</h1>
                <span class="sub">
                    {format!("{count} file{}", if count == 1 { "" } else { "s" })}
                    " · no browser plays Matroska, so each one is repackaged on demand"
                </span>
            </header>
            <ul class="grid">
                {movies.into_iter().map(|m| {
                    // "0 min · 0.0 GB" is the same lie as a blank macro field
                    // rendering as zero grams: ffprobe not reporting a
                    // duration and a file genuinely being zero seconds long
                    // are different facts, and only one of them is possible.
                    // Scale the unit to the value. Fixed "min" and "GB" turned
                    // a 20-second clip into "0 min" and a 40 MB file into
                    // "0.0 GB" - not false exactly, but it reads as missing
                    // data and sent me looking for a bug that was not there.
                    let dur = if m.duration_s <= 0.0 {
                        "duration unknown".to_string()
                    } else if m.duration_s < 60.0 {
                        format!("{:.0} s", m.duration_s)
                    } else {
                        format!("{} min", (m.duration_s / 60.0).round() as i64)
                    };
                    let size = if m.bytes == 0 {
                        "—".to_string()
                    } else if m.bytes < 1_048_576 {
                        format!("{} KB", m.bytes / 1024)
                    } else if m.bytes < 1_073_741_824 {
                        format!("{} MB", m.bytes / 1_048_576)
                    } else {
                        format!("{:.1} GB", m.bytes as f64 / 1_073_741_824.0)
                    };
                    let dims = match (m.width, m.height) {
                        (Some(w), Some(h)) => format!("{w}×{h}"),
                        _ => "—".to_string(),
                    };
                    let href = format!("/watch/{}", m.id);
                    view! {
                        <li class="card">
                            <a href=href>
                                <b>{m.title.clone()}</b>
                                <div class="meta">
                                    {dims} " · " {dur} " · " {size}
                                </div>
                                <div class="codecs">
                                    {m.video_codec.clone().unwrap_or_default()} " + "
                                    {m.audio_codec.clone().unwrap_or_default()}
                                </div>
                                <div class="plan">{m.plan.clone()}</div>
                            </a>
                        </li>
                    }
                }).collect_view()}
            </ul>
        </div>
    }
}

#[component]
fn Watch(movie: Movie) -> impl IntoView {
    let id = movie.id.clone();
    let title = movie.title.clone();
    let plan = movie.plan.clone();
    view! {
        <div class="wrap">
            <header>
                <a class="back" href="/">"← library"</a>
                <h1>{title}</h1>
                <span class="sub">{plan}</span>
            </header>
            <video id="v" controls playsinline></video>
            <div id="status" class="status">"preparing…"</div>
            <div id="tracks" class="tracks"></div>
            <script src="https://cdn.jsdelivr.net/npm/hls.js@1.5.17/dist/hls.min.js"></script>
            <script>
                {format!("window.__MOVIE_ID = {:?};", id)}
            </script>
            <script src="/static/player.js"></script>
        </div>
    }
}

fn shell(body: String, title: &str) -> Html<String> {
    Html(format!(
        r#"<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="/static/app.css"></head>
<body>{body}</body></html>"#
    ))
}

// ------------------------------------------------------------------- handlers

async fn page_library(State(app): State<Shared>) -> impl IntoResponse {
    let movies = app.library.read().await.clone();
    let body = leptos::prelude::RenderHtml::to_html(view! { <Library movies=movies/> });
    shell(body, "mkvplayer")
}

async fn page_watch(State(app): State<Shared>, AxPath(id): AxPath<String>) -> Response {
    let Some(movie) = app.library.read().await.iter().find(|m| m.id == id).cloned() else {
        return (StatusCode::NOT_FOUND, "no such file").into_response();
    };
    let t = movie.title.clone();
    let body = leptos::prelude::RenderHtml::to_html(view! { <Watch movie=movie/> });
    shell(body, &t).into_response()
}

async fn api_library(State(app): State<Shared>) -> Json<Vec<Movie>> {
    Json(app.library.read().await.clone())
}

async fn api_status(State(app): State<Shared>, AxPath(id): AxPath<String>) -> Json<Job> {
    Json(app.jobs.read().await.get(&id).cloned().unwrap_or_default())
}

/// Start packaging, or report that it is already done.
///
/// Idempotent on purpose: the page polls this, a reload must not launch a
/// second ffmpeg writing into the same directory as the first.
async fn api_prepare(State(app): State<Shared>, AxPath(id): AxPath<String>) -> Json<Job> {
    {
        let jobs = app.jobs.read().await;
        if let Some(j) = jobs.get(&id) {
            if j.state == "packaging" || j.state == "ready" {
                return Json(j.clone());
            }
        }
    }
    let Some(movie) = app.library.read().await.iter().find(|m| m.id == id).cloned() else {
        return Json(Job { state: "failed".into(), error: Some("unknown id".into()), ..Default::default() });
    };

    let out_dir = app.cache.join(&id);
    // A finished playlist from a previous run is reusable. Packaging a 2.7 GB
    // film twice because the browser was refreshed is pure waste.
    if out_dir.join("done").exists() {
        let j = Job { state: "ready".into(), duration_s: movie.duration_s, out_time_s: movie.duration_s, error: None };
        app.jobs.write().await.insert(id.clone(), j.clone());
        return Json(j);
    }
    let _ = std::fs::create_dir_all(&out_dir);

    let v_copy = movie.video_codec.as_deref().map(|c| matches!(c, "h264" | "hevc" | "av1" | "vp9")).unwrap_or(false);
    let a_copy = movie.audio_codec.as_deref().map(|c| matches!(c, "aac" | "mp3" | "opus" | "flac")).unwrap_or(false);
    let args = hls_args(PathBuf::from(&movie.path).as_path(), &out_dir, v_copy, a_copy);

    let job = Job { state: "packaging".into(), duration_s: movie.duration_s, ..Default::default() };
    app.jobs.write().await.insert(id.clone(), job.clone());

    let app2 = app.clone();
    let id2 = id.clone();
    tokio::spawn(async move {
        let mut child = match tokio::process::Command::new("ffmpeg")
            .args(&args)
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::piped())
            .spawn()
        {
            Ok(c) => c,
            Err(e) => {
                let mut jobs = app2.jobs.write().await;
                jobs.insert(id2, Job { state: "failed".into(), error: Some(e.to_string()), ..Default::default() });
                return;
            }
        };
        // -progress writes key=value lines to stdout. Parsing out_time_us is
        // how the UI can show real progress instead of a spinner that means
        // nothing.
        if let Some(out) = child.stdout.take() {
            let mut lines = tokio::io::BufReader::new(out).lines();
            while let Ok(Some(line)) = lines.next_line().await {
                if let Some(v) = line.strip_prefix("out_time_us=") {
                    if let Ok(us) = v.trim().parse::<f64>() {
                        let mut jobs = app2.jobs.write().await;
                        if let Some(j) = jobs.get_mut(&id2) {
                            j.out_time_s = us / 1_000_000.0;
                        }
                    }
                }
            }
        }
        let status = child.wait().await;
        let ok = status.map(|s| s.success()).unwrap_or(false);
        let dir = app2.cache.join(&id2);
        let mut jobs = app2.jobs.write().await;
        if ok {
            // event -> vod, so the player knows the end exists and will seek
            // anywhere rather than treating it as a growing live stream.
            let pl = dir.join("index.m3u8");
            if let Ok(s) = std::fs::read_to_string(&pl) {
                let s = s.replace("#EXT-X-PLAYLIST-TYPE:EVENT", "#EXT-X-PLAYLIST-TYPE:VOD");
                let s = if s.contains("#EXT-X-ENDLIST") { s } else { format!("{s}\n#EXT-X-ENDLIST\n") };
                let _ = std::fs::write(&pl, s);
            }
            let _ = std::fs::write(dir.join("done"), b"1");
            if let Some(j) = jobs.get_mut(&id2) {
                j.state = "ready".into();
            }
        } else if let Some(j) = jobs.get_mut(&id2) {
            j.state = "failed".into();
            j.error = Some("ffmpeg exited non-zero - see server log".into());
        }
    });

    Json(job)
}

async fn api_rescan(State(app): State<Shared>) -> Json<usize> {
    let roots = roots_from_env();
    let movies = scan(&roots).await;
    let n = movies.len();
    *app.library.write().await = movies;
    Json(n)
}

// ----------------------------------------------------------------------- boot

fn roots_from_env() -> Vec<PathBuf> {
    std::env::var("MKV_ROOTS")
        .ok()
        .map(|s| s.split(':').filter(|x| !x.is_empty()).map(PathBuf::from).collect())
        .unwrap_or_else(|| {
            let home = std::env::var("HOME").unwrap_or_default();
            vec![
                PathBuf::from(format!("{home}/Movies")),
                PathBuf::from(format!("{home}/Downloads")),
            ]
        })
}

async fn scan(roots: &[PathBuf]) -> Vec<Movie> {
    let mut out = Vec::new();
    for r in roots {
        if !r.exists() {
            continue;
        }
        for p in find_videos(r, 4) {
            if let Some(m) = probe(&p).await {
                out.push(m);
            }
        }
    }
    out.sort_by(|a, b| a.title.to_lowercase().cmp(&b.title.to_lowercase()));
    out
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt().with_max_level(tracing::Level::INFO).init();

    let roots = roots_from_env();
    tracing::info!(?roots, "scanning");
    let movies = scan(&roots).await;
    tracing::info!(count = movies.len(), "library ready");

    let cache = std::env::var("MKV_CACHE")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::temp_dir().join("mkvplayer-cache"));
    let _ = std::fs::create_dir_all(&cache);

    let app: Shared = Arc::new(App {
        library: RwLock::new(movies),
        jobs: RwLock::new(HashMap::new()),
        cache: cache.clone(),
    });

    let router = Router::new()
        .route("/", get(page_library))
        .route("/watch/{id}", get(page_watch))
        .route("/api/library", get(api_library))
        .route("/api/prepare/{id}", post(api_prepare))
        .route("/api/status/{id}", get(api_status))
        .route("/api/rescan", post(api_rescan))
        .nest_service("/hls", tower_http::services::ServeDir::new(cache))
        .nest_service("/static", tower_http::services::ServeDir::new("static"))
        .with_state(app);

    let port: u16 = std::env::var("PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(8788);
    let addr = format!("127.0.0.1:{port}");
    let listener = tokio::net::TcpListener::bind(&addr).await.expect("bind");
    tracing::info!("mkvplayer on http://{addr}");
    axum::serve(listener, router).await.unwrap();
}

#[allow(dead_code)]
fn _unused(_: header::HeaderName) {}
