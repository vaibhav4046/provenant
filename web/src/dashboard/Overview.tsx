import { api } from "../api";
import { Async, CountUp, Empty, Metric, ms, num, useApi } from "../ui";
import { statusWords } from "../metrics";
import { BenchmarkPanel } from "./BenchmarkPanel";

export function Overview() {
  const usage = useApi(api.usage);
  return (
    <div className="stack">
      <section aria-labelledby="usage-title" className="panel glass">
        <div className="panel-head">
          <h2 id="usage-title">Live usage</h2>
          <button type="button" className="btn btn-quiet" onClick={usage.reload} disabled={usage.loading}>
            Refresh
          </button>
        </div>
        <Async load={usage} label="Loading usage">
          {(u) =>
            u.total_calls === 0 ? (
              <Empty>No requests yet. Ask a question in Ask to get started.</Empty>
            ) : (
              <>
                <dl className="kpis">
                  <Metric
                    hero
                    label="Requests answered with no AI cost"
                    value={<span className="num"><CountUp value={u.zero_llm_token_calls} /></span>}
                    note={
                      <>
                        of <span className="num">{num(u.total_calls)}</span> requests in total
                      </>
                    }
                  />
                  <Metric label="Reading saved for your AI (tokens)" value={<span className="num"><CountUp value={u.prompt_tokens_saved_vs_rag} /></span>} />
                  <Metric
                    label="Served from cache"
                    value={<span className="num"><CountUp value={u.cache_hit_rate_pct} format={(x) => `${(x ?? 0).toFixed(1)}%`} /></span>}
                    note={
                      <>
                        <span className="num">{num(u.cache_hits)}</span> hits
                      </>
                    }
                  />
                  <Metric label="Typical time, cached" value={<span className="num">{ms(u.warm_p50_ms)}</span>} />
                  <Metric label="Typical time, first run" value={<span className="num">{ms(u.cold_p50_ms)}</span>} />
                  <Metric label="Data / rules version" value={<span className="num">{u.corpus_epoch} / {u.policy_epoch}</span>} />
                </dl>
                {Object.keys(u.by_status).length > 0 && (
                  <ul className="status-list" aria-label="Requests by outcome">
                    {Object.entries(u.by_status)
                      .sort((a, b) => b[1] - a[1])
                      .map(([k, v]) => (
                        <li key={k}>
                          <span className="status-name">{statusWords(k)}</span>
                          <span className="num">{num(v)}</span>
                        </li>
                      ))}
                  </ul>
                )}
              </>
            )
          }
        </Async>
      </section>
      <BenchmarkPanel />
    </div>
  );
}
