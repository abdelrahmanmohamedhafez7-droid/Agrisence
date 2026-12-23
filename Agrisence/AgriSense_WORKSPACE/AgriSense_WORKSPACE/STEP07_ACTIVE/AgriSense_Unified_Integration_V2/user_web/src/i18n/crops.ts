import type { Locale } from "./catalogue";

/** The farm's crop names in Arabic. The farm answers in English; an unknown id keeps its label. */
const AR: Record<string, string> = {
  cucumber: "خيار", tomato: "طماطم", garlic: "ثوم", sweet_potato: "بطاطا", potato: "بطاطس",
  pepper: "فلفل", eggplant: "باذنجان", lettuce: "خس", onion: "بصل", faba_bean: "فول",
  strawberry: "فراولة", melon: "شمام", watermelon: "بطيخ", grapes: "عنب", citrus: "موالح",
  mango: "مانجو", guava: "جوافة", date_palm: "نخيل البلح", wheat: "قمح", maize: "ذرة"
};

function plain(id: string): string {
  const words = id.replace(/_/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function cropName(locale: Locale, id: string | null | undefined, label?: string | null): string {
  if (!id) return "—";
  if (locale === "ar") return AR[id] ?? label ?? plain(id);
  return label ?? plain(id);
}

/** The leaf conditions the photo check can name. */
const LEAF_AR: Record<string, string> = {
  healthy: "سليمة", bacterial_spot: "التبقع البكتيري", early_blight: "اللفحة المبكرة", late_blight: "اللفحة المتأخرة",
  leaf_mold: "عفن الأوراق", septoria_leaf_spot: "تبقع الأوراق السبتوري", target_spot: "التبقع الهدفي",
  spider_mites_two_spotted_spider_mite: "العنكبوت الأحمر ذو البقعتين",
  tomato_yellow_leaf_curl_virus: "فيروس تجعد واصفرار أوراق الطماطم", tomato_mosaic_virus: "فيروس تبرقش الطماطم",
  anthracnose: "الأنثراكنوز", bacterial_wilt: "الذبول البكتيري", downy_mildew: "البياض الزغبي",
  powdery_mildew: "البياض الدقيقي", gummy_stem_blight: "لفحة الساق الصمغية"
};

/** A model label such as `Tomato___Late_blight` as words. An unknown one keeps the model's words. */
export function leafName(locale: Locale, label: string): string {
  const id = (label.split("___").pop() ?? label).replace(/[\s-]+/g, "_").toLowerCase();
  return locale === "ar" ? LEAF_AR[id] ?? plain(id) : plain(id);
}
