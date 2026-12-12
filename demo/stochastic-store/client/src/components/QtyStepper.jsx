import { useCallback, useEffect, useRef, useState } from 'react';

// Typing only changes the box; the value is committed on the native `change`
// event (blur or Enter) or by the buttons, then clamped to min..max.
export default function QtyStepper({ value, min = 1, max = 10, label, onChange }) {
  const [draft, setDraft] = useState(String(value));
  const input = useRef(null);
  const latest = useRef({ min, max, onChange });
  latest.current = { min, max, onChange };

  useEffect(() => setDraft(String(value)), [value]);

  const commit = useCallback((n) => {
    const { min: lo, max: hi, onChange: report } = latest.current;
    const next = Math.max(lo, Math.min(hi, Number.isFinite(n) ? n : lo));
    setDraft(String(next));
    report(next);
  }, []);

  useEffect(() => {
    const el = input.current;
    const onNativeChange = () => commit(Math.trunc(Number(el.value)));
    el.addEventListener('change', onNativeChange);
    return () => el.removeEventListener('change', onNativeChange);
  }, [commit]);

  return (
    <div className="stepper">
      <button type="button" aria-label={`Decrease quantity of ${label}`} data-testid="qty-dec" onClick={() => commit(Number(input.current.value) - 1)}>
        −
      </button>
      <input
        ref={input}
        type="number"
        min={min}
        max={max}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        aria-label={label}
        data-testid="qty-input"
      />
      <button type="button" aria-label={`Increase quantity of ${label}`} data-testid="qty-inc" onClick={() => commit(Number(input.current.value) + 1)}>
        +
      </button>
    </div>
  );
}
