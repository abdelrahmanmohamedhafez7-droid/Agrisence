import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { flushSync } from "react-dom";
import { api, bindActor } from "../api/client";
import type { FarmScope, SessionView } from "../api/contract";
import type { Failure } from "../api/client";
import { clearLastJourney, readLastJourney } from "./lastJourney";
import { isPractice } from "./places";
import { clearOpenings } from "./opening";
import { clearSetupDraft } from "./setupDraft";

export type SessionStatus = "unknown" | "anonymous" | "signedIn" | "unreachable";

type SessionValue = {
  status: SessionStatus;
  session: SessionView | null;
  scope: FarmScope | null;
  /** The last plot of a real farm this account chose: where a reader goes back to after practice. */
  home: FarmScope | null;
  memberships: FarmScope[];
  failure: Failure | null;
  signIn: (username: string, password: string) => Promise<Failure | null>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
  selectScope: (scope: FarmScope) => void;
};

const SessionContext = createContext<SessionValue | null>(null);

const SCOPE_KEY = "agrisense.notebook.scope";

/**
 * The last place, for the account that chose it. A browser is shared, so another account starts
 * at its own place. An entry written before the account was recorded is still accepted; the farm
 * decides on every read whether this account may see it.
 */
function readStoredScope(actor: string, which: "scope" | "home" = "scope"): FarmScope | null {
  try {
    const raw = window.localStorage.getItem(SCOPE_KEY);
    if (!raw) return null;
    const stored = JSON.parse(raw) as FarmScope & { actor?: string; home?: FarmScope };
    if (!stored || (stored.actor && stored.actor !== actor)) return null;
    const parsed = which === "home" ? stored.home : stored;
    if (typeof parsed?.farm !== "string") return null;
    return { farm: parsed.farm, plot: parsed.plot ?? null };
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
  const [scope, setScope] = useState<FarmScope | null>(null);
  const [home, setHome] = useState<FarmScope | null>(null);
  const actor = useRef<string | null>(null);
  const recheck = useRef<() => void>(() => undefined);

  const applyScope = useCallback((next: SessionView, current: FarmScope | null): FarmScope | null => {
    const memberships = next.memberships ?? [];
    if (current && memberships.some((m) => m.farm === current.farm
        && (current.plot === null || m.plot === null || m.plot === current.plot))) {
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

  /** One account's page state never outlives that account: nothing is carried to the next one. */
  const adopt = useCallback((next: SessionView) => {
    const same = actor.current === next.actor.id;
    actor.current = next.actor.id;
    const kept = readLastJourney();
    if (kept && kept.binding.actorId !== next.actor.id) clearLastJourney();
    bindActor(next.actor.id, () => recheck.current());
    const show = () => {
      setSession(next);
      setStatus("signedIn");
      setFailure(null);
      if (!same) setHome(readStoredScope(next.actor.id, "home"));
      setScope((current) => applyScope(next, (same ? current : null) ?? readStoredScope(next.actor.id)));
    };
    // From here on a request goes out in the new account's name, so the other account's page has to
    // be gone in this same moment: a step it was waiting to send must not find itself renamed.
    if (same) show(); else flushSync(show);
  }, [applyScope]);

  const forget = useCallback(() => {
    actor.current = null;
    bindActor(null);
    clearLastJourney();
    setSession(null);
    setScope(null);
    setHome(null);
    setStatus("anonymous");
    setFailure(null);
  }, []);

  const refresh = useCallback(async () => {
    const result = await api.session();
    if (result.state === "ok") { adopt(result.data); return; }
    if (result.state === "unauthenticated" || result.state === "notFound") { forget(); return; }
    setSession(null);
    setStatus("unreachable");
    setFailure(result);
  }, [adopt, forget]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // A read was refused as "not signed in", or was answered to somebody else. Several reads can say
  // so together; who is signed in is asked once. Without a clear answer the page is not kept.
  useEffect(() => {
    let asking = false;
    recheck.current = () => {
      if (asking) return;
      asking = true;
      void refresh().finally(() => { asking = false; });
    };
    return () => { recheck.current = () => undefined; };
  }, [refresh]);

  // The session belongs to the browser, not to this tab: another tab may have signed out or
  // signed in as someone else. A tab that is looked at again asks who is signed in now. Only a
  // clear answer changes anything; a farm that cannot be reached leaves the page as it is.
  useEffect(() => {
    const onReturn = () => {
      if (document.hidden) return;
      void api.session().then((result) => {
        if (result.state === "ok" && result.data?.actor && result.data.actor.id !== actor.current) adopt(result.data);
        if (result.state === "unauthenticated" && actor.current) forget();
      });
    };
    document.addEventListener("visibilitychange", onReturn);
    return () => document.removeEventListener("visibilitychange", onReturn);
  }, [adopt, forget]);

  // An account that holds a whole farm, or every farm, may keep the plot it chose while the farm
  // still has it.
  const wide = Boolean(scope && scope.farm !== "*" && (session?.scope.global
    || (scope.plot && !session?.memberships?.some((m) => m.farm === scope.farm && m.plot === scope.plot))));
  const held = session && scope && wide ? JSON.stringify([session.actor.id, scope.farm, scope.plot]) : "";
  useEffect(() => {
    if (!held) return undefined;
    let gone = false;
    void api.farms().then((result) => {
      if (gone || result.state !== "ok" || !Array.isArray(result.data?.farms)) return;
      const [, farm, plot] = JSON.parse(held) as [string, string, string | null];
      const listed = result.data.farms.find((entry) => entry.farm === farm);
      if (listed && (plot === null || !listed.described || (listed.plots ?? []).some((entry) => entry.plot === plot))) return;
      setScope(session?.scope.global ? { farm: "*", plot: null } : { farm: farm, plot: null });
    });
    return () => { gone = true; };
  }, [held]);   // eslint-disable-line react-hooks/exhaustive-deps

  const signIn = useCallback(async (username: string, password: string) => {
    const result = await api.login(username, password);
    if (result.state === "ok") { adopt(result.data); return null; }
    setFailure(result);
    return result;
  }, [adopt]);

  const signOut = useCallback(async () => {
    // What is on screen goes first: a slow or lost answer must not leave it there.
    const mine = actor.current;
    forget();
    clearSetupDraft();
    clearOpenings();
    const result = await api.logout(mine);
    // Somebody else signed in from another tab. Their session is not this page's to end, and saying
    // "signed out" over it would be wrong, so the page shows who is signed in.
    if (result.state === "conflict") await refresh();
  }, [forget, refresh]);

  const real = scope && scope.plot && scope.farm !== "*" && !isPractice(scope.farm) ? scope : null;
  useEffect(() => { if (real) setHome(real); }, [real]);
  const homeRef = useRef<FarmScope | null>(null);
  homeRef.current = real ?? home;

  const selectScope = useCallback((next: FarmScope) => {
    setScope(next);
    try {
      window.localStorage.setItem(SCOPE_KEY, JSON.stringify({ ...next, actor: actor.current, ...(homeRef.current ? { home: homeRef.current } : {}) }));
    } catch {
      /* selection is a convenience; the page still works with it in memory */
    }
  }, []);

  const value = useMemo<SessionValue>(() => ({
    status, session, scope, home, memberships: session?.memberships ?? [],
    failure, signIn, signOut, refresh, selectScope
  }), [status, session, scope, home, failure, signIn, signOut, refresh, selectScope]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
