/* Cyber-Bruno: an original robot-android bear in Brown colours.
   Bruno(mood) returns an <svg> string, viewBox 0 0 220 260.
   Moods: calm, sweat, panic, cracked, cheer. Logo(): the title mark. */
(function () {
  const INK = "#23262D", BROWN = "#4E3629", BROWN2 = "#7A5A44", RED = "#C4122F", METAL = "#C9CED6", PLATE = "#EFE8D8";

  function eyes(mood) {
    const led = (x, extra = "") => `<rect class="led ${extra}" x="${x}" y="80" width="26" height="9" rx="4.5" fill="#FF5A4E"/>`;
    switch (mood) {
      case "sweat":  return `<rect class="led" x="70" y="82" width="26" height="8" rx="4" fill="#FF5A4E" transform="rotate(10 83 86)"/>
                             <rect class="led" x="124" y="82" width="26" height="8" rx="4" fill="#FF5A4E" transform="rotate(-10 137 86)"/>`;
      case "panic":  return `<circle cx="83" cy="85" r="10" fill="none" stroke="#FF5A4E" stroke-width="4"/><circle cx="137" cy="85" r="10" fill="none" stroke="#FF5A4E" stroke-width="4"/>
                             <circle cx="83" cy="85" r="3" fill="#FF5A4E"/><circle cx="137" cy="85" r="3" fill="#FF5A4E"/>`;
      case "cracked":return `${led(70)}<rect class="led flicker" x="124" y="80" width="26" height="9" rx="4.5" fill="#FF5A4E"/>`;
      case "cheer":  return `<path d="M72 90 l11 -10 l11 10 M126 90 l11 -10 l11 10" fill="none" stroke="#7FE0A8" stroke-width="5" stroke-linecap="round"/>`;
    }
    return led(70) + led(124);
  }

  function mouth(mood) {
    switch (mood) {
      case "sweat":  return `<path class="ln" d="M100 124 q5 -4 10 0 t10 0" stroke-width="2.5"/>`;
      case "panic":  return `<rect x="99" y="118" width="22" height="14" rx="6" fill="${INK}"/>`;
      case "cracked":return `<path class="ln" d="M100 126 h20" stroke-width="2.5"/>`;
      case "cheer":  return `<path class="sh" fill="#fff" d="M96 118 Q110 136 124 118 Z"/>`;
    }
    return `<path class="ln" d="M100 122 Q110 130 120 122" stroke-width="2.5"/>`;
  }

  function arms(mood) {
    if (mood === "panic" || mood === "cheer")
      return `<path class="sh" fill="${BROWN}" d="M66 172 L38 132 L50 124 L78 162 Z M154 172 L182 132 L170 124 L142 162 Z"/>
              <circle cx="42" cy="124" r="10" fill="${METAL}" class="sh"/><circle cx="178" cy="124" r="10" fill="${METAL}" class="sh"/>`;
    return `<path class="sh" fill="${BROWN}" d="M66 168 L48 212 L62 216 L76 176 Z M154 168 L172 212 L158 216 L144 176 Z"/>
            <circle cx="54" cy="218" r="10" fill="${METAL}" class="sh"/><circle cx="166" cy="218" r="10" fill="${METAL}" class="sh"/>`;
  }

  function extras(mood) {
    switch (mood) {
      case "sweat":
        return `<g class="loop-sweat"><path class="drop" d="M166 54 q-7 12 0 16 q7 -4 0 -16 Z" fill="#8EC3F2" stroke="${INK}" stroke-width="2"/>
                <path class="drop" d="M48 66 q-6 10 0 14 q6 -4 0 -14 Z" fill="#8EC3F2" stroke="${INK}" stroke-width="2" style="animation-delay:.5s"/></g>`;
      case "panic":
        return `<path class="ln" stroke-width="2.5" d="M22 70 l-14 -6 M20 92 h-16 M198 70 l14 -6 M200 92 h16"/>
                <text x="168" y="40" font-family="Kalam" font-weight="700" font-size="40" fill="${RED}">!!</text>`;
      case "cracked":
        return `<path class="ln" stroke-width="2.5" d="M120 34 l-8 18 l10 8 l-12 16 l6 6"/>
                <path fill="#9AA0A8" d="M150 236 l6 -6 l4 8 Z M60 240 l8 -4 l-2 8 Z"/>`;
      case "cheer":
        return `<path fill="var(--amber)" stroke="${INK}" stroke-width="2" d="M26 40 l4 10 l10 4 l-10 4 l-4 10 l-4 -10 l-10 -4 l10 -4 Z
                 M190 30 l3 8 l8 3 l-8 3 l-3 8 l-3 -8 l-8 -3 l8 -3 Z"/>`;
    }
    return "";
  }

  function Bruno(mood = "calm", opts = {}) {
    const w = opts.w || 200;
    const loop = mood === "panic" ? "loop-shake" : mood === "cheer" ? "loop-bob" : "";
    return `<svg class="bruno ${loop} ${opts.cls || ""}" viewBox="0 0 220 260" width="${w}" height="${w * 260 / 220}" overflow="visible">
      <!-- antenna -->
      <path class="ln" d="M110 32 V10"/><circle cx="110" cy="8" r="7" fill="${RED}" class="sh led"/>
      <!-- body with chest plate: the two doors -->
      <rect x="62" y="150" width="96" height="88" rx="22" fill="${BROWN}" class="sh"/>
      <rect x="80" y="164" width="60" height="58" rx="8" fill="${PLATE}" class="sh"/>
      <rect x="86" y="172" width="22" height="42" rx="3" fill="${RED}" class="sh" stroke-width="2.5"/>
      <rect x="112" y="172" width="22" height="42" rx="3" fill="${RED}" class="sh" stroke-width="2.5"/>
      <circle cx="104" cy="194" r="2.2" fill="${PLATE}"/><circle cx="116" cy="194" r="2.2" fill="${PLATE}"/>
      ${arms(mood)}
      <path class="ln" d="M92 238 v14 M128 238 v14"/><path class="sh" fill="${INK}" d="M82 252 h20 v4 h-20 Z M118 252 h20 v4 h-20 Z"/>
      <!-- ears -->
      <circle cx="56" cy="46" r="22" fill="${BROWN}" class="sh"/><circle cx="56" cy="46" r="11" fill="${METAL}" class="sh"/>
      <circle cx="164" cy="46" r="22" fill="${BROWN}" class="sh"/><circle cx="164" cy="46" r="11" fill="${METAL}" class="sh"/>
      <!-- head -->
      <rect x="44" y="30" width="132" height="122" rx="50" fill="${BROWN}" class="sh"/>
      <path d="M58 60 Q110 30 162 60" fill="none" stroke="${BROWN2}" stroke-width="4" stroke-linecap="round"/>
      <!-- visor -->
      <rect x="60" y="70" width="100" height="30" rx="14" fill="#1F2228" class="sh"/>
      ${eyes(mood)}
      <!-- muzzle -->
      <ellipse cx="110" cy="122" rx="30" ry="22" fill="${METAL}" class="sh"/>
      <path class="sh" fill="${INK}" d="M102 108 h16 l-8 9 Z"/>
      ${mouth(mood)}
      <!-- bolts -->
      <circle cx="56" cy="116" r="4" fill="${METAL}" class="sh" stroke-width="2"/><circle cx="164" cy="116" r="4" fill="${METAL}" class="sh" stroke-width="2"/>
      ${extras(mood)}
    </svg>`;
  }

  window.Mascot = { Bruno };
})();
