import { useCallback, useEffect, useRef, useState } from "react";
import type { Failure, Result } from "../api/client";

/**
 * Reads that keep an open page current.
 *
 * It only ever calls the reads it is given. Each one has its own pace, its own answer and its own
 * failure, so one that hangs holds nothing else back. The rules, in one place:
 *
 *  - an answer belongs to the question that is still being asked. A new place, account or range, or
 *    a newer check, makes an answer that is still on its way an old one, and it is dropped;
 *  - an answer is given up after `within`, so a slow farm never holds a page or stacks requests;
 *  - a farm that does not answer is asked less and less often, down to once in two minutes;
 *  - a tab nobody is looking at asks nothing, and asks at once when it is looked at again;
 *  - after a failed check the last answer stays, with the time it was read. After "you may not see
 *    this" it goes at once.
 */
export type Slot<T> = {
  /** The question the answer below belongs to. */
  id: string;
  data: T | null;
  /** When the answer on screen arrived, in this browser's own time. */
  readAt: number | null;
  /** Why the newest check brought nothing, or null when it did. */
  failure: Failure | null;
};

export type ReadSpec<T> = {
  /** Changes when the question changes. */
  id: string;
  every: number;
  within: number;
  read: (signal: AbortSignal) => Promise<Result<T>>;
};

type Specs<T> = { [K in keyof T]: ReadSpec<T[K]> | null };
export type Slots<T> = { [K in keyof T]?: Slot<T[K]> };

const SLOWEST = 120_000;
const REFUSED = new Set(["denied", "notFound", "unauthenticated"]);

type Job = { spec: ReadSpec<unknown>; slot: Slot<unknown> | null; misses: number; seq: number; asked: number;
             timer: number; limit: number; stop: AbortController | null };

class Reads {
  private jobs = new Map<string, Job>();
  private over = false;
  constructor(private readonly tell: (name: string, slot: Slot<unknown> | null) => void) {}

  set(specs: Record<string, ReadSpec<unknown> | null>): void {
    if (this.over) return;
    for (const [name, spec] of Object.entries(specs)) {
      const job = this.jobs.get(name);
      if (!spec) {
        if (job) { this.halt(job); this.jobs.delete(name); this.tell(name, null); }
      } else if (!job) {
        const fresh: Job = { spec, slot: null, misses: 0, seq: 0, asked: 0, timer: 0, limit: 0, stop: null };
        this.jobs.set(name, fresh);
        this.ask(name, fresh);
      } else {
        const moved = job.spec.id !== spec.id;
        const quicker = spec.every < job.spec.every;
        job.spec = spec;
        if (moved) { job.misses = 0; this.ask(name, job); } else if (quicker && !job.stop) this.plan(name, job);
      }
    }
  }

  /** Ask everything again now. */
  all(): Promise<void[]> {
    return Promise.all([...this.jobs].map(([name, job]) => { job.misses = 0; return this.ask(name, job); }));
  }

  /** The farm's own answer to an act, put into what it had said before. Older answers on their way are dropped. */
  amend(name: string, change: (data: unknown) => unknown): void {
    const job = this.jobs.get(name);
    if (this.over || !job) return;
    this.halt(job);
    if (job.slot?.data && !job.slot.failure) {
      job.slot = { ...job.slot, data: change(job.slot.data), readAt: Date.now() };
      this.tell(name, job.slot);
    }
    this.plan(name, job);
  }

  /** An act got no clear answer, so what is on screen is the last known state and not the present one. */
  doubt(name: string): void {
    const job = this.jobs.get(name);
    if (this.over || !job) return;
    this.halt(job);
    if (job.slot) { job.slot = { ...job.slot, failure: { state: "disconnected" } }; this.tell(name, job.slot); }
    this.plan(name, job);
  }

  /** Nobody is looking: what was asked may still arrive, and nothing new is asked. */
  rest(): void { for (const job of this.jobs.values()) window.clearTimeout(job.timer); }

  end(): void {
    this.over = true;
    for (const job of this.jobs.values()) this.halt(job);
  }

  private halt(job: Job): void {
    job.seq += 1;
    window.clearTimeout(job.timer);
    window.clearTimeout(job.limit);
    job.stop?.abort();
    job.stop = null;
  }

