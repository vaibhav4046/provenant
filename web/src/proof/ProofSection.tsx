// "Proof": benchmark numbers and graphs from GET /api/proof. Every number on screen comes from that payload.
import { useMemo, type ReactNode } from "react";
import { CountUp } from "../ui";
import { accuracyRows, modelRows, useProof, type ModelRow, type Models, type ProofPayload } from "./useProof";
import { AccuracyChart, accuracyTakeaway, HaltChart, Measuring, ModelsChart } from "./charts";
import "./proof.css";

interface Fact {
  key: string;
  big: number;
  of?: number;
  line: string;
  sub: string;
}

const best = <T,>(xs: T[], by: (x: T) => number): T | undefined => xs.reduce<T | undefined>((a, x) => (a === undefined || by(x) > by(a) ? x : a), undefined);

/** Headline facts, built only from the models list. The comparison is always against the strongest plain model on that measure. */
function facts(m: Models): Fact[] {
  const ours = m.rows.find((r) => r.ours);
  const plain = m.rows.filter((r) => !r.ours);
  if (!ours || plain.length === 0) return [];
  const out: Fact[] = [];
  const vs = (r: ModelRow | undefined, what: string, v: string) => (r ? `${r.label}: ${v} ${what}` : "");
  const plainHalt = best(plain.filter((r) => r.halted), (r) => r.halted!.value);
  if (ours.halted && plainHalt?.halted) {
    const of = ours.halted.of ?? plainHalt.halted.of;
    out.push({ key: "halt", big: ours.halted.value, of, line: "risky answers held for a person", sub: vs(plainHalt, "held", `${plainHalt.halted.value}${of ? ` of ${of}` : ""}`) });
  }
  const plainCite = best(plain.filter((r) => r.citations !== undefined), (r) => r.citations!);
  if (ours.citations !== undefined && plainCite) {
    out.push({ key: "cite", big: ours.citations, line: "citations checked by machine", sub: vs(plainCite, "checked", String(plainCite.citations)) });
  }
  const plainRight = best(plain, (r) => r.correct);
  if (plainRight) {
    out.push({ key: "right", big: ours.correct, of: m.n, line: "answers fully correct", sub: vs(plainRight, "fully correct", `${plainRight.correct}${m.n ? ` of ${m.n}` : ""}`) });
  }
  return out;
}

function Card({ title, lead, children }: { title: string; lead?: string; children: ReactNode }) {
  return (
    <section className="pf-card" data-reveal aria-label={title}>
      <header>
        <h3>{title}</h3>
        {lead && <p>{lead}</p>}
      </header>
      {children}
    </section>
  );
}

function Headline({ list }: { list: Fact[] }) {
  return (
    <ul className="pf-facts" data-reveal>
      {list.map((f) => (
        <li key={f.key}>
          <p className="pf-fact-big num">
            <CountUp value={f.big} onView />
            {f.of !== undefined && <span className="pf-fact-of"> / {f.of}</span>}
          </p>
          <p className="pf-fact-line">{f.line}</p>
          <p className="pf-fact-sub">{f.sub}</p>
        </li>
      ))}
    </ul>
  );
}

function Charts({ data }: { data: ProofPayload }) {
  const acc = useMemo(() => accuracyRows(data.benchmark), [data.benchmark]);
  const models = useMemo(() => modelRows(data), [data]);
  const list = useMemo(() => facts(models), [models]);
  const hasModels = models.rows.length > 0;
  const takeaway = accuracyTakeaway(acc);
  return (
    <>
      {list.length > 0 && <Headline list={list} />}
      <div className="pf-cards">
        <Card title="Accuracy by question type" lead={takeaway ?? "Vector search, vector search with rerank, and Provenant on the same benchmark questions."}>
          {acc.length ? <AccuracyChart rows={acc} /> : <Measuring what="The benchmark is still running. This chart fills in when it finishes." />}
        </Card>
        <Card title="Same questions, different models" lead="A small model with Provenant, against larger models working alone.">
          {hasModels ? <ModelsChart models={models} /> : <Measuring what="The model comparison is still running." />}
        </Card>
        <Card title="Halting and checked citations" lead="Risky questions must stop for a person. Every citation must resolve to a real record.">
          {hasModels ? <HaltChart models={models} /> : <Measuring what="The model comparison is still running." />}
        </Card>
      </div>
    </>
  );
}

const updatedText = (iso?: string) => {
  const t = iso ? new Date(iso) : null;
  return t && !Number.isNaN(t.getTime()) ? `Updated ${t.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.` : "";
};

export function ProofSection() {
  const proof = useProof();
  const data = proof.status === "ok" && proof.data.ready !== false ? proof.data : undefined;
  return (
    <section id="proof" className="lp-section pf" aria-labelledby="proof-title">
      <div className="lp-section-head" data-reveal>
        <h2 id="proof-title">Proof</h2>
        <p>
          Same questions, same writing model for every system. We show every number, including the ones that did not move. {data ? updatedText(data.updated) : ""}
        </p>
      </div>
      {data ? (
        <Charts data={data} />
      ) : (
        <div className="pf-cards is-skel">
          <Card title="Accuracy by question type">
            <Measuring what={proof.status === "loading" ? "Loading the results." : "The results appear here as soon as the benchmark finishes."} />
          </Card>
          <Card title="Same questions, different models">
            <Measuring what="The model comparison is still running." />
          </Card>
        </div>
      )}
    </section>
  );
}
