import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { FarmScope, SessionView } from "../api/contract";
import type { Failure } from "../api/client";

export type SessionStatus = "unknown" | "anonymous" | "signedIn" | "unreachable";

type SessionValue = {
  status: SessionStatus;
  session: SessionView | null;
  scope: FarmScope | null;
  memberships: FarmScope[];
  failure: Failure | null;
  signIn: (username: string, password: string) => Promise<Failure | null>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
  selectScope: (scope: FarmScope) => void;
};

const SessionContext = createContext<SessionValue | null>(null);

const SCOPE_KEY = "agrisense.notebook.scope";

function readStoredScope(): FarmScope | null {
  try {
    const raw = window.localStorage.getItem(SCOPE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as FarmScope;
    return typeof parsed?.farm === "string" ? parsed : null;
  } catch {
    return null;
  }
}

/**
 * The scope is *selected*, never derived. A farm-scoped account must name a farm on every
 * request (the service refuses to guess which of two farms a caller means), so the shell
 * keeps the selection and every page reads it from here.
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<SessionStatus>("unknown");
  const [session, setSession] = useState<SessionView | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [scope, setScope] = useState<FarmScope | null>(readStoredScope());

  const applyScope = useCallback((next: SessionView, current: FarmScope | null): FarmScope | null => {
    const memberships = next.memberships ?? [];
    if (current && memberships.some((m) => m.farm === current.farm
        && (current.plot === null || m.plot === current.plot))) {
      return current;
    }
    // UX-CP05 P0-5. A global principal (the farm owner's own account) holds `*`, which covers
    // every farm. It may therefore keep a *concrete* place it chose: refusing to would mean the
    // owner could reach the camera and alert pages only by enrolling a second, farm-scoped
    // account -- a workaround for a boundary that was never the authority's.
    if (next.scope.global && current && current.farm && current.farm !== "*") return current;
    // With no choice made yet the whole authority is offered as one explicit choice, because a
    // farm-scoped account may not ask without naming a farm and the owner should not have to
    // guess a name either.
    if (next.scope.global) return { farm: "*", plot: null };
    const owned = memberships.find((m) => m.farm === next.scope.farm && m.farm !== "*");
    return owned ?? memberships.find((m) => m.farm !== "*") ?? memberships[0] ?? null;
  }, []);

  const refresh = useCallback(async () => {
    const result = await api.session();
    if (result.state === "ok") {
      setSession(result.data);
      setStatus("signedIn");
      setFailure(null);
      setScope((current) => applyScope(result.data, current));
      return;
    }
    if (result.state === "unauthenticated" || result.state === "notFound") {
      setSession(null);
      setStatus("anonymous");
      setFailure(null);
      return;
    }
    setSession(null);
    setStatus("unreachable");
    setFailure(result);
  }, [applyScope]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const signIn = useCallback(async (username: string, password: string) => {
    const result = await api.login(username, password);
    if (result.state === "ok") {
      setSession(result.data);
      setStatus("signedIn");
      setFailure(null);
      setScope((current) => applyScope(result.data, current));
      return null;
    }
    setFailure(result);
    return result;
  }, [applyScope]);

  const signOut = useCallback(async () => {
    await api.logout();
    setSession(null);
    setStatus("anonymous");
  }, []);

  const selectScope = useCallback((next: FarmScope) => {
    setScope(next);
    try {
      window.localStorage.setItem(SCOPE_KEY, JSON.stringify(next));
    } catch {
      /* selection is a convenience; the page still works with it in memory */
    }
  }, []);

  const value = useMemo<SessionValue>(() => ({
    status, session, scope, memberships: session?.memberships ?? [],
    failure, signIn, signOut, refresh, selectScope
  }), [status, session, scope, failure, signIn, signOut, refresh, selectScope]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
