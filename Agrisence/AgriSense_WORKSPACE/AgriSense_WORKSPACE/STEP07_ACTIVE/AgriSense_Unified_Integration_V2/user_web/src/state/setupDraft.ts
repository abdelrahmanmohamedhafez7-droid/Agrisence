/** Text typed in farm setup, kept for one account in one browser tab until it is saved. */
export const SETUP_KEY = "agrisense.notebook.setup";
export function clearSetupDraft(): void {
  try { window.sessionStorage.removeItem(SETUP_KEY); } catch { /* nothing was kept */ }
}
