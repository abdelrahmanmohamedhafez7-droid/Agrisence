import { useCallback, useEffect, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useSession } from "../state/Session";
import { useRoute, useNavigate } from "../app/router";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { AccountView } from "../api/contract";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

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
              <span className="mono">
                {!scope ? "—"
                  : scope.farm === "*" ? t("settings.permissions.global")
                    : `${scope.farm}${scope.plot ? ` · ${scope.plot}` : ""}`}
              </span>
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
          <PasswordCard />
        </Card>

        <Card>
          <div className="card-head"><h2>{t("settings.permissions")}</h2></div>
          <PermissionsCard />
        </Card>

        <Card>
          <div className="card-head"><h2>{t("settings.about")}</h2></div>
          <p className="card-sub">{t("settings.about.body")}</p>
        </Card>
      </div>
    </>
  );
}

/**
 * The password form. It posts to the BFF, which posts to G01; nothing here decides whether a
 * credential is valid, and every answer the grower sees is the authority's own.
 */
function PasswordCard() {
  const { t } = useI18n();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [done, setDone] = useState<{ sessionsRevoked: number | null } | null>(null);

  const mismatch = confirm.length > 0 && next !== confirm;
  const tooShort = next.length > 0 && next.length < 12;
  const ready = current.length > 0 && next.length >= 12 && next === confirm && !busy;

  const submit = async () => {
    if (!ready) return;
    setBusy(true);
    setFailure(null);
    setDone(null);
    const result = await api.changePassword(current, next);
    setBusy(false);
    if (result.state === "ok") {
      setDone({ sessionsRevoked: result.data.sessionsRevoked });
      setCurrent(""); setNext(""); setConfirm("");
      return;
    }
    setFailure(result);
  };

  return (
    <div className="stack">
      <p className="card-sub">{t("settings.password.body")}</p>
      <Field id="pw-current" label={t("settings.password.current")}>
        <input id="pw-current" className="input" type="password" autoComplete="current-password"
               value={current} onChange={(event) => setCurrent(event.target.value)} />
      </Field>
      <Field id="pw-new" label={t("settings.password.new")}
             hint={tooShort ? t("settings.password.short") : t("settings.password.hint")}>
        <input id="pw-new" className="input" type="password" autoComplete="new-password"
               aria-invalid={tooShort} value={next}
               onChange={(event) => setNext(event.target.value)} />
      </Field>
      <Field id="pw-confirm" label={t("settings.password.confirm")}
             hint={mismatch ? t("settings.password.mismatch") : undefined}>
        <input id="pw-confirm" className="input" type="password" autoComplete="new-password"
               aria-invalid={mismatch} value={confirm}
               onChange={(event) => setConfirm(event.target.value)} />
      </Field>
      <div className="panel-actions">
        <Button variant="primary" disabled={!ready} onClick={() => { void submit(); }}>
          {busy ? t("common.sending") : t("settings.password.submit")}
        </Button>
      </div>
      {failure ? <FailurePanel failure={failure} /> : null}
      {done ? (
        <StatePanel kind="custom" title={t("settings.password.done.title")}
                    body={done.sessionsRevoked !== null
                      ? t("settings.password.done.body", { count: String(done.sessionsRevoked) })
                      : t("settings.password.done.bodyUnknown")} />
      ) : null}
    </div>
  );
}

/** What this account may do, as the authority reported it — never guessed by the page. */
function PermissionsCard() {
  const { t } = useI18n();
  const [account, setAccount] = useState<AccountView | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);

  const load = useCallback(async () => {
    const result = await api.account();
    if (result.state === "ok") { setAccount(result.data); setFailure(null); }
    else setFailure(result);
  }, []);

  useEffect(() => { void load(); }, [load]);

  if (failure) return <FailurePanel failure={failure} onRetry={() => { void load(); }} />;
  if (!account) return <p className="card-sub">{t("common.loading")}</p>;
  if (!account.scopes.length) {
    return <StatePanel kind="custom" title={t("settings.permissions.empty")} body="" />;
  }
  return (
    <div className="stack">
      <p className="card-sub">{t("settings.permissions.body")}</p>
      <ul className="list">
        {account.scopes.map((scope) => (
          <li key={`${scope.farm ?? "global"}:${scope.plot ?? "*"}`} className="row-item">
            <span className="row-main">
              <span className="row-title">
                {/* `*` is the authority's word for "every farm", not a name — and a grower
                    is never shown a wildcard where a scope belongs. */}
                {scope.farm === "*" ? t("settings.permissions.global")
                  : scope.farm ? `${scope.farm}${scope.plot ? ` · ${scope.plot}` : ""}`
                    : t("settings.permissions.global")}
              </span>
              <span className="row-meta">
                {accountRoleKey(scope.role) ? t(accountRoleKey(scope.role)!) : scope.role}
              </span>
            </span>
            <Pill tone="muted">{t("settings.permissions.count", { count: String(scope.permissions.length) })}</Pill>
          </li>
        ))}
      </ul>
    </div>
  );
}

function accountRoleKey(role: string): "role.owner" | "role.operator" | "role.viewer" | null {
  switch (role) {
    case "OWNER": return "role.owner";
    case "OPERATOR": return "role.operator";
    case "VIEWER": return "role.viewer";
    default: return null;
  }
}
