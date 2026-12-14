import { useEffect, useState } from "react";
import { About } from "./about/About";
import { Landing } from "./landing/Landing";
import { Dashboard, NAV, type Section } from "./dashboard/Dashboard";

// Old links keep working after the tabs were renamed.
const LEGACY: Record<string, Section> = { overview: "today", workbench: "ask", memory: "sources", policies: "rules" };

// Tiny hash router: #/ → landing, #/dashboard[/section] → dashboard.
function useHash(): string {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const on = () => setHash(window.location.hash);
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

export default function App() {
  const parts = useHash().replace(/^#\/?/, "").split("/");
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [parts[0]]);
  if (parts[0] === "dashboard") {
    const section = NAV.find((n) => n.id === parts[1])?.id ?? LEGACY[parts[1]] ?? "today";
    return <Dashboard section={section} />;
  }
  if (parts[0] === "about") return <About />;
  return <Landing />;
}
