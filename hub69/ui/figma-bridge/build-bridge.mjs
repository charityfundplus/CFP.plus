// CFP+ HUB 69 • Figma Bridge • SANDBOX PRACTICE • PRODUCTION NO-GO
// Đọc nguồn hiện hữu (Design Tokens 1.1.0 + styles.css gốc + danh sách 100 DN Hoa Kỳ từ Notion)
// và sinh: figma-variables.json, contrast-audit.json, hstdn-us-100-booths.json.
// Không gọi mạng, không tạo ID: mọi trường ID để null cho đến khi Registry cấp/đối chiếu.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const tokens = JSON.parse(readFileSync(join(here, '../public/design-tokens.json'), 'utf8'));
const us100 = JSON.parse(readFileSync(join(here, 'source-us100-notion.json'), 'utf8'));
const vars = tokens.cssVariables;

// ---------- 1. Token → Figma Variables (payload dạng POST /v1/files/:key/variables) ----------
const hexToRgb = (hex) => {
  const h = hex.replace('#', '');
  const f = h.length === 3 ? h.split('').map((c) => c + c).join('') : h.slice(0, 6);
  const a = h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1;
  return { r: parseInt(f.slice(0, 2), 16) / 255, g: parseInt(f.slice(2, 4), 16) / 255, b: parseInt(f.slice(4, 6), 16) / 255, a };
};
const round = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Math.round(v * 10000) / 10000]));
const px = (v) => (v.endsWith('px') ? parseFloat(v) : v.endsWith('rem') ? parseFloat(v) * 16 : null);

const collections = [
  { id: 'c_color', name: 'CFP+ • Color', modes: [{ id: 'm_light', name: 'Light' }] },
  { id: 'c_space', name: 'CFP+ • Spacing & Radius', modes: [{ id: 'm_base', name: 'Base' }] },
  { id: 'c_type', name: 'CFP+ • Typography', modes: [{ id: 'm_base', name: 'Base' }] },
];
const variables = [];
const modeValues = [];
for (const [name, value] of Object.entries(vars)) {
  const key = name.replace(/^--/, '');
  if (/^#[0-9a-f]{3,8}$/i.test(value)) {
    variables.push({ action: 'CREATE', id: `v_${key}`, name: `color/${key}`, variableCollectionId: 'c_color', resolvedType: 'COLOR', codeSyntax: { WEB: `var(${name})` } });
    modeValues.push({ variableId: `v_${key}`, modeId: 'm_light', value: round(hexToRgb(value)) });
  } else if (/^(space|radius|touch|focus-width|content-max|sidebar-width)/.test(key) && px(value) !== null) {
    variables.push({ action: 'CREATE', id: `v_${key}`, name: `${key.split('-')[0]}/${key}`, variableCollectionId: 'c_space', resolvedType: 'FLOAT', scopes: ['ALL_SCOPES'], codeSyntax: { WEB: `var(${name})` } });
    modeValues.push({ variableId: `v_${key}`, modeId: 'm_base', value: px(value) });
  } else if (/^(text|weight|line-height|font)/.test(key)) {
    const num = px(value) ?? (/^\d+(\.\d+)?$/.test(value) ? Number(value) : null);
    variables.push({ action: 'CREATE', id: `v_${key}`, name: `type/${key}`, variableCollectionId: 'c_type', resolvedType: num === null ? 'STRING' : 'FLOAT', codeSyntax: { WEB: `var(${name})` } });
    modeValues.push({ variableId: `v_${key}`, modeId: 'm_base', value: num === null ? value : num });
  }
}
const figmaPayload = {
  _meta: {
    source: 'hub69/ui/public/design-tokens.json',
    sourceVersion: tokens.version,
    target: 'Figma Variables REST POST /v1/files/:file_key/variables (Enterprise + Full seat + file_variables:write) HOẶC Figma MCP remote (use_figma) HOẶC nhập tay',
    status: 'DRAFT • SANDBOX PRACTICE • chưa ghi vào Figma',
    note: 'id dạng v_/c_/m_ là temp id nội bộ của payload Figma, KHÔNG phải Canonical ID CFP+.',
  },
  variableCollections: collections.map((c) => ({ action: 'CREATE', id: c.id, name: c.name, initialModeId: c.modes[0].id })),
  variableModes: collections.flatMap((c) => c.modes.slice(1).map((m) => ({ action: 'CREATE', id: m.id, name: m.name, variableCollectionId: c.id }))),
  variables,
  variableModeValues: modeValues,
};

