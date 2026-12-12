/**
 * Locale switching.
 *
 * English is the authored default; Arabic is authored for the chrome (labels,
 * states, navigation) and for the quick-start documentation. This module does
 * not claim full localization: `coverage` reports how many authored strings are
 * translated, and any key without a translation falls back to English rather
 * than rendering a blank.
 */

export const LOCALES = Object.freeze({
  en: Object.freeze({ code: "en", label: "English", dir: "ltr" }),
  ar: Object.freeze({ code: "ar", label: "العربية", dir: "rtl" })
});

export const MESSAGES = Object.freeze({
  /* Navigation and chrome */
  "brand.sub": {
    en: "Independent P3 engineering shell · not production software",
    ar: "قشرة هندسية مستقلة P3 · ليست برمجيات إنتاجية"
  },
  "source.label": { en: "Source", ar: "المصدر" },
  "control.profile": { en: "Source profile", ar: "ملف تعريف المصدر" },
  "control.locale": { en: "Language", ar: "اللغة" },
  "control.theme": { en: "Theme", ar: "المظهر" },
  "nav.label": { en: "Pages", ar: "الصفحات" },
  "nav.overview": { en: "Overview", ar: "نظرة عامة" },
  "nav.sensors": { en: "Sensor Studio", ar: "استوديو المستشعرات" },
  "nav.journeys": { en: "Six-Journey Scenario Builder", ar: "منشئ سيناريوهات الرحلات الستة" },
  "nav.diagnostics": { en: "AI, Rules & Component Diagnostics", ar: "تشخيصات الذكاء والاحكام والمكونات" },
  "nav.irrigation": { en: "Irrigation", ar: "الري" },
  "nav.ventilation": { en: "Ventilation A & B", ar: "التهوية أ و ب" },
  "nav.camera": { en: "Camera", ar: "الكاميرا" },
  "nav.alerts": { en: "Alerts & Event Timeline", ar: "التنبيهات والخط الزمني" },
  "nav.settings": { en: "Diagnostics & Settings", ar: "التشخيصات والإعدادات" },
  "skip.link": { en: "Skip to main content", ar: "تخطي إلى المحتوى الرئيسي" },
  "footer.note": {
    en: "Engineering shell for independent P3 review. Not a production interface; no actuator, device or owner-data path is implemented.",
    ar: "قشرة هندسية لمراجعة P3 المستقلة. ليست واجهة إنتاجية؛ لا يوجد مسار للمشغّل أو الجهاز أو بيانات المالك."
  },
  "noscript": {
    en: "This shell requires JavaScript. The documentation and contracts under docs/M3/parallel/P3-engineering-gui/ remain readable without it.",
    ar: "هذه القشرة تتطلب JavaScript. تبقى الوثائق والعقود القابلة للقراءة دونه."
  },

  /* Page titles */
  "page.overview.title": { en: "Overview", ar: "نظرة عامة" },
  "page.sensors.title": { en: "Sensor Studio", ar: "استوديو المستشعرات" },
  "page.journeys.title": { en: "Six-Journey Scenario Builder", ar: "منشئ سيناريوهات الرحلات الستة" },
  "page.diagnostics.title": { en: "AI, Rules & Component Diagnostics", ar: "تشخيصات الذكاء والاحكام والمكونات" },
  "page.irrigation.title": { en: "Irrigation", ar: "الري" },
  "page.ventilation.title": { en: "Ventilation A & B", ar: "التهوية أ و ب" },
  "page.camera.title": { en: "Camera", ar: "الكاميرا" },
  "page.alerts.title": { en: "Alerts & Event Timeline", ar: "التنبيهات والخط الزمني" },
  "page.settings.title": { en: "Diagnostics & Settings", ar: "التشخيصات والإعدادات" },

  /* Shared states */
  "state.loading": { en: "Loading", ar: "جارٍ التحميل" },
  "state.empty": { en: "Nothing to show yet", ar: "لا يوجد ما يُعرض بعد" },
  "state.error": { en: "Could not load this view", ar: "تعذّر تحميل هذه الصفحة" },
  "state.degraded": { en: "Partially available", ar: "متاح جزئيًا" },
  "state.unavailable": { en: "Not available in this profile", ar: "غير متاح في هذا الملف الشخصي" },
  "state.stale": { en: "Showing cached values", ar: "تُعرض قيم محفوظة" },

  /* Labels */
  "label.synthetic": { en: "Synthetic", ar: "اصطناعي" },
  "label.fixture": { en: "Fixture", ar: "قالب تجريبي" },
  "label.missing": { en: "Missing", ar: "مفقود" },
  "label.unknown": { en: "Unknown", ar: "غير معروف" },
  "label.readOnly": { en: "Read-only", ar: "للقراءة فقط" },
  "label.noActuation": { en: "No actuation", ar: "بلا تشغيل ميكانيكي" },
  "label.notRequested": { en: "Not requested", ar: "لم يُطلب" },
  "label.gap": { en: "Gap preserved", ar: "الفجوة محفوظة" },

  /* Actions */
  "action.retry": { en: "Retry", ar: "إعادة المحاولة" },
  "action.cancel": { en: "Cancel", ar: "إلغاء" },
  "action.refresh": { en: "Reload fixtures", ar: "إعادة تحميل القوالب" },
  "action.acknowledge": { en: "Acknowledge", ar: "إقرار" },

  /* Profile-specific */
  "profile.mock.note": {
    en: "Local deterministic fixtures. No network request is made and no device is contacted.",
    ar: "قوالب محلية محددة. لا يُرسَل طلب شبكي ولا يتم الاتصال بجهاز."
  },
  "profile.readonly.note": {
    en: "Strict GET-only access to a private loopback test backend. Disabled until isolation and request enforcement are proven.",
    ar: "وصول للقراءة فقط عبر GET إلى خادم اختبار خاص على loopback. معطّل حتى تثبت العزلة وفرض الطلبات."
  },
  "profile.unavailable.reason": {
    en: "This profile is disabled in this build. Enabling it requires a separately authorized, isolated test backend.",
    ar: "هذا الملف الشخصي معطّل في هذه النسخة. تمكينه يتطلب خادم اختبار معزول ومفوَّض بشكل منفصل."
  }
});

