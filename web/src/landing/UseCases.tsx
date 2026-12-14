// "Real problems, solved": eight video cards built from docs/USE_CASES_CARDS.json (copied to public/use-cases.json).
import { useEffect, useRef, useState } from "react";
import { Chip, NodeGlyph, SgButton, type Tone } from "../ui/signature";
import { goTo } from "../ui/reveal";

export interface UseCase {
  id: string;
  title: string;
  problem: string;
  result: string;
  steps: string[];
  proof: string;
  clip: string;
}

const TONES: Tone[] = ["blue", "teal", "amber", "blue", "magenta", "teal", "blue", "amber"];
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

export function useUseCases(): { cards: UseCase[]; failed: boolean } {
  const [state, set] = useState<{ cards: UseCase[]; failed: boolean }>({ cards: [], failed: false });
  useEffect(() => {
    let live = true;
    fetch("/use-cases.json")
      .then((r) => (r.ok ? (r.json() as Promise<UseCase[]>) : Promise.reject(new Error(String(r.status)))))
      .then((cards) => live && Array.isArray(cards) && set({ cards, failed: false }))
      .catch(() => live && set({ cards: [], failed: true }));
    return () => {
      live = false;
    };
  }, []);
  return state;
}

/** Poster shown until the clip plays (and for good under reduced motion): the three steps as a node-and-edge chain. */
function Poster({ card, tone }: { card: UseCase; tone: Tone }) {
  return (
    <div className={`lp-poster sg-tone-${tone}`} aria-hidden="true">
      <div className="lp-poster-chain">
        {card.steps.map((s, i) => (
          <div key={s} className="lp-poster-step">
            <span className="lp-poster-node">{i + 1}</span>
            <span className="lp-poster-text">{s}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function useClip(file: string) {
  const box = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const el = box.current;
    const v = video.current;
    if (!el || !v || reduced() || failed) return;
    let loaded = false;
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) {
          v.pause();
          return;
        }
        if (!loaded) {
          loaded = true;
          v.src = `/clips/${file}`;
        }
        v.play().catch(() => {});
      },
      { threshold: 0.35 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [file, failed]);

  return { box, video, playing, setPlaying, failed, setFailed };
}

export function ClipCard({ card, tone }: { card: UseCase; tone: Tone }) {
  const { box, video, playing, setPlaying, failed, setFailed } = useClip(card.clip);
  return (
    <article className={`lp-card sg-tone-${tone}`} data-reveal>
      <div ref={box} className={`lp-clip ${playing ? "is-playing" : ""}`}>
        <Poster card={card} tone={tone} />
        {!failed && (
          <video
            ref={video}
            className="lp-clip-video"
            muted
            loop
            playsInline
            preload="none"
            aria-label={`Clip: ${card.title}`}
            onPlaying={() => setPlaying(true)}
            onError={() => {
              setPlaying(false);
              setFailed(true);
            }}
          />
        )}
      </div>
      <div className="lp-card-body">
        <h3>{card.title}</h3>
        <p className="lp-card-problem">{card.problem}</p>
        <p className="lp-card-result">{card.result}</p>
        <details className="lp-card-steps">
          <summary>How it ran</summary>
          <ol>
            {card.steps.map((s) => (
              <li key={s}>
                <NodeGlyph size={22} tone={tone} live />
                <span>{s}</span>
              </li>
            ))}
          </ol>
        </details>
        <p className="lp-card-proof">
          <Chip mono tone="neutral" title="The file in the repository that holds this run">
            {card.proof}
          </Chip>
        </p>
      </div>
    </article>
  );
}

export function UseCases() {
  const { cards, failed } = useUseCases();
  return (
    <section id="use-cases" className="lp-section" aria-labelledby="uc-title">
      <div className="lp-section-head" data-reveal>
        <h2 id="uc-title">Real problems, solved</h2>
        <p>Every card is a real run, with the proof file behind it.</p>
      </div>
      {failed && <p className="lp-quiet">The use-case cards could not be loaded.</p>}
      <div className="lp-grid">
        {cards.map((c, i) => (
          <ClipCard key={c.id} card={c} tone={TONES[i % TONES.length]} />
        ))}
        {cards.length > 0 && (
          <article className="lp-card lp-card-cta" data-reveal>
            <h3>Try it on your own question</h3>
            <p>Connect the AI you already use. It takes one line.</p>
            <SgButton href="#connect" variant="primary" icon="arrow" onClick={(e) => { e.preventDefault(); goTo("connect"); }}>
              Connect your AI
            </SgButton>
          </article>
        )}
      </div>
    </section>
  );
}
