// Procedural "specimen" illustrations. One tiny SVG per product glyph, tinted
// by the product's hue. Output is built from static templates plus a numeric
// hue, so there is no user-controlled markup.

const INK = '#14213d';
const S = `stroke="${INK}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"`;

const GLYPHS = {
  die: () => `
    <g transform="rotate(-9 100 100)"><rect x="42" y="42" width="116" height="116" rx="22" fill="var(--a)" ${S}/>
    ${[[72, 72], [128, 72], [72, 100], [128, 100], [72, 128], [128, 128]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="9" fill="${INK}"/>`).join('')}</g>`,
  coin: () => `
    <circle cx="100" cy="100" r="68" fill="var(--a)" ${S}/><circle cx="100" cy="100" r="52" fill="var(--b)" ${S} stroke-dasharray="3 9"/>
    <text x="100" y="124" text-anchor="middle" font-family="Georgia,serif" font-weight="900" font-size="76" fill="${INK}">H</text>`,
  mug: () => `
    <path d="M62 150c-4 0-6-3-6-6V70h86v74c0 3-2 6-6 6z" fill="var(--b)" ${S}/>
    <path d="M56 104h86v40c0 3-2 6-6 6H62c-4 0-6-3-6-6z" fill="var(--a)"/>
    <path d="M56 104l10 -5 10 5 10 -5 10 5 10 -5 10 5 10 -5 6 3" fill="none" ${S}/>
    <path d="M142 86h14a20 20 0 0 1 0 40h-14" fill="none" ${S}/>
    <path d="M78 54c-8-8 8-14 0-22M102 54c-8-8 8-14 0-22M126 54c-8-8 8-14 0-22" fill="none" ${S}/>
    <path d="M62 150c-4 0-6-3-6-6V70h86v74c0 3-2 6-6 6z" fill="none" ${S}/>`,
  hoodie: () => `
    <path d="M70 52l-40 30 14 62 24-10v44h64v-44l24 10 14-62-40-30z" fill="var(--a)" ${S}/>
    <path d="M76 56c4 22 44 22 48 0" fill="var(--b)" ${S}/><path d="M92 74v22M108 74v22" fill="none" ${S}/>
    <path d="M78 140h44l8 20H70z" fill="var(--b)" ${S}/>`,
  glasses: () => `
    <rect x="22" y="76" width="68" height="50" rx="18" fill="${INK}" ${S}/><rect x="110" y="76" width="68" height="50" rx="18" fill="${INK}" ${S}/>
    <path d="M90 92c6-6 14-6 20 0" fill="none" ${S}/><path d="M22 90L8 78M178 90l14-12" fill="none" ${S}/>
    <path d="M34 90c8-6 18-6 26 0M122 90c8-6 18-6 26 0" stroke="var(--b)" stroke-width="5" fill="none" stroke-linecap="round" opacity=".9"/>
    <path d="M30 150c20-30 40-30 70 0s50 30 70 0" fill="none" stroke="var(--a)" stroke-width="5" stroke-dasharray="1 10" stroke-linecap="round"/>`,
  socks: () => `
    <path d="M48 36h40v62l30 28c10 10 0 30-14 24l-56-24z" fill="var(--a)" ${S} transform="translate(-4 4)"/>
    <path d="M48 36h40v16H48z" fill="var(--b)" ${S} transform="translate(-4 4)"/>
    <path d="M112 30h40v62l30 28c10 10 0 30-14 24l-56-24z" fill="var(--b)" ${S} transform="translate(-14 8) scale(.9)"/>
    <path d="M112 30h40v16h-40z" fill="var(--a)" ${S} transform="translate(-14 8) scale(.9)"/>`,
  boots: () => `
    <path d="M70 34h46v62l50 14c12 4 14 16 14 28v10H52V34z" fill="var(--a)" ${S}/>
    <path d="M52 148h128v18H52z" fill="${INK}" ${S}/><path d="M64 166l6 8M88 166l6 8M112 166l6 8M136 166l6 8M160 166l6 8" ${S} fill="none"/>
    <path d="M70 34h46v16H70z" fill="var(--b)" ${S}/><path d="M80 66h26M80 82h26M96 98h30" fill="none" ${S}/>`,
  hat: () => `
    <path d="M58 98c0-34 20-54 42-54s42 20 42 54z" fill="var(--a)" ${S}/>
    <path d="M30 108c0-14 138-14 140 0 0 18-140 18-140 0z" fill="var(--b)" ${S}/>
    <path d="M58 90h84" fill="none" ${S}/><circle cx="156" cy="52" r="6" fill="var(--a)" ${S}/><path d="M168 36l10-10M174 56l12 2" fill="none" ${S}/>
    <text x="100" y="76" text-anchor="middle" font-family="ui-monospace,monospace" font-weight="700" font-size="14" fill="${INK}">+3σ</text>`,
  candle: () => `
    <rect x="66" y="82" width="68" height="76" rx="6" fill="var(--b)" ${S}/><path d="M66 112h68" ${S} fill="none"/>
    <path d="M100 82V68" ${S} fill="none"/><path d="M100 64c-16-14-10-30 0-42 10 12 16 28 0 42z" fill="var(--a)" ${S}/>
    <ellipse cx="100" cy="162" rx="48" ry="10" fill="${INK}"/>
    <path d="M78 130c8-6 16 6 24 0s14-6 20 0" fill="none" ${S}/>`,
  plant: () => `
    <path d="M64 120h72l-10 44H74z" fill="var(--b)" ${S}/><path d="M60 112h80v14H60z" fill="var(--a)" ${S}/>
    <path d="M100 110c-30 0-52-24-46-52 28 0 48 20 46 52z" fill="var(--a)" ${S}/>
    <path d="M100 110c30 0 52-24 46-52-28 0-48 20-46 52z" fill="var(--a)" ${S}/>
    <path d="M100 110c-14-22-14-46 0-64 14 18 14 42 0 64z" fill="var(--b)" ${S}/>
    <text x="100" y="152" text-anchor="middle" font-family="ui-monospace,monospace" font-weight="700" font-size="16" fill="${INK}">42</text>`,
  jar: () => `
    <rect x="62" y="40" width="76" height="22" rx="6" fill="${INK}" ${S}/>
    <path d="M68 62h64l10 20v64c0 10-6 16-16 16H74c-10 0-16-6-16-16V82z" fill="var(--b)" ${S}/>
    ${Array.from({ length: 22 }, (_, i) => `<circle cx="${76 + ((i * 37) % 50)}" cy="${150 - ((i * 53) % 62)}" r="${2 + (i % 3)}" fill="${i % 2 ? 'var(--a)' : INK}"/>`).join('')}`,
  alarm: () => `
    <circle cx="100" cy="100" r="62" fill="var(--b)" ${S}/><circle cx="100" cy="100" r="40" fill="var(--a)" ${S}/>
    <text x="100" y="118" text-anchor="middle" font-family="Georgia,serif" font-weight="900" font-size="54" fill="${INK}">!</text>
    <path d="M100 16v14M100 170v14M16 100h14M170 100h14M40 40l10 10M150 150l10 10M160 40l-10 10M50 150l-10 10" ${S} fill="none"/>`,
  swan: () => `
    <ellipse cx="108" cy="134" rx="58" ry="34" fill="${INK}" ${S}/>
    <path d="M70 126C40 120 44 70 74 62c14-4 20 8 12 16-14 6-4 28 10 34" fill="none" stroke="${INK}" stroke-width="16" stroke-linecap="round"/>
    <circle cx="80" cy="56" r="12" fill="${INK}"/><path d="M70 54l-16 6 16 4z" fill="var(--a)" ${S}/><circle cx="80" cy="54" r="3" fill="#fff"/>
    <text x="150" y="60" font-family="Georgia,serif" font-weight="900" font-size="46" fill="var(--a)">?</text>`,
  tea: () => `
    <rect x="44" y="70" width="112" height="86" rx="6" fill="var(--a)" ${S}/><rect x="44" y="70" width="112" height="22" fill="var(--b)" ${S}/>
    <path d="M100 70V34" ${S} fill="none"/><rect x="86" y="14" width="30" height="22" fill="#fff" ${S} transform="rotate(8 100 25)"/>
    <path d="M62 140c12-34 24-34 38 0s26 34 38 0" fill="none" ${S}/><text x="100" y="86" text-anchor="middle" font-family="ui-monospace,monospace" font-weight="700" font-size="13" fill="${INK}">n ≥ 30</text>`,
  bagel: () => `
    <circle cx="100" cy="100" r="64" fill="var(--b)" ${S}/><circle cx="100" cy="100" r="54" fill="var(--a)" ${S} opacity=".95"/>
    <circle cx="100" cy="100" r="20" fill="#f4ecd8" ${S}/>
    ${[[60, 80], [76, 56], [110, 50], [140, 74], [146, 114], [124, 144], [84, 148], [58, 122]].map(([x, y], i) => `<ellipse cx="${x}" cy="${y}" rx="5" ry="2.6" fill="${INK}" transform="rotate(${i * 40} ${x} ${y})"/>`).join('')}`,
  mix: () => `
    <path d="M52 50h96l14 112H38z" fill="var(--b)" ${S}/><path d="M52 50h96v18H52z" fill="var(--a)" ${S}/>
    ${Array.from({ length: 26 }, (_, i) => `<circle cx="${52 + ((i * 41) % 98)}" cy="${84 + ((i * 29) % 70)}" r="${3 + (i % 4)}" fill="${['var(--a)', INK, '#fff', '#ffd23f'][i % 4]}" ${S.replace('4', '2')}/>`).join('')}`,
  kit: () => `
    <rect x="52" y="30" width="96" height="140" rx="8" fill="#fff" ${S}/><rect x="80" y="20" width="40" height="22" rx="6" fill="var(--a)" ${S}/>
    <path d="M68 70l8 8 14-16M68 104l8 8 14-16M68 138l8 8 14-16" fill="none" stroke="var(--a)" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M100 72h34M100 106h34M100 140h34" ${S} fill="none"/><text x="100" y="164" text-anchor="middle" font-family="ui-monospace,monospace" font-weight="700" font-size="12" fill="${INK}">p&lt;.05*</text>`,
};

export function art(glyph, hue, { label = '' } = {}) {
  const draw = GLYPHS[glyph] ?? GLYPHS.die;
  const h = Number.isFinite(Number(hue)) ? Number(hue) : 20;
  // Informative when labelled; otherwise purely decorative and hidden from assistive tech.
  const a11y = label ? `role="img" aria-label="${label.replace(/[<>&"]/g, '')}"` : 'aria-hidden="true" focusable="false"';
  const svg = `<svg class="art" viewBox="0 0 200 200" ${a11y} style="--a:hsl(${h} 90% 58%);--b:hsl(${h} 85% 84%)">
    <circle class="art__bg" cx="100" cy="100" r="92"/>${draw()}</svg>`;
  const tpl = document.createElement('template');
  tpl.innerHTML = svg.trim();
  return tpl.content.firstElementChild;
}

export const GLYPH_NAMES = Object.keys(GLYPHS);
