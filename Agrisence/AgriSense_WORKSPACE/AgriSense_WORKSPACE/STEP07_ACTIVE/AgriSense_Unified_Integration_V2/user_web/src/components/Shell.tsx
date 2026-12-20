import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useSession } from "../state/Session";
import { api } from "../api/client";
import type { FarmRecordView } from "../api/contract";
import { ROUTES, navigate, useRoute } from "../app/router";
import type { Route } from "../app/router";
import { Icons, Pill } from "./ui";
import type { MessageKey } from "../i18n/catalogue";

type NavEntry = { route: Route; labelKey: MessageKey; icon: keyof typeof Icons };

const WORK: NavEntry[] = [
  { route: "/overview", labelKey: "nav.overview", icon: "overview" },
  { route: "/journeys", labelKey: "nav.journeys", icon: "compass" },
  { route: "/camera", labelKey: "nav.camera", icon: "camera" },
  { route: "/alerts", labelKey: "nav.alerts", icon: "bell" }
];

const FARM: NavEntry[] = [
  { route: "/irrigation", labelKey: "nav.irrigation", icon: "droplet" },
  { route: "/ventilation", labelKey: "nav.ventilation", icon: "wind" },
  { route: "/simulation", labelKey: "nav.simulation", icon: "flask" },
  { route: "/setup", labelKey: "nav.setup", icon: "gear" }
];

const ACCOUNT: NavEntry[] = [
  { route: "/reports", labelKey: "nav.reports", icon: "file" },
  { route: "/settings", labelKey: "nav.settings", icon: "gear" }
];

/**
 * UX-CP04-D: the phone's navigation reaches **every** mandatory page, not the five that fit.
 * The bar scrolls horizontally rather than hiding a destination behind a gesture nobody is
 * told about, so setup, irrigation, ventilation, simulation and reports are one tap away on a
 * phone as well as on a desktop.
 */
const BOTTOM: Route[] = ["/overview", "/journeys", "/camera", "/alerts", "/irrigation",
                        "/ventilation", "/simulation", "/setup", "/reports", "/settings"];

function ThemeToggle() {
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

function LanguageToggle() {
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
function ScopeSelector() {
  const { t } = useI18n();
  const { memberships, scope, selectScope, session } = useSession();
  // UX-CP05 P0-5: a global principal holds every farm, so the places it may *select* are the
  // farms the authority describes -- not only the membership rows it happens to carry. The
  // list is read, never assumed: an account that may not read them simply sees its memberships.
  const [places, setPlaces] = useState<FarmRecordView[]>([]);
  const global = Boolean(session?.scope.global);

  useEffect(() => {
    if (!global) { setPlaces([]); return; }
    let cancelled = false;
    void (async () => {
      const result = await api.farms();
      if (cancelled || result.state !== "ok") return;
      setPlaces(Array.isArray(result.data.farms) ? result.data.farms : []);
    })();
    return () => { cancelled = true; };
  }, [global]);

  const options = useMemo(() => {
    const seen = new Map<string, string>();
    if (global) seen.set("*::", t("common.allFarms"));
    for (const member of memberships) {
      if (member.farm === "*") continue;          // already offered as "all farms" above
      const key = `${member.farm}::${member.plot ?? ""}`;
      seen.set(key, member.plot ? `${member.farm} · ${member.plot}` : member.farm);
    }
    for (const farm of places) {
      for (const plot of farm.plots ?? []) {
        const key = `${farm.farm}::${plot.plot}`;
        if (!seen.has(key)) {
          seen.set(key, `${farm.label || farm.farm} · ${plot.label || plot.plot}`);
        }
      }
    }
    // A selection restored from a previous visit stays selectable even before the farm list
    // arrives, so the header never shows a value that is not in its own options.
    if (scope && !seen.has(`${scope.farm}::${scope.plot ?? ""}`)) {
      seen.set(`${scope.farm}::${scope.plot ?? ""}`,
        scope.plot ? `${scope.farm} · ${scope.plot}` : scope.farm);
    }
    return [...seen.entries()];
  }, [memberships, places, global, scope, t]);

  if (options.length === 0) {
    return <Pill tone="warn">{t("state.unavailable.noFarm.title")}</Pill>;
  }

  const current = scope ? `${scope.farm}::${scope.plot ?? ""}` : "";

  return (
    <div className="scope-selector">
      <label htmlFor="scope-select">{t("common.scope")}</label>
      <select id="scope-select" className="input" value={current}
              onChange={(event) => {
                const [farm, plot] = event.target.value.split("::");
                if (farm) selectScope({ farm, plot: plot ? plot : null });
              }}>
        {options.map(([value, label]) => (
          <option key={value} value={value}>{label}</option>
        ))}
      </select>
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

export function Shell({ children, route }: { children: ReactNode; route: Route }) {
  const { t } = useI18n();
  const { signOut, session } = useSession();
  const current = useRoute();

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">{t("app.skip")}</a>

      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><Icons.leaf size={18} /></span>
          <span>
            <span className="brand-name">{t("brand.name")}</span>
            <span className="brand-sub"> · {t("brand.product")}</span>
          </span>
        </div>
        <div className="topbar-spacer" />
        <ScopeSelector />
        <LanguageToggle />
        <ThemeToggle />
        {session ? (
          <button type="button" className="btn btn--ghost btn--sm"
                  onClick={() => { void signOut(); }}>
            {t("common.signOut")}
          </button>
        ) : null}
      </header>

      <div className="body-grid">
        <nav className="nav" aria-label={t("brand.product")}>
          <NavList entries={WORK} current={route} labelKey="nav.group.work" />
          <NavList entries={FARM} current={route} labelKey="nav.group.farm" />
          <NavList entries={ACCOUNT} current={route} labelKey="nav.group.account" />
        </nav>

        <main className="main" id="main-content" tabIndex={-1}>
          <div className="main-inner">{children}</div>
        </main>
      </div>

      <nav className="bottomnav" aria-label={t("brand.product")}>
        {BOTTOM.map((target) => {
          const entry = [...WORK, ...FARM, ...ACCOUNT].find((item) => item.route === target);
          if (!entry) return null;
          const IconComponent = Icons[entry.icon];
          return (
            <a key={target} href={target} aria-current={route === target ? "page" : undefined}
               onClick={(event) => { event.preventDefault(); navigate(target); }}>
              <IconComponent size={20} />
              <span>{t(entry.labelKey)}</span>
            </a>
          );
        })}
      </nav>

      <footer className="footer">
        <span>{t("footer.physical")}</span>
        <span aria-hidden="true">·</span>
        <span>{t("footer.version", { version: "0.1.0" })}</span>
      </footer>
    </div>
  );
}
