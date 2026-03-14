import { useState, useEffect, useRef } from 'react';

function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3);
}

export function useAnimatedCounter(target: string | number): string {
  const [display, setDisplay] = useState(String(target));
  const rafRef = useRef<number>(0);

  useEffect(() => {
    const raw = String(target);
    const match = raw.match(/^([\d,.]+)(.*)$/);
    if (!match) {
      setDisplay(raw);
      return;
    }

    const numStr = match[1].replace(/,/g, '');
    const suffix = match[2] || '';
    const end = parseFloat(numStr);

    if (isNaN(end) || end === 0) {
      setDisplay(raw);
      return;
    }

    const isInteger = !numStr.includes('.');
    const decimals = isInteger ? 0 : (numStr.split('.')[1]?.length || 0);
    const duration = 600;
    const start = performance.now();

    const animate = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      const eased = easeOutCubic(progress);
      const current = eased * end;

      const formatted = isInteger
        ? Math.round(current).toLocaleString()
        : current.toFixed(decimals);

      setDisplay(formatted + suffix);

      if (progress < 1) {
        rafRef.current = requestAnimationFrame(animate);
      }
    };

    rafRef.current = requestAnimationFrame(animate);

    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [target]);

  return display;
}
