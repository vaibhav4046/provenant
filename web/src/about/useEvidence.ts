// Reads /evidence.json (written by the research pass). Fields are read defensively; a missing file gives a skeleton, never made-up facts.
import { useEffect, useState } from "react";

export interface EvItem {
  claim?: string;
  figure?: string;
  source_title?: string;
  publisher?: string;
  date?: string;
  url?: string;
}
export interface EvSection {
  title: string;
  items: EvItem[];
}
export type Persona = Record<string, unknown>;
export interface Evidence {
  sections: EvSection[];
  personas: Persona[];
}

type Rec = Record<string, unknown>;
const isRec = (x: unknown): x is Rec => typeof x === "object" && x !== null && !Array.isArray(x);
const str = (x: unknown) => (typeof x === "string" && x.trim() ? x.trim() : undefined);
const humanize = (s: string) => s.replace(/[_-]+/g, " ").replace(/^./, (c) => c.toUpperCase());

function item(x: unknown): EvItem | undefined {
  if (!isRec(x)) return undefined;
  const figure = x.figure !== undefined && x.figure !== null ? String(x.figure) : undefined;
  const it: EvItem = { claim: str(x.claim), figure: figure?.trim() || undefined, source_title: str(x.source_title), publisher: str(x.publisher), date: str(x.date), url: str(x.url) };
  return it.claim || it.figure ? it : undefined;
}

export function parseEvidence(raw: unknown): Evidence | undefined {
  if (!isRec(raw)) return undefined;
  const sections = (Array.isArray(raw.sections) ? raw.sections : [])
    .filter(isRec)
    .map<EvSection>((s) => ({
      title: str(s.title) ?? str(s.name) ?? str(s.heading) ?? humanize(str(s.id) ?? "Evidence"),
      items: (Array.isArray(s.items) ? s.items : []).map(item).filter((i): i is EvItem => !!i),
    }))
    .filter((s) => s.items.length > 0);
  const personas = (Array.isArray(raw.personas) ? raw.personas : []).filter(isRec);
  return sections.length || personas.length ? { sections, personas } : undefined;
}

export type EvidenceState = { status: "loading" } | { status: "missing" } | { status: "ok"; data: Evidence };

export function useEvidence(): EvidenceState {
  const [s, set] = useState<EvidenceState>({ status: "loading" });
  useEffect(() => {
    const ac = new AbortController();
    fetch("/evidence.json", { signal: ac.signal, headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((raw: unknown) => {
        const data = parseEvidence(raw);
        set(data ? { status: "ok", data } : { status: "missing" });
      })
      .catch((e: Error) => e.name !== "AbortError" && set({ status: "missing" }));
    return () => ac.abort();
  }, []);
  return s;
}

/** Turns a persona object into a name plus readable label/value rows, whatever keys the research pass used. */
export function personaView(p: Persona): { name: string; rows: { label: string; text: string[] }[] } {
  const nameKey = ["role", "name", "title", "persona"].find((k) => str(p[k]));
  const name = nameKey ? (str(p[nameKey]) as string) : "Role";
  const skip = new Set([nameKey, "id", "url", "source", "sources", "source_title", "publisher", "date"]);
  const rows = Object.entries(p)
    .filter(([k]) => !skip.has(k))
    .map(([k, v]) => {
      const text = Array.isArray(v) ? v.map((x) => (typeof x === "string" ? x : "")).filter(Boolean) : str(v) ? [str(v) as string] : [];
      return { label: humanize(k), text };
    })
    .filter((r) => r.text.length > 0);
  return { name, rows };
}
