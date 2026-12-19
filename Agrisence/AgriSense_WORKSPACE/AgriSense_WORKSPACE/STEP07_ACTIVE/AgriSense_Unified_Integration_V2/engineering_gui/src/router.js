/**
 * Hash router over the nine page containers.
 *
 * Hash navigation keeps the shell usable from a plain static file server with
 * no server-side rewrite rules, and it preserves browser back/forward behaviour.
 */

export const PAGES = Object.freeze([
  { id: "overview", titleKey: "page.overview.title" },
  { id: "sensors", titleKey: "page.sensors.title" },
  { id: "journeys", titleKey: "page.journeys.title" },
  { id: "diagnostics", titleKey: "page.diagnostics.title" },
  { id: "irrigation", titleKey: "page.irrigation.title" },
  { id: "ventilation", titleKey: "page.ventilation.title" },
  { id: "camera", titleKey: "page.camera.title" },
  { id: "alerts", titleKey: "page.alerts.title" },
  { id: "settings", titleKey: "page.settings.title" }
]);

export const PAGE_IDS = Object.freeze(PAGES.map((page) => page.id));

export function pageFromHash(hash = "") {
  if (hash === "" || hash === "#") return "overview";
  const match = /^#\/([a-z-]+)$/.exec(hash ?? "");
  if (!match) return null;
  const id = match[1];
  return PAGE_IDS.includes(id) ? id : null;
}

export function hashFor(id) {
  return PAGE_IDS.includes(id) ? `#/${id}` : "#/overview";
}

export class Router {
  #current;
  #listeners = new Set();

  constructor(initial = "overview") {
    this.#current = PAGE_IDS.includes(initial) ? initial : "overview";
  }

  get current() { return this.#current; }

  navigate(id) {
    const next = PAGE_IDS.includes(id) ? id : "overview";
    if (next === this.#current) return this.#current;
    this.#current = next;
    if (typeof window !== "undefined" && window.location.hash !== hashFor(next)) {
      window.location.hash = hashFor(next);
    }
    this.#emit();
    return next;
  }

  syncFromLocation() {
    const hash = typeof window === "undefined" ? "" : window.location.hash;
    const fromHash = pageFromHash(hash);
    if (fromHash && fromHash !== this.#current) {
      this.#current = fromHash;
      this.#emit();
    }
  }

  subscribe(listener) {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  #emit() {
    for (const listener of this.#listeners) {
      try { listener(this.#current); } catch { /* listeners must not break the router */ }
    }
  }
}
