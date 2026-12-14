// Single place GSAP plugins are registered, so every component imports the same configured instance.
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useGSAP } from "@gsap/react";

gsap.registerPlugin(useGSAP, ScrollTrigger);

export const MOTION_OK = "(prefers-reduced-motion: no-preference)";
export { gsap, ScrollTrigger, useGSAP };
