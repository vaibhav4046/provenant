// Scroll reveal: elements marked data-reveal rise and fade in once, in small batches. Reduced motion shows them at once.
import type { RefObject } from "react";
import { gsap, MOTION_OK, ScrollTrigger, useGSAP } from "../motion";

export function useReveal(scope: RefObject<HTMLElement>) {
  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const els = gsap.utils.toArray<HTMLElement>("[data-reveal]", scope.current ?? undefined);
        gsap.set(els, { autoAlpha: 0, y: 18 });
        ScrollTrigger.batch(els, {
          start: "top 92%",
          once: true,
          onEnter: (batch) =>
            gsap.to(batch, { autoAlpha: 1, y: 0, duration: 0.8, ease: "expo.out", stagger: 0.07, overwrite: true, clearProps: "transform,opacity,visibility" }),
        });
      });
    },
    { scope },
  );
}

/** Smooth in-page scroll for header links; keeps the hash router out of it. */
export function goTo(id: string) {
  const el = document.getElementById(id);
  if (!el) return false;
  el.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  return true;
}
