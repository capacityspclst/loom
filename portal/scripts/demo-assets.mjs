// After `vite build --mode demo`: copy the theme (served by the Platform API in
// a real install) next to the static demo, and add Cloudflare Pages headers.
import { cpSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "..", "dist-demo");
const theme = join(here, "..", "..", "deploy", "helm", "loom", "theme");
for (const f of ["loom-theme.css", "loom-mark.svg", "loom-mark-dark.svg"]) cpSync(join(theme, f), join(out, "theme", f));
writeFileSync(
  join(out, "_headers"),
  [
    "/*",
    "  X-Content-Type-Options: nosniff",
    "  Referrer-Policy: strict-origin-when-cross-origin",
    "  X-Frame-Options: SAMEORIGIN",
    "  Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self'; frame-ancestors 'self'",
    "/assets/*",
    "  Cache-Control: public, max-age=31536000, immutable",
    "",
  ].join("\n"),
);
console.log(`Static demo ready in ${out}`);
