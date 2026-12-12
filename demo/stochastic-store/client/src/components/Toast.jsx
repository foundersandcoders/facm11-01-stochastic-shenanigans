import { useEffect, useState } from 'react';
import { useToast } from '../hooks.js';

export default function Toast() {
  const { message, id } = useToast();
  const [shown, setShown] = useState(false);

  useEffect(() => {
    if (!id) return undefined;
    setShown(true);
    const timer = setTimeout(() => setShown(false), 2600);
    return () => clearTimeout(timer);
  }, [id]);

  return (
    <div className={`toast${shown ? ' toast--show' : ''}`} id="toast" role="status" aria-live="polite">
      {message}
    </div>
  );
}
