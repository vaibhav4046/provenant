import { api } from "../api";
import type { ScheduledJob } from "../types";
import { ArrowIcon, CountUp, Skeleton, relTime, useApi, usePoll } from "../ui";
import { Overview } from "./Overview";
import { useWaiting } from "./waiting";

/** Earliest upcoming run among jobs that are switched on. */
function nextJob(jobs: ScheduledJob[]): ScheduledJob | undefined {
  return jobs
    .filter((j) => j.enabled && j.next_run && !Number.isNaN(Date.parse(j.next_run)))
    .sort((a, b) => Date.parse(a.next_run!) - Date.parse(b.next_run!))[0];
}

export function Today({ refreshKey }: { refreshKey: number }) {
  const waiting = useWaiting(refreshKey);
  const activity = useApi(api.activity);
  usePoll(activity.reload, 15000);
  const n = waiting.n;
  const act = activity.data;
  const next = act ? nextJob(act.scheduled) : undefined;
  const oldest = waiting.oldestHours;
  const actLoading = activity.loading && !act;

  return (
    <div className="stack">
      <section className="today" aria-label="At a glance">
        <article className={`today-card ${n ? "is-hot" : ""}`}>
          <h2 className="today-label">Waiting for you</h2>
          {n === undefined ? (
            waiting.error ? <p className="today-note">Could not load the queue. {waiting.error}</p> : <Skeleton rows={2} />
          ) : (
            <>
              <p className="today-big num">
                <CountUp value={n} />
                {waiting.label?.endsWith("+") && "+"}
              </p>
              <p className="today-note">
                {n === 0
                  ? "Nothing needs your OK. Risky answers will show up here."
                  : oldest
                    ? `Oldest has waited ${oldest < 1 ? "under an hour" : `${Math.round(oldest)} h`}.`
                    : "Answers held until a person signs off."}
              </p>
              {n > 0 && (
                <a className="btn btn-primary btn-go" href="#/dashboard/inbox">
                  Review now <ArrowIcon />
                </a>
              )}
            </>
          )}
        </article>

        <article className="today-card">
          <h2 className="today-label">Running now</h2>
          {actLoading ? (
            <Skeleton rows={2} />
          ) : act ? (
            <>
              <p className="today-big num">
                {act.running.length > 0 && <span className="live-dot" aria-hidden="true" />}
                <CountUp value={act.running.length} />
              </p>
              <p className="today-note">
                {act.running.length ? act.running.map((r) => r.label).slice(0, 2).join(", ") : "Nothing is running right now."}
              </p>
            </>
          ) : (
            <p className="today-note">Live job tracking is not available on this server yet.</p>
          )}
          <a className="link today-link" href="#/dashboard/activity">
            See all activity
          </a>
        </article>

        <article className="today-card">
          <h2 className="today-label">Next scheduled job</h2>
          {actLoading ? (
            <Skeleton rows={2} />
          ) : next ? (
            <>
              <p className="today-name">{next.name}</p>
              <p className="today-note">
                {relTime(next.next_run)} · {next.schedule}
              </p>
            </>
          ) : (
            <p className="today-note">{act ? "No jobs are scheduled. Turn one on in Activity." : "Scheduled jobs are not available on this server yet."}</p>
          )}
          <a className="link today-link" href="#/dashboard/activity">
            Manage jobs
          </a>
        </article>
      </section>
      <Overview />
    </div>
  );
}
