import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useSession } from "../state/Session";
import { api } from "../api/client";
import type { FarmRecordView } from "../api/contract";
import { ROUTES, navigate, useRoute } from "../app/router";
import type { Route } from "../app/router";
import { isPractice } from "../state/places";
import { Icons, Pill } from "./ui";
import type { MessageKey } from "../i18n/catalogue";

type NavEntry = { route: Route; labelKey: MessageKey; icon: keyof typeof Icons };

const WORK: NavEntry[] = [
  { route: "/overview", labelKey: "nav.overview", icon: "overview" },
  { route: "/journeys", labelKey: "nav.journeys", icon: "compass" },
  { route: "/camera", labelKey: "nav.camera", icon: "camera" },
  { route: "/alerts", labelKey: "nav.alerts", icon: "bell" },
  { route: "/history", labelKey: "nav.history", icon: "clock" },
  { route: "/reports", labelKey: "nav.reports", icon: "file" }
];

const FARM: NavEntry[] = [
  { route: "/irrigation", labelKey: "nav.irrigation", icon: "droplet" },
  { route: "/ventilation", labelKey: "nav.ventilation", icon: "wind" },
  { route: "/simulation", labelKey: "nav.simulation", icon: "flask" },
  { route: "/setup", labelKey: "nav.setup", icon: "gear" }
];

const ACCOUNT: NavEntry[] = [
  { route: "/settings", labelKey: "nav.settings", icon: "gear" }
];

/**
 * The phone keeps four pages one tap away and puts everything else behind one labelled
 * button. UX-CP04-D's promise still holds: every page the application has is in this bar's own
 * markup as a real link, so nothing is dropped; what changed is that a grower no longer has
 * to discover that a ten-item strip scrolls sideways.
 */
const PRIMARY: Route[] = ["/overview", "/journeys", "/irrigation", "/alerts"];

export function ThemeToggle() {
  const { t } = useI18n();
  const { theme, setTheme } = usePreferences();
  const order = ["light", "dark", "system"] as const;
  return (
    <div className="seg" role="group" aria-label={t("common.theme")}>
      {order.map((choice) => (
        <button key={choice} type="button" onClick={() => setTheme(choice)}
                aria-pressed={theme === choice}
                title={t(choice === "light" ? "common.theme.light"
                  : choice === "dark" ? "common.theme.dark" : "common.theme.system")}>
          {choice === "light" ? <Icons.sun size={15} /> : null}
          {choice === "dark" ? <Icons.moon size={15} /> : null}
          {choice === "system" ? <Icons.gear size={15} /> : null}
          <span className="sr-only">
            {t(choice === "light" ? "common.theme.light"
              : choice === "dark" ? "common.theme.dark" : "common.theme.system")}
          </span>
        </button>
      ))}
    </div>
  );
}

export function LanguageToggle() {
  const { locale, setLocale, t } = useI18n();
  return (
    <div className="seg" role="group" aria-label={t("common.language")}>
      <button type="button" onClick={() => setLocale("en")} aria-pressed={locale === "en"}
              lang="en">EN</button>
      <button type="button" onClick={() => setLocale("ar")} aria-pressed={locale === "ar"}
              lang="ar">ع</button>
    </div>
  );
}

/**
 * Scope is chosen, and always explicit. The service refuses a farm-scoped principal that
 * names no farm, so the selector is part of the shell rather than a page filter: a page
 * without a scope cannot honestly ask for anything.
 */
/** The way back from practice to the plot the reader came from, if the farm still lists it. */
export function PracticeReturn() {
  const { t } = useI18n();
  const { scope, home, selectScope } = useSession();
  const [farms, setFarms] = useState<FarmRecordView[] | null>(null);
  const inside = isPractice(scope?.farm);
  useEffect(() => {
    let gone = false;
    void api.farms().then((result) => { if (!gone && result.state === "ok") setFarms(result.data.farms ?? []); });
    return () => { gone = true; };
  }, [home]);
  const farm = farms?.find((entry) => entry.farm === home?.farm);
  const plot = farm?.plots?.find((entry) => entry.plot === home?.plot);
  if (plot) {
    const place = `${plot.label ?? plot.plot} · ${farm!.label ?? farm!.farm}`;
    return <button type="button" className="link" data-action="leave-practice"
                   onClick={() => { selectScope(home!); navigate("/overview"); }}>{t("practice.return", { place })}</button>;
  }
  return inside && farms ? <button type="button" className="link" onClick={() => navigate("/setup")}>{t("practice.leave")}</button> : null;
}

/**
 * One line that keeps practice and the real farm apart: when the practice plot itself is selected
 * every page says so. The simulation page has its own line and carries the same way back.
 */
