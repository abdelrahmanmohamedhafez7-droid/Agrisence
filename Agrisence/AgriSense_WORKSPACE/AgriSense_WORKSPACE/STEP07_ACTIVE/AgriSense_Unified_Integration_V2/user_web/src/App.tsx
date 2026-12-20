import { useEffect } from "react";
import { useI18n } from "./i18n/I18nProvider";
import { useSession } from "./state/Session";
import { Shell } from "./components/Shell";
import { StatePanel } from "./components/ui";
import { normalise, navigate, useRoute } from "./app/router";
import { LoginPage } from "./pages/Login";
import { OverviewPage } from "./pages/Overview";
import { JourneysPage } from "./pages/Journeys";
import { CameraPage } from "./pages/Camera";
import { AlertsPage } from "./pages/Alerts";
import { SettingsPage } from "./pages/Static";
import { SimulationPage } from "./pages/Simulation";
import { ReportsPage } from "./pages/Reports";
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
  "/reports": ReportsPage,
  "/settings": SettingsPage,
  "/setup": SetupPage
};

export function App() {
  const { t } = useI18n();
  const { status, failure } = useSession();
  const route = useRoute();
  const Page = PAGES[normalise(route)];

  // A session that ended sends the reader to sign in — once, with the reason kept.
  useEffect(() => {
    if (status === "anonymous" && window.location.pathname !== "/login") {
      navigate("/login");
    }
  }, [status]);

  if (status === "unknown") {
    return (
      <main className="main" id="main-content">
        <div className="main-inner"><StatePanel kind="loading" /></div>
      </main>
    );
  }

  if (status === "unreachable") {
    return (
      <main className="main" id="main-content">
        <div className="main-inner">
          <StatePanel kind="disconnected" title={t("state.disconnected.title")}
                      body={failure?.state === "disconnected" ? t("state.disconnected.body")
                        : t("state.unavailable.body")} />
        </div>
      </main>
    );
  }

  if (status === "anonymous") {
    return (
      <div className="auth">
        <LoginPage />
      </div>
    );
  }

  return (
    <Shell route={normalise(route)}>
      <Page />
    </Shell>
  );
}
