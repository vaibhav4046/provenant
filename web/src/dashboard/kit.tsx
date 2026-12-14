import { useMemo, type ReactNode } from "react";
import { api } from "../api";
import { useApi } from "../ui";
import { NodeGlyph, RuleChip } from "../ui/signature";
import "../ui/signature.css";

/** rule id -> plain title, from the live policy list. */
export function useRuleTitles(): Record<string, string> {
  const p = useApi(api.policies);
  return useMemo(
    () => Object.fromEntries([...(p.data?.builtin ?? []), ...(p.data?.custom ?? [])].map((r) => [r.rule_id, r.title])),
    [p.data],
  );
}

// Dashboard adapters over the shared signature kit (src/ui/signature.tsx, documented in web/DESIGN_SYSTEM.md).
export { RiskBar } from "../ui/signature";

/** A rule in plain words as a gradient capsule; the rule id is secondary (hover). */
export function RuleCapsule({ id, title }: { id: string; title?: string }) {
  return <RuleChip id={id} title={title} />;
}

type GlyphState = "ok" | "off" | "alert";

/** The kit's node-and-edge glyph with a plain-words tooltip; optional link and count. */
export function StatusGlyph({ state, tip, children, href }: { state: GlyphState; tip: string; children?: ReactNode; href?: string }) {
  const body = (
    <>
      <NodeGlyph state={state} size={22} tone={state === "alert" ? "amber" : "blue"} />
      {children}
      <span className="sr-only">{tip}</span>
    </>
  );
  return href ? (
    <a className={`glyph is-${state}`} href={href} data-tip={tip}>
      {body}
    </a>
  ) : (
    <span className={`glyph is-${state}`} data-tip={tip} tabIndex={0}>
      {body}
    </span>
  );
}