  private plan(name: string, job: Job): void {
    window.clearTimeout(job.timer);
    if (this.over || document.hidden) return;
    const wait = job.misses ? Math.min(Math.max(SLOWEST, job.spec.every), job.spec.every * 2 ** job.misses) : job.spec.every;
    job.timer = window.setTimeout(() => void this.ask(name, job), Math.max(0, job.asked + wait - Date.now()));
  }

  private ask(name: string, job: Job): Promise<void> {
    this.halt(job);
    const seq = job.seq;
    const { id, within, read } = job.spec;
    const stop = new AbortController();
    job.stop = stop;
    job.asked = Date.now();
    const late = new Promise<Result<unknown>>((done) => {
      job.limit = window.setTimeout(() => done({ state: "disconnected" }), within);
    });
    return Promise.race([read(stop.signal), late]).then((result) => {
      if (this.over || job.seq !== seq) return;
      window.clearTimeout(job.limit);
      stop.abort();
      job.stop = null;
      if (result.state === "ok") {
        job.misses = 0;
        job.slot = { id, data: result.data, readAt: Date.now(), failure: null };
      } else {
        job.misses += 1;
        const keep = !REFUSED.has(result.state) && job.slot?.id === id ? job.slot : null;
        job.slot = { id, data: keep?.data ?? null, readAt: keep?.readAt ?? null, failure: result };
      }
      this.tell(name, job.slot);
      this.plan(name, job);
    });
  }
}

/**
 * Everything asked for one `scope` (an account in one place). When it changes, or is empty, nothing
 * that was read under the old one is returned again, not even for one frame.
 */
export function useReads<T extends object>(scope: string, specs: Specs<T>):
  { slots: Slots<T>; check: () => void; checking: boolean; checked: number;
    amend: <K extends keyof T & string>(name: K, change: (data: T[K]) => T[K]) => void; doubt: (name: keyof T & string) => void } {
  const [state, setState] = useState<{ run: object | null; slots: Slots<T> }>({ run: null, slots: {} });
  const [asking, setAsking] = useState<object | null>(null);
  /** Counts the checks a person asked for and that ended, so the page can say so once. */
  const [checked, setChecked] = useState(0);
  const reads = useRef<{ run: object; scope: string; of: Reads } | null>(null);
  const latest = useRef(specs);
  latest.current = specs;

  useEffect(() => {
    if (!scope) return undefined;
    const run = {};
    const of = new Reads((name, slot) => setState((now) => {
      const slots = { ...(now.run === run ? now.slots : {}) } as Record<string, unknown>;
      if (slot) slots[name] = slot; else delete slots[name];
      return { run, slots: slots as Slots<T> };
    }));
    reads.current = { run, scope, of };
    setState({ run, slots: {} });
    if (!document.hidden) of.set(latest.current as unknown as Record<string, ReadSpec<unknown> | null>);
    const look = () => {
      if (document.hidden) { of.rest(); return; }
      of.set(latest.current as unknown as Record<string, ReadSpec<unknown> | null>);
      void of.all();
    };
    document.addEventListener("visibilitychange", look);
    window.addEventListener("online", look);
    return () => {
      of.end();
      if (reads.current?.of === of) reads.current = null;
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("online", look);
    };
  }, [scope]);

  // The pace and the question may change while the place stays the same.
  const shape = JSON.stringify(Object.entries(specs).map(([name, spec]) =>
    [name, (spec as ReadSpec<unknown> | null)?.id ?? null, (spec as ReadSpec<unknown> | null)?.every ?? 0]));
  useEffect(() => {
    if (!document.hidden) reads.current?.of.set(latest.current as unknown as Record<string, ReadSpec<unknown> | null>);
  }, [shape]);

  const check = useCallback(() => {
    const current = reads.current;
    if (!current) return;
    const mine = {};
    setAsking(mine);
    void current.of.all().then(() => {
      setAsking((now) => (now === mine ? null : now));
      setChecked((count) => count + 1);
    });
  }, []);

  const amend = useCallback(<K extends keyof T & string>(name: K, change: (data: T[K]) => T[K]) => {
    reads.current?.of.amend(name, change as (data: unknown) => unknown);
  }, []);
  const doubt = useCallback((name: keyof T & string) => { reads.current?.of.doubt(name); }, []);

  const own = reads.current !== null && reads.current.scope === scope && state.run === reads.current.run;
  return { slots: own ? state.slots : {}, check, checking: asking !== null, checked, amend, doubt };
}
