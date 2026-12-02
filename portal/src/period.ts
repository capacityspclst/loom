// One reporting period for the console. Changing it on Home, AI usage or
// Compliance carries to the others, and the choice is kept in this browser.
import { useEffect, useState } from "react";

const KEY = "posterra.period";
const EVENT = "posterra:period";
export const DEFAULT_PERIOD = 30;

function read(): number {
  try {
    const v = Number(window.localStorage.getItem(KEY));
    return Number.isFinite(v) && v > 0 ? v : DEFAULT_PERIOD;
  } catch {
    return DEFAULT_PERIOD;
  }
}

export function usePeriod(): [number, (days: number) => void] {
  const [days, setDays] = useState(read);
  useEffect(() => {
    const sync = () => setDays(read());
    window.addEventListener(EVENT, sync);
    return () => window.removeEventListener(EVENT, sync);
  }, []);
  const set = (d: number) => {
    try {
      window.localStorage.setItem(KEY, String(d));
    } catch {
      /* kept for this page only */
    }
    setDays(d);
    window.dispatchEvent(new Event(EVENT));
  };
  return [days, set];
}

export const periodLabel = (days: number) => (days === 365 ? "Last 12 months" : `Last ${days} days`);
