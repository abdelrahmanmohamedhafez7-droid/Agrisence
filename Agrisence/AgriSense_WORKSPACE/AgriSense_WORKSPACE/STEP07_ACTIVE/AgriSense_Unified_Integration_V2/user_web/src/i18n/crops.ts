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