function PracticeLine({ route }: { route: Route }) {
  const { t } = useI18n();
  const { scope } = useSession();
  if (!isPractice(scope?.farm) || route === "/simulation") return null;
  return (
    <div className="practice-line" role="note">
      <Icons.flask size={18} />
      <span>{t("practice.banner")}</span>
      <PracticeReturn />
    </div>
  );
}

export function ScopeSelector() {
  const { t } = useI18n();
  const { memberships, scope, selectScope, session } = useSession();
  const route = useRoute();
  // UX-CP05 P0-5: a global principal holds every farm, so the places it may *select* are the
  // farms the authority describes -- not only the membership rows it happens to carry. The
  // list is read, never assumed: an account that may not read them simply sees its memberships.
  // It is read again when the reader moves between pages, because setup can add a place.
  const [places, setPlaces] = useState<FarmRecordView[]>([]);
  const [read, setRead] = useState(false);
  const global = Boolean(session?.scope.global);
  const actor = session?.actor.id ?? null;

  useEffect(() => {
    if (!actor) { setPlaces([]); setRead(false); return; }
    let cancelled = false;
    void (async () => {
      const result = await api.farms();
      if (cancelled) return;
      setPlaces(result.state === "ok" && Array.isArray(result.data.farms) ? result.data.farms : []);
      setRead(true);
    })();
    return () => { cancelled = true; };
  }, [actor, route, scope?.farm, scope?.plot]);

  const options = useMemo(() => {
    const named = (farm: string, plot: string | null): string => {
      if (isPractice(farm)) return t("practice.name");
      const record = places.find((entry) => entry.farm === farm);
      const plotRecord = record?.plots?.find((entry) => entry.plot === plot);
      // Codes are shown only when the farm has no name for the place, not while names are on their way.
      if (!read && !record) return t("common.loading");
      const farmLabel = record?.label || farm;
      return plot ? `${plotRecord?.label || plot} · ${farmLabel}` : farmLabel;
    };
    const seen = new Map<string, string>();
    if (global) seen.set("*::", t("common.allFarms"));
    for (const member of memberships) {
      if (member.farm === "*") continue;          // never a place: offered as "choose" above
      seen.set(`${member.farm}::${member.plot ?? ""}`, named(member.farm, member.plot));
    }
    for (const farm of places) {
      // An account that belongs to a whole farm may open any of its plots.
      if (global || memberships.some((member) => member.farm === farm.farm && !member.plot)) {
        if (farm.plots?.length && !global && !(scope?.farm === farm.farm && !scope.plot)) seen.delete(`${farm.farm}::`);
        for (const plot of farm.plots ?? []) {
          seen.set(`${farm.farm}::${plot.plot}`, named(farm.farm, plot.plot));
        }
      }
    }
    // A selection restored from a previous visit stays selectable even before the farm list
    // arrives, so the header never shows a value that is not in its own options.
    if (scope && !seen.has(`${scope.farm}::${scope.plot ?? ""}`)) {
      seen.set(`${scope.farm}::${scope.plot ?? ""}`, named(scope.farm, scope.plot));
    }
    return [...seen.entries()];
  }, [memberships, places, read, global, scope, t]);

  if (options.length === 0) {
    return <Pill tone="warn">{t("state.unavailable.noFarm.title")}</Pill>;
  }

  const practice = options.filter(([value]) => isPractice(value.split("::")[0]));
  const own = options.filter((entry) => !practice.includes(entry));
  const current = scope ? `${scope.farm}::${scope.plot ?? ""}` : "";
  // The plot leads and its farm stands under it. Each name keeps its own direction and may take a
  // second line, so a narrow header never hides which plot this is.
  const shown = options.find(([value]) => value === current)?.[1] ?? "";
  const cut = scope?.plot && !isPractice(scope.farm) ? shown.lastIndexOf(" · ") : -1;

  return (
    <div className="scope-selector">
      <label htmlFor="scope-select"><Icons.field size={18} /><span>{t("common.scope")}</span></label>
      <div className="scope-box">
      <span className="scope-shown" aria-hidden="true">
        <strong dir="auto">{cut > 0 ? shown.slice(0, cut) : shown}</strong>
        {cut > 0 ? <span dir="auto">{shown.slice(cut + 3)}</span> : null}
      </span>
      <select id="scope-select" title={shown} value={current}
              onChange={(event) => {
                const [farm, plot] = event.target.value.split("::");
                if (farm) selectScope({ farm, plot: plot ? plot : null });
              }}>
        {own.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        {practice.length ? (
          <optgroup label={t("scope.practice")}>
            {practice.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </optgroup>
        ) : null}
      </select>
      </div>
    </div>
  );
}

function NavList({ entries, current, labelKey }:
  { entries: NavEntry[]; current: Route; labelKey?: MessageKey }) {
  const { t } = useI18n();
  return (
    <>
      {labelKey ? <p className="nav-group-label">{t(labelKey)}</p> : null}
      {entries.map(({ route, labelKey: key, icon }) => {
        const IconComponent = Icons[icon];
        return (
          <a key={route} className="nav-item" href={route}
             aria-current={current === route ? "page" : undefined}
             onClick={(event) => { event.preventDefault(); navigate(route); }}>
            <IconComponent size={18} className="icon" />
            <span>{t(key)}</span>
          </a>
        );
      })}
    </>
  );
}

/** The phone's bar: four pages, and one button that opens all the others. */
function PhoneNav({ route }: { route: Route }) {
  const { t } = useI18n();
  const { signOut, session } = useSession();
  const [open, setOpen] = useState(false);
  const sheetId = useId();
  const button = useRef<HTMLButtonElement | null>(null);
  const sheet = useRef<HTMLDivElement | null>(null);

  useEffect(() => { setOpen(false); }, [route]);
  useEffect(() => {
    if (!open) return undefined;
    sheet.current?.querySelector<HTMLElement>("a")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const entries = [...WORK, ...FARM, ...ACCOUNT];
  const elsewhere = !PRIMARY.includes(route);

  return (
    <nav className="bottomnav" aria-label={t("nav.primary")}>
      {open ? <div className="sheet-back" aria-hidden="true" onClick={() => setOpen(false)} /> : null}
      <div className="sheet" id={sheetId} ref={sheet} hidden={!open}>
        <p className="sheet-title">{t("nav.more.title")}</p>
        <div className="sheet-links">
          <NavList entries={entries.filter((entry) => !PRIMARY.includes(entry.route))} current={route} />
        </div>
        <div className="sheet-foot">
          <ThemeToggle />
          {session ? (
            <button type="button" className="btn" onClick={() => { void signOut(); }}>
              {t("common.signOut")}
            </button>
          ) : null}
        </div>
      </div>
      <div className="bottomnav-row">
        {PRIMARY.map((target) => {
          const entry = entries.find((item) => item.route === target);
          if (!entry) return null;
          const IconComponent = Icons[entry.icon];
          return (
            <a key={target} href={target} aria-current={route === target ? "page" : undefined}
               onClick={(event) => { event.preventDefault(); setOpen(false); navigate(target); }}>
              <IconComponent size={22} />
              <span>{t(entry.labelKey)}</span>
            </a>
          );
        })}
        <button type="button" ref={button} aria-expanded={open} aria-controls={sheetId}
                data-current={elsewhere ? "true" : undefined}
                onClick={() => setOpen((value) => !value)}>
          {open ? <Icons.close size={22} /> : <Icons.menu size={22} />}
          <span>{t("nav.more")}</span>
        </button>
      </div>
    </nav>
  );
}

export function Shell({ children, route }: { children: ReactNode; route: Route }) {
  const { t } = useI18n();
  const { signOut, session } = useSession();

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">{t("app.skip")}</a>

      <header className="topbar">
        <a className="brand" href="/overview"
           onClick={(event) => { event.preventDefault(); navigate("/overview"); }}>
          <span className="brand-mark" aria-hidden="true"><Icons.leaf size={20} /></span>
          <span className="brand-name">{t("brand.name")}</span>
        </a>
        <ScopeSelector />
        <div className="topbar-spacer" />
        <LanguageToggle />
        <div className="topbar-wide">
          <ThemeToggle />
          {session ? (
            <button type="button" className="btn btn--ghost btn--sm" onClick={() => { void signOut(); }}>
              {t("common.signOut")}
            </button>
          ) : null}
        </div>
      </header>

      <div className="body-grid">
        <nav className="nav" aria-label={t("brand.product")}>
          <NavList entries={WORK} current={route} labelKey="nav.group.work" />
          <NavList entries={FARM} current={route} labelKey="nav.group.farm" />
          <NavList entries={ACCOUNT} current={route} labelKey="nav.group.account" />
        </nav>

        <main className="main" id="main-content" tabIndex={-1}>
          <PracticeLine route={route} />
          <div className="main-inner" key={route}>{children}</div>
        </main>
      </div>

      <PhoneNav route={route} />

      <footer className="footer">
        <span>{t("footer.physical")}</span>
        <span>{t("footer.version", { version: "0.1.0" })}</span>
      </footer>
    </div>
  );
}
