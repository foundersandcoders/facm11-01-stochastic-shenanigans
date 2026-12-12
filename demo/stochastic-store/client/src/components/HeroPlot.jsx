// A bell curve with sample dots "dropping" into it (static, computed markup).
const curve = (x) => 170 - 120 * Math.exp(-(((x - 200) / 70) ** 2) / 2);

const DOTS = Array.from({ length: 46 }, (_, i) => {
  const x = 20 + ((i * 97) % 360);
  const y = curve(x) + ((i * 13) % 9) - 4;
  return { x, y: Number(y.toFixed(1)), r: 3 + (i % 3), delay: `${(i % 12) * 0.12}s` };
});
const PATH = Array.from({ length: 81 }, (_, i) => {
  const x = 20 + i * 4.5;
  return `${i ? 'L' : 'M'}${x.toFixed(1)} ${curve(x).toFixed(1)}`;
}).join(' ');

export default function HeroPlot() {
  return (
    <svg className="plot" viewBox="0 0 400 200" role="img" aria-label="A bell curve with scattered samples">
      <path className="plot__area" d={`${PATH} L380 170 L20 170 Z`} />
      <path className="plot__line" d={PATH} />
      <path className="plot__axis" d="M20 170H380" />
      {DOTS.map((d, i) => (
        <circle key={i} className="plot__dot" style={{ '--d': d.delay }} cx={d.x} cy={d.y} r={d.r} />
      ))}
      <text x="200" y="192" textAnchor="middle" className="plot__label">μ = you, probably</text>
    </svg>
  );
}