// ---------- 2. Contrast audit (WCAG 2.x) ----------
const lum = (hex) => {
  const { r, g, b } = hexToRgb(hex);
  const ch = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b);
};
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return Math.round(((x + 0.05) / (y + 0.05)) * 100) / 100; };
const pairs = [
  ['HUB69 1.1.0', '--ink', '--paper'], ['HUB69 1.1.0', '--ink', '--surface'], ['HUB69 1.1.0', '--muted', '--paper'],
  ['HUB69 1.1.0', '--muted', '--surface'], ['HUB69 1.1.0', '--on-accent', '--green'], ['HUB69 1.1.0', '--green', '--surface'],
  ['HUB69 1.1.0', '--amber', '--warning-surface'], ['HUB69 1.1.0', '--ink', '--lime'], ['HUB69 1.1.0', '--line', '--surface'],
].map(([set, fg, bg]) => ({ set, fg, bg, fgHex: vars[fg], bgHex: vars[bg], ratio: ratio(vars[fg], vars[bg]) }));
// Bảng màu styles.css gốc của website (main @ 8356163) — để thấy độ lệch giữa hai nguồn.
const root = { '--ink': '#101418', '--muted': '#5d6670', '--line': '#dfe5e8', '--surface': '#f5f8f7', '--accent': '#117a65', '--accent-dark': '#0b5c4c', white: '#ffffff' };
pairs.push(
  ...[['--ink', '--surface'], ['--muted', '--surface'], ['white', '--accent'], ['white', '--accent-dark'], ['--accent', 'white']]
    .map(([fg, bg]) => ({ set: 'styles.css gốc (main)', fg, bg, fgHex: root[fg], bgHex: root[bg], ratio: ratio(root[fg], root[bg]) })),
);
for (const p of pairs) {
  p.AA_text = p.ratio >= 4.5 ? 'PASS' : 'FAIL';
  p.AA_large_or_ui = p.ratio >= 3 ? 'PASS' : 'FAIL';
}
const audit = { standard: 'WCAG 2.x contrast ratio; AA text ≥ 4.5, AA large text/UI ≥ 3', pairs };

// ---------- 3. 100 gian hàng HSTDN Hoa Kỳ (nháp, không cấp ID) ----------
const booths = [];
for (const g of us100) {
  g.items.forEach((name, i) => {
    booths.push({
      boothSlot: `US-${g.group}-${String(i + 1).padStart(2, '0')}`,
      displayName: name,
      sourceGroup: { order: g.group, label: g.name },
      market: 'US',
      platforms: { website9397: 'booth-card', tmtc8682: 'listing + RFQ', forum3374: 'thread' },
      tradeDirection: ['US→Global', 'Global→US'],
      transactionTypes: ['SELL', 'BUY', 'TRADE', 'RFQ', 'QUOTE', 'SUPPLY'],
      ids: { enterpriseId: null, countryId: null, parent: null, did: null, canonical: null },
      legalNameVerified: false,
      officialUrl: null,
      ads: { status: 'NOT STARTED', creativeOwner: 'Canva / Muse (đề xuất)', claimsRequireEvidence: true },
      status: 'DRAFT • CHƯA LIÊN HỆ • KHÔNG PHẢI ĐỐI TÁC',
    });
  });
}
const boothDoc = {
  _meta: {
    source: 'Notion • Hoa Kỳ 🇺🇸 • 100 Doanh nghiệp lớn ưu tiên CFP+ • https://app.notion.com/p/3e4caac9a5578151ae45d6204c29c1c8',
    fieldTemplate: 'Notion • TMTC 8682 • Mẫu Chuẩn Sản Phẩm • Hàng Hóa • Tài Sản v0.1 • https://app.notion.com/p/3e5caac9a55781288304db5cf5b9eb9a',
    rule: 'boothSlot chỉ là vị trí hiển thị sandbox, KHÔNG phải Canonical/Enterprise ID. ID gọi lại từ Registry khi đối chiếu; không cấp trùng. Không dùng logo/nhãn hiệu khi chưa có quyền.',
    count: booths.length,
  },
  booths,
};

const out = (f, o) => writeFileSync(join(here, f), JSON.stringify(o, null, 2) + '\n');
out('figma-variables.json', figmaPayload);
out('evidence/contrast-audit.json', audit);
out('hstdn-us-100-booths.json', boothDoc);
console.log(`variables=${variables.length} collections=${collections.length} contrastPairs=${pairs.length} fails=${pairs.filter((p) => p.AA_text === 'FAIL').length} booths=${booths.length}`);
for (const p of pairs) console.log(`${p.set.padEnd(22)} ${p.fg}/${p.bg} ${p.ratio} text:${p.AA_text} ui:${p.AA_large_or_ui}`);
