// Progress of the running command, read from its output. Shared by every GUI page; each
// page draws the result in its own style. The CLI marks its structure with
//   "===== <collection>"  (update / add --run: one per collection, then "===== rbsync")
//   "--- <step>"          (the per-collection pipeline, see cli._pipeline)
//   "<i>/<n> ..."         (counters inside a step: mixes, singles, tracks added)
window.mxProgress = (() => {
  const STEPS = ["resolve", "tracklists", "fetch", "tracklists", "art", "split"];
  const WEIGHT = [1, 1, 4, 0.5, 1, 3];        // rough share of the time each step takes
  const NAME = { resolve: "finding mixes + tracks", tracklists: "reading tracklists", fetch: "downloading",
    art: "cover art", split: "splitting + tagging", modmatch: "matching modules", modrender: "rendering modules",
    rbsync: "adding to rekordbox" };
  const COUNT = /^\s+(?:added\s+)?(\d[\d,]*)\/(\d[\d,]*)(?:\s|$)/;   // indented counters only, not titles
  const W = WEIGHT.reduce((a, b) => a + b, 0);

  // What the output says so far. Kept between calls (one running command per page), so each
  // poll reads only the lines added since the last one, not the whole log again.
  let memo = { key: null, len: 0, st: null };
  function scan(text, key) {
    if (memo.key !== key || text.length < memo.len)      // another command, or the log was cleared
      memo = { key, len: 0, st: { cols: 0, col: "", rb: false, step: -1, stepName: "", count: null, live: false } };
    const st = memo.st, end = text.lastIndexOf("\n") + 1;   // whole lines only
    if (end <= memo.len) return st;
    const live = memo.len > 0;        // lines that came in while we watched, not the log read on page load
    for (const l of text.slice(memo.len, end).split("\n")) {
      let m;
      if ((m = /^===== (.+)$/.exec(l))) {
        if (m[1] === "rbsync") { st.rb = true; st.stepName = "rbsync"; } else { st.cols++; st.col = m[1]; st.stepName = ""; }
        st.step = -1; st.count = null; st.live = live;
      } else if ((m = /^--- (\w+)/.exec(l))) {
        st.step++; st.stepName = m[1]; st.count = null; st.live = live;
      } else if ((m = COUNT.exec(l))) {
        st.count = [+m[1].replace(/,/g, ""), +m[2].replace(/,/g, "")];
      }
    }
    memo.len = end;
    return st;
  }
  // collections `add LINK... --run` goes through: one per channel / playlist, one for the videos
  function addTotal(args) {
    const urls = args.filter(a => /^https?:\/\//i.test(a));
    const own = urls.filter(u => /[?&]list=/.test(u) || /youtube\.com\/(@|c\/|channel\/|user\/)/i.test(u)).length;
    return own + (urls.length > own ? 1 : 0);
  }

  // text: everything printed so far; args: the command; nCollections: library size;
  // started: when the command started (tells a new run of the same command apart)
  return function (text, args, nCollections, started) {
    args = args || [];
    const { cols, col, rb, step, stepName, count, live } = scan(text, JSON.stringify(args) + " " + started);
    const cmd = args[0] || "";
    const named = args.slice(1).filter(a => !a.startsWith("-"));
    const piped = cmd === "update" || cmd === "run" || (cmd === "add" && args.includes("--run"));
    const inner = count && count[1] ? Math.min(1, count[0] / count[1]) : null;
    // for mxEta: which step this is, its counter, whether we saw it start, and its usual share
    // of the time against what still follows it in this collection
    const timing = { num: count ? count[0] : null, den: count ? count[1] : null, live };
    if (!piped) {      // rbsync, files, merge...: only the counter, if there is one
      return { cmd, collection: "", step: NAME[cmd] || cmd, stepNo: 0, steps: 0,
        count: count ? `${count[0].toLocaleString()}/${count[1].toLocaleString()}` : "", frac: inner, cells: [], counted: inner != null,
        ...timing, stepKey: cmd, stepShare: 1, laterShare: 0, more: false };
    }
    // how many units of work: each collection, plus rbsync at the end of update
    const total = cmd === "run" ? 1 : cmd === "update" ? (named.length || nCollections || 1)
      : Math.max(cols, addTotal(args), 1);      // add --run: known up front, so the bar never jumps back
    const units = total + (cmd === "update" && !args.includes("--no-rbsync") ? 1 : 0);
    const s = Math.min(step, STEPS.length - 1);
    let done = 0;
    for (let i = 0; i < s; i++) done += WEIGHT[i];
    const within = s < 0 ? 0 : (done + WEIGHT[s] * (inner ?? 0.3)) / W;   // 0.3: "under way", no counter yet
    const frac = rb ? (units - 1 + (inner ?? 0.3)) / units : Math.min(1, (Math.max(cols, 1) - 1 + within) / units);
    // one cell per pipeline step: 1 done, 0..1 the one running, 0 not yet
    const cells = rb ? STEPS.map(() => 1) : STEPS.map((_, i) => i < s ? 1 : i === s ? (inner ?? 0.3) : 0);
    return {
      cmd, collection: rb ? "rekordbox" : col, collectionNo: Math.max(cols, 1), collections: total,
      step: NAME[stepName] || stepName || "starting", stepNo: rb ? STEPS.length : s + 1, steps: STEPS.length,
      count: count ? `${count[0].toLocaleString()}/${count[1].toLocaleString()}` : "", frac, cells,
      counted: inner != null,     // false: frac leans on a guessed "under way" share
      ...timing, stepKey: rb ? "rbsync" : `${Math.max(cols, 1)}:${s}`,
      stepShare: rb || s < 0 ? 1 : WEIGHT[s], laterShare: rb || s < 0 ? 0 : WEIGHT.slice(s + 1).reduce((a, b) => a + b, 0),
      more: !rb && (Math.max(cols, 1) < total || units > total),   // another collection, or rbsync, comes after this one
    };
  };
})();

// Seconds left for the running job (on this collection, when more follow), or null. Timed by
// the running step's own pace: how long its counted items took so far, times the items left;
// then the later steps of this collection by their usual share of the time, at that pace.
// Steps take very different times from run to run (a refresh may fetch nothing and split a
// lot), so one fixed share per step, as before, could say "~5 min" for half an hour. Between
// counts it counts down, and while one item takes longer than the others it grows instead;
// with nothing to go on (a step without a counter) it says nothing rather than guess.
window.mxEta = (() => {
  let e = { started: null };
  return function (p, started, now) {
    if (!p || !started) return null;
    if (e.started !== started) e = { started, key: null, den: null, t0: 0, n0: null, n: null, tn: 0, secs: null, at: 0 };
    const newStep = p.stepKey !== e.key, newCounter = !newStep && e.den != null && p.den != null && p.den !== e.den;
    if (newStep || newCounter) {      // timed from the step's start if we saw it start, else from the first count
      Object.assign(e, { key: p.stepKey, den: p.den, t0: now, n0: newStep && p.live ? 0 : p.num, tn: now });
      e.n = e.n0;
    } else if (e.den == null && p.den != null) {          // the step's first counter
      e.den = p.den;
      if (e.n0 == null) Object.assign(e, { n0: p.num, n: p.num, t0: now, tn: now });
    }
    if (p.num != null && p.num !== e.n) { e.n = p.num; e.tn = now; }
    const done = e.n - e.n0;
    if (p.den && done > 0 && e.tn - e.t0 >= 5) {
      const per = (e.tn - e.t0) / done, left = p.den - e.n;
      const here = Math.max(per * left - (now - e.tn),               // counting down to the next item...
        (now - e.t0) / (done + 1) * (left - 1), 0);                  // ...but if the one running ended now
      e.secs = here + per * p.den * p.laterShare / p.stepShare;
      e.at = now;
      return e.secs;
    }
    if (e.secs == null) return null;
    const left = e.secs - (now - e.at);
    return left > 0 ? left : null;
  };
})();

// "~4 min left", "under a minute left", "~1 h 20 min left"; p (mxProgress's): "... on this
// collection" when other collections or rbsync come after it
window.mxLeft = (secs, p) => {
  if (secs == null) return "";
  const where = p && p.more ? " on this collection" : "";
  if (secs < 60) return "under a minute left" + where;
  const m = Math.round(secs / 60);
  return (m < 60 ? `~${m} min left` : `~${Math.floor(m / 60)} h ${m % 60} min left`) + where;
};
