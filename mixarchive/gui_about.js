// The About panel, the same in every design: what's installed, where its data lives, updates,
// who made mixarchive, what it's built on, and links. Every design has a design picker in its
// header; the About button goes in front of it, and the panel takes the page's own colours
// (each design names them a little differently, hence the fallbacks).
(() => {
  const token = new URLSearchParams(location.search).get("t") || "";
  async function api(path, body) {
    const r = await fetch(path, body === undefined ? { headers: { "X-Token": token } }
      : { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const link = (text, url) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>`;

  const REPO = "https://github.com/wolfybird/mixarchive";
  const MADE_BY = [
    ["Robert Frank", "rfrank", "https://github.com/wolfybird", "made mixarchive"],
    ["David Murray", "22halo", "https://github.com/22halo", "macOS support, the GUI layouts and live progress"],
  ];
  const BUILT_ON = [
    ["yt-dlp", "https://github.com/yt-dlp/yt-dlp", "every download and every channel and playlist listing"],
    ["FFmpeg", "https://ffmpeg.org", "decoding, cutting, loudness and encoding"],
    ["pyrekordbox", "https://github.com/dylanljones/pyrekordbox", "rekordbox's database"],
    ["Deno", "https://deno.com", "with yt-dlp's EJS, YouTube's JavaScript challenges"],
    ["mutagen", "https://github.com/quodlibet/mutagen", "tags"],
    ["Pillow", "https://python-pillow.org", "cover art"],
    ["NumPy", "https://numpy.org", "the silence scan and matching copies by ear"],
    ["pywebview", "https://pywebview.flowrl.com", "this window"],
    ["rekfix", "https://github.com/wolfybird/rekfix", "the sticks' databases"],
    ["bgutil-ytdlp-pot-provider", "https://github.com/Brainicism/bgutil-ytdlp-pot-provider", "PO tokens"],
    ["the Internet Archive", "https://archive.org", "the Winamp and WMP skins, each its artist's work (the default is johnnyg0's)"],
    ["Modland", "https://ftp.modland.com", "and libopenmpt, for the MOD renders"],
  ];
  const LINKS = [["GitHub", REPO], ["Walkthrough video", "https://youtu.be/FwVTzx84aK8"],
    ["Report a problem", REPO + "/issues/new"], ["Releases", REPO + "/releases"],
    ["PyPI", "https://pypi.org/project/mixarchive/"], ["Ko-fi", "https://ko-fi.com/rfrank"],
    ["Buy Me a Coffee", "https://buymeacoffee.com/wolfybird"], ["Licence: GPL-3.0", REPO + "/blob/main/LICENSE"]];
  const INSTALL = { clone: "a clone of the repository", pip: "pip", pipx: "pipx", app: "the standalone app" };
  const NAME = () => (window.MXBRAND ? MXBRAND.html("name") : "mixarchive");     // the name as a picture (brand.js)

  const css = document.createElement("style");
  css.textContent = `
.mxa-btn { font: inherit; font-size: .9em; color: inherit; background: none; cursor: pointer; margin: 0 8px 0 0;
  border: var(--bw, 1px) solid currentColor; border-radius: var(--radius-ctl, var(--r, 6px)); padding: 1px 9px; opacity: .85; }
.mxa-btn:hover { opacity: 1; }
.mxa-dot { display: none; width: 7px; height: 7px; border-radius: 50%; margin-left: 5px; vertical-align: middle;
  background: var(--accent, var(--hl, #2f5fd0)); }
.mxa-btn.has-news .mxa-dot { display: inline-block; }
.mxa-btn.has-warning .mxa-dot { display: inline-block; background: var(--warn, #c80); }
dialog.mxa { width: min(660px, 92vw); max-height: 88vh; overflow: auto; padding: 0; color: var(--ink, #111);
  text-transform: none; letter-spacing: normal; text-align: left;
  background: var(--panel, var(--bg, #fff)); border: var(--bw, 1px) solid var(--line, var(--rule, #8888));
  border-radius: var(--radius, var(--r, 10px)); font: inherit; box-shadow: 0 16px 48px #0007; }
dialog.mxa::backdrop { background: #0008; }
.mxa .mxa-head, .mxa .mxa-sec { padding: 14px 20px; border-bottom: var(--bw, 1px) solid var(--line, var(--rule, #8884));
  background: none; }
.mxa .mxa-head { display: flex; align-items: baseline; gap: 10px; }
.mxa .mxa-title { margin: 0; font-size: 1.3em; font-weight: 700; }
.mxa .mxa-label { margin: 0 0 8px; font-size: .78em; font-weight: 600; letter-spacing: .08em; text-transform: uppercase;
  color: var(--muted, #777); }
.mxa .mxa-grow { flex: 1; } .mxa .mxa-muted { color: var(--muted, #777); } .mxa .mxa-small { font-size: .88em; }
.mxa a { color: var(--accent, var(--hl, inherit)); }
.mxa dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; margin: 0; }
.mxa dt { color: var(--muted, #777); } .mxa dd { margin: 0; overflow-wrap: anywhere; }
.mxa ul { margin: 0; padding-left: 18px; } .mxa li { margin: 2px 0; }
.mxa .mxa-links { display: flex; flex-wrap: wrap; gap: 6px 16px; }
.mxa .mxa-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 4px 0; }
.mxa button { font: inherit; color: inherit; background: none; cursor: pointer; padding: 3px 10px; width: auto;
  height: auto; min-width: 0; background-image: none; box-shadow: none; text-shadow: none; text-transform: none;
  border: var(--bw, 1px) solid var(--line, var(--rule, currentColor)); border-radius: var(--radius-ctl, var(--r, 6px)); }
.mxa button.mxa-go { background: var(--accent, var(--hl, #2f5fd0)); color: var(--accent-ink, #fff); border-color: transparent; }
.mxa .mxa-warn { color: var(--warn, #b60); } .mxa .mxa-good { color: var(--good, #1a7a45); }
.mxa .mxa-msg { min-height: 1.2em; }
.mxa input[type=checkbox] { flex: none; width: auto; min-width: 0; height: auto; margin: 0 6px 0 0; vertical-align: middle; }`;
  document.head.append(css);

  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "mxa-btn"; btn.innerHTML = 'About<span class="mxa-dot" aria-hidden="true"></span>';
  const dlg = document.createElement("dialog");
  dlg.className = "mxa"; dlg.setAttribute("aria-label", "About mixarchive");
  function place() {
    document.body.append(dlg);
    const picker = document.querySelector("select.design");
    if (picker) (picker.closest("label") || picker).before(btn);
    else { btn.style.cssText = "position:fixed;right:12px;bottom:12px;z-index:50"; document.body.append(btn); }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", place); else place();

  let info = null;
  function versionLine(name, v, canUpdate, how, key) {
    const now = v.current ? esc(v.current) : '<span class="mxa-warn">not found</span>';
    let state = v.latest ? (v.newer ? `<span class="mxa-warn">${esc(v.latest)} is out</span>` : '<span class="mxa-good">the newest</span>')
      : '<span class="mxa-muted">newest not known yet</span>';
    let action = "";
    if (v.newer && canUpdate) action = `<button type="button" class="mxa-go" data-upgrade="${key}">Update ${esc(name)}</button>`;
    else if (v.newer && how) action = `<span class="mxa-small mxa-muted">${esc(how)}</span>`;
    return `<div class="mxa-row"><b>${esc(name)}</b> ${now} · ${state} ${action}</div>`;
  }
  function render() {
    const a = info, u = a.updates;
    const checked = u.checked ? new Date(u.checked * 1000).toLocaleString() : "never";
    const empty = a.collections === 0;
    dlg.innerHTML = `
<div class="mxa-head"><div class="mxa-title" role="heading" aria-level="2">${NAME()}</div><span class="mxa-muted">${esc(a.version)}</span>
  <span class="mxa-grow"></span><button type="button" data-close aria-label="Close">Close</button></div>
<div class="mxa-sec"><div class="mxa-label">Updates</div>
  ${versionLine("mixarchive", u.mixarchive, a.can_update.mixarchive, a.how.mixarchive, "mixarchive")}
  ${versionLine("yt-dlp", u.ytdlp, a.can_update.ytdlp, a.how.ytdlp, "ytdlp")}
  <div class="mxa-row mxa-small mxa-muted">Last checked: ${esc(checked)}${u.error ? ` · <span class="mxa-warn">${esc(u.error)}</span>` : ""}</div>
  <div class="mxa-row"><button type="button" data-check>Check for updates</button>
    <label class="mxa-small"><input type="checkbox" data-daily ${u.enabled ? "checked" : ""}> check once a day (asks PyPI, nothing else)</label></div>
  <div class="mxa-msg mxa-small" data-msg></div></div>
<div class="mxa-sec"><div class="mxa-label">This copy</div><dl>
  <dt>Installed as</dt><dd>${esc(INSTALL[a.install] || a.install)} · Python ${esc(a.python)}</dd>
  <dt>Data folder</dt><dd>${esc(a.data_folder)} <span class="mxa-muted mxa-small">(${esc(a.data_folder_from)})</span></dd>
  <dt>Collections</dt><dd>${empty ? `<span class="mxa-warn">none in this data folder.</span> <span class="mxa-small">If you have
    collections, another copy of mixarchive with its own data folder may be running: set MIXARCHIVE_HOME to the
    folder that has your library.json, or open the copy you used before.</span>` : esc(a.collections)}</dd>
  ${a.library_root ? `<dt>New collections go to</dt><dd>${esc(a.library_root)}</dd>` : ""}</dl>
  <div class="mxa-row" style="margin-top:10px"><button type="button" data-places-open>Where things live</button>
    <span class="mxa-small mxa-muted">a map of your drives, collections, rekordbox and backups</span></div></div>
<div class="mxa-sec"><div class="mxa-label">Made by</div><ul>${MADE_BY.map(([n, h, url, what]) =>
    `<li><b>${esc(n)}</b> (${link(h, url)}): ${esc(what)}</li>`).join("")}</ul></div>
<div class="mxa-sec"><div class="mxa-label">Built on</div><ul class="mxa-small">${BUILT_ON.map(([n, url, what]) => `<li>${link(n, url)}: ${esc(what)}</li>`).join("")}</ul>
  <p class="mxa-small" style="margin:8px 0 0">Logo fonts: Cyberwave 2000 by HipFonts · Zen Dots by Yoshimichi Ohira.</p>
  <p class="mxa-small mxa-muted" style="margin:8px 0 0">Thank you to everyone who works on them.</p></div>
<div class="mxa-sec"><div class="mxa-label">Links</div><div class="mxa-links">${LINKS.map(([t, url]) => link(t, url)).join("")}</div>
  <p class="mxa-small mxa-muted" style="margin:10px 0 0">Questions, ideas or something broken: ${link("report a problem on GitHub", REPO + "/issues/new")}.</p></div>`;
  }
  function badge() {
    const u = info.updates;
    const news = u.mixarchive.newer || u.ytdlp.newer;
    btn.classList.toggle("has-news", news);
    btn.classList.toggle("has-warning", !news && info.collections === 0);
    btn.title = news ? "An update is available" : info.collections === 0 ? "No collections in this data folder" : "About mixarchive";
  }
  async function load() {
    info = await api("/api/about");
    badge();
    return info;
  }
  function withPlaces(fn) {      // the map's script, loaded the first time it's asked for
    if (window.mxPlaces) return fn(window.mxPlaces);
    const s = document.createElement("script");
    s.src = "/places.js" + location.search;
    s.onload = () => window.mxPlaces && fn(window.mxPlaces);
    document.head.append(s);
  }
  const say = (text, cls) => { const m = dlg.querySelector("[data-msg]"); if (m) { m.className = "mxa-msg mxa-small " + (cls ? "mxa-" + cls : ""); m.textContent = text; } };

  btn.addEventListener("click", async () => {
    try { await load(); render(); }
    catch (e) {         // the server stopped, say: the panel says so instead of staying shut
      dlg.innerHTML = `<div class="mxa-head"><div class="mxa-title">${NAME()}</div><span class="mxa-grow"></span><button type="button" data-close>Close</button></div>
<div class="mxa-sec mxa-warn">Couldn't load this panel: ${esc(e.message)}</div>`;
    }
    dlg.showModal();
  });
  dlg.addEventListener("click", async e => {
    const t = e.target;
    if (t === dlg || t.closest("[data-close]")) return dlg.close();      // the backdrop, or Close
    if (t.closest("[data-places-open]")) { dlg.close(); return withPlaces(p => p.open()); }
    if (t.closest("[data-check]")) {
      say("Asking PyPI…");
      try { info = await api("/api/updates/check", {}); badge(); render(); say(info.updates.error ? "" : "Checked just now.", "good"); }
      catch (err) { say(err.message, "warn"); }
    }
    const up = t.closest("[data-upgrade]");
    if (up) {
      const args = up.dataset.upgrade === "ytdlp" ? ["upgrade", "--ytdlp"] : ["upgrade"];
      try {
        await api("/api/run", { args });
        say("Updating: the output follows in the console…", "good");
        setTimeout(() => location.reload(), 700);      // every design shows a running command on load
      } catch (err) { say(err.message, "warn"); }      // e.g. another command still running
    }
  });
  dlg.addEventListener("change", async e => {
    if (!e.target.matches("[data-daily]")) return;
    try { info = await api("/api/updates/daily", { on: e.target.checked }); badge(); }
    catch (err) { say(err.message, "warn"); e.target.checked = !e.target.checked; }
  });

  // the dot on the button: now, and again once the background daily check has had time to answer
  load().catch(() => {});
  setTimeout(() => load().catch(() => {}), 20000);
})();
