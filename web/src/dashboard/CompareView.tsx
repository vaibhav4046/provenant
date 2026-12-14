import { statusWords } from "../metrics";
import type { CompareTokens } from "../types";
import { ErrorNote, num, safeUrl } from "../ui";
import { RuleCapsule, useRuleTitles } from "./kit";

export function CompareView({ data, error }: { data?: CompareTokens; error?: string }) {
  const ruleTitles = useRuleTitles();
  if (error) return <ErrorNote message={`Comparison failed. ${error}`} />;
  if (!data) return null;
  const p = data.provenant;
  const v = data.vector_rag;
  const vOk = !("available" in v);
  return (
    <section className="panel glass" aria-labelledby="cmp-title">
      <h2 id="cmp-title">Provenant vs vector search, same question</h2>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col" />
              <th scope="col" className="r">
                Provenant
              </th>
              <th scope="col" className="r">
                Vector search
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Tokens to read</th>
              <td className="r num">{num(p.packet_tokens)}</td>
              <td className="r num">{vOk ? num(v.context_tokens) : "–"}</td>
            </tr>
            <tr>
              <th scope="row">Evidence items</th>
              <td className="r num">{num(p.records)}</td>
              <td className="r num">{vOk ? num(v.chunks) : "–"}</td>
            </tr>
            <tr>
              <th scope="row">Linked facts</th>
              <td className="r num">{num(p.graph_edges)}</td>
              <td className="r num">{vOk ? num(v.graph_edges) : "–"}</td>
            </tr>
            <tr>
              <th scope="row">Outdated facts caught</th>
              <td className="r num">{num(p.superseded_edges)}</td>
              <td className="r num">{vOk ? num(v.superseded_edges) : "–"}</td>
            </tr>
            <tr>
              <th scope="row">Status</th>
              <td className="r">{statusWords(p.status)}</td>
              <td className="r">{vOk ? "always answers" : "–"}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {p.rules.length > 0 && (
        <p className="gov">
          <span className="fine">Risk rules triggered:</span>
          {p.rules.map((r) => (
            <RuleCapsule key={r} id={r} title={ruleTitles[r]} />
          ))}
        </p>
      )}
      {!vOk && <p className="fine">Vector search unavailable: {v.reason ?? "no vector index is loaded on this server"}.</p>}
      {vOk && v.top_sources.length > 0 && (
        <details className="triples">
          <summary>Vector search top sources</summary>
          <ul className="plain">
            {v.top_sources.map((u) => (
              <li key={u}>
                {safeUrl(u) ? (
                  <a className="link" href={safeUrl(u)} target="_blank" rel="noopener noreferrer">
                    {u}
                  </a>
                ) : (
                  u
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
