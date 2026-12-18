import { useEffect, useRef } from 'react';

/**
 * Run `refresh` every `intervalMs` while the tab is visible, and once as soon as
 * the user comes back to the tab. A run that is still going is never overlapped.
 * It does not run on mount: load the first data in the component itself.
 */
export function usePolling(refresh: () => Promise<void>, intervalMs: number) {
  const latest = useRef(refresh);
  useEffect(() => {
    latest.current = refresh;
  });

  useEffect(() => {
    let running = false;
    const tick = async () => {
      if (document.hidden || running) return;
      running = true;
      try {
        await latest.current();
      } finally {
        running = false;
      }
    };
    const timer = setInterval(tick, intervalMs);
    document.addEventListener('visibilitychange', tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', tick);
    };
  }, [intervalMs]);
}
