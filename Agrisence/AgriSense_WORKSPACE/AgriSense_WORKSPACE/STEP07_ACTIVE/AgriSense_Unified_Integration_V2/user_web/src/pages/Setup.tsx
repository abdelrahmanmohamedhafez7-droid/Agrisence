import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { CropOption, CropSessionView, FarmRecordView } from "../api/contract";
import { greenhouseFieldKey } from "../i18n/catalogue";
import { useI18n } from "../i18n/I18nProvider";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

type Environment = "open_field" | "greenhouse";

const GREENHOUSE_FIELDS = [
  { key: "ventilation_capacity_m3_h", kind: "number" },
  { key: "window_area_sqm", kind: "number" },
  { key: "heat_load_kw", kind: "number" },
  { key: "roof_coverage_percent", kind: "number" }
] as const;

function isEmpty(value: string): boolean {
  return value.trim() === "";
}

/**
 * Farm setup: the farm and plot record the memberships name, and the crop on each plot.
 *
 * Two rules shape this page. A farm the farm has no record for is shown as *no record yet*,
 * never under a name this page made up. A greenhouse's structure is what the grower
 * declares — it is stored as an assumption the scientific layer may read, and the page says
 * so instead of presenting it as a measurement.
 */
export function SetupPage() {
  const { t, formatDateTime } = useI18n();
  const [farms, setFarms] = useState<FarmRecordView[] | null>(null);
  const [crops, setCrops] = useState<CropOption[]>([]);
  const [sessions, setSessions] = useState<CropSessionView[]>([]);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [actionFailure, setActionFailure] = useState<Failure | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [farmDraft, setFarmDraft] = useState({ farm: "", label: "", timezone: "UTC" });
  const [plotDraft, setPlotDraft] = useState({
    farm: "", plot: "", label: "", environment: "greenhouse" as Environment
  });
  const [characteristics, setCharacteristics] = useState<Record<string, string>>({});
  const [windShield, setWindShield] = useState(false);
  const [insulation, setInsulation] = useState(false);
  const [controls, setControls] = useState(false);
  const [cropDraft, setCropDraft] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    const [farmResult, cropResult, sessionResult] = await Promise.all([
      api.farms(), api.crops(), api.cropSessions()
    ]);
    if (farmResult.state === "ok") setFarms(farmResult.data.farms);
    else setFailure(farmResult);
    if (cropResult.state === "ok") setCrops(cropResult.data.crops);
    if (sessionResult.state === "ok") setSessions(sessionResult.data.cropSessions);
  }, []);

  useEffect(() => { void load(); }, [load]);

  const described = useMemo(() => (farms ?? []).filter((row) => row.described), [farms]);

  const describeFarm = async () => {
    setBusy(true);
    setActionFailure(null);
    setNotice(null);
    const result = await api.writeFarm(farmDraft.farm.trim(), {
      label: farmDraft.label.trim(),
      timezoneName: farmDraft.timezone.trim() || "UTC"
    });
    setBusy(false);
    if (result.state === "ok") {
      setNotice(t("setup.saved"));
      setFarmDraft({ farm: "", label: "", timezone: "UTC" });
      void load();
    } else setActionFailure(result);
  };

  const describePlot = async () => {
    setBusy(true);
    setActionFailure(null);
    setNotice(null);
    const payload: Record<string, string | number | boolean> = {};
    if (plotDraft.environment === "greenhouse") {
      for (const field of GREENHOUSE_FIELDS) {
        const raw = characteristics[field.key] ?? "";
        if (!isEmpty(raw)) payload[field.key] = Number(raw);
      }
      if (windShield) payload.wind_shield_installed = true;
      if (insulation) payload.roof_insulation_installed = true;
      if (controls) payload.ventilation_controls_present = true;
      const ventilation = characteristics.ventilation_type ?? "";
      if (ventilation) payload.ventilation_type = ventilation;
    }
    const result = await api.writePlot(plotDraft.farm.trim(), plotDraft.plot.trim(), {
      label: plotDraft.label.trim(),
      environment: plotDraft.environment,
      characteristics: payload
    });
    setBusy(false);
    if (result.state === "ok") {
      setNotice(t("setup.saved"));
      setPlotDraft({ farm: "", plot: "", label: "", environment: "greenhouse" });
      setCharacteristics({});
      void load();
    } else setActionFailure(result);
  };

  const startCrop = async (farm: string, plot: string) => {
    const crop = cropDraft[`${farm}:${plot}`];
    if (!crop) return;
    setBusy(true);
    setActionFailure(null);
    const result = await api.startCropSession({ farm, plot, crop });
    setBusy(false);
    if (result.state === "ok") { setNotice(t("setup.cropStarted")); void load(); }
    else setActionFailure(result);
  };

  const endCrop = async (session: CropSessionView) => {
    setBusy(true);
    setActionFailure(null);
    const result = await api.endCropSession(session.cropSessionId, "ended in the notebook");
    setBusy(false);
    if (result.state === "ok") { setNotice(t("setup.cropEnded")); void load(); }
    else setActionFailure(result);
  };

  return (
    <>
      <PageHead title={t("setup.title")} lede={t("setup.lede")} eyebrow={t("nav.group.farm")} />

      {failure ? <FailurePanel failure={failure} onRetry={() => { void load(); }} /> : null}
      {actionFailure ? <FailurePanel failure={actionFailure} onRetry={() => { void load(); }} /> : null}
      {notice ? <p className="hint" role="status">{notice}</p> : null}

      <div className="grid two">
        <Card>
          <div className="card-head"><h2>{t("setup.farm.describe")}</h2></div>
          <Field id="farm-id" label={t("setup.farm.id")} hint={t("setup.farm.idHint")} required>
            <input id="farm-id" className="input" value={farmDraft.farm}
                   onChange={(event) => setFarmDraft({ ...farmDraft, farm: event.target.value })} />
          </Field>
          <Field id="farm-label" label={t("setup.farm.label")} required>
            <input id="farm-label" className="input" value={farmDraft.label}
                   onChange={(event) => setFarmDraft({ ...farmDraft, label: event.target.value })} />
          </Field>
          <Field id="farm-tz" label={t("setup.farm.timezone")} hint={t("setup.farm.timezoneHint")}>
            <input id="farm-tz" className="input" value={farmDraft.timezone}
                   onChange={(event) => setFarmDraft({ ...farmDraft, timezone: event.target.value })} />
          </Field>
          <Button variant="primary" disabled={busy}
                  onClick={() => { void describeFarm(); }}>
            {t("setup.save")}
          </Button>
        </Card>

        <Card>
          <div className="card-head"><h2>{t("setup.plot.describe")}</h2></div>
          <Field id="plot-farm" label={t("setup.farm.id")} required>
            <input id="plot-farm" className="input" value={plotDraft.farm}
                   onChange={(event) => setPlotDraft({ ...plotDraft, farm: event.target.value })} />
          </Field>
          <Field id="plot-id" label={t("setup.plot.id")} required>
            <input id="plot-id" className="input" value={plotDraft.plot}
                   onChange={(event) => setPlotDraft({ ...plotDraft, plot: event.target.value })} />
          </Field>
          <Field id="plot-label" label={t("setup.plot.label")}>
            <input id="plot-label" className="input" value={plotDraft.label}
                   onChange={(event) => setPlotDraft({ ...plotDraft, label: event.target.value })} />
          </Field>
          <Field id="plot-env" label={t("setup.plot.environment")}>
            <select id="plot-env" className="input" value={plotDraft.environment}
                    onChange={(event) => setPlotDraft({
                      ...plotDraft, environment: event.target.value as Environment
                    })}>
              <option value="greenhouse">{t("setup.environment.greenhouse")}</option>
              <option value="open_field">{t("setup.environment.open_field")}</option>
            </select>
          </Field>

          {plotDraft.environment === "greenhouse" ? (
            <fieldset className="field">
              <legend>{t("setup.greenhouse.structure")}</legend>
              <p className="hint">{t("setup.greenhouse.hint")}</p>
              <Field id="vent-type" label={t("setup.greenhouse.ventilationType")}>
                <select id="vent-type" className="input"
                        value={characteristics.ventilation_type ?? ""}
                        onChange={(event) => setCharacteristics({
                          ...characteristics, ventilation_type: event.target.value
                        })}>
                  <option value="">{t("common.unknown")}</option>
                  <option value="ridge">{t("setup.ventilation.ridge")}</option>
                  <option value="side">{t("setup.ventilation.side")}</option>
                  <option value="roof">{t("setup.ventilation.roof")}</option>
                  <option value="fan">{t("setup.ventilation.fan")}</option>
                  <option value="none">{t("setup.ventilation.none")}</option>
                </select>
              </Field>
              {GREENHOUSE_FIELDS.map((field) => (
                <Field key={field.key} id={field.key} label={t(`setup.greenhouse.${field.key}`)}>
                  <input id={field.key} className="input" inputMode="decimal"
                         value={characteristics[field.key] ?? ""}
                         onChange={(event) => setCharacteristics({
                           ...characteristics, [field.key]: event.target.value
                         })} />
                </Field>
              ))}
              <label className="check">
                <input type="checkbox" checked={windShield}
                       onChange={(event) => setWindShield(event.target.checked)} />
                {t("setup.greenhouse.windShield")}
              </label>
              <label className="check">
                <input type="checkbox" checked={insulation}
                       onChange={(event) => setInsulation(event.target.checked)} />
                {t("setup.greenhouse.roof_insulation")}
              </label>
              <label className="check">
                <input type="checkbox" checked={controls}
                       onChange={(event) => setControls(event.target.checked)} />
                {t("setup.greenhouse.controls")}
              </label>
            </fieldset>
          ) : null}

          <Button variant="primary" disabled={busy} onClick={() => { void describePlot(); }}>
            {t("setup.save")}
          </Button>
        </Card>
      </div>

      <Card>
        <div className="card-head">
          <h2>{t("setup.farms")}</h2>
          <Button size="sm" onClick={() => { void load(); }}>{t("common.reload")}</Button>
        </div>
        {farms === null ? <StatePanel kind="loading" /> : null}
        {farms !== null && farms.length === 0 ? (
          <StatePanel kind="custom" title={t("setup.empty")} body={t("setup.empty.body")} />
        ) : null}
        <ul className="list">
          {(farms ?? []).map((farm) => (
            <li key={farm.farm} className="row-item">
              <span className="row-main">
                <span className="row-title">
                  {farm.label ?? t("setup.farm.noRecord")}
                  {farm.described ? null : (
                    <Pill tone="warn">{t("setup.farm.noRecordPill")}</Pill>
                  )}
                </span>
                <span className="row-meta">
                  {farm.role ? t("setup.farm.yourRole", { role: farm.role.toLowerCase() }) : ""}
                  {farm.timezone ? ` · ${farm.timezone}` : ""}
                  {farm.revision !== null
                    ? ` · ${t("setup.revision", { revision: String(farm.revision) })}`
                    : ""}
                </span>
                {farm.described ? null : <span className="row-meta">{t("setup.farm.noRecordBody")}</span>}
                {(farm.plots ?? []).map((plot) => {
                  const live = sessions.filter((session) => session.farm === farm.farm
                    && session.plot === plot.plot && session.status === "ACTIVE");
                  const key = `${farm.farm}:${plot.plot}`;
                  return (
                    <span key={key} className="row-meta">
                      <strong>{plot.label ?? plot.plot}</strong>{" "}
                      <Pill tone={plot.environment === "greenhouse" ? "info" : "muted"}>
                        {plot.environment === "greenhouse"
                          ? t("setup.environment.greenhouse")
                          : t("setup.environment.open_field")}
                      </Pill>{" "}
                      {Object.entries(plot.characteristics).map(([name, value]) => {
                        const label = greenhouseFieldKey(name);
                        return (
                          <span key={name}>
                            {label ? t(label) : name}: {String(value)}{" "}
                          </span>
                        );
                      })}
                      {live.length === 0 ? (
                        <span className="inline">
                          <select className="input" aria-label={t("setup.crop.choose")}
                                  value={cropDraft[key] ?? ""}
                                  onChange={(event) => setCropDraft({
                                    ...cropDraft, [key]: event.target.value
                                  })}>
                            <option value="">{t("setup.crop.choose")}</option>
                            {crops.map((crop) => (
                              <option key={crop.id} value={crop.id} disabled={!crop.enabled}>
                                {crop.label}{crop.enabled ? "" : ` — ${t("setup.crop.disabled")}`}
                              </option>
                            ))}
                          </select>
                          <Button size="sm" variant="primary" disabled={busy || !cropDraft[key]}
                                  onClick={() => { void startCrop(farm.farm, plot.plot); }}>
                            {t("setup.crop.start")}
                          </Button>
                        </span>
                      ) : null}
                      {live.map((session) => (
                        <span key={session.cropSessionId} className="inline">
                          <Pill tone="ok">{t("setup.crop.active", { crop: session.crop ?? "" })}</Pill>
                          <span className="row-meta">
                            {session.startedAt
                              ? formatDateTime(new Date(session.startedAt * 1000).toISOString())
                              : ""}
                          </span>
                          <Button size="sm" disabled={busy}
                                  onClick={() => { void endCrop(session); }}>
                            {t("setup.crop.end")}
                          </Button>
                        </span>
                      ))}
                    </span>
                  );
                })}
              </span>
            </li>
          ))}
        </ul>
        {described.length === 0 ? <p className="hint">{t("setup.describeHint")}</p> : null}
      </Card>
    </>
  );
}
