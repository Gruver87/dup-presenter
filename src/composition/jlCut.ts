import type { CaptionCue, ResolvedSlide } from "../types";

/**
 * Phase 2 J/L-cut placement (pure, frame-deterministic).
 *
 * A slide carries `audio_lead_sec` (J-cut: its voice starts BEFORE its picture) and/or
 * `audio_lag_sec` (L-cut: its voice keeps playing AFTER its picture cuts away). When either is set,
 * the voice is lifted out of the slide's local `Sequence` (which would clip it at the picture end)
 * and placed on the absolute deck timeline at `start_sec + voice_delay_sec - audio_lead_sec`.
 * Subtitles are shifted by the same lead so words stay locked to the voice.
 */

/** Absolute frame at which the voice of a J/L-cut slide starts, or `null` for regular slides. */
export function jlVoiceStartFrame(slide: ResolvedSlide, fps: number): number | null {
  const lead = typeof slide.audio_lead_sec === "number" ? slide.audio_lead_sec : null;
  const lag = typeof slide.audio_lag_sec === "number" ? slide.audio_lag_sec : null;
  if (lead === null && lag === null) return null;
  const startSec = typeof slide.start_sec === "number" ? slide.start_sec : 0;
  const delaySec = typeof slide.voice_delay_sec === "number" ? slide.voice_delay_sec : 0;
  return Math.max(0, Math.round((startSec + delaySec - (lead ?? 0)) * fps));
}

/** Seconds subtitles must move earlier so they stay aligned with a J-cut voice. */
export function jlCaptionShiftSec(slide: ResolvedSlide): number {
  return typeof slide.audio_lead_sec === "number" && slide.audio_lead_sec > 0 ? slide.audio_lead_sec : 0;
}

/** Shift every cue and word earlier by `shiftSec` (clamped at slide-local 0). */
export function shiftCaptionCues(cues: CaptionCue[] | undefined, shiftSec: number): CaptionCue[] | undefined {
  if (!cues || shiftSec === 0) return cues;
  return cues.map((c) => ({
    ...c,
    start_sec: Math.max(0, c.start_sec - shiftSec),
    end_sec: Math.max(0, c.end_sec - shiftSec),
    words: c.words?.map((w) => ({ ...w, start: Math.max(0, w.start - shiftSec), end: Math.max(0, w.end - shiftSec) })),
  }));
}
