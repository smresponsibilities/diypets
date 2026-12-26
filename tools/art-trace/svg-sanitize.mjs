// Standalone sanitizer for raster->SVG trace candidates.
// Strips unsafe SVG nodes/attributes and external refs, with no DOM or npm
// dependency so it runs on hosted CI and in the Kaggle kernel bundle.
const ALLOWED_TAGS = new Set([
  'svg', 'g', 'defs', 'clipPath', 'pattern', 'use', 'rect', 'circle', 'ellipse',
  'line', 'polyline', 'polygon', 'path', 'text', 'tspan', 'linearGradient',
  'radialGradient', 'stop', 'mask', 'title', 'desc',
]);
const DROP_WITH_CONTENT = ['script', 'style', 'foreignObject', 'iframe', 'image', 'object', 'embed'];
const URL_ATTR_VALUE = /\burl\(\s*['"]?(?!#)/i;

function escapeAttr(value) {
  return String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;');
}

export function sanitizeSvg(svgText, { name = 'trace' } = {}) {
  if (typeof svgText !== 'string' || !/<svg\b/i.test(svgText)) {
    throw new Error(`sanitizeSvg(${name}): missing <svg> root`);
  }
  let removed = 0;
  let svg = svgText;

  for (const tag of DROP_WITH_CONTENT) {
    const paired = new RegExp(`<${tag}\\b[^>]*>[\\s\\S]*?<\\/${tag}\\s*>`, 'gi');
    svg = svg.replace(paired, () => { removed += 1; return ''; });
    const selfClosing = new RegExp(`<${tag}\\b[^>]*\\/?>`, 'gi');
    svg = svg.replace(selfClosing, () => { removed += 1; return ''; });
  }

  svg = svg.replace(/<([a-zA-Z][\w:-]*)(\s[^<>]*?)?(\/?)>/g, (whole, tag, attrs = '', selfClose) => {
    if (!ALLOWED_TAGS.has(tag)) {
      removed += 1;
      return '';
    }
    let cleanAttrs = '';
    const attrRe = /([a-zA-Z_:][\w:.-]*)\s*=\s*"([^"]*)"/g;
    let match;
    while ((match = attrRe.exec(attrs)) !== null) {
      const [, attrName, attrValue] = match;
      if (/^on/i.test(attrName)) { removed += 1; continue; }
      if (/^(href|xlink:href|src)$/i.test(attrName) && !attrValue.trim().startsWith('#')) {
        removed += 1;
        continue;
      }
      if (URL_ATTR_VALUE.test(attrValue)) { removed += 1; continue; }
      cleanAttrs += ` ${attrName}="${escapeAttr(attrValue)}"`;
    }
    return `<${tag}${cleanAttrs}${selfClose ? ' /' : ''}>`;
  });

  svg = svg.replace(/<\/([a-zA-Z][\w:-]*)\s*>/g, (whole, tag) => {
    if (!ALLOWED_TAGS.has(tag)) { removed += 1; return ''; }
    return whole;
  });

  if (/<script|<foreignObject|onload=|javascript:/i.test(svg)) {
    throw new Error(`sanitizeSvg(${name}): unsafe content survived sanitization`);
  }

  const opens = (svg.match(/<svg\b/gi) || []).length;
  const closes = (svg.match(/<\/svg>/gi) || []).length;
  if (opens !== 1 || closes !== 1) {
    throw new Error(`sanitizeSvg(${name}): malformed svg root (opens=${opens}, closes=${closes})`);
  }

  return { svg: svg.trim(), issues: [], removed, snapped: 0 };
}
