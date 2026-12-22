import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useI18n } from "../i18n/I18nProvider";
import type { MessageKey } from "../i18n/catalogue";
import { useSession } from "../state/Session";
import { LanguageToggle, ThemeToggle } from "../components/Shell";
import { Button, Field, Icons } from "../components/ui";
import { SceneStage } from "../scene/SceneStage";
import { navigate, takeWanted } from "../app/router";

/**
 * The welcome, and the way in.
 *
 * Sign-in posts to the BFF, which posts to the farm's own authority and sets an opaque
 * HttpOnly cookie. Nothing here stores a credential, and there is no "remember me":
 * a session that outlives its revocation is not a convenience. The one thing this browser
 * keeps is that somebody has signed in here before, so a returning grower meets the form
 * directly instead of the introduction.
 */
type Intent = "start" | "return" | "sample";

const RETURNING_KEY = "agrisense.notebook.returning";

const INTENT_TEXT: Record<Intent, { title: MessageKey; body: MessageKey }> = {
  start: { title: "welcome.start.title", body: "welcome.start.body" },
  return: { title: "welcome.return.title", body: "welcome.return.body" },
  sample: { title: "welcome.sample.title", body: "welcome.sample.body" }
};

function hasReturned(): boolean {
  try { return window.localStorage.getItem(RETURNING_KEY) === "yes"; } catch { return false; }
}

export function LoginPage() {
  const { t } = useI18n();
  const { signIn } = useSession();
  const [intent, setIntent] = useState<Intent | null>(() => (hasReturned() ? "return" : null));
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [shown, setShown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nameField = useRef<HTMLInputElement | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);
  const chosen = useRef(false);

  // Focus follows a choice the reader made; it is never taken when the page first opens.
  useEffect(() => {
    if (!chosen.current) return;
    if (intent) nameField.current?.focus(); else heading.current?.focus();
  }, [intent]);

  const choose = (next: Intent | null) => {
    chosen.current = true;
    setError(null);
    setIntent(next);
  };

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!username.trim() || !password) { setError(t("welcome.need")); return; }
    setBusy(true);
    setError(null);
    const problem = await signIn(username.trim(), password);
    if (!problem) {
      try { window.localStorage.setItem(RETURNING_KEY, "yes"); } catch { /* only a convenience */ }
      const wanted = takeWanted();
      navigate(intent === "sample" ? "/simulation" : wanted ?? "/overview");
      return;
    }
    setBusy(false);
    if (problem.state === "denied") setError(t("login.denied"));
    else if (problem.state === "unauthenticated" || problem.state === "invalid") setError(t("login.invalid"));
    else setError(t("login.unavailable"));
  };

  return (
    <div className="welcome">
      <header className="welcome-top">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><Icons.leaf size={20} /></span>
          <span className="brand-name">{t("brand.name")}</span>
        </div>
        <div className="inline">
          <LanguageToggle />
          <ThemeToggle />
        </div>
      </header>

      <main className="welcome-main" id="main-content">
        {intent === null ? (
          <div className="welcome-copy" key="intro">
            <h1 ref={heading} tabIndex={-1}>{t("welcome.headline")}</h1>
            <p className="welcome-lede">{t("welcome.body")}</p>
            <div className="welcome-actions">
              <Button variant="primary" size="lg" onClick={() => choose("start")}>
                {t("welcome.start")}<span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span>
              </Button>
              <Button size="lg" onClick={() => choose("return")}>{t("welcome.returning")}</Button>
            </div>
            <button type="button" className="link-button" onClick={() => choose("sample")}>
              <Icons.flask size={18} /> {t("welcome.sample")}
            </button>
            <ul className="welcome-points">
              <li><Icons.thermo size={20} />{t("welcome.points.day")}</li>
              <li><Icons.sprout size={20} />{t("welcome.points.crop")}</li>
              <li><Icons.flask size={20} />{t("welcome.points.safe")}</li>
            </ul>
          </div>
        ) : (
          <div className="welcome-form" key={intent}>
            <button type="button" className="link-button" onClick={() => choose(null)}>
              <span className="flip" aria-hidden="true"><Icons.chevronStart size={18} /></span>{t("welcome.back")}
            </button>
            <h1>{t(INTENT_TEXT[intent].title)}</h1>
            <p className="welcome-lede">{t(INTENT_TEXT[intent].body)}</p>
            <form onSubmit={onSubmit} noValidate>
              <Field id="login-username" label={t("login.username")}>
                <input id="login-username" ref={nameField} className="input" name="username"
                       autoComplete="username" autoCapitalize="none" spellCheck={false} dir="auto"
                       value={username} onChange={(event) => setUsername(event.target.value)}
                       required aria-invalid={error ? true : undefined}
                       aria-describedby={error ? "login-error" : undefined} />
              </Field>
              <Field id="login-password" label={t("login.password")}>
                <div className="with-toggle">
                  <input id="login-password" className="input" name="password" dir="auto"
                         type={shown ? "text" : "password"} autoComplete="current-password"
                         value={password} onChange={(event) => setPassword(event.target.value)}
                         required aria-invalid={error ? true : undefined}
                         aria-describedby={error ? "login-error" : undefined} />
                  <button type="button" onClick={() => setShown((value) => !value)} aria-pressed={shown}
                          aria-label={shown ? t("welcome.password.hide") : t("welcome.password.show")}>
                    <Icons.eye size={20} />
                  </button>
                </div>
              </Field>
              {error ? <p className="field-error" id="login-error" role="alert">{error}</p> : null}
              <Button variant="primary" size="lg" type="submit" disabled={busy}>
                {busy ? t("login.submitting") : t("login.submit")}
              </Button>
            </form>
            <p className="welcome-aside">{t("login.noAccount")}</p>
          </div>
        )}
        <SceneStage view="hero" label={t("scene.label.farm")} className="welcome-scene" />
      </main>
    </div>
  );
}
