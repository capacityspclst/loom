# Public demo

A copy of the Posterra Admin Console that anyone can click around, with no install behind it. It shows a sample organisation, Acme (90 days of usage and spend, agents, policies, compliance, connections, key requests and alerts), as **demo mode** does in a real install, but:

- it is plain static files: no Platform API, database, sign-in, gateway or models, so there is nothing to break and nothing that costs money to run;
- it is always in demo mode, signed in as a sample platform admin who sees every page;
- nothing can be changed: every save, approval or delete says it's a demo, and downloads are stopped;
- it makes no network calls besides loading its own files;
- **Studio** (the agent builder) isn't included, because it is a real application. Its links say so.

## Build it

```bash
cd portal
npm ci
npm run build:demo     # writes portal/dist-demo/
```

`build:demo` builds the console with `VITE_DEMO_ONLY=1` (`portal/.env.demo`), copies the theme from `deploy/helm/loom/theme/`, and adds a `_headers` file for Cloudflare Pages (security headers, long caching for hashed assets). The release notes on its Releases page come from `CHANGELOG.md` at build time. A normal `npm run build` contains none of this.

CI builds it on every pull request, so it can't silently break.

## The guided tour

The demo opens with a short tour the first time someone visits. It has eight steps, from AI estate to the executive report, and each one opens a page and says what to look at. To send someone straight into the tour, use a link ending in `?tour`, for example `https://demo.thebayesgroup.com/?tour`. The **Take the tour** button in the demo banner starts it again. The steps and their wording are in `portal/src/demo/Tour.tsx`.

## Host it on Cloudflare Workers

Cloudflare's current **Workers & Pages → Create → Workers → Import a repository** flow. Pick the `capacityspclst/posterra` repository, then:

| Setting | Value |
|---|---|
| Project name | `posterra-demo` (must match `name` in `portal/wrangler.jsonc`) |
| Build command | `npm ci && npm run build:demo` |
| Deploy command | `npx wrangler deploy` |
| Non-production branch deploy command | `npx wrangler versions upload` |
| Path | `portal` |
| Build variable | `NODE_VERSION` = `22` |

`portal/wrangler.jsonc` serves `dist-demo/` as static assets, with `index.html` for any page address. The `_headers` file applies too. Then **Settings → Domains & Routes → Add → Custom domain**: `demo.thebayesgroup.com`.

## Or on Cloudflare Pages

Done once, in the Cloudflare dashboard (choose **Looking to deploy Pages?** on the create screen):

1. **Workers & Pages → Create → Pages → Connect to Git**, and pick the `capacityspclst/posterra` repository.
2. Build settings:

   | Setting | Value |
   |---|---|
   | Production branch | `main` |
   | Framework preset | None |
   | Root directory | `portal` |
   | Build command | `npm ci && npm run build:demo` |
   | Build output directory | `dist-demo` |
   | Environment variable | `NODE_VERSION` = `22` |

3. Save and deploy. Cloudflare gives it a `*.pages.dev` address.
4. **Custom domains → Set up a custom domain**: `demo.thebayesgroup.com` (or another subdomain). Because thebayesgroup.com's DNS is already on Cloudflare, it adds the record for you.

From then on every merge to `main` updates the demo. Pages serves `index.html` for any page address (such as `/gateway`), so links to a page work.

Host it on its own subdomain, not under a path such as `thebayesgroup.com/posterra`: the console expects to sit at the root of its address.

Optional: to keep search engines out, add `X-Robots-Tag: noindex` under `/*` in `portal/scripts/demo-assets.mjs`.
