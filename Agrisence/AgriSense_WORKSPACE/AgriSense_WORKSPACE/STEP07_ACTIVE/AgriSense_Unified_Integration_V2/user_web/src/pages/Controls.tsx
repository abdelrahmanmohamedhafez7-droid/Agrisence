import { useI18n } from "../i18n/I18nProvider";
import { Card, PageHead, Pill, StatePanel } from "../components/ui";

/**
 * Irrigation and ventilation: the two places where a button could move water or air.
 *
 * This host has no route that can actuate either, so the notebook does not offer a button
 * that would only pretend. What it offers instead is the honest sentence, the scope the
 * request would carry, and the journey that records the decision (irrigation is one of the
 * six journeys and is recorded as a declaration, not an action).
 */
function ControlPage({ kind }: { kind: "irrigation" | "ventilation" }) {
  const { t } = useI18n();
  const offline = kind === "irrigation" ? "irrigation.offline" : "ventilation.offline";
  return (
    <>
      <PageHead title={t(`nav.${kind}`)} lede={t(`${kind}.lede`)} eyebrow={t("nav.group.farm")} />
      <Card>
        <div className="card-head">
          <h2>{t(kind === "irrigation" ? "irrigation.request" : "ventilation.request")}</h2>
          <Pill tone="warn">{t("overview.notWired")}</Pill>
        </div>
        <StatePanel kind="custom" title={t(offline)}
                    body={t(kind === "irrigation" ? "irrigation.request.hint" : "ventilation.lede")} />
        <p className="card-sub" style={{ marginBlockStart: "var(--space-4)" }}>
          {t("footer.physical")}
        </p>
      </Card>
    </>
  );
}

export const IrrigationPage = () => <ControlPage kind="irrigation" />;
export const VentilationPage = () => <ControlPage kind="ventilation" />;
