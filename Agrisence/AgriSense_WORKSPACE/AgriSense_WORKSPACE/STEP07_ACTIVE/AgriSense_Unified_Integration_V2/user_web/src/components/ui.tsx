import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import type { Failure } from "../api/client";
import { useI18n } from "../i18n/I18nProvider";
import type { MessageKey } from "../i18n/catalogue";

/* --------------------------------------------------------------------- icons */
type IconProps = { size?: number; className?: string };

const svg = (children: ReactNode, viewBox = "0 0 24 24") =>
  function Icon({ size = 18, className }: IconProps) {
    return (
      <svg className={className} width={size} height={size} viewBox={viewBox} fill="none"
           stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"
           strokeLinejoin="round" aria-hidden="true" focusable="false">
        {children}
      </svg>
    );
  };

export const Icons = {
  leaf: svg(<><path d="M4 20c0-8 6-14 16-16 0 10-6 16-14 16H4Z" /><path d="M9 15c2-3 5-5 8-6" /></>),
  overview: svg(<><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></>),
  compass: svg(<><circle cx="12" cy="12" r="9" /><path d="m15 9-2 5-5 2 2-5 5-2Z" /></>),
  camera: svg(<><path d="M4 8h3l1.5-2h7L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z" /><circle cx="12" cy="13" r="3.4" /></>),
  droplet: svg(<path d="M12 3s6 6.4 6 10.4A6 6 0 0 1 6 13.4C6 9.4 12 3 12 3Z" />),
  wind: svg(<><path d="M3 8h11a3 3 0 1 0-3-3" /><path d="M3 12h15a3 3 0 1 1-3 3" /><path d="M3 16h8" /></>),
  flask: svg(<><path d="M9 3h6" /><path d="M10 3v6L5 19a1.5 1.5 0 0 0 1.3 2h11.4A1.5 1.5 0 0 0 19 19l-5-10V3" /><path d="M7.5 15h9" /></>),
  clock: svg(<><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.5 2" /></>),
  bell: svg(<><path d="M6 9a6 6 0 1 1 12 0c0 4 1.5 6 1.5 6h-15S6 13 6 9Z" /><path d="M10 20a2 2 0 0 0 4 0" /></>),
  file: svg(<><path d="M14 3H7a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V7l-4-4Z" /><path d="M14 3v4h4" /><path d="M9 13h6M9 17h4" /></>),
  gear: svg(<><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2 2 2 0 1 1-4 0 1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.4-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 4a2 2 0 1 1 4 0 1.7 1.7 0 0 0 2.9 1.4l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21 11a2 2 0 1 1 0 4Z" /></>),
  sun: svg(<><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M19 5l-1.5 1.5M6.5 17.5 5 19" /></>),
  moon: svg(<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z" />),
  check: svg(<path d="m5 13 4 4L19 7" />),
  alert: svg(<><path d="M12 4 3 20h18L12 4Z" /><path d="M12 10v4M12 17.5v.5" /></>),
  offline: svg(<><path d="M3 3l18 18" /><path d="M8.5 15.5a5 5 0 0 1 7 0" /><path d="M5 12a10 10 0 0 1 4-2.4M14.5 9.6A10 10 0 0 1 19 12" /><path d="M12 19.5v.5" /></>),
  lock: svg(<><rect x="4" y="10" width="16" height="10" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></>),
  info: svg(<><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8v.5" /></>),
  arrow: svg(<path d="M5 12h14M13 6l6 6-6 6" />),
  menu: svg(<path d="M4 7h16M4 12h16M4 17h16" />),
  close: svg(<path d="M6 6l12 12M18 6 6 18" />),
  play: svg(<path d="M8 5v14l11-7L8 5Z" />),
  pause: svg(<path d="M9 5v14M15 5v14" />),
  /* Always "towards the start" and "towards the end" of the picture, which is not mirrored. */
  chevronStart: svg(<path d="m15 5-7 7 7 7" />),
  zoomIn: svg(<path d="M12 5v14M5 12h14" />),
  zoomOut: svg(<path d="M5 12h14" />),
  wholeView: svg(<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" />),
  chevronEnd: svg(<path d="m9 5 7 7-7 7" />),
  field: svg(<><path d="M3 20h18" /><path d="M6 20c0-5 2-9 6-14 4 5 6 9 6 14" /><path d="M12 6v14" /></>),
  house: svg(<><path d="M3 20V11l9-7 9 7v9" /><path d="M3 20h18M12 4v16M7 8v12M17 8v12" /></>),
  sprout: svg(<><path d="M12 21v-9" /><path d="M12 12c0-4 3-7 8-7 0 5-3 7-8 7ZM12 14c0-3-3-6-8-6 0 4 3 6 8 6Z" /></>),
  star: svg(<path d="m12 4 2.4 5 5.6.8-4 3.9.9 5.5-4.9-2.6-4.9 2.6.9-5.5-4-3.9 5.6-.8L12 4Z" />),
  eye: svg(<><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="2.8" /></>),
  soil: svg(<><path d="M3 9h18M5 14h.5M10 13h.5M15 15h.5M19 13h.5M8 18h.5M13 18.5h.5M17 19h.5" /><path d="M12 9V4M12 6c1-2 3-2 4-2 0 2-2 3-4 3" /></>),
  thermo: svg(<><path d="M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0Z" /><path d="M12 9v7" /></>),
  globe: svg(<><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a15 15 0 0 1 0 18a15 15 0 0 1 0-18Z" /></>)
};

/* -------------------------------------------------------------------- basics */
export function Button({ variant = "default", size = "md", children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: "default" | "primary" | "danger" | "ghost"; size?: "md" | "sm" | "lg" }) {
  const classes = ["btn", `btn--${variant}`, size !== "md" ? `btn--${size}` : ""].filter(Boolean).join(" ");
  return <button type="button" className={classes} {...rest}>{children}</button>;
}

export function Card({ children, className = "", ...rest }:
  HTMLAttributes<HTMLElement> & { children: ReactNode }) {
  return <section className={`card ${className}`.trim()} {...rest}>{children}</section>;
}

export type PillTone = "ok" | "warn" | "danger" | "info" | "muted";

export function Pill({ tone = "muted", children }:
  { tone?: PillTone; children: ReactNode }) {
  return (
    <span className={`pill pill--${tone}`}>
      <span className="dot" aria-hidden="true" />
      {children}
    </span>
  );
}

export function PageHead({ title, lede, eyebrow, actions }:
  { title: string; lede?: string; eyebrow?: string; actions?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
        <h1>{title}</h1>
        {lede ? <p className="lede">{lede}</p> : null}
      </div>
      {actions ? <div className="inline">{actions}</div> : null}
    </header>
  );
}

/* -------------------------------------------------------------- state panel */
export type PanelKind = "empty" | "loading" | "denied" | "unavailable" | "degraded"
  | "disconnected" | "error" | "notFound" | "custom";

const PANEL_KEYS: Record<Exclude<PanelKind, "custom">, { title: MessageKey; body: MessageKey }> = {
  empty: { title: "state.empty.title", body: "state.empty.body" },
  loading: { title: "state.loading.title", body: "state.loading.body" },
  denied: { title: "state.denied.title", body: "state.denied.body" },
  unavailable: { title: "state.unavailable.title", body: "state.unavailable.body" },
  degraded: { title: "state.degraded.title", body: "state.degraded.body" },
  disconnected: { title: "state.disconnected.title", body: "state.disconnected.body" },
  error: { title: "state.error.title", body: "state.error.body" },
  notFound: { title: "state.notFound.title", body: "state.notFound.body" }
};

const PANEL_ICON: Partial<Record<PanelKind, keyof typeof Icons>> = {
  denied: "lock", unavailable: "info", degraded: "info",
  disconnected: "offline", error: "alert", notFound: "info", empty: "leaf"
};

/** How far something the farm holds has come. `at` is the step it is on; the one after it is awaited. */
export function Steps({ label, names, at }: { label: string; names: string[]; at: number }) {
  return (
    <ol className="track" aria-label={label}>
      {names.map((name, index) => (
        <li key={name} data-state={index <= at ? "done" : index === at + 1 ? "wait" : "next"} aria-current={index === at ? "step" : undefined}>
          <span className="track-dot" aria-hidden="true">{index <= at ? <Icons.check size={16} /> : null}</span>{name}
        </li>
      ))}
    </ol>
  );
}

export function StatePanel({ kind, title, body, actions, tone, page = false }: {
  kind: PanelKind;
  title?: string;
  body?: string;
  actions?: ReactNode;
  tone?: "denied" | "unavailable" | "degraded" | "disconnected";
  /** The panel is the whole page: its title is then the main heading. */
  page?: boolean;
}) {
  const { t } = useI18n();
  const Heading = page ? "h1" : "h2";
  const keys = kind === "custom" ? null : PANEL_KEYS[kind];
  const IconComponent = Icons[PANEL_ICON[kind] ?? "info"];
  return (
    <div className={`panel${tone ? ` panel--${tone}` : kind !== "custom" ? ` panel--${kind}` : ""}`}
         role={kind === "loading" ? "status" : undefined}
         aria-live={kind === "loading" ? "polite" : undefined}>
      <span className="panel-icon">
        {kind === "loading" ? <span className="spinner" aria-hidden="true" /> : <IconComponent size={22} />}
      </span>
      <div>
        {/* Other panels stand right under the page title, so no level is skipped. */}
        <Heading>{title ?? (keys ? t(keys.title) : "")}</Heading>
        <p>{body ?? (keys ? t(keys.body) : "")}</p>
        {actions ? <div className="panel-actions">{actions}</div> : null}
      </div>
    </div>
  );
}

/**
 * A refusal the farm wrote in prose, kept only when it *is* prose.
 *
 * A denial used to reduce to one generic sentence, so a grower told "you may not grant this
 * role" was shown "outside the scope it holds" and had to guess. The farm's own sentence is
 * used when it is a sentence: no URL, no stack, no uppercase code, no raw path.
 */
export function farmSentence(detail: string | undefined): string | null {
  const text = (detail ?? "").trim();
  if (!text || text.length > 280) return null;
  if (/[:/\\]|\n|\t/.test(text)) return null;
  if (/(traceback|exception|error:|undefined|null\b|ENOENT)/i.test(text)) return null;
  if (/^[A-Z0-9_]+$/.test(text)) return null;
  return text;
}

/** Renders the state a failure calls for, in the interface's own words. */
export function FailurePanel({ failure, onRetry, scopeHint = false }: {
  failure: Failure; onRetry?: () => void; scopeHint?: boolean;
}) {
  const { t } = useI18n();
  const retry = onRetry ? <Button onClick={onRetry}>{t("common.retry")}</Button> : null;
  if (failure.state === "unauthenticated") {
    return <StatePanel kind="denied" title={t("login.sessionExpired")} body=""
      /* A fresh load finds no session, keeps this page as the place to return to, and asks to sign in. */
      actions={<Button variant="primary" onClick={() => window.location.reload()}>{t("login.submit")}</Button>} />;
  }
  if (failure.state === "denied") {
    const own = farmSentence(failure.detail);
    return (
      <StatePanel kind="denied"
        body={scopeHint ? t("state.unavailable.noFarm.body") : own ?? undefined}
        title={scopeHint ? t("state.unavailable.noFarm.title") : undefined}
        actions={retry} />
    );
  }
  if (failure.state === "unavailable") return <StatePanel kind="unavailable" actions={retry} />;
  if (failure.state === "degraded") return <StatePanel kind="degraded" actions={retry} />;
  if (failure.state === "disconnected") return <StatePanel kind="disconnected" actions={retry} />;
  if (failure.state === "notFound") return <StatePanel kind="notFound" actions={retry} />;
  if (failure.state === "invalid" || failure.state === "conflict") {
    return (
      <StatePanel kind="custom" title={t(failure.state === "invalid"
        ? "journeys.invalid" : "alerts.conflict")}
        body={failure.detail} actions={retry} tone="denied" />
    );
  }
  return <StatePanel kind="error" actions={retry} />;
}

/* -------------------------------------------------------------------- fields */
export function Field({ id, label, hint, error, children, required }: {
  id: string; label: string; hint?: string; error?: string; children: ReactNode; required?: boolean;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}{required ? <span aria-hidden="true"> *</span> : null}
      </label>
      {children}
      {error ? <p className="field-error" role="alert">{error}</p>
        : hint ? <p className="hint">{hint}</p> : null}
    </div>
  );
}

export function Stat({ value, label }: { value: ReactNode; label: string }) {
  return (
    <div className="stat">
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
    </div>
  );
}
