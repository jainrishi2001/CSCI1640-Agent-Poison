/* Step engine: one scroll / key = one beat. State is classes, so going back reverses every animation. */
(function () {
  const STEPS = window.STEPS, CHAPTERS = window.CHAPTERS;
  const stage = document.getElementById("stage");
  const scenesEl = document.getElementById("scenes");
  const chan = "BroadcastChannel" in window ? new BroadcastChannel("deck-sync") : null;

  // ---- Fit the 1600x900 canvas to the window ----
  function fit() { document.documentElement.style.setProperty("--s", Math.min(document.documentElement.clientWidth / 1600, innerHeight / 900)); }
  addEventListener("resize", fit); fit();

  // ---- Build scenes, map, mascot, HUD ----
  for (const [id, html] of Object.entries(window.SCENES))
    scenesEl.insertAdjacentHTML("beforeend", `<section class="scene" data-scene="${id}">${html}</section>`);
  Map2.mount(stage);
  const mascot = document.getElementById("mascot");
  mascot.innerHTML = ["calm", "sweat", "panic", "cracked", "cheer"].map(m =>
    Mascot.Bruno(m, { w: 130 }).replace("<svg ", `<svg data-mood="${m}" `)).join("");
  document.getElementById("progress").innerHTML = CHAPTERS.map(c =>
    `<div class="seg" data-ch="${c.id}"><span>${c.name}</span><div class="bar"></div></div>`).join("");

  const sceneEl = id => scenesEl.querySelector(`.scene[data-scene="${id}"]`);

  // ---- Beat state ----
  function parseCls(str) {
    return str.split(";").filter(Boolean).map(part => {
      const [range, cls] = part.split(":");
      const [a, b] = range.split("-").map(Number);
      return { a, b: isNaN(b) ? Infinity : b, cls: cls.trim() };
    });
  }
  function valueAt(spec, beat) {
    let v = null;
    for (const part of spec.split(";")) { const [k, val] = part.split(":").map(Number); if (beat >= k) v = val; }
    return v;
  }
  const fmt = (n, kind) => kind === "money" ? "$" + Math.round(n).toLocaleString("en-US") : Math.round(n).toLocaleString("en-US");

  function setCounter(el, beat, animate) {
    if (el._init === undefined) el._init = el.textContent;
    let target = valueAt(el.dataset.count, beat);
    cancelAnimationFrame(el._raf); clearTimeout(el._to); clearTimeout(el._end);
    if (target === null) { el._v = undefined; el.textContent = el._init; return; }  // before its first beat
    const kind = el.dataset.fmt;
    if (!animate || el._v === undefined || el._v === target) { el._v = target; el.textContent = fmt(target, kind); return; }
    const from = el._v, ms = 1600, delay = +(el.dataset.countDelay || 0);
    const land = () => { cancelAnimationFrame(el._raf); el._v = target; el.textContent = fmt(target, kind); };
    el._to = setTimeout(() => {
      const t0 = performance.now();
      const tick = now => {
        const t = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - t, 3);
        el._v = from + (target - from) * e; el.textContent = fmt(el._v, kind);
        if (t < 1) el._raf = requestAnimationFrame(tick); else land();
      };
      el._raf = requestAnimationFrame(tick);
    }, delay);
    // Frames stop when the page is hidden; always land on the right number.
    el._end = setTimeout(land, delay + ms + 120);
  }

  function applyBeat(sc, beat, animate) {
    sc.querySelectorAll("[data-in]").forEach(el => {
      const i = +el.dataset.in, o = el.dataset.out ? +el.dataset.out : Infinity;
      el.classList.toggle("on", beat >= i && beat < o);
    });
    sc.querySelectorAll("[data-cls]").forEach(el => {
      el._cls = el._cls || parseCls(el.dataset.cls);
      el._cls.forEach(({ a, b, cls }) => el.classList.toggle(cls, beat >= a && beat <= b));
    });
    sc.querySelectorAll("[data-count]").forEach(el => setCounter(el, beat, animate));
  }

  function resetScene(sc) {
    sc.classList.add("instant");
    applyBeat(sc, -1, false);
    sc.querySelectorAll("[data-count]").forEach(el => { el._v = undefined; });
    void sc.offsetWidth;
    sc.classList.remove("instant");
  }

  function activate(id) {
    scenesEl.querySelectorAll(".scene").forEach(sc => {
      const on = sc.dataset.scene === id;
      if (!on && sc.classList.contains("active")) resetScene(sc);
      sc.classList.toggle("active", on);
    });
  }

  // ---- HUD ----
  let notesOn = false, termsOn = new URLSearchParams(location.search).has("terms");
  function renderTerms(s) {
    const t = document.getElementById("terms"), list = termsFor(s);
    t.className = (termsOn ? "show " : "") + (list.length > 12 ? "c3" : list.length > 5 ? "c2" : "c1");
    t.innerHTML = `<div class="hd">Terms on this slide <span>T to hide</span></div>` + (list.length
      ? `<div class="cols">${list.map(([w, d]) => `<div class="term"><b>${w}</b>${d}</div>`).join("")}</div>`
      : `<div class="none">No new terms here.</div>`);
  }
  function hud(i) {
    const s = STEPS[i];
    document.getElementById("counter").textContent = `${i + 1} / ${STEPS.length}`;
    const chIdx = CHAPTERS.findIndex(c => c.id === s.chapter);
    document.querySelectorAll("#progress .seg").forEach((seg, k) => {
      seg.classList.toggle("now", k === chIdx); seg.classList.toggle("done", k < chIdx);
    });
    mascot.classList.toggle("off", !s.mascot);
    mascot.querySelectorAll("svg").forEach(svg => svg.classList.toggle("on", svg.dataset.mood === s.mascot));
    const n = document.getElementById("notes");
    n.innerHTML = `<div class="who">${s.id} · ${s.who || ""}</div>${s.notes || ""}`;
    n.classList.toggle("show", notesOn);
    renderTerms(s);
    history.replaceState(null, "", "#" + (i + 1));
    if (chan) chan.postMessage({ type: "state", i, total: STEPS.length, step: s, next: STEPS[i + 1] || null, terms: termsFor(s) });
  }

  // ---- Navigation ----
  let cur = -1, cam = "overview", token = 0;

  async function go(n, opts = {}) {
    n = Math.max(0, Math.min(STEPS.length - 1, n));
    if (n === cur) return;
    const prev = STEPS[cur], step = STEPS[n];
    const jump = opts.instant || cur < 0 || Math.abs(n - cur) > 1;
    cur = n; const my = ++token;
    hud(n);

    if (jump) {
      stage.classList.add("instant");
      Map2.set(step.camera); cam = step.camera;
      Map2.mode(step.map);
      activate(step.scene);
      applyBeat(sceneEl(step.scene), step.beat, false);
      void stage.offsetWidth;
      requestAnimationFrame(() => stage.classList.remove("instant"));
      return;
    }

    const sceneChanged = !prev || prev.scene !== step.scene;
    const camChanged = step.camera !== cam;

    if (sceneChanged) {
      activate(null);
      if (camChanged) {
        Map2.mode("full"); cam = step.camera;
        const arrived = await Map2.fly(step.camera);
        if (my !== token || !arrived) return;
      }
      Map2.mode(step.map);
      activate(step.scene);
      applyBeat(sceneEl(step.scene), step.beat, true);
    } else {
      Map2.mode(step.map);
      activate(step.scene);
      if (camChanged) { cam = step.camera; Map2.fly(step.camera); }
      applyBeat(sceneEl(step.scene), step.beat, true);
    }
  }
  const next = () => go(cur + 1), prev = () => go(cur - 1);

  addEventListener("keydown", e => {
    const k = e.key;
    if (["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"].includes(k)) { e.preventDefault(); next(); }
    else if (["ArrowLeft", "ArrowUp", "PageUp", "Backspace"].includes(k)) { e.preventDefault(); prev(); }
    else if (k === "Home") go(0, { instant: true });
    else if (k === "End") go(STEPS.length - 1, { instant: true });
    else if (k === "t" || k === "T") { termsOn = !termsOn; renderTerms(STEPS[cur]); }
    else if (k === "n" || k === "N") { notesOn = !notesOn; document.getElementById("notes").classList.toggle("show", notesOn); }
    else if (k === "p" || k === "P") window.open("presenter.html", "presenter", "width=760,height=560");
    else if (k === "f" || k === "F") { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); }
  });

  // One wheel gesture = one step: lock until the wheel has been quiet for a moment
  let locked = false, quiet = 0;
  addEventListener("wheel", e => {
    e.preventDefault();
    clearTimeout(quiet);
    quiet = setTimeout(() => { locked = false; }, 260);
    if (locked || Math.abs(e.deltaY) < 4) return;
    locked = true;
    e.deltaY > 0 ? next() : prev();
  }, { passive: false });

  // Touch: tap = next (left quarter = back), swipe left/up = next, right/down = back.
  // Touch events only, so mouse clicks never move the deck. While pinch-zoomed, a drag pans instead.
  let touch = null;
  const zoomed = () => !!window.visualViewport && visualViewport.scale > 1.05;
  addEventListener("touchstart", e => {
    const t = e.touches[0];
    touch = e.touches.length === 1 ? { x: t.clientX, y: t.clientY, at: e.timeStamp } : null;
  }, { passive: true });
  addEventListener("touchmove", e => {
    if (e.touches.length === 1 && !zoomed() && e.cancelable) e.preventDefault();  // no pull-to-refresh
  }, { passive: false });
  addEventListener("touchcancel", () => { touch = null; });
  addEventListener("touchend", e => {
    if (!touch || e.touches.length) return;
    const t = e.changedTouches[0], dx = t.clientX - touch.x, dy = t.clientY - touch.y;
    const held = e.timeStamp - touch.at, dist = Math.max(Math.abs(dx), Math.abs(dy));
    touch = null;
    if (dist < 12) { if (held < 500) t.clientX < innerWidth / 4 ? prev() : next(); }
    else if (dist >= 40 && !zoomed()) (Math.abs(dx) > Math.abs(dy) ? dx : dy) < 0 ? next() : prev();
  });

  if (chan) chan.onmessage = ({ data }) => {
    if (data.type === "next") next();
    else if (data.type === "prev") prev();
    else if (data.type === "hello") hud(cur);
  };

  const start = parseInt(location.hash.slice(1), 10);
  go(isNaN(start) ? 0 : start - 1, { instant: true });

  // Test hook for headless checks: ?play=6,7&gap=2500 steps through those (1-based) steps after load.
  const qs = new URLSearchParams(location.search);
  if (qs.get("play")) {
    const gap = +(qs.get("gap") || 2500);
    const list = qs.get("play").split(",").map(Number);
    list.forEach((s, k) => setTimeout(() => go(s - 1), 300 + k * gap));
    if (qs.has("dump")) setTimeout(dumpState, 300 + list.length * gap + 3500);
  } else if (qs.has("dump")) setTimeout(dumpState, 800);

  // Snapshot of everything a step controls, for comparing an animated arrival with a direct jump.
  function dumpState() {
    const sc = scenesEl.querySelector(".scene.active");
    const map = document.getElementById("map");
    const state = {
      step: cur + 1,
      scene: sc ? sc.dataset.scene : null,
      on: sc ? [...sc.querySelectorAll("[data-in]")].map((e, k) => e.classList.contains("on") ? k : null).filter(k => k !== null) : [],
      cls: sc ? [...sc.querySelectorAll("[data-cls]")].map(e => e.className.baseVal ?? e.className).join("|") : "",
      counters: sc ? [...sc.querySelectorAll("[data-count]")].map(e => e.textContent).join("|") : "",
      map: map.getAttribute("class"), vb: map.getAttribute("viewBox").split(" ").map(v => Math.round(+v)).join(" "),
      mascot: [...mascot.querySelectorAll("svg.on")].map(s => s.dataset.mood).join(),
      activeScenes: scenesEl.querySelectorAll(".scene.active").length,
    };
    const pre = document.createElement("pre"); pre.id = "state"; pre.textContent = JSON.stringify(state);
    document.body.appendChild(pre);
  }
  window.Deck = { go, next, prev, get cur() { return cur; } };
})();
