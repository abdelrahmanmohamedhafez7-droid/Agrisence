import { useState } from "react";
import type { FormEvent } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { useTheme } from "../state/theme";
import { Button, Field, Icons, Pill } from "../components/ui";
import { navigate } from "../app/router";

/**
 * Sign-in posts to the BFF, which posts to the farm's own authority and sets an opaque
 * HttpOnly cookie. Nothing here stores a credential, and there is no "remember me":
 * a session that outlives its revocation is not a convenience.
 */
export function LoginPage() {
  const { t } = useI18n();
  const { signIn, failure } = useSession();
  const { resolved } = useTheme();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const problem = await signIn(username.trim(), password);
    setBusy(false);
    if (!problem) {
      navigate("/overview");
      return;
    }
    if (problem.state === "unauthenticated") setError(t("login.invalid"));
    else if (problem.state === "denied") setError(t("login.denied"));
    else if (problem.state === "unavailable" || problem.state === "disconnected") {
      setError(t("login.unavailable"));
    } else if (problem.state === "error" || problem.state === "degraded") {
      setError(t("login.unavailable"));
    } else setError(t("login.invalid"));
  };

  return (
    <div className="auth">
      <main className="auth-card">
        <div className="auth-brand">
          <span className="brand-mark" aria-hidden="true"><Icons.leaf size={24} /></span>
          <div>
            <p className="brand-name">{t("brand.name")}</p>
            <p className="brand-sub">{t("brand.product")}</p>
          </div>
        </div>

        <div>
          <h1>{t("login.title")}</h1>
          <p className="lede">{t("login.brand.tagline")}</p>
        </div>

        <form className="auth-actions" onSubmit={onSubmit} noValidate>
          <Field id="login-username" label={t("login.username")} hint={t("login.username.hint")}>
            <input id="login-username" className="input" name="username" autoComplete="username"
                   value={username} onChange={(event) => setUsername(event.target.value)}
                   required aria-invalid={error ? true : undefined} />
          </Field>
          <Field id="login-password" label={t("login.password")}>
            <input id="login-password" className="input" name="password" type="password"
                   autoComplete="current-password" value={password}
                   onChange={(event) => setPassword(event.target.value)} required
                   aria-invalid={error ? true : undefined} />
          </Field>

          {error ? <p className="field-error" role="alert">{error}</p> : null}
          {failure?.state === "unavailable" ? <Pill tone="warn">{t("login.unavailable")}</Pill> : null}

          <Button variant="primary" type="submit"
                  disabled={busy || !username.trim() || !password}>
            {busy ? t("login.submitting") : t("login.submit")}
          </Button>
        </form>

        <p className="auth-aside">{t("login.noAccount")}</p>
        <p className="auth-aside" data-theme-resolved={resolved}>{t("footer.physical")}</p>
      </main>
    </div>
  );
}
