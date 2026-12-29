// Where things live: a map of mixarchive's places, the same in every design. On top, how the
// music moves (YouTube > collections > rekordbox > the players' exports, and each backup); below,
// one card per drive with its free space and everything mixarchive keeps on it, each with its
// path and an Open button. Shown at the top of the classic page's Library files tab (any
// element with data-places, drawn once it's in view) and from About's "Where things live".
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
  const gb = b => b == null ? "?" : b >= 1e12 ? (b / 1e12).toFixed(1) + " TB" : b >= 1e9 ? (b / 1e9).toFixed(1) + " GB" : Math.round(b / 1e6) + " MB";
  const num = n => Number(n || 0).toLocaleString();
  const KIND = { mixarchive: "mixarchive", library: "library", collection: "collection", rekordbox: "rekordbox",
    "rb-backups": "safety copies", backup: "backup", "stick-backup": "stick backup", snapshots: "snapshots", stick: "export" };

  const css = document.createElement("style");
  css.textContent = `
.mxp { text-transform: none; letter-spacing: normal; text-align: left; color: var(--ink, #111); }
.mxp .mxp-flow { display: flex; flex-direction: column; gap: 8px; margin: 0 0 16px; }
.mxp .mxp-chain { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.mxp .mxp-node { border: var(--bw, 1px) solid var(--line, var(--rule, #8886)); border-radius: var(--radius-ctl, var(--r, 6px));
  padding: 5px 10px; background: var(--chip, var(--panel2, transparent)); line-height: 1.25; }
.mxp .mxp-node b { display: block; } .mxp .mxp-node small { color: var(--muted, #777); }
.mxp .mxp-arrow { color: var(--muted, #777); font-size: .82em; text-align: center; padding: 0 2px; }
.mxp .mxp-arrow::after { content: "\\2192"; display: block; font-size: 1.4em; line-height: 1; color: var(--accent, var(--hl, inherit)); }
.mxp .mxp-drives { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 12px; }
.mxp .mxp-drive { border: var(--bw, 1px) solid var(--line, var(--rule, #8886)); border-radius: var(--radius, var(--r, 10px));
  padding: 12px 14px; background: var(--panel, transparent); min-width: 0; }
.mxp .mxp-drive h4 { margin: 0; font-size: 1.05em; display: flex; gap: 8px; align-items: baseline; }
.mxp .mxp-bar { height: 7px; border-radius: 4px; background: var(--line, var(--rule, #8884)); overflow: hidden; margin: 6px 0 2px; }
.mxp .mxp-bar i { display: block; height: 100%; background: var(--accent, var(--hl, #2f5fd0)); }
.mxp .mxp-bar.mxp-full i { background: var(--warn, #c80); }
.mxp .mxp-muted { color: var(--muted, #777); } .mxp .mxp-small { font-size: .86em; }
.mxp .mxp-warn { color: var(--warn, #b60); }
.mxp .mxp-place { border-top: var(--bw, 1px) solid var(--line, var(--rule, #8884)); padding: 8px 0 4px; margin-top: 8px; }
.mxp .mxp-place:first-of-type { margin-top: 10px; }
.mxp .mxp-tag { font-size: .72em; text-transform: uppercase; letter-spacing: .06em; color: var(--muted, #777); }
.mxp .mxp-path { font-family: var(--mono, ui-monospace, Consolas, monospace); font-size: .8em; overflow-wrap: anywhere;
  user-select: all; color: var(--muted, #777); }
.mxp .mxp-row { display: flex; align-items: baseline; gap: 8px; } .mxp .mxp-grow { flex: 1; min-width: 0; }
.mxp button { font: inherit; font-size: .8em; color: inherit; background: none; cursor: pointer; padding: 1px 8px; width: auto;
  height: auto; min-width: 0; background-image: none; box-shadow: none; text-transform: none;
  border: var(--bw, 1px) solid var(--line, var(--rule, currentColor)); border-radius: var(--radius-ctl, var(--r, 6px)); }
.mxp details summary { cursor: pointer; } .mxp details ul { margin: 6px 0 0; padding-left: 16px; } .mxp details li { margin: 6px 0; }
dialog.mxp-dlg { width: min(1100px, 94vw); max-height: 90vh; overflow: auto; padding: 16px 20px; color: var(--ink, #111);
  background: var(--bg, var(--panel, #fff)); border: var(--bw, 1px) solid var(--line, var(--rule, #8888));
  border-radius: var(--radius, var(--r, 10px)); font: inherit; box-shadow: 0 16px 48px #0007; }
dialog.mxp-dlg::backdrop { background: #0008; }
.mxp-dlg .mxp-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 12px; }
.mxp-dlg .mxp-title { font-size: 1.3em; font-weight: 700; }`;
  document.head.append(css);

  function placeHtml(p) {
    const open = p.exists ? `<button type="button" data-open-place="${esc(p.id)}">Open</button>` : '<span class="mxp-warn mxp-small">not there</span>';
    let extra = "";
    if (p.kind === "mixarchive" && p.items) extra = `<div class="mxp-small mxp-muted">${p.items.map(esc).join(" · ")}</div>`;
    if (p.kind === "backup" && p.source) extra = `<div class="mxp-small mxp-muted">a copy of ${esc(p.source)}</div>`;
    if (p.kind === "stick" && p.label) extra = `<div class="mxp-small mxp-muted">${esc(p.label)}</div>`;
    return `<div class="mxp-place"><div class="mxp-row"><span class="mxp-grow"><span class="mxp-tag">${esc(KIND[p.kind] || p.kind)}</span>
      <b>${esc(p.name)}</b></span>${open}</div><div class="mxp-path">${esc(p.path)}</div>${extra}</div>`;
  }
  function collectionsHtml(cols) {
    const tracks = cols.reduce((a, c) => a + (c.tracks || 0), 0), bytes = cols.reduce((a, c) => a + (c.bytes || 0), 0);
    return `<div class="mxp-place"><details><summary><span class="mxp-tag">collections</span> <b>${cols.length} collection${cols.length > 1 ? "s" : ""}</b>
      <span class="mxp-muted mxp-small">· ${num(tracks)} tracks · ${gb(bytes)} split</span></summary><ul>
      ${cols.map(c => `<li><div class="mxp-row"><span class="mxp-grow"><b>${esc(c.name)}</b>
        <span class="mxp-muted mxp-small">${c.tracks != null ? `${num(c.tracks)} tracks · ${gb(c.bytes)}` : c.error ? esc(c.error) : ""}</span></span>
        ${c.exists ? `<button type="button" data-open-place="${esc(c.id)}">Open</button>` : '<span class="mxp-warn mxp-small">not there</span>'}</div>
        <div class="mxp-path">${esc(c.path)}</div>
        ${(c.outputs || []).map(o => `<div class="mxp-small mxp-muted">${esc(o.format)}: ${esc(o.path)}${o.exists ? "" : " (not made yet)"}</div>`).join("")}</li>`).join("")}
      </ul></details></div>`;
  }
  function flowHtml(all) {
    const by = k => all.filter(p => p.kind === k), drives = ps => [...new Set(ps.map(p => p.drive))].join(", ");
    const node = (name, sub) => `<span class="mxp-node"><b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span>`;
    const arrow = label => `<span class="mxp-arrow">${esc(label)}</span>`;
    const cols = by("collection"), rb = by("rekordbox")[0], sticks = by("stick");
    const main = [node("YouTube", "channels, playlists, videos"), arrow("update"),
      node(`${cols.length} collection${cols.length === 1 ? "" : "s"}`, cols.length ? "on " + drives(cols) : "none yet")];
    if (rb) main.push(arrow("rbsync"), node("rekordbox", "its database on " + rb.drive));
    main.push(arrow("export in rekordbox"), node("the players' exports", sticks.length ? "found on " + drives(sticks) : "none plugged in"));
    const side = [];
    const base = p => String(p).split(/[\\/]/).filter(Boolean).pop() || p;
    const driveOf = p => /^[A-Za-z]:/.test(p) ? p.slice(0, 2).toUpperCase() : "";
    for (const b of by("backup")) side.push([node(b.source ? base(b.source) : "a folder", b.source && driveOf(b.source) ? "on " + driveOf(b.source) : ""),
      arrow("backup"), node(b.name, "on " + b.drive)]);
    const copies = by("rb-backups")[0];
    if (rb && copies) side.push([node("rekordbox's database"), arrow("before each write"), node("safety copies", "on " + copies.drive)]);
    const mirror = by("stick-backup")[0];
    if (mirror) side.push([node("a stick"), arrow("robocopy"), node("stick backup", "on " + mirror.drive)]);
    const snaps = by("snapshots")[0];
    if (snaps) side.push([node("a stick"), arrow("rekfix snapshot"), node("snapshots", "on " + snaps.drive)]);
    return `<div class="mxp-flow"><div class="mxp-chain">${main.join("")}</div>
      ${side.map(s => `<div class="mxp-chain mxp-small">${s.join("")}</div>`).join("")}</div>`;
  }
  function mapHtml(d) {
    const all = d.places, drives = d.drives.slice().sort((a, b) =>
      all.filter(p => p.drive === b.drive).length - all.filter(p => p.drive === a.drive).length || a.drive.localeCompare(b.drive));
    return flowHtml(all) + `<div class="mxp-drives">${drives.map(dr => {
      const here = all.filter(p => p.drive === dr.drive), cols = here.filter(p => p.kind === "collection");
      const used = dr.total ? 1 - dr.free / dr.total : null, full = dr.total && (dr.free < 50e9 || used > 0.95);
      return `<div class="mxp-drive"><h4>${esc(dr.drive)} <span class="mxp-muted mxp-small">${esc(dr.label || "")}</span></h4>
        ${used == null ? '<div class="mxp-small mxp-warn">not plugged in</div>' : `<div class="mxp-bar${full ? " mxp-full" : ""}" role="img"
          aria-label="${Math.round(used * 100)}% used"><i style="width:${(used * 100).toFixed(1)}%"></i></div>
          <div class="mxp-small ${full ? "mxp-warn" : "mxp-muted"}">${gb(dr.free)} free of ${gb(dr.total)}${full ? " · nearly full" : ""}</div>`}
        ${here.filter(p => p.kind !== "collection" && p.kind !== "stick").map(placeHtml).join("")}
        ${cols.length ? collectionsHtml(cols) : ""}
        ${here.filter(p => p.kind === "stick").map(placeHtml).join("")}</div>`;
    }).join("")}</div>
    <p class="mxp-small mxp-muted" style="margin:12px 0 0">Sizes are the split tracks rekordbox gets (the originals aren't counted).
      Open shows the folder in ${navigator.platform.startsWith("Mac") ? "Finder" : "Explorer"}.</p>`;
  }
  async function render(el) {
    el.classList.add("mxp");
    el.innerHTML = '<p class="mxp-muted">Looking for everything mixarchive keeps…</p>';
    try { el.innerHTML = mapHtml(await api("/api/places")); }
    catch (e) { el.innerHTML = `<p class="mxp-warn">Couldn't draw the map: ${esc(e.message)}</p>`; }
  }
  document.addEventListener("click", async e => {
    const b = e.target.closest("[data-open-place]");
    if (!b) return;
    try { await api("/api/open", { what: "place", id: b.dataset.openPlace }); }
    catch (err) { b.textContent = err.message; }
  });

  let dlg = null;
  function open() {
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.className = "mxp-dlg"; dlg.setAttribute("aria-label", "Where things live");
      dlg.innerHTML = `<div class="mxp-head mxp"><span class="mxp-title">Where things live</span><span class="mxp-grow"></span>
        <button type="button" data-close>Close</button></div><div data-map></div>`;
      dlg.addEventListener("click", e => { if (e.target === dlg || e.target.closest("[data-close]")) dlg.close(); });
      document.body.append(dlg);
    }
    render(dlg.querySelector("[data-map]"));
    dlg.showModal();
  }
  // a [data-places] spot draws itself the first time it comes into view (a hidden tab: once opened)
  function watch() {
    const spots = document.querySelectorAll("[data-places]");
    if (!spots.length) return;
    const seen = new IntersectionObserver(entries => entries.forEach(en => {
      if (en.isIntersecting) { seen.unobserve(en.target); render(en.target); }
    }));
    spots.forEach(s => seen.observe(s));
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", watch); else watch();
  window.mxPlaces = { open, render };
})();
