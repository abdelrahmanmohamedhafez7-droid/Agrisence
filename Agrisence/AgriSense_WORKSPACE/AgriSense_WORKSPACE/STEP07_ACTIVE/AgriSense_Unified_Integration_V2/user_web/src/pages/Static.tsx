import { useCallback, useEffect, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useSession } from "../state/Session";
import { useRoute, useNavigate } from "../app/router";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { AccountView, TeamMemberView } from "../api/contract";
import { teamRoleKey } from "../i18n/catalogue";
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

        <Card className="team-card">
          <TeamCard />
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
 * UX-CP05-A — the people on the farm.
 *
 * Accounts are created by G01's own enrolment authority, reached through the BFF with this
 * reader's token; the page holds no user table and keeps no password. What a refusal says is
 * the authority's sentence, shown as it came.
 */
function TeamCard() {
  const { t } = useI18n();
  const { scope } = useSession();
  const [team, setTeam] = useState<TeamMemberView[] | null>(null);
  // The reader's working scope answers first, but the session loads after this page mounts,
  // so the default is adopted when it arrives rather than frozen at mount.
  const [teamScope, setTeamScope] = useState({ farm: "", plot: "" });
  const [draft, setDraft] = useState({ username: "", password: "", role: "OPERATOR" });
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    const farm = teamScope.farm.trim();
    if (!farm || farm === "*") { setTeam(null); return; }
    const result = await api.team({ farm, plot: teamScope.plot.trim() || null });
    if (result.state === "ok") { setTeam(result.data.memberships); setFailure(null); }
    else { setTeam(null); setFailure(result); }
  }, [teamScope.farm, teamScope.plot]);

  useEffect(() => {
    if (teamScope.farm || !scope || scope.farm === "*") return;
    setTeamScope({ farm: scope.farm, plot: scope.plot ?? "" });
  }, [scope, teamScope.farm]);

  useEffect(() => { void load(); }, [load]);

  const create = async () => {
    const farm = teamScope.farm.trim();
    if (!farm || farm === "*") {
      setFailure({ state: "invalid", detail: t("settings.team.scopeRequired") });
      return;
    }
    setBusy(true); setFailure(null); setNotice(null);
    const result = await api.createAccount({
      username: draft.username.trim(), password: draft.password, role: draft.role,
      farm, plot: teamScope.plot.trim() || null
    });
    setBusy(false);
    if (result.state === "ok") {
      setNotice(t("settings.team.created", {
        username: result.data.username, role: t(teamRoleKey(result.data.role))
      }));
      setDraft({ username: "", password: "", role: draft.role });
      void load();
    } else setFailure(result);
  };

  return (
    <>
      <div className="card-head">
        <h2>{t("settings.team.title")}</h2>
        <Button size="sm" onClick={() => { void load(); }}>{t("common.reload")}</Button>
      </div>
      <p className="card-sub">{t("settings.team.body")}</p>
      <div className="inline">
        <Field id="team-farm" label={t("setup.farm.id")}>
          <input id="team-farm" className="input" value={teamScope.farm}
                 onChange={(event) => setTeamScope({ ...teamScope, farm: event.target.value })} />
        </Field>
        <Field id="team-plot" label={t("setup.plot.id")}>
          <input id="team-plot" className="input" value={teamScope.plot}
                 onChange={(event) => setTeamScope({ ...teamScope, plot: event.target.value })} />
        </Field>
      </div>
      {team === null ? <p className="muted">{t("settings.team.scopeRequired")}</p> : null}
      {team !== null && team.length === 0 ? <p className="muted">{t("settings.team.empty")}</p> : null}
      {team !== null && team.length > 0 ? (
        <ul className="list">
          {team.map((member) => (
            <li key={member.membershipId ?? `${member.username}-${member.plot ?? ""}`}
                className="row-item">
              <span className="row-main">
                <span className="row-title">{member.username ?? t("common.unknown")}</span>
                <span className="row-meta">
                  {member.plot ? `${member.farm} · ${member.plot}` : member.farm}
                </span>
              </span>
              <Pill tone={member.role === "OWNER" ? "ok" : "muted"}>
                {t(teamRoleKey(member.role))}
              </Pill>
            </li>
          ))}
        </ul>
      ) : null}

      <fieldset className="field">
        <legend>{t("settings.team.create")}</legend>
        <div className="inline">
          <Field id="account-username" label={t("settings.team.username")} required>
            <input id="account-username" className="input" autoComplete="off"
                   value={draft.username}
                   onChange={(event) => setDraft({ ...draft, username: event.target.value })} />
          </Field>
          <Field id="account-password" label={t("settings.team.password")} required
                 hint={t("settings.team.passwordHint")}>
            <input id="account-password" className="input" type="password" autoComplete="new-password"
                   value={draft.password}
                   onChange={(event) => setDraft({ ...draft, password: event.target.value })} />
          </Field>
          <Field id="account-role" label={t("settings.team.role")}>
            <select id="account-role" className="input" value={draft.role}
                    onChange={(event) => setDraft({ ...draft, role: event.target.value })}>
              <option value="OPERATOR">{t("settings.team.role.operator")}</option>
              <option value="VIEWER">{t("settings.team.role.viewer")}</option>
              <option value="OWNER">{t("settings.team.role.owner")}</option>
            </select>
          </Field>
        </div>
        <Button variant="primary" disabled={busy} data-action="create-account"
                onClick={() => { void create(); }}>
          {t("settings.team.createAction")}
        </Button>
        {notice ? <p className="hint" role="status">{notice}</p> : null}
      </fieldset>
      {failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} /> : null}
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
