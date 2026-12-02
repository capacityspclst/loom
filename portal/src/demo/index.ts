// Demo mode switch. Demo mode is per browser: it shows a sample organisation
// in place of this install's data, and turns changes off. Nothing is written
// to Posterra, so real records, the prompt record included, are never touched.
const KEY = "posterra.demo";
const EVENT = "posterra:demo";

export function isDemo(): boolean {
  try {
    return window.localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function setDemo(on: boolean) {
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
export const DEMO_PASSTHROUGH = ["/api/me", "/api/releases"];
