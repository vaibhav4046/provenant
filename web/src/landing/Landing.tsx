import { useRef } from "react";
import { ProofSection } from "../proof/ProofSection";
import { useReveal } from "../ui/reveal";
import { ConnectDock } from "./ConnectDock";
import { Hero } from "./Hero";
import { HowItWorks } from "./HowItWorks";
import { SiteFooter, SiteHeader, useLandingTarget } from "./SiteChrome";
import { UseCases } from "./UseCases";

export function Landing() {
  const root = useRef<HTMLDivElement>(null);
  useReveal(root);
  useLandingTarget();
  return (
    <div className="lp" ref={root}>
      <SiteHeader page="landing" />
      <main id="main" className="lp-main">
        <Hero />
        <UseCases />
        <HowItWorks />
        <section id="live" className="lp-section" aria-labelledby="live-title">
          <div className="lp-section-head" data-reveal>
            <h2 id="live-title">A real session, three questions at once</h2>
            <p>Claude Code with Provenant connected. This is one real run of 166 seconds, shown faster. The payee check ends first.</p>
          </div>
          {/* On a phone the picture scrolls sideways, so the keyboard must be able to reach it. */}
          <figure className="lp-live" data-reveal aria-label="Replay of one real run" tabIndex={0}>
            <img
              src="/demo_async.svg"
              width={1200}
              height={520}
              loading="lazy"
              alt="Three terminal panes replay one real run. The payee check ends first: a person must decide, halt the wire. The OpenAI and Okta questions each end with a ticket that a person must sign."
            />
            <figcaption>Every line comes from the run log. Two answers wait as tickets for a person.</figcaption>
          </figure>
        </section>
        <ProofSection />
        <section id="connect" className="lp-section" aria-labelledby="connect-title">
          <div className="lp-section-head" data-reveal>
            <h2 id="connect-title">Connect in one line</h2>
            <p>Pick the AI you use, copy one line, and ask a question.</p>
          </div>
          <div data-reveal>
            <ConnectDock />
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
