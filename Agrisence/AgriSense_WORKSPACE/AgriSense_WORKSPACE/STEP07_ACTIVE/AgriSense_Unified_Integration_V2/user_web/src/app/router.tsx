import { useCallback, useEffect, useState } from "react";

/**
 * A three-line router. The notebook is one document with a few screens; a routing library
 * would add a dependency and a second history model for no gain. Paths are real paths so a
 * refresh and a bookmark work, and the BFF serves the same shell for all of them.
 */
export const ROUTES = [
  "/overview", "/journeys", "/camera", "/irrigation", "/ventilation",
  "/simulation", "/alerts", "/history", "/reports", "/settings", "/setup"
] as const;

export type Route = (typeof ROUTES)[number];

export function normalise(pathname: string): Route {
  const path = pathname.replace(/\/+$/, "") || "/overview";
  if (path === "/" || path === "") return "/overview";
  return (ROUTES as readonly string[]).includes(path) ? (path as Route) : "/overview";
}

export function navigate(to: Route | string): void {
  const target = to.startsWith("/") ? to : `/${to}`;
  if (window.location.pathname === target) return;
  window.history.pushState({}, "", target);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => normalise(window.location.pathname));
  useEffect(() => {
    const listener = () => setRoute(normalise(window.location.pathname));
    window.addEventListener("popstate", listener);
    return () => window.removeEventListener("popstate", listener);
  }, []);
  return route;
}

export function useNavigate() {
  return useCallback((to: Route | string) => navigate(to), []);
}

/**
 * The page a reader asked for before they were signed in, so a bookmark survives sign-in.
 * It lives in memory only and is handed out once.
 */
let wanted: Route | null = null;
export function rememberWanted(route: Route): void { wanted = route; }
export function takeWanted(): Route | null {
  const route = wanted;
  wanted = null;
  return route;
}
