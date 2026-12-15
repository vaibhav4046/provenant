// Header and footer shared by the landing page and the About page.
import { useEffect, useState, type MouseEvent } from "react";
import { SgButton } from "../ui/signature";
import { goTo } from "../ui/reveal";
import { ProvenantMark } from "./logos";
import { APP_LINK } from "../site";
import "./landing.css";

const TARGET_KEY = "lp-target";

export type Page = "landing" | "about";

/** After a jump from another page, the landing page scrolls to the section the visitor asked for. */
export function useLandingTarget() {
  useEffect(() => {
    const id = sessionStorage.getItem(TARGET_KEY);
    if (!id) return;
    sessionStorage.removeItem(TARGET_KEY);
    const t = setTimeout(() => goTo(id), 350);
    return () => clearTimeout(t);
  }, []);
}

const SECTION_LINKS = [
  ["Product", "product"],
  ["How it works", "how-it-works"],
  ["Proof", "proof"],
  ["Use cases", "use-cases"],
] as const;

export function SiteHeader({ page }: { page: Page }) {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 24);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  function jump(e: MouseEvent, id: string) {
    e.preventDefault();
    setOpen(false);
    if (page === "landing") {
      goTo(id);
      return;
    }
    sessionStorage.setItem(TARGET_KEY, id);
    window.location.hash = "#/";
  }

  return (
    <header className={`lp-head ${scrolled ? "is-scrolled" : ""}`}>
      <a className="lp-brand" href="#/" aria-label="Provenant home" onClick={() => setOpen(false)}>
        <ProvenantMark size={24} />
        <span>Provenant</span>
      </a>
      <button type="button" className="lp-menu-btn" aria-expanded={open} aria-controls="lp-nav" onClick={() => setOpen((o) => !o)}>
        <span className="sr-only">Menu</span>
        <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
          <path d={open ? "M5 5l10 10M15 5L5 15" : "M3 7h14M3 13h14"} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
        </svg>
      </button>
      <nav id="lp-nav" aria-label="Primary" className={`lp-nav ${open ? "is-open" : ""}`}>
        {SECTION_LINKS.map(([label, id]) => (
          <a key={id} href={`#${id}`} onClick={(e) => jump(e, id)}>
            {label}
          </a>
        ))}
        <a href="#/about" aria-current={page === "about" ? "page" : undefined} onClick={() => setOpen(false)}>
          About
        </a>
        <SgButton href={APP_LINK.href} variant="ghost" size="sm" icon="arrow">
          {APP_LINK.label}
        </SgButton>
      </nav>
    </header>
  );
}

const SELFGRAPH = "https://github.com/hydra-db/selfgraph";

export function SiteFooter() {
  return (
    <footer className="lp-foot">
      <div className="lp-foot-main">
        <div className="lp-foot-brand">
          <a className="lp-brand" href="#/" aria-label="Provenant home">
            <ProvenantMark size={22} />
            <span>Provenant</span>
          </a>
          <p>Proof before every answer.</p>
        </div>
        <nav aria-label="Footer" className="lp-foot-links">
          <a href="#/about">About</a>
          <a href={APP_LINK.href}>{APP_LINK.label}</a>
        </nav>
        <p className="lp-foot-credit">
          Built on{" "}
          <a href="https://hydradb.com" target="_blank" rel="noopener noreferrer">
            HydraDB
          </a>{" "}
          and{" "}
          <a href={SELFGRAPH} target="_blank" rel="noopener noreferrer">
            SelfGraph
          </a>
          . While building, we filed two issues upstream:{" "}
          <a href={`${SELFGRAPH}/issues/1496`} target="_blank" rel="noopener noreferrer">
            selfgraph#1496
          </a>{" "}
          and{" "}
          <a href={`${SELFGRAPH}/issues/1497`} target="_blank" rel="noopener noreferrer">
            selfgraph#1497
          </a>
          .
        </p>
      </div>
    </footer>
  );
}
