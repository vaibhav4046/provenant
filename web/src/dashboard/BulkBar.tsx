import { useEffect, useRef, useState } from "react";
import type { BulkResult, Disposition } from "../types";
import { ACTIONS, actionOf, decideMany, summarise } from "./decisions";

export interface BulkDraft {
  reviewer: string;
  reason: string;
}

export const draftReady = (d: BulkDraft) => d.reviewer.trim().length > 0 && d.reason.trim().length >= 10;

/** Sticky bottom bar: one reviewer, one reason, five decisions for everything selected. */
export function BulkBar({
  count,
  draft,
  onDraft,
  onAction,
  onClear,
}: {
  count: number;
  draft: BulkDraft;
  onDraft: (d: BulkDraft) => void;
  onAction: (a: Disposition) => void;
  onClear: () => void;
}) {
  const ready = draftReady(draft);
  return (
    <div className="bulk-bar glass" role="region" aria-label="Decide for the selected answers">
      <p className="bulk-count">
        <strong className="num">{count}</strong> selected
        <button type="button" className="link bulk-clear" onClick={onClear}>
          Clear
        </button>
      </p>
      <label className="bulk-field">
        <span className="field-label">Reviewer</span>
        <input value={draft.reviewer} maxLength={80} placeholder="j.smith" onChange={(e) => onDraft({ ...draft, reviewer: e.target.value })} />
      </label>
      <label className="bulk-field bulk-reason">
        <span className="field-label">Reason</span>
        <input
          value={draft.reason}
          maxLength={2000}
          placeholder="Why, in a sentence (at least 10 characters)"
          onChange={(e) => onDraft({ ...draft, reason: e.target.value })}
        />
      </label>
      <div className="bulk-actions">
        {ACTIONS.map((a, i) => (
          <button
            key={a.id}
            type="button"
            className={`btn ${i === 0 ? "btn-primary" : "btn-quiet"}`}
            disabled={!ready}
            onClick={() => onAction(a.id)}
            title={ready ? undefined : "Add a reviewer and a reason first"}
          >
            {a.verb}
          </button>
        ))}
      </div>
    </div>
  );
}

type Phase = { kind: "confirm" } | { kind: "running"; done: number; total: number } | { kind: "done"; text: string; result: BulkResult };

/** Confirm sheet: repeats the count, then shows progress and a plain result. Decisions are audited, so no undo. */
export function ConfirmSheet({
  action,
  ids,
  draft,
  onClose,
  onFinished,
}: {
  action: Disposition | null;
  ids: string[];
  draft: BulkDraft;
  onClose: () => void;
  onFinished: (r: BulkResult) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "confirm" });
  const [human, setHuman] = useState(false);
  const a = action ? actionOf(action) : undefined;

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (action && !d.open) {
      setPhase({ kind: "confirm" });
      setHuman(false);
      d.showModal();
    }
    if (!action && d.open) d.close();
  }, [action]);

  async function go() {
    if (!action || !a) return;
    setPhase({ kind: "running", done: 0, total: ids.length });
    try {
      const r = await decideMany(ids, action, draft.reviewer.trim(), draft.reason.trim(), (done, total) =>
        setPhase({ kind: "running", done, total }),
      );
      setPhase({ kind: "done", text: summarise(r, a.past), result: r });
      onFinished(r);
    } catch (e) {
      const r = { done: 0, failed: ids.map((id) => ({ id, error: (e as Error).message })) };
      setPhase({ kind: "done", text: summarise(r, a.past), result: r });
      onFinished(r);
    }
  }

  const running = phase.kind === "running";
  const n = ids.length;
  return (
    <dialog
      ref={ref}
      className="sheet glass"
      aria-labelledby="sheet-title"
      onCancel={(e) => (running ? e.preventDefault() : onClose())}
    >
      {a && phase.kind === "confirm" && (
        <>
          <h2 id="sheet-title">
            {a.verb} {n} {n === 1 ? "answer" : "answers"}?
          </h2>
          <p className="sheet-recap">
            Recorded as <strong>{draft.reviewer.trim()}</strong>: “{draft.reason.trim()}”
          </p>
          <label className="check">
            <input type="checkbox" checked={human} onChange={(e) => setHuman(e.target.checked)} />I reviewed these {n} myself
          </label>
          <div className="sheet-actions">
            <button type="button" className="btn btn-quiet" onClick={onClose}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" disabled={!human} onClick={go}>
              {a.verb} {n}
            </button>
          </div>
        </>
      )}
      {running && (
        <div role="status">
          <h2 id="sheet-title">Recording {phase.total} decisions…</h2>
          <p className="state state-loading">
            <span className="spinner" aria-hidden="true" />
            {phase.done > 0 ? `${phase.done} of ${phase.total} done` : "Each one is written to the record."}
          </p>
        </div>
      )}
      {phase.kind === "done" && (
        <div role="status">
          <h2 id="sheet-title">{phase.result.failed.length ? "Done, with problems" : "Done"}</h2>
          <p className="sheet-recap">{phase.text}</p>
          <div className="sheet-actions">
            <button type="button" className="btn btn-primary" onClick={onClose} autoFocus>
              Close
            </button>
          </div>
        </div>
      )}
    </dialog>
  );
}
