// The public build (VITE_STATIC=1) has no API behind it, so it links to the code instead of the dashboard.
export const STATIC_SITE = import.meta.env.VITE_STATIC === "1";
export const REPO_URL = "https://github.com/vaibhav4046/provenant";
export const APP_LINK = STATIC_SITE ? { href: REPO_URL, label: "View on GitHub" } : { href: "#/dashboard", label: "Dashboard" };
