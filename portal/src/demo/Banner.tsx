// Shown on every page while demo mode is on, so nobody mistakes the sample
// organisation for this install. Downloads of real data are stopped too.
import { useEffect, useState } from "react";
import { DEMO_BLOCKED, setDemo } from ".";

export function DemoBanner() {
  const [note, setNote] = useState("");
  useEffect(() => {
    // Exports and evidence packs are plain links to the API: stop them, since
    // they would download this install's real data, not the demo's.
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[href^='/api/']");
      if (!a) return;
      e.preventDefault();
      setNote(DEMO_BLOCKED);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);
  return (
    <div className="demo-banner" role="status">
      <span className="demo-pill">Demo</span>
      <span className="demo-text">
        {note || "You're looking at a sample organisation, Acme. This install's data is unchanged, and changes are turned off."}
      </span>
      <button className="btn btn-secondary demo-exit" onClick={() => setDemo(false)}>
        Leave demo
      </button>
    </div>
  );
}