export function translate(key, locale = "en", vars = {}) {
  const entry = MESSAGES[key];
  const fallback = entry?.en ?? key;
  let text = entry?.[locale] ?? fallback;
  for (const [name, value] of Object.entries(vars)) {
    text = text.replaceAll(`{${name}}`, String(value));
  }
  return text;
}

export function availableLocales() {
  return Object.values(LOCALES);
}

export function localeDirection(locale) {
  return LOCALES[locale]?.dir ?? "ltr";
}

/**
 * Counts authored translations. The UI surfaces this so a reader can see that
 * Arabic chrome is partial rather than implied to be complete.
 */
export function translationCoverage() {
  let total = 0;
  let translated = 0;
  for (const entry of Object.values(MESSAGES)) {
    for (const locale of ["en", "ar"]) {
      total += 1;
      if (typeof entry[locale] === "string" && entry[locale].length > 0) translated += 1;
    }
  }
  return Object.freeze({ total, translated, ratio: total === 0 ? 0 : translated / total });
}

export class LocaleController {
  #locale;
  #storage;
  constructor(initial = "en", storage = globalThis.sessionStorage ?? null) {
    if (!LOCALES[initial]) throw new Error(`unsupported locale: ${initial}`);
    this.#locale = initial;
    this.#storage = storage;
  }

  get locale() { return this.#locale; }

  get direction() { return LOCALES[this.#locale].dir; }

  set(locale, { persist = true } = {}) {
    if (!LOCALES[locale]) throw new Error(`unsupported locale: ${locale}`);
    this.#locale = locale;
    if (persist && this.#storage) {
      try { this.#storage.setItem("agrisense.locale", locale); } catch { /* storage may be unavailable */ }
    }
    applyDocumentLocale(this.#locale);
    return this.#locale;
  }

  t(key, vars) { return translate(key, this.#locale, vars); }

  /** Returns the value without mutating the document (used by tests). */
  peek(key, vars) { return translate(key, this.#locale, vars); }
}

export function applyDocumentLocale(locale) {
  if (typeof document === "undefined") return;
  const direction = localeDirection(locale);
  document.documentElement.lang = locale;
  document.documentElement.dir = direction;
  document.documentElement.dataset.locale = locale;
  for (const element of document.querySelectorAll("[data-i18n-key]")) {
    const key = element.getAttribute("data-i18n-key");
    if (!key) continue;
    element.textContent = translate(key, locale);
  }
  for (const element of document.querySelectorAll("[data-i18n-aria-label]")) {
    element.setAttribute("aria-label", translate(element.getAttribute("data-i18n-aria-label"), locale));
  }
}

export function readStoredLocale(storage = globalThis.sessionStorage ?? null) {
  try {
    const stored = storage?.getItem("agrisense.locale");
    return stored && LOCALES[stored] ? stored : null;
  } catch {
    return null;
  }
}
