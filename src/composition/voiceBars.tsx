import React from "react";
import { staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { useAudioData, visualizeAudio } from "@remotion/media-utils";

/** `visualizeAudio` requires a power-of-two sample count. */
const BAR_COUNT = 32;

/**
 * Audio-reactive bars for a slide's narration (`audio_viz: "bars"`).
 *
 * The spectrum is read from the same WAV the slide's `<Audio>` plays, at the frame local to the
 * voice `<Sequence>`. Bars therefore follow the voice exactly and every frame is deterministic.
 * `useAudioData` decodes the file and delays rendering internally until it is ready.
 * Rendered as a small corner accent so it never covers the slide headline or the captions.
 */
export const VoiceBars: React.FC<{ voiceFile: string }> = ({ voiceFile }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const audioData = useAudioData(staticFile(voiceFile));
  if (!audioData) return null;

  const spectrum = visualizeAudio({
    fps,
    frame,
    audioData,
    numberOfSamples: BAR_COUNT,
    optimizeFor: "accuracy",
    smoothing: true,
  });

  const boxW = Math.round(width * 0.2);
  const boxH = Math.round(height * 0.08);
  const gap = Math.max(2, Math.round(boxW / (BAR_COUNT * 4)));
  const barW = Math.max(2, Math.floor((boxW - gap * (BAR_COUNT - 1)) / BAR_COUNT));

  return (
    <div
      data-testid="voice-bars"
      style={{
        position: "absolute",
        top: Math.round(height * 0.14),
        right: Math.round(width * 0.04),
        width: boxW,
        height: boxH,
        display: "flex",
        alignItems: "flex-end",
        gap,
        pointerEvents: "none",
      }}
    >
      {spectrum.map((value, idx) => {
        const level = Math.min(1, Math.max(0, value));
        return (
          <div
            key={`vb-${idx}`}
            style={{
              width: barW,
              height: Math.max(3, Math.round(level * boxH)),
              borderRadius: barW / 2,
              background: "linear-gradient(180deg, #7ef9ff 0%, #3a8dff 100%)",
              opacity: 0.55 + 0.45 * level,
            }}
          />
        );
      })}
    </div>
  );
};
