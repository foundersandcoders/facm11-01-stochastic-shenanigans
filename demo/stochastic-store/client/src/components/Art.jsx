import { glyphMarkup, hueOf } from '../art.js';

// The markup comes from static templates in art.js plus a number, never from
// product copy or user input, so setting it as HTML is safe.
export default function Art({ glyph, hue, label = '' }) {
  const h = hueOf(hue);
  // Informative when labelled; otherwise purely decorative and hidden from assistive tech.
  const a11y = label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': 'true', focusable: 'false' };
  return (
    <svg
      className="art"
      viewBox="0 0 200 200"
      {...a11y}
      style={{ '--a': `hsl(${h} 90% 58%)`, '--b': `hsl(${h} 85% 84%)` }}
      dangerouslySetInnerHTML={{ __html: glyphMarkup(glyph) }}
    />
  );
}
