import { useCallback, useEffect, useState } from "react";

/**
 * Tiny hash router.
 *
 * The app has three pages, so a routing library would add a dependency and a
 * provider tree for no benefit. The hash keeps links shareable and survives a
 * refresh without server-side rewrites.
 */
export type Route = "overview" | "sql" | "knowledge";

const HASHES: Record<Route, string> = {
  overview: "#/overview",
  sql: "#/sql",
  knowledge: "#/knowledge",
};

function parseHash(hash: string): Route {
  if (hash === HASHES.sql) return "sql";
  if (hash === HASHES.knowledge) return "knowledge";
  return "overview";
}

export function useHashRoute(): { route: Route; navigate: (next: Route) => void } {
  const [route, setRoute] = useState<Route>(() =>
    typeof window === "undefined" ? "overview" : parseHash(window.location.hash),
  );

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = useCallback((next: Route) => {
    if (window.location.hash !== HASHES[next]) {
      window.location.hash = HASHES[next];
    }
    setRoute(next);
  }, []);

  return { route, navigate };
}
