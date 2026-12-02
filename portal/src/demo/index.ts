// Demo mode switch. Demo mode is per browser: it shows a sample organisation
// in place of this install's data, and turns changes off. Nothing is written
// to Posterra, so real records, the prompt record included, are never touched.
const KEY = "posterra.demo";
const EVENT = "posterra:demo";

// The public demo (npm run build:demo): a static copy of the console with no
// Platform API behind it. It is always in demo mode and can't leave it.
export const DEMO_ONLY = import.meta.env.VITE_DEMO_ONLY === "1";

export function isDemo(): boolean {
  if (DEMO_ONLY) return true;
  try {
    return window.localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function setDemo(on: boolean) {
  if (DEMO_ONLY) return;
  try {
    if (on) window.localStorage.setItem(KEY, "1");
    else window.localStorage.removeItem(KEY);
  } catch {
    /* storage blocked: demo mode can't be kept */
  }
  window.dispatchEvent(new Event(EVENT));
  // Every page reloads its data from the new source.
  window.location.reload();
}

export const DEMO_BLOCKED = "This is demo data, so changes are turned off. Leave demo mode to make changes.";

// Endpoints that always show this install: who is signed in, and its releases.
// The public demo has no install behind it, so it answers these too.
export const DEMO_PASSTHROUGH = DEMO_ONLY ? [] : ["/api/me", "/api/releases"];

export const DEMO_ONLY_BLOCKED = "This is a demo of Posterra with a sample organisation, so nothing here can be changed.";
export const STUDIO_DEMO_NOTE = "Posterra Studio, where people build agents, runs in a real install. The demo shows the console only.";
