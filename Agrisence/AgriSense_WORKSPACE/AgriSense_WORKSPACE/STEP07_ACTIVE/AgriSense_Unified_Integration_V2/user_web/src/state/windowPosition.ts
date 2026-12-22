import type { VentilationStatusView } from "../api/contract";

/**
 * The word for where a window is. The farm's lifecycle word `initialized` says only that a first
 * position was recorded, so a trusted report ("closed") is shown in its place. Every other word,
 * and every untrusted position, is passed through as the farm gave it.
 */
export function windowPosition(state: VentilationStatusView["state"]): string | null {
  if (!state) return null;
  if (state.state === "initialized" && state.positionTrusted && state.reportedState) return state.reportedState;
  return state.state;
}
