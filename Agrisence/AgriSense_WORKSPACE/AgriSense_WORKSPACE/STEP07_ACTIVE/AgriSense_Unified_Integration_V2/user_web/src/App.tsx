import { useEffect, useRef } from "react";
import { useI18n } from "./i18n/I18nProvider";
import { useSession } from "./state/Session";
import { Shell } from "./components/Shell";
import { StatePanel } from "./components/ui";
import { normalise, navigate, rememberWanted, useRoute } from "./app/router";
import { LoginPage } from "./pages/Login";
import { OverviewPage } from "./pages/Overview";
import { JourneysPage } from "./pages/Journeys";
import { CameraPage } from "./pages/Camera";
import { AlertsPage } from "./pages/Alerts";
import { SettingsPage } from "./pages/Static";
import { SimulationPage } from "./pages/Simulation";
import { ReportsPage } from "./pages/Reports";
import { HistoryPage } from "./pages/History";
import { SetupPage } from "./pages/Setup";
import { IrrigationPage, VentilationPage } from "./pages/Controls";
import type { Route } from "./app/router";

const PAGES: Record<Route, () => JSX.Element> = {
  "/overview": OverviewPage,
  "/journeys": JourneysPage,
  "/camera": CameraPage,
  "/irrigation": IrrigationPage,
  "/ventilation": VentilationPage,
  "/simulation": SimulationPage,
  "/alerts": AlertsPage,
  "/history": HistoryPage,
  "/reports": ReportsPage,
  "/settings": SettingsPage,
  "/setup": SetupPage
};

export function App() {
  const { t } = useI18n();
  const { status, session, failure, refresh, signOut } = useSession();
  const route = useRoute();
  const Page = PAGES[normalise(route)];

  // A session that ended sends the reader to sign in — once, with the reason kept.
  // A bookmark opened without a session is remembered; a page left by signing out is not, so
  // the next account starts at its own farm.
  const before = useRef(status);
  useEffect(() => {
    if (status === "anonymous" && window.location.pathname !== "/login") {
      if (before.current === "unknown" && window.location.pathname !== "/") rememberWanted(normalise(window.location.pathname));
      navigate("/login");
    }
    // Somebody is signed in after all, for one because another tab did it. The page under this
    // address is already the overview, so the address says so too.
    if (status === "signedIn" && window.location.pathname === "/login") window.history.replaceState({}, "", "/overview");
    before.current = status;
  }, [status]);

  if (status === "unknown") {
    return (
      <main className="main" id="main-content">
        <div className="main-inner"><StatePanel page kind="loading" /></div>
      </main>
    );
  }

  if (status === "unreachable" && failure?.state === "denied") {
    return (
      <main className="main" id="main-content">
        <div className="main-inner">
          <StatePanel page kind="denied" title={t("state.noPlace.title")} body={t("state.noPlace.body")} actions={<>
            <button type="button" className="btn btn--primary" onClick={() => { void refresh(); }}>{t("state.noPlace.again")}</button>
            <button type="button" className="btn" onClick={() => { void signOut(); }}>{t("common.signOut")}</button>
          </>} />
        </div>
      </main>
    );
  }

  if (status === "unreachable") {
    return (
      <main className="main" id="main-content">
        <div className="main-inner">
          <StatePanel page kind="disconnected" title={t("state.disconnected.title")}
                      body={failure?.state === "disconnected" ? t("state.disconnected.body")
                        : t("state.unavailable.body")} />
        </div>
      </main>
    );
  }

  if (status === "anonymous") {
    return <LoginPage />;
  }

  // Another account gets a new page: nothing typed, read or half done by the last one stays in it.
  return (
    <Shell key={session?.actor.id} route={normalise(route)}>
      <Page />
    </Shell>
  );
}
