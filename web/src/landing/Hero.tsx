// Hero: the wordmark (with its lens), one headline, one line, two buttons, and a looping product clip.
import { REPO_URL, STATIC_SITE } from "../site";
import { useRef } from "react";
import { gsap, MOTION_OK, useGSAP } from "../motion";
import { goTo } from "../ui/reveal";
import { NodeGlyph, SgButton } from "../ui/signature";
import { useClip, useUseCases } from "./UseCases";
import { Wordmark } from "./Wordmark";

/** The one authored entrance: letters rise through a slot, then the copy and the clip settle in. */
function useHeroEntrance(scope: React.RefObject<HTMLElement>) {
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        gsap
          .timeline({ defaults: { ease: "expo.out" } })
          .fromTo(".wordmark", { yPercent: 38, clipPath: "inset(0% 0% 100% 0%)" }, { yPercent: 0, clipPath: "inset(-20% -5% -20% -5%)", duration: 0.9, clearProps: "transform,clipPath" })
          .from(".lp-hero-copy > *", { y: 14, autoAlpha: 0, duration: 0.6, stagger: 0.07, clearProps: "transform,opacity,visibility" }, 0.35)
          .from(".lp-product", { y: 22, autoAlpha: 0, duration: 0.8, clearProps: "transform,opacity,visibility" }, 0.5);
      });
    },
    { scope },
  );
}

/** Product frame. Plays /clips/clip-hero.mp4 when it exists; until then it shows a poster made from the first real run. */
function ProductClip() {
  const { box, video, playing, setPlaying, failed, setFailed } = useClip("clip-hero.mp4");
  const first = useUseCases().cards[0];
  return (
    <figure className="lp-product" aria-label="A real run of Provenant">
      <div className="lp-product-bar" aria-hidden="true">
        <NodeGlyph live size={30} />
        <span>{first?.title ?? "A real run"}</span>
      </div>
      <div ref={box} className={`lp-product-stage ${playing ? "is-playing" : ""}`}>
        <div className="lp-product-poster" aria-hidden="true">
          {first && (
            <>
              <p className="lp-product-q">{first.problem}</p>
              <ol>
                {first.steps.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
              <p className="lp-product-a">{first.result}</p>
            </>
          )}
        </div>
        {!failed && <video ref={video} className="lp-clip-video" muted loop playsInline preload="none" aria-label="Provenant product clip" onPlaying={() => setPlaying(true)} onError={() => { setPlaying(false); setFailed(true); }} />}
      </div>
    </figure>
  );
}

export function Hero() {
  const root = useRef<HTMLElement>(null);
  useHeroEntrance(root);
  return (
    <section id="product" className="lp-hero" aria-labelledby="hero-title" ref={root}>
      <Wordmark />
      <div className="lp-hero-grid">
        <div className="lp-hero-copy">
          <h2 className="lp-headline">Check every claim against the graph. Never guess.</h2>
          <p className="lp-lede">Connect Provenant to Claude, ChatGPT, Copilot, OpenCode, or Ollama in one step. Powered by HydraDB.</p>
          <div className="lp-actions">
            <SgButton href={STATIC_SITE ? REPO_URL : "#/dashboard"} variant="primary" size="lg" icon="arrow">
              {STATIC_SITE ? "View on GitHub" : "Open dashboard"}
            </SgButton>
            <SgButton
              href="#connect"
              variant="ghost"
              size="lg"
              onClick={(e) => {
                e.preventDefault();
                goTo("connect");
              }}
            >
              Connect your AI
            </SgButton>
            <SgButton href="#/about" variant="ghost" size="lg" icon="arrow">
              See evidence
            </SgButton>
          </div>
          <p className="lp-moat">Proof before every answer.</p>
        </div>
        <ProductClip />
      </div>
    </section>
  );
}
