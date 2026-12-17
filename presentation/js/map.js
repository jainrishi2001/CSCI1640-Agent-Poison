/* Hand-drawn College Hill map (schematic, not to scale) with a tweened camera.
   Map.set(id) jumps; Map.fly(id) returns a Promise that resolves when the camera arrives. */
(function () {
  const INK = "#23262D", W = 3200, H = 1800;

  const PINS = {
    gates:     { x: 724,  y: 930,  label: "Van Wickle Gates", left: true },
    office:    { x: 2730, y: 1040, label: "Prof. Nikos's office*" },
    cit:       { x: 2600, y: 360,  label: "CIT" },
    scili:     { x: 2015, y: 300,  label: "Sci Li" },
    blueroom:  { x: 1700, y: 700,  label: "The Blue Room" },
    maingreen: { x: 1300, y: 1090, label: "Main Green" },
    faunce:    { x: 1880, y: 760,  label: "Faunce Arch" },
    uhall:     { x: 1000, y: 880,  label: "University Hall" },
  };
  const ROUTE = ["gates", "office", "cit", "scili", "blueroom", "maingreen", "faunce", "uhall", "office"];

  function street(d, name, lx, ly, rot = 0) {
    return `<path d="${d}" stroke="${INK}" stroke-width="58" fill="none" stroke-linecap="round"/>
            <path d="${d}" stroke="#FBF9F1" stroke-width="50" fill="none" stroke-linecap="round"/>
            <path d="${d}" stroke="#D9D3C4" stroke-width="3" stroke-dasharray="22 20" fill="none"/>
            <text x="${lx}" y="${ly}" transform="rotate(${rot} ${lx} ${ly})" font-family="Caveat" font-size="40" font-weight="700" fill="#6B6F78">${name}</text>`;
  }

  function bldg(x, y, w, h, name, opts = {}) {
    const r = opts.rot || 0, fill = opts.fill || "#F1E6D2";
    const windows = opts.windows ? Array.from({ length: Math.floor((h - 30) / 34) }, (_, i) =>
      Array.from({ length: Math.floor((w - 20) / 30) }, (_, j) =>
        `<rect x="${x + 16 + j * 30}" y="${y + 18 + i * 34}" width="14" height="18" fill="#BFD6EE" stroke="${INK}" stroke-width="1.5"/>`).join("")).join("") : "";
    return `<g transform="rotate(${r} ${x + w / 2} ${y + h / 2})">
      <rect x="${x + 7}" y="${y + 7}" width="${w}" height="${h}" fill="${INK}" rx="6"/>
      <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${INK}" stroke-width="4" rx="6"/>
      ${windows}
      ${name ? `<text x="${x + w / 2}" y="${y + h + 44}" text-anchor="middle" font-family="Caveat" font-size="38" font-weight="700" fill="${INK}">${name}</text>` : ""}
    </g>`;
  }

  function tree(x, y, r = 26) {
    return `<circle cx="${x + 4}" cy="${y + 4}" r="${r}" fill="${INK}"/><circle cx="${x}" cy="${y}" r="${r}" fill="#9CCB8A" stroke="${INK}" stroke-width="3"/>
            <path d="M${x - 8} ${y - 6} q6 -8 14 -2" stroke="#6FA25E" stroke-width="3" fill="none" stroke-linecap="round"/>`;
  }

  function pin(id, p) {
    return `<g class="pin" data-pin="${id}">
      <path class="head" d="M${p.x} ${p.y} C${p.x - 10} ${p.y - 26} ${p.x - 30} ${p.y - 40} ${p.x - 30} ${p.y - 62}
            A30 30 0 1 1 ${p.x + 30} ${p.y - 62} C${p.x + 30} ${p.y - 40} ${p.x + 10} ${p.y - 26} ${p.x} ${p.y} Z"
            fill="#E77A6E" stroke="${INK}" stroke-width="4"/>
      <circle cx="${p.x}" cy="${p.y - 64}" r="11" fill="#fff" stroke="${INK}" stroke-width="3"/>
      <rect class="lbl-bg" x="${p.left ? p.x - 36 - (p.label.length * 18 + 30) : p.x + 36}" y="${p.y - 112}" width="${p.label.length * 18 + 30}" height="50" rx="6"
            fill="#fff" stroke="${INK}" stroke-width="3" transform="rotate(-2 ${p.x} ${p.y})"/>
      <text x="${p.left ? p.x - 50 : p.x + 50}" text-anchor="${p.left ? "end" : "start"}" y="${p.y - 76}" font-family="Kalam" font-weight="700" font-size="32" fill="${INK}" transform="rotate(-2 ${p.x} ${p.y})">${p.label}</text>
    </g>`;
  }

  // Deterministic tree positions on the greens
  const TREES = [[820, 620], [900, 700], [1180, 620], [1420, 640], [1560, 820], [1460, 980], [880, 1150], [1080, 1220],
                 [1520, 1220], [1220, 1010], [820, 1010], [1640, 1100], [2300, 640], [2420, 820], [2200, 1180], [2500, 1300],
                 [300, 500], [420, 1300], [2950, 600], [3050, 1400], [1180, 1500], [600, 1600]];

  const routeD = "M" + ROUTE.map(k => `${PINS[k].x} ${PINS[k].y - 20}`).join(" L");

  const svg = `
  <svg id="map" class="hidden" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice">
    <defs><filter id="wob"><feTurbulence baseFrequency=".02" numOctaves="2" seed="3"/><feDisplacementMap in="SourceGraphic" scale="5"/></filter></defs>
    <g filter="url(#wob)">
      <!-- greens -->
      <path d="M770 540 L1630 540 L1640 1300 L770 1300 Z" fill="#D6EBCB" stroke="${INK}" stroke-width="4"/>
      <path d="M1980 560 L2860 560 L2860 1300 L1980 1300 Z" fill="#E4F0DA" stroke="${INK}" stroke-width="3" stroke-dasharray="14 10"/>
      <text x="1110" y="1270" font-family="Kalam" font-weight="700" font-size="54" fill="#5E8C52">Main Green</text>
      <!-- streets -->
      ${street("M700 -50 V1850", "Prospect St", 670, 300, -90)}
      ${street("M1930 -50 V1850", "Thayer St", 1900, 1700, -90)}
      ${street("M2920 -50 V1850", "Brook St", 2890, 1700, -90)}
      ${street("M-50 470 H3250", "Waterman St", 2980, 455)}
      ${street("M-50 1370 H3250", "George St", 200, 1355)}
      ${street("M-50 150 H3250", "Angell St", 1200, 135)}
      <!-- route -->
      <path d="${routeD}" fill="none" stroke="${INK}" stroke-width="5" stroke-dasharray="4 16" stroke-linecap="round" opacity=".55"/>
      ${TREES.map(([x, y]) => tree(x, y)).join("")}
      <!-- buildings -->
      ${bldg(900, 820, 210, 120, "University Hall", { windows: true })}
      ${bldg(1620, 600, 240, 220, "Faunce House", { fill: "#EADFCB" })}
      <path d="M1846 740 Q1880 690 1914 740 L1914 790 L1846 790 Z" fill="#FBF9F1" stroke="${INK}" stroke-width="4"/>
      ${bldg(1965, 170, 110, 250, "", { windows: true, fill: "#E8DCC7" })}
      <text x="2090" y="235" font-family="Caveat" font-size="38" font-weight="700" fill="${INK}">Sci Li</text>
      ${bldg(2430, 230, 340, 170, "CIT", { windows: true })}
      ${bldg(2620, 960, 230, 150, "", { windows: true, fill: "#F3E2D6" })}
      ${bldg(1380, 1170, 230, 100, "Sayles Hall", { fill: "#EADFCB" })}
      ${bldg(820, 1190, 160, 90, "", { fill: "#EFE6D6" })}
      ${bldg(2080, 1000, 180, 130, "", { fill: "#EFE6D6" })}
      ${bldg(260, 640, 260, 160, "", { fill: "#EFE6D6", rot: -3 })}
      ${bldg(2980, 900, 160, 260, "", { fill: "#EFE6D6", rot: 2 })}
      <!-- Van Wickle Gates -->
      <rect x="744" y="880" width="20" height="100" fill="${INK}"/><rect x="744" y="1010" width="20" height="100" fill="${INK}"/>
      <path d="M754 880 Q790 945 754 1110" fill="none" stroke="${INK}" stroke-width="6"/>
      <text x="2640" y="1180" font-family="Caveat" font-size="26" fill="#9A9DA4">*fictional</text>
    </g>
    ${Object.entries(PINS).map(([k, p]) => pin(k, p)).join("")}
  </svg>`;

  // ---- Camera --------------------------------------------------------------
  let el, vb = { x: 0, y: 0, w: W, h: H }, raf = 0, flight = null;

  function view(id) {
    if (!id || id === "overview") return { x: 0, y: 0, w: W, h: H };
    const p = PINS[id], w = 1150, h = w * 9 / 16;
    return { x: p.x - w / 2, y: p.y - 60 - h / 2, w, h };
  }
  function apply(v) { vb = v; el.setAttribute("viewBox", `${v.x} ${v.y} ${v.w} ${v.h}`); }
  function setHere(id) { el.querySelectorAll(".pin").forEach(p => p.classList.toggle("here", p.dataset.pin === id)); }
  const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;

  function tween(a, b, ms) {
    return new Promise(res => {
      const t0 = performance.now();
      let done = false;
      const finish = () => { if (done) return; done = true; cancelAnimationFrame(raf); apply(b); res(); };
      const step = now => {
        if (done) return;
        const t = Math.min(1, (now - t0) / ms), e = ease(t);
        apply({ x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, w: a.w + (b.w - a.w) * e, h: a.h + (b.h - a.h) * e });
        if (t < 1) raf = requestAnimationFrame(step); else finish();
      };
      raf = requestAnimationFrame(step);
      // If the page is hidden, frames stop; never leave the deck stuck mid-flight.
      setTimeout(finish, ms + 150);
    });
  }

  function set(id) { cancelAnimationFrame(raf); flight = null; apply(view(id)); setHere(id); }

  async function fly(id) {
    cancelAnimationFrame(raf);
    const token = flight = {};
    const a = { ...vb }, b = view(id);
    setHere(null);
    const ca = { x: a.x + a.w / 2, y: a.y + a.h / 2 }, cb = { x: b.x + b.w / 2, y: b.y + b.h / 2 };
    const dist = Math.hypot(cb.x - ca.x, cb.y - ca.y);
    if (a.w < 2400 && dist > 80) {
      // phase 1: pull back so both places are in view
      const w = Math.min(W, Math.max(1900, dist * 1.5 + 700)), h = w * 9 / 16;
      const mid = { x: (ca.x + cb.x) / 2 - w / 2, y: (ca.y + cb.y) / 2 - h / 2, w, h };
      await tween(a, mid, 850);
      if (flight !== token) return false;
      await tween(mid, b, 1050);
    } else {
      await tween(a, b, 1300);
    }
    if (flight !== token) return false;
    setHere(id);
    return true;
  }

  function mount(parent) {
    parent.insertAdjacentHTML("afterbegin", svg);
    el = parent.querySelector("#map");
    apply(vb);
  }
  function mode(m) { el.classList.toggle("hidden", m === "hidden"); el.classList.toggle("dim", m === "dim"); }

  window.Map2 = { mount, set, fly, mode, PINS };
})();
