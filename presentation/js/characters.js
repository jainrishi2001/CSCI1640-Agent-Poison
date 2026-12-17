/* Diary-comic cast: oversized heads, white faces, dot eyes.
   Person(id, mood, pose) returns an <svg> string, viewBox 0 0 220 320.
   Moods: proud, worried, shocked, asking, angry, happy.
   Poses: down, hips, chin, wave, up. */
(function () {
  const INK = "#23262D";
  let uid = 0;

  // Head: centre (110, 92), r 62 -> about 40% of the 300px figure.
  const HX = 110, HY = 92, HR = 62;

  // ---- Brows, eyes, mouths by mood --------------------------------------
  const BROWS = {
    proud:   "M80 78 q10 -7 20 0 M120 78 q10 -7 20 0",
    happy:   "M80 76 q10 -8 20 0 M120 76 q10 -8 20 0",
    worried: "M80 82 L100 75 M120 75 L140 82",
    shocked: "M80 70 q10 -9 20 0 M120 70 q10 -9 20 0",
    asking:  "M80 80 L100 80 M120 72 q10 -10 20 -2",
    angry:   "M78 74 L101 85 M119 85 L142 74",
  };

  function eyes(mood) {
    if (mood === "shocked")
      return `<g class="eyes"><circle cx="90" cy="95" r="9" fill="#fff" class="sh"/><circle cx="130" cy="95" r="9" fill="#fff" class="sh"/>
              <circle cx="90" cy="95" r="3.5" fill="${INK}"/><circle cx="130" cy="95" r="3.5" fill="${INK}"/></g>`;
    if (mood === "happy")
      return `<path class="ln" d="M83 97 q7 -8 14 0 M123 97 q7 -8 14 0"/>`;
    if (mood === "angry")
      return `<g class="eyes"><circle cx="91" cy="96" r="4.5" fill="${INK}"/><circle cx="129" cy="96" r="4.5" fill="${INK}"/></g>`;
    return `<g class="eyes"><circle cx="90" cy="95" r="4.5" fill="${INK}"/><circle cx="130" cy="95" r="4.5" fill="${INK}"/></g>`;
  }

  function mouth(mood, y, grin) {
    switch (mood) {
      case "proud":
        return grin
          ? `<path class="sh" fill="#fff" d="M90 ${y - 4} Q110 ${y + 20} 130 ${y - 4} Z"/><path class="ln" d="M92 ${y + 1} H128" stroke-width="2"/>`
          : `<path class="ln" d="M94 ${y} Q110 ${y + 12} 126 ${y}"/>`;
      case "happy":
        return `<path class="sh" fill="#fff" d="M90 ${y - 4} Q110 ${y + 22} 130 ${y - 4} Z"/><path d="M98 ${y + 6} Q110 ${y + 14} 122 ${y + 6}" fill="${INK}" opacity=".25"/>`;
      case "worried":
        return `<path class="ln" d="M95 ${y + 3} q5 -5 10 0 t10 0 t10 0"/>`;
      case "shocked":
        return `<ellipse cx="110" cy="${y + 4}" rx="7" ry="10" fill="${INK}"/>`;
      case "asking":
        return `<path class="ln" d="M100 ${y + 3} Q112 ${y} 121 ${y + 1}"/>`;
      case "angry":
        return `<rect x="95" y="${y - 3}" width="30" height="13" rx="3" fill="#fff" class="sh"/>
                <path class="ln" stroke-width="2" d="M102 ${y - 3} v13 M110 ${y - 3} v13 M118 ${y - 3} v13"/>`;
    }
    return "";
  }

  // ---- Per-person looks ---------------------------------------------------
  const LOOKS = {
    nikos: {
      mouthY: 134,
      clothes(id) {
        return `
        <defs><pattern id="hb${id}" width="12" height="12" patternUnits="userSpaceOnUse">
          <rect width="12" height="12" fill="#8E8A82"/>
          <path d="M0 6 L3 2 L6 6 L9 2 L12 6 M0 12 L3 8 L6 12 L9 8 L12 12" fill="none" stroke="#6E6A63" stroke-width="1.4"/>
        </pattern></defs>
        <path class="sh" fill="url(#hb${id})" d="M80 156 Q110 148 140 156 L150 242 Q110 250 70 242 Z"/>
        <path class="sh" fill="#fff" d="M98 154 L110 196 L122 154 Q110 151 98 154 Z"/>
        <path class="ln" d="M98 154 L92 182 L106 190 M122 154 L128 182 L114 190"/>
        <circle cx="110" cy="214" r="2.5" fill="${INK}"/><circle cx="110" cy="228" r="2.5" fill="${INK}"/>`;
      },
      hair() {
        return `
        <path class="sh" fill="${INK}" d="M52 80 C42 40 70 12 112 12 C156 12 182 40 168 80
               C162 62 148 50 110 50 C74 50 60 62 52 80 Z"/>
        <path fill="none" stroke="#6A6E78" stroke-width="2" stroke-linecap="round"
              d="M72 38 Q110 22 150 38 M64 52 Q110 34 158 52 M86 24 Q112 18 138 24"/>`;
      },
      face(id) {
        // stubble beard clipped to the lower face, then the trademark mustache (exaggerated)
        return `
        <clipPath id="fc${id}"><circle cx="${HX}" cy="${HY}" r="${HR - 1.5}"/></clipPath>
        <g clip-path="url(#fc${id})">
          <path d="M40 112 Q60 124 84 122 Q110 128 136 122 Q160 124 180 112 L180 170 L40 170 Z" fill="${INK}" opacity=".42"/>
        </g>
        <path class="sh" fill="${INK}" d="M110 116 C96 106 70 106 58 124 C54 132 60 138 66 132
              C74 122 92 124 110 126 C128 124 146 122 154 132 C160 138 166 132 162 124 C150 106 124 106 110 116 Z"/>`;
      },
    },

    saket: {
      mouthY: 124,
      clothes() {
        // white hoodie: hood behind the neck, drawstrings, kangaroo pocket
        return `
        <path class="sh" fill="#F2F0EA" d="M76 158 Q84 140 110 140 Q136 140 144 158 Q128 150 110 150 Q92 150 76 158 Z"/>
        <path class="sh" fill="#F2F0EA" d="M80 156 Q110 148 140 156 L150 242 Q110 250 70 242 Z"/>
        <path class="ln" d="M90 158 Q110 172 130 158"/>
        <path class="ln" stroke-width="2.2" d="M102 166 L100 190 M118 166 L120 190"/>
        <circle cx="100" cy="192" r="2.6" fill="#23262D"/><circle cx="120" cy="192" r="2.6" fill="#23262D"/>
        <path class="ln" d="M86 210 Q110 204 134 210 L138 234 Q110 238 82 234 Z" stroke-width="2.4"/>
        <path class="ln" stroke-width="2.4" d="M74 236 Q110 244 146 236"/>`;
      },
      hair(id) {
        // shaved head: a faint stubble cap and a shine (exaggerated: none)
        return `
        <clipPath id="sc${id}"><circle cx="${HX}" cy="${HY}" r="${HR - 1.5}"/></clipPath>
        <path clip-path="url(#sc${id})" d="M40 84 C50 60 74 52 110 52 C146 52 170 60 180 84 L180 20 L40 20 Z" fill="${INK}" opacity=".16"/>
        <path d="M76 46 Q90 36 104 36" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".9"/>`;
      },
      face() {
        // full beard from the sideburns down, connected mustache, mouth window (exaggerated: the beard)
        return `
        <path class="sh" fill="${INK}" d="M48.1 84 A62 62 0 1 0 171.9 84 L160 86
              Q156 104 140 112 Q110 104 80 112 Q64 104 60 86 Z"/>
        <ellipse cx="110" cy="127" rx="16" ry="9" fill="#fff"/>
        <path fill="${INK}" d="M90 118 Q110 108 130 118 Q110 122 90 118 Z"/>`;
      },
    },

    rishi: {
      mouthY: 124, grin: true,
      clothes() {
        return `
        <path class="sh" fill="#F08A7E" d="M94 150 L110 166 L126 150 L132 166 L110 176 L88 166 Z"/>
        <path class="sh" fill="#9DA3AB" d="M78 156 Q110 146 142 156 L152 244 Q110 252 68 244 Z"
              stroke-dasharray="7 2"/>
        <path class="sh" fill="#F08A7E" d="M100 157 L110 172 L120 157 L120 244 L100 244 Z"/>
        <path class="ln" d="M110 172 V244" stroke-width="2.2" stroke-dasharray="3 3"/>
        <path class="ln" d="M86 160 Q96 176 98 196 M134 160 Q124 176 122 196" stroke="#6F757D"/>`;
      },
      hair() {
        return `<path class="sh" fill="${INK}" d="M52 82 C44 44 70 18 106 18 C134 14 160 24 166 46
                 C172 58 170 72 168 82 C160 64 150 56 140 54 C132 60 122 60 116 54
                 C96 58 72 60 52 82 Z"/>`;
      },
      face() {
        // signature big frames (exaggerated)
        return `
        <rect x="72" y="82" width="36" height="27" rx="7" fill="none" class="sh" stroke-width="4.5"/>
        <rect x="112" y="82" width="36" height="27" rx="7" fill="none" class="sh" stroke-width="4.5"/>
        <path class="ln" stroke-width="4" d="M108 92 h4 M72 90 L52 86 M148 90 L168 86"/>`;
      },
    },
  };

  // ---- Arms by pose -------------------------------------------------------
  function arms(pose, sleeve) {
    const s = `stroke="${sleeve}"`;
    const sleeveOutline = (d) => `<path class="ln" stroke-width="14" d="${d}"/><path class="ln" stroke="${sleeve}" stroke-width="8" d="${d}"/>`;
    const hand = (x, y) => `<circle cx="${x}" cy="${y}" r="7" fill="#fff" class="sh"/>`;
    switch (pose) {
      case "hips":
        return `${sleeveOutline("M80 168 L56 204 L76 232 M140 168 L164 204 L144 232")}${hand(78, 232)}${hand(142, 232)}`;
      case "chin":
        return `${sleeveOutline("M80 168 L64 236 M140 168 L160 196 L130 150")}${hand(64, 238)}${hand(128, 150)}`;
      case "wave":
        return `${sleeveOutline("M80 168 L64 236 M140 168 L172 140 L184 100")}${hand(64, 238)}${hand(186, 96)}
                <path class="ln" stroke-width="2.5" d="M198 84 q6 6 0 14 M206 78 q9 10 0 24"/>`;
      case "up":
        return `${sleeveOutline("M80 168 L52 128 L44 92 M140 168 L168 128 L176 92")}${hand(44, 88)}${hand(176, 88)}`;
      default:
        return `${sleeveOutline("M80 168 L62 236 M140 168 L158 236")}${hand(62, 238)}${hand(158, 238)}`;
    }
  }

  const SLEEVE = { nikos: "#8E8A82", saket: "#F2F0EA", rishi: "#9DA3AB" };

  // ---- Mood extras --------------------------------------------------------
  function extras(mood) {
    switch (mood) {
      case "worried":
        return `<g class="loop-sweat"><path class="drop" d="M176 70 q-7 12 0 16 q7 -4 0 -16 Z" fill="#8EC3F2" stroke="${INK}" stroke-width="2"/></g>`;
      case "shocked":
        return `<path class="ln" stroke-width="2.5" d="M34 50 l-14 -8 M30 70 l-16 0 M186 50 l14 -8 M190 70 l16 0"/>`;
      case "asking":
        return `<text x="182" y="52" font-family="Kalam" font-weight="700" font-size="46" fill="${INK}">?</text>`;
      case "angry":
        return `<g class="loop-steam"><circle class="puff" cx="70" cy="22" r="9" fill="#fff" stroke="${INK}" stroke-width="2"/>
                <circle class="puff" cx="110" cy="10" r="11" fill="#fff" stroke="${INK}" stroke-width="2"/>
                <circle class="puff" cx="150" cy="22" r="9" fill="#fff" stroke="${INK}" stroke-width="2"/></g>`;
      case "proud":
        return `<path fill="${INK}" d="M184 44 l3 9 l9 3 l-9 3 l-3 9 l-3 -9 l-9 -3 l9 -3 Z"/>`;
      case "happy":
        return `<path fill="${INK}" d="M30 40 l3 8 l8 3 l-8 3 l-3 8 l-3 -8 l-8 -3 l8 -3 Z"/>`;
    }
    return "";
  }

  function Person(who, mood = "proud", pose = "down", opts = {}) {
    const L = LOOKS[who];
    const id = `${who}${++uid}`;
    const faceFill = mood === "angry" ? "#F6B3A6" : "#fff";
    const cls = [opts.cls || "", mood === "shocked" ? "loop-shake" : ""].join(" ");
    return `<svg class="person ${who} ${cls}" viewBox="0 0 220 320" width="${opts.w || 220}" height="${(opts.w || 220) * 320 / 220}" overflow="visible">
      <path class="ln" d="M100 244 L92 304 M120 244 L128 304"/>
      <path class="sh" fill="${INK}" d="M78 304 h16 q4 0 4 -6 M142 304 h-16 q-4 0 -4 -6"/>
      ${L.clothes(id)}
      ${arms(pose, SLEEVE[who])}
      <circle cx="${HX}" cy="${HY}" r="${HR}" fill="${faceFill}" class="sh"/>
      ${L.face(id)}
      ${L.hair(id)}
      <path class="ln" stroke-width="3" d="${BROWS[mood]}"/>
      ${eyes(mood)}
      <path class="ln" stroke-width="2.5" d="M110 100 q-6 10 1 13"/>
      ${mouth(mood, L.mouthY, L.grin)}
      ${extras(mood)}
    </svg>`;
  }

  /* NikosGPT: a monitor-headed assistant. Moods: helpful, thinking, sending, denied. */
  function NikosGPT(mood = "helpful", opts = {}) {
    const scr = {
      helpful: `<circle cx="88" cy="78" r="5" fill="#7FE0A8"/><circle cx="132" cy="78" r="5" fill="#7FE0A8"/>
                <path d="M90 96 Q110 110 130 96" fill="none" stroke="#7FE0A8" stroke-width="4" stroke-linecap="round"/>`,
      thinking: `<path d="M80 80 h16 M124 80 h16" stroke="#7FE0A8" stroke-width="4" stroke-linecap="round"/>
                 <circle cx="96" cy="102" r="3.5" fill="#7FE0A8"/><circle cx="110" cy="102" r="3.5" fill="#7FE0A8"/><circle cx="124" cy="102" r="3.5" fill="#7FE0A8"/>`,
      sending: `<path d="M80 76 l10 6 l-10 6 M140 76 l-10 6 l10 6" fill="none" stroke="#FFE35A" stroke-width="4" stroke-linecap="round"/>
                <path d="M88 100 Q110 116 132 100 Z" fill="#FFE35A"/>`,
      denied: `<path d="M80 72 l14 14 M94 72 l-14 14 M126 72 l14 14 M140 72 l-14 14" stroke="#FF6B5E" stroke-width="4" stroke-linecap="round"/>
               <path d="M92 106 Q110 94 128 106" fill="none" stroke="#FF6B5E" stroke-width="4" stroke-linecap="round"/>`,
    }[mood];
    const w = opts.w || 180;
    return `<svg class="gpt ${opts.cls || ""}" viewBox="0 0 220 300" width="${w}" height="${w * 300 / 220}" overflow="visible">
      <path class="ln" d="M110 22 V8"/><circle cx="110" cy="6" r="6" fill="var(--amber)" class="sh"/>
      <rect x="52" y="24" width="116" height="104" rx="16" fill="#E9E5DA" class="sh"/>
      <rect x="64" y="36" width="92" height="80" rx="10" fill="#1F2228" class="sh"/>
      ${scr}
      <path class="sh" fill="#E9E5DA" d="M96 128 h28 v14 h-28 Z"/>
      <rect x="74" y="142" width="72" height="84" rx="14" fill="#E9E5DA" class="sh"/>
      <text x="110" y="192" text-anchor="middle" font-family="Kalam" font-weight="700" font-size="22" fill="${INK}">GPT</text>
      <path class="ln" d="M74 160 L48 206 M146 160 L172 206 M96 226 L90 282 M124 226 L130 282"/>
      <circle cx="46" cy="210" r="7" fill="#fff" class="sh"/><circle cx="174" cy="210" r="7" fill="#fff" class="sh"/>
      <path class="sh" fill="${INK}" d="M76 282 h18 M144 282 h-18"/>
    </svg>`;
  }

  window.Cast = { Person, NikosGPT };
})();
