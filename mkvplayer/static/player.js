/* The player. hls.js where the browser needs help, native HLS where it does
   not (Safari plays HLS directly and hls.js would be a worse path). */
(function () {
  const id = window.__MOVIE_ID;
  const v = document.getElementById("v");
  const status = document.getElementById("status");
  const src = `/hls/${id}/index.m3u8`;
  let started = false;

  const say = (t, cls) => { status.textContent = t; status.className = "status " + (cls || ""); };

  function attach() {
    if (started) return;
    started = true;
    if (v.canPlayType("application/vnd.apple.mpegurl")) {
      v.src = src;                       // Safari
    } else if (window.Hls && window.Hls.isSupported()) {
      const hls = new window.Hls({ lowLatencyMode: false });
      hls.loadSource(src);
      hls.attachMedia(v);
      hls.on(window.Hls.Events.ERROR, (_e, d) => {
        // A 404 on the playlist while packaging has barely started is
        // expected, not an error worth shouting about. Only fatal, terminal
        // failures get reported.
        if (d.fatal) say("playback error: " + d.details, "bad");
      });
    } else {
      say("this browser cannot play HLS", "bad");
    }
  }

  async function tick() {
    try {
      const r = await fetch(`/api/status/${id}`, { cache: "no-store" });
      const j = await r.json();
      if (j.state === "failed") { say("packaging failed: " + (j.error || "unknown"), "bad"); return; }
      if (j.state === "ready") {
        say("ready · whole film packaged, seek anywhere", "ok");
        attach();
        return;
      }
      const pct = j.duration_s > 0 ? Math.min(100, (j.out_time_s / j.duration_s) * 100) : 0;
      say(`packaging ${pct.toFixed(1)}% · ${Math.round(j.out_time_s / 60)} of ${Math.round(j.duration_s / 60)} min`);
      // Start playing as soon as there is a playlist to play, rather than
      // waiting for the whole film. The playlist is EVENT type until it
      // finishes, so hls.js will keep picking up new segments.
      if (j.out_time_s > 20) attach();
      setTimeout(tick, 1000);
    } catch (e) {
      setTimeout(tick, 2000);
    }
  }

  fetch(`/api/prepare/${id}`, { method: "POST" }).then(tick).catch(() => tick());
})();
