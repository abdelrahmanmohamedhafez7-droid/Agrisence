import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useSession } from "../state/Session";
import { useRoute, useNavigate } from "../app/router";
import { Card, PageHead, Pill, StatePanel } from "../components/ui";

export function SimulationPage() {
  const { t } = useI18n();
  return (
    <>
      <PageHead title={t("simulation.title")} lede={t("simulation.lede")} eyebrow={t("nav.group.farm")} />
      <Card>
        <StatePanel kind="custom" title={t("simulation.disabled.title")}
                    body={t("simulation.disabled.body")} tone="unavailable" />
      </Card>
    </>
  );
}

export function ReportsPage() {
  const { t } = useI18n();
  return (
    <>
      <PageHead title={t("reports.title")} lede={t("reports.lede")} eyebrow={t("nav.group.account")} />
      <Card>
        <StatePanel kind="custom" title={t("reports.unavailable.title")}
                    body={t("reports.unavailable.body")} tone="unavailable" />
      </Card>
    </>
  );
}

export function SettingsPage() {
  const { t, locale, setLocale, formatDateTime } = useI18n();
  const { theme, setTheme, reducedMotion, setReducedMotion, systemPrefersReducedMotion } = usePreferences();
  const { session, scope, signOut } = useSession();
  const navigate = useNavigate();
  void useRoute();

  return (
    <>
      <PageHead title={t("settings.title")} lede={t("settings.lede")} eyebrow={t("nav.group.account")} />

      <div className="grid two">
        <Card>
          <div className="card-head"><h2>{t("settings.appearance")}</h2></div>
          <div className="seg" role="group" aria-label={t("common.theme")}>
            {(["light", "dark", "system"] as const).map((choice) => (
              <button key={choice} type="button" onClick={() => setTheme(choice)}
                      aria-pressed={theme === choice}>
                {t(choice === "light" ? "common.theme.light"
                  : choice === "dark" ? "common.theme.dark" : "common.theme.system")}
              </button>
            ))}
          </div>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("settings.language")}</h2></div>
          <div className="seg" role="group" aria-label={t("common.language")}>
            <button type="button" onClick={() => setLocale("en")} aria-pressed={locale === "en"}
                    lang="en">English</button>
            <button type="button" onClick={() => setLocale("ar")} aria-pressed={locale === "ar"}
                    lang="ar">العربية</button>
          </div>
          <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
            {t("settings.language.body")}
          </p>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("settings.motion")}</h2></div>
          <div className="seg" role="group" aria-label={t("common.reduceMotion")}>
            <button type="button" aria-pressed={!reducedMotion}
                    onClick={() => setReducedMotion(false)}>{t("common.off")}</button>
            <button type="button" aria-pressed={reducedMotion}
                    onClick={() => setReducedMotion(true)}>{t("common.on")}</button>
          </div>
          <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
            {t("settings.motion.body")}
          </p>
          {systemPrefersReducedMotion ? (
            <p className="hint" style={{ marginBlockStart: "var(--space-2)" }}>
              {t("common.on")} · {t("common.theme.system")}
            </p>
          ) : null}
        </Card>

        <Card>
          <div className="card-head">
            <h2>{t("settings.account")}</h2>
            <Pill tone="info">{session?.actor.role ?? "—"}</Pill>
          </div>
          <ul className="list">
            <li className="row-item">
              <span className="row-title">{t("settings.scope")}</span>
              <span className="mono">{scope ? `${scope.farm}${scope.plot ? ` · ${scope.plot}` : ""}` : "—"}</span>
            </li>
            <li className="row-item">
              <span className="row-title">{t("settings.session")}</span>
              <span className="mono">
                {session ? t("settings.session.expires", { when: formatDateTime(session.expiresAtUtc) })
                  : t("settings.session.none")}
              </span>
            </li>
          </ul>
          <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
            {t("settings.scope.body")}
          </p>
          <div className="panel-actions">
            <button type="button" className="btn btn--sm" onClick={() => { void signOut(); navigate("/login"); }}>
              {t("common.signOut")}
            </button>
          </div>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("settings.password")}</h2></div>
          <p className="card-sub">{t("settings.password.body")}</p>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("settings.about")}</h2></div>
          <p className="card-sub">{t("settings.about.body")}</p>
        </Card>
      </div>
    </>
  );
}
