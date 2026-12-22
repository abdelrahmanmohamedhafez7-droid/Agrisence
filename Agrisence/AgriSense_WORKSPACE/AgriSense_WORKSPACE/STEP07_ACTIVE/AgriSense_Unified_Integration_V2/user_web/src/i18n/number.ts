/**
 * Reads a number the way growers type it: Latin or Arabic digits, "." or "," or "٫" for the
 * decimal mark. Blank is `null` (nothing was said); text that is not a number is `NaN`, so a
 * form can refuse it. It never turns either of them into zero, and it never changes a value.
 */
export function readNumber(text: string): number | null {
  const plain = text.trim()
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - 0x660))
    .replace(/[۰-۹]/g, (digit) => String(digit.charCodeAt(0) - 0x6f0))
    .replace(/[٫,]/g, ".").replace(/−/g, "-");
  if (plain === "") return null;
  return /^[-+]?(\d+\.?\d*|\.\d+)$/.test(plain) ? Number(plain) : NaN;
}
