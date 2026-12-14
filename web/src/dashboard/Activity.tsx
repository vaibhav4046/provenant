import { useState } from "react";
import { api } from "../api";
import type { Activity as ActivityData, ScheduledJob } from "../types";
import { ErrorNote, Skeleton, clock, ms, relTime, useApi, usePoll, type Load } from "../ui";

const RESULT: Record<string, { text: string; tone: string }> = {
  ok: { text: "Worked", tone: "ok" },
  failed: { text: "Failed", tone: "failed" },
  attention: { text: "Needs a look", tone: "failed" },
  running: { text: "Running", tone: "running" },
  never: { text: "Not run yet", tone: "never" },
};
/** Unknown statuses from the server still read as words, never as "Not run yet". */
const resultOf = (s: string) => RESULT[s] ?? { text: s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " "), tone: "never" };

function Unavailable({ load }: { load: Load<ActivityData> }) {
  if (load.status === 404)
    return <p className="state state-empty">This server does not report activity yet. It will appear here as soon as it does.</p>;
  return <ErrorNote message={`Could not load activity. ${load.error}`} onRetry={load.reload} />;
}

function JobCard({ job, onChanged }: { job: ScheduledJob; onChanged: () => void }) {
  const [enabled, setEnabled] = useState(job.enabled);
  const [busy, setBusy] = useState<"run" | "toggle" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState(false);
  const r = resultOf(job.last_status);
  const running = job.last_status === "running" || started;

  async function toggle() {
    const next = !enabled;
    setEnabled(next); // optimistic; rolled back below if the server says no
    setBusy("toggle");
    setError(null);
    try {
      setEnabled((await api.setScheduleEnabled(job.id, next)).enabled);
      onChanged();
    } catch (e) {
      setEnabled(!next);
      setError(`Could not ${next ? "resume" : "pause"} this job. ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  }

  async function runNow() {
    setBusy("run");
    setError(null);
    try {
      await api.runSchedule(job.id);
      setStarted(true);
      onChanged();
    } catch (e) {
      setError(`Could not start this job. ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <li className={`job-card ${enabled ? "" : "is-paused"}`}>
      <div className="job-main">
        <h3 className="job-name">{job.name}</h3>
        <p className="job-what">{job.what}</p>
        <dl className="job-meta">
          <div>
            <dt>Runs</dt>
            <dd>{job.schedule}</dd>
          </div>
          <div>
            <dt>Last run</dt>
            <dd>
              {job.last_run ? relTime(job.last_run) : "Never"}{" "}
              <span className={`job-result is-${running ? "running" : r.tone}`}>{running ? "Running" : r.text}</span>
            </dd>
          </div>
          <div>
            <dt>Next run</dt>
            <dd>{enabled ? relTime(job.next_run) : "Paused"}</dd>
          </div>
        </dl>
        {job.last_output && (
          <p className="job-output fine" title={job.last_output}>
            {job.last_output}
          </p>
        )}
        {error && <ErrorNote message={error} />}
      </div>
      <div className="job-actions">
        <button
          type="button"
          className="btn btn-quiet"
          onClick={runNow}
          disabled={!job.can_run_now || running || busy !== null || !enabled}
          title={!enabled ? "Resume the job to run it" : undefined}
        >
          {busy === "run" ? "Starting…" : running ? "Running…" : "Run now"}
        </button>
        <button type="button" role="switch" aria-checked={enabled} className="switch" onClick={toggle} disabled={busy !== null}>
          <span className="switch-track" aria-hidden="true">
            <span className="switch-thumb" />
          </span>
          {enabled ? "On" : "Paused"}
          <span className="sr-only"> {job.name}</span>
        </button>
      </div>
    </li>
  );
}

export function Activity() {
  const load = useApi(api.activity);
  usePoll(load.reload, 5000);
  const a = load.data;
  const first = load.loading && !a;

  if (!a && !first)
    return (
      <section className="panel glass" aria-labelledby="act-off">
        <h2 id="act-off">Activity</h2>
        <Unavailable load={load} />
      </section>
    );

  return (
    <div className="stack">
      <section className="panel glass" aria-labelledby="run-title">
        <div className="panel-head">
          <h2 id="run-title">
            Running now {a && a.running.length > 0 && <span className="live-dot" aria-hidden="true" />}
          </h2>
          <span className="fine">Updates every 5 seconds</span>
        </div>
        {first ? (
          <Skeleton rows={2} label="Loading running jobs" />
        ) : !a ? null : a.running.length === 0 ? (
          <p className="state state-empty">Nothing is running right now. Jobs below start on their own, or press Run now.</p>
        ) : (
          <ul className="run-list">
            {a.running.map((r) => (
              <li key={r.id}>
                <span className="live-dot" aria-hidden="true" />
                <span className="run-label">{r.label}</span>
                <span className="run-detail">{r.detail}</span>
                <span className="fine">started {relTime(r.started)}</span>
              </li>
            ))}
          </ul>
        )}
        {a && load.error && <ErrorNote message={`Showing the last update. ${load.error}`} onRetry={load.reload} />}
      </section>

      <section className="panel glass" aria-labelledby="sched-title">
        <h2 id="sched-title">Scheduled jobs</h2>
        {first ? (
          <Skeleton rows={4} label="Loading scheduled jobs" />
        ) : !a ? null : a.scheduled.length === 0 ? (
          <p className="state state-empty">No jobs are scheduled. They appear here once the server sets them up.</p>
        ) : (
          <ul className="job-list">
            {a.scheduled.map((j) => (
              <JobCard key={`${j.id}-${j.enabled}-${j.last_run}`} job={j} onChanged={load.reload} />
            ))}
          </ul>
        )}
      </section>

      <section className="panel glass" aria-labelledby="recent-title">
        <h2 id="recent-title">Recent activity</h2>
        {first ? (
          <Skeleton rows={5} label="Loading recent activity" />
        ) : !a ? null : a.recent.length === 0 ? (
          <p className="state state-empty">Nothing has happened yet. Ask a question in Ask to see it here.</p>
        ) : (
          <ol className="recent">
            {a.recent.slice(0, 25).map((e, i) => (
              <li key={`${e.ts}-${i}`}>
                <time className="num" dateTime={e.ts} title={e.ts}>
                  {clock(e.ts)}
                </time>
                <span className="recent-what">{e.what}</span>
                <span className="recent-result">{e.result}</span>
                <span className="num recent-ms">{ms(e.ms)}</span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
