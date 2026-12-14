import { useRef } from "react";
import { ProofSection } from "../proof/ProofSection";
import { useReveal } from "../ui/reveal";
import { ConnectDock } from "./ConnectDock";
import { Hero } from "./Hero";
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
