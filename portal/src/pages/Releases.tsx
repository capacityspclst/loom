import { Fragment, type ReactNode } from "react";
import { api, type Release, type ReleaseHistory } from "../api";
import { Alert, Badge, Card, Empty, PageHeader, useLoad } from "../ui";

// The notes are CHANGELOG.md bullets. Render the little Markdown they use
// (**bold**, `code`, [links](url) and "#12" pull request references) as React
// elements, never as HTML.
const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|#\d+\b)/g;

function inline(text: string, repo: string): ReactNode[] {
  return text.split(INLINE).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i}>{inline(part.slice(2, -2), repo)}</strong>;
    if (part.startsWith("`") && part.endsWith("`") && part.length > 1) return <code key={i}>{part.slice(1, -1)}</code>;
    const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(part);
    if (link) {
      const href = /^https?:\/\//.test(link[2]) ? link[2] : `${repo}/blob/main/${link[2].replace(/^\.?\//, "")}`;
      return (
        <a key={i} href={href} target="_blank" rel="noreferrer">
          {link[1]}
        </a>
      );
    }
    const pr = /^#(\d+)$/.exec(part);
    if (pr && repo) {
      return (
        <a key={i} href={`${repo}/pull/${pr[1]}`} target="_blank" rel="noreferrer" title={`Pull request ${pr[1]}`}>
          #{pr[1]}
        </a>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

function longDate(iso: string): string {
  if (!iso) return "";
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
}

function ReleaseCard({ release, current, repo }: { release: Release; current: string; repo: string }) {
  const unreleased = release.version === "Unreleased";
  return (
    <Card
      className="release"
      title={
        <span className="row">
          <span>{unreleased ? "Unreleased" : `Posterra ${release.version}`}</span>
          {release.title && <span className="muted release-title">{release.title}</span>}
        </span>
      }
      actions={
        <span className="row">
          {release.version === current && <Badge tone="ok">Running</Badge>}
          {unreleased && <Badge tone="info">Not released yet</Badge>}
          {release.date && <span className="muted small">{longDate(release.date)}</span>}
        </span>
      }
    >
      {release.summary && <p className="release-summary">{inline(release.summary, repo)}</p>}
      {release.sections.map((s) => (
        <div key={s.name} className="release-section">
          <h3>{s.name}</h3>
          <ul>
            {s.items.map((item, i) => (
              <li key={i}>{inline(item, repo)}</li>
            ))}
          </ul>
        </div>
      ))}
    </Card>
  );
}

export default function Releases() {
  const { data, error, loading } = useLoad(() => api.get<ReleaseHistory>("/api/releases"));
  const releases = data?.releases ?? [];
  const latest = releases.find((r) => r.version !== "Unreleased");
  const behind = data && latest && latest.version !== data.current;

  return (
    <>
      <PageHeader
        title="Releases"
        lead={data ? `You're running Posterra ${data.current}. What changed in each release, newest first.` : "What changed in each release, newest first."}
        actions={
          data?.repository && (
            <a className="btn btn-secondary" href={`${data.repository}/blob/main/CHANGELOG.md`} target="_blank" rel="noreferrer">
              Changelog on GitHub ↗
            </a>
          )
        }
      />
      <Alert>{error}</Alert>
      {behind && (
        <Alert tone="info">
          These notes go up to {latest.version}, but the Platform API reports {data.current}. The console and the Platform API image may be from different builds.
        </Alert>
      )}
      {!loading && !error && releases.length === 0 && <Empty>No release notes were found in this build.</Empty>}
      <div className="stack">
        {releases.map((r) => (
          <ReleaseCard key={r.version} release={r} current={data?.current ?? ""} repo={data?.repository ?? ""} />
        ))}
      </div>
    </>
  );
}
