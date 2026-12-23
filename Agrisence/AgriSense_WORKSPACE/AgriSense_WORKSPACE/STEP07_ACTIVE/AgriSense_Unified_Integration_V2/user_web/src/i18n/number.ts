/**
 * Reads a number the way growers type it: Latin or Arabic digits, "." or "," or "٫" for the
 * decimal mark, "," or "٬" between thousands. Blank is `null` (nothing was said); text that is
 * not a number is `NaN`, so a form can refuse it. It never turns either of them into zero.
 *
 * "1,500" is one and a half to some readers and fifteen hundred to others. It is refused and the
 * reader is asked (`isAmbiguous`), because either guess could be a thousand times wrong.
 */
const plain = (text: string) => text.trim()
  .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x660))
  .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x6f0))
  .replace(/،/g, ",").replace(/−/g, "-");

const AMBIGUOUS = /^[-+]?[1-9]\d{0,2},\d{3}$/;

export function isAmbiguous(text: string): boolean {
  return AMBIGUOUS.test(plain(text));
}

export function readNumber(text: string): number | null {
  const typed = plain(text);
  if (typed === "") return null;
  if (AMBIGUOUS.test(typed)) return NaN;
  const arabic = /^[-+]?[1-9]\d{0,2}(٬\d{3})+(٫\d+)?$/.test(typed);
  const grouped = /^[-+]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?$/.test(typed);
  const number = arabic ? typed.replace(/٬/g, "").replace("٫", ".")
    : grouped ? typed.replace(/,/g, "") : typed.replace(/[٫,]/, ".");
  return /^[-+]?(\d+\.?\d*|\.\d+)$/.test(number) ? Number(number) : NaN;
}

/** Enough decimals to print a number exactly as it was given. A limit is never crossed by rounding. */
export function exactly(value: number): { maximumFractionDigits: number } {
  const text = value.toFixed(12).replace(/0+$/, "");
  return { maximumFractionDigits: Math.max(0, text.length - text.indexOf(".") - 1) };
}
