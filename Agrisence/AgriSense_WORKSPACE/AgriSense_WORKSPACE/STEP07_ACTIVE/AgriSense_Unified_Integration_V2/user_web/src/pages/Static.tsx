import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useSession } from "../state/Session";
import { useRoute, useNavigate } from "../app/router";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { AccountView, FarmRecordView, TeamMemberView } from "../api/contract";
import { teamRoleKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { useDeviceTime } from "../state/farmZone";
import { isPractice, mayDo, roleAt } from "../state/places";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

export function SettingsPage() {
  const { t, locale, setLocale } = useI18n();
  const deviceTime = useDeviceTime();
  const { theme, setTheme, reducedMotion, setReducedMotion, systemPrefersReducedMotion } = usePreferences();
  const { session, signOut } = useSession();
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
          <div className="seg" role="group" aria-label={t("settings.motion")}>
            <button type="button" aria-pressed={!reducedMotion}
                    onClick={() => setReducedMotion(false)}>{t("common.on")}</button>
            <button type="button" aria-pressed={reducedMotion}
                    onClick={() => setReducedMotion(true)}>{t("common.off")}</button>
          </div>
          <p className="card-sub" style={{ marginBlockStart: "var(--space-3)" }}>
            {t("settings.motion.body")}
          </p>
          {systemPrefersReducedMotion ? (
            <p className="hint" style={{ marginBlockStart: "var(--space-2)" }}>
              {t("settings.motion.system")}
            </p>
          ) : null}
        </Card>

        <Card className="team-card">
          <TeamCard />
        </Card>

        <Card>
          <div className="card-head">
            <h2>{t("settings.account")}</h2>
          </div>
          <ul className="list">
            <li className="row-item">
              <span className="row-title">{t("settings.session")}</span>
              <span className="mono">
                {session ? t("settings.session.expires", { when: deviceTime(session.expiresAtUtc) })
                  : t("settings.session.none")}
              </span>
            </li>
          </ul>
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
          {/* Another account starts with nothing of this one. */}
          <PermissionsCard key={session?.actor.id ?? "none"} />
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
 * UX-CP05-A: the people on the farm.
 *
 * Accounts are created by G01's own enrolment authority, reached through the BFF with this
 * reader's token; the page holds no user table and keeps no password. The place is chosen by
 * name, and the form is offered only to an account the farm lets create others.
 */
function TeamCard() {
  const { t } = useI18n();
  const { scope } = useSession();
  const [farms, setFarms] = useState<FarmRecordView[]>([]);
  const [account, setAccount] = useState<AccountView | null>(null);
  const [team, setTeam] = useState<TeamMemberView[] | null>(null);
  // The working place answers first. The session loads after this page, so it is adopted late.
  const [chosen, setChosen] = useState("");
  const [part, setPart] = useState("");
  const [draft, setDraft] = useState({ username: "", password: "", role: "VIEWER" });
  const [errors, setErrors] = useState<{ username?: MessageKey; password?: MessageKey }>({});
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [refused, setRefused] = useState<Failure | null>(null);
  const [created, setCreated] = useState<string | null>(null);
  const working = scope && scope.farm !== "*" && !isPractice(scope.farm) ? scope.farm : "";
  // One farm needs no choosing.
  const real = farms.filter((entry) => !isPractice(entry.farm));
  const farm = chosen || working || (real.length === 1 ? real[0]!.farm : "");
  const reads = useRef(0);

  useEffect(() => {
    void api.farms().then((result) => { if (result.state === "ok") setFarms(result.data.farms ?? []); });
    void api.account().then((result) => { if (result.state === "ok") setAccount(result.data); else setFailure(result); });
  }, []);
  const load = useCallback(async () => {
    const mine = ++reads.current;
    setTeam(null);
    if (!farm) return;
    // Reading the people needs the same right as managing them, on the farm or on one plot.
    const only = scope?.farm === farm && account && !mayDo(account, "membership:manage", farm) ? scope.plot : null;
    if (!account) return;
    if (!mayDo(account, "membership:manage", farm, only)) { setFailure({ state: "denied", detail: "" }); return; }
    const result = await api.team({ farm, plot: only });
    if (mine !== reads.current) return;
    if (result.state === "ok") { setTeam((result.data.memberships ?? []).filter((row) => !row.revokedAt)); setFailure(null); } else setFailure(result);
  }, [farm, account, scope?.farm, scope?.plot]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { setPart(""); setCreated(null); setRefused(null); setErrors({}); }, [farm]);

  const record = farms.find((entry) => entry.farm === farm);
  const plots = record?.plots ?? [];
  const nameOf = (plot: string | null) => (plot ? plots.find((entry) => entry.plot === plot)?.label ?? plot : t("team.wholeFarm"));
  const mayAdd = mayDo(account, "identity:enroll");

  const create = async () => {
    const found = { ...(draft.username.trim() ? {} : { username: "team.error.username" as const }),
                    ...(draft.password.length >= 12 ? {} : { password: "team.error.password" as const }) };
    setErrors(found); setCreated(null);
    if (!farm || Object.keys(found).length) {
      document.getElementById(found.username ? "account-username" : "account-password")?.focus();
      return;
    }
    setBusy(true); setRefused(null);
    const username = draft.username.trim();
    const result = await api.createAccount({ username, password: draft.password, role: draft.role, farm, plot: part || null });
    setBusy(false);
    // The password leaves the page whatever the answer was.
    if (result.state === "ok") { setCreated(result.data.username); setDraft({ username: "", password: "", role: draft.role }); await load(); }
    else { setDraft({ ...draft, password: "" }); setRefused(result); await load(); }
  };

  return (
    <>
      <div className="card-head">
        <h2>{t("team.title")}</h2>
        {farm ? <Button size="sm" onClick={() => { void load(); }}>{t("common.reload")}</Button> : null}
      </div>
      <p className="card-sub">{t("team.body")}</p>
      <Field id="team-farm" label={t("team.where")}>
        <select id="team-farm" className="input" value={farm} onChange={(event) => { setCreated(null); setFailure(null); setChosen(event.target.value); }}>
          {!farm ? <option value="">{t("team.pick")}</option> : null}
          {farm && !real.some((entry) => entry.farm === farm) ? <option value={farm}>{record?.label ?? farm}</option> : null}
          {real.map((entry) => <option key={entry.farm} value={entry.farm}>{entry.label ?? entry.farm}</option>)}
        </select>
      </Field>
      {farm && team === null && !failure ? <p className="muted">{t("common.loading")}</p> : null}
      {team !== null && team.length === 0 ? <p className="muted">{t("team.empty")}</p> : null}
      {team !== null && team.length > 0 ? (
        <ul className="list">
          {team.map((member) => (
            <li key={member.membershipId ?? `${member.username}-${member.plot ?? ""}`} className="row-item">
              <span className="row-main">
                <span className="row-title"><bdi>{member.username ?? t("common.unknown")}</bdi></span>
                <span className="row-meta">{nameOf(member.plot)}</span>
              </span>
              <Pill tone={member.role === "OWNER" ? "ok" : "muted"}>{t(teamRoleKey(member.role))}</Pill>
            </li>
          ))}
        </ul>
      ) : null}
      {failure?.state === "denied" ? <p className="card-sub" role="status">{t("team.denied")}</p>
        : failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} /> : null}
      {created ? (
        <div className="notice notice--info" role="status">
          <span><strong>{t("team.created", { username: created })}</strong> {t("team.created.body")}</span>
        </div>
      ) : null}

      {account && !mayAdd ? <p className="card-sub">{t("team.notYours")}</p> : null}
      {mayAdd && farm ? (
        <form className="team-add" noValidate onSubmit={(event) => { event.preventDefault(); void create(); }}>
          <h3>{t("team.add")}</h3>
          <Field id="account-username" label={t("team.username")} error={errors.username ? t(errors.username) : undefined}>
            <input id="account-username" className="input" autoComplete="off" autoCapitalize="none" spellCheck={false} dir="auto" maxLength={128}
                   aria-invalid={errors.username ? true : undefined} value={draft.username}
                   onChange={(event) => setDraft({ ...draft, username: event.target.value })} />
          </Field>
          <Field id="account-password" label={t("team.password")} hint={t("team.passwordHint")} error={errors.password ? t(errors.password) : undefined}>
            <input id="account-password" className="input" type="password" autoComplete="new-password" dir="auto"
                   aria-invalid={errors.password ? true : undefined} value={draft.password}
                   onChange={(event) => setDraft({ ...draft, password: event.target.value })} />
          </Field>
          <Field id="account-role" label={t("team.role")}>
            <select id="account-role" className="input" value={draft.role}
                    onChange={(event) => setDraft({ ...draft, role: event.target.value })}>
              {(["VIEWER", "OPERATOR", "OWNER"] as const).map((role) => <option key={role} value={role}>{t(`team.role.${role}`)}</option>)}
            </select>
          </Field>
          <Field id="account-part" label={t("team.part")}>
            <select id="account-part" className="input" value={part} onChange={(event) => setPart(event.target.value)}>
              <option value="">{t("team.wholeFarm")}</option>
              {plots.map((entry) => <option key={entry.plot} value={entry.plot}>{entry.label ?? entry.plot}</option>)}
            </select>
          </Field>
          {refused ? <FailurePanel failure={refused} /> : null}
          <Button variant="primary" type="submit" disabled={busy} data-action="create-account">{busy ? t("common.sending") : t("team.create")}</Button>
        </form>
      ) : null}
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
  const { t, formatNumber } = useI18n();
  const { scope: here } = useSession();
  const [read, setFarms] = useState<FarmRecordView[] | null>(null);
  const farms = read ?? [];
  useEffect(() => {
    let gone = false;
    void api.farms().then((result) => { if (!gone) setFarms(result.state === "ok" ? result.data.farms ?? [] : []); });
    return () => { gone = true; };
  }, []);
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
  const role = here ? accountRoleKey(roleAt(account, here.farm, here.plot) ?? "") ?? "role.member" : null;
  return (
    <div className="stack">
      {here && role && read ? (
        <p data-role-here={role}><strong>{here.farm === "*" ? t("settings.role.everywhere", { role: t(role) })
          : t("settings.role.here", { place: placeName(farms, here.farm, here.plot, t("practice.name")), role: t(role) })}</strong></p>
      ) : null}
      <p className="card-sub">{t("settings.permissions.body")}</p>
      <ul className="list">
        {account.scopes.map((scope) => (
          <li key={`${scope.farm ?? "global"}:${scope.plot ?? "*"}`} className="row-item">
            <span className="row-main">
              <span className="row-title">
                {/* `*` is the authority's word for "every farm", not a name, so it is never shown. */}
                {!scope.farm || scope.farm === "*" ? t("settings.permissions.global") : placeName(farms, scope.farm, scope.plot, t("practice.name"))}
              </span>
              <span className="row-meta">
                {accountRoleKey(scope.role) ? t(accountRoleKey(scope.role)!) : scope.role}
              </span>
            </span>
            <Pill tone="muted">{t("settings.permissions.count", { count: formatNumber(scope.permissions.length) })}</Pill>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A place by the names the farm holds. A code stands in only when the farm has no name for it. */
function placeName(farms: FarmRecordView[], farm: string, plot: string | null, practice: string): string {
  if (isPractice(farm)) return practice;
  const record = farms.find((entry) => entry.farm === farm);
  const part = plot ? record?.plots?.find((entry) => entry.plot === plot)?.label ?? plot : null;
  return [part, record?.label ?? farm].filter(Boolean).join(" · ");
}

function accountRoleKey(role: string): "role.owner" | "role.operator" | "role.viewer" | null {
  switch (role) {
    case "OWNER": return "role.owner";
    case "OPERATOR": return "role.operator";
    case "VIEWER": return "role.viewer";
    default: return null;
  }
}
