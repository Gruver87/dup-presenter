import React from "react";
import {
  useCurrentFrame,
} from "remotion";
import { CaptionCue } from "../types";
import { FONT_MONO, FONT_SANS } from "../fonts";
import { useDeck } from "./deckContext";
import {
  PORTRAIT_CAPTION_BOTTOM,
  PORTRAIT_CAPTION_RIGHT,
  SQUARE_CAPTION_BOTTOM,
  SQUARE_CAPTION_SIDE,
} from "./frameSafe";

export { PORTRAIT_CAPTION_BOTTOM, PORTRAIT_CAPTION_RIGHT };

type CaptionKind = "portrait" | "square" | "landscape";

const captionKind = (isPortrait: boolean, isSquare: boolean): CaptionKind =>
  isPortrait ? "portrait" : isSquare ? "square" : "landscape";

/** 9:16 inset keeps burned captions above the short-form bottom bar and left of the action rail. */
export const captionWrapStyle = (kind: CaptionKind): React.CSSProperties => ({
  position: "absolute",
  left: kind === "portrait" ? 48 : kind === "square" ? SQUARE_CAPTION_SIDE : 120,
  right: kind === "portrait" ? PORTRAIT_CAPTION_RIGHT : kind === "square" ? SQUARE_CAPTION_SIDE : 120,
  bottom: kind === "portrait" ? PORTRAIT_CAPTION_BOTTOM : kind === "square" ? SQUARE_CAPTION_BOTTOM : 26,
  display: "flex",
  justifyContent: "center",
  pointerEvents: "none",
});

export const CaptionKaraokeLayer: React.FC<{ cue: CaptionCue; sec: number }> = ({ cue, sec }) => {
  const { CYAN, IS_PORTRAIT, IS_SQUARE, PINK, THEME } = useDeck();
  const words = cue.words ?? [];
  const kind = captionKind(IS_PORTRAIT, IS_SQUARE);
  return (
    <div style={captionWrapStyle(kind)}>
      <div
        style={{
          background: THEME.captionBg,
          color: THEME.captionText,
          padding: IS_PORTRAIT ? "14px 22px" : "10px 22px",
          borderRadius: 14,
          border: `1px solid ${THEME.cardBorder}`,
          fontFamily: FONT_SANS,
          fontSize: IS_PORTRAIT ? 28 : 24,
          fontWeight: 700,
          lineHeight: 1.32,
          textAlign: "center",
          maxWidth: "100%",
          boxShadow: "0 12px 30px rgba(0,0,0,0.45)",
        }}
      >
        {cue.speaker && (
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              padding: "2px 10px",
              borderRadius: 999,
              marginRight: 10,
              background: cue.speaker === "B" ? `${PINK}28` : `${CYAN}24`,
              border: `1px solid ${cue.speaker === "B" ? PINK : CYAN}`,
              color: cue.speaker === "B" ? PINK : CYAN,
              fontFamily: FONT_MONO,
              fontSize: IS_PORTRAIT ? 20 : 17,
              fontWeight: 900,
              verticalAlign: "middle",
            }}
          >
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: cue.speaker === "B" ? PINK : CYAN,
                boxShadow: `0 0 10px ${cue.speaker === "B" ? PINK : CYAN}`,
              }}
            />
            {cue.speaker === "A" ? "HOST" : cue.speaker === "B" ? "EXPERT" : cue.speaker}
          </span>
        )}
        {words.map((w, i) => {
          const current = sec >= w.start && sec < w.end;
          const spoken = sec >= w.end;
          return (
            <span
              key={`${i}-${w.start}`}
              style={{
                color: current ? CYAN : spoken ? THEME.captionText : "rgba(226,232,240,0.45)",
                textShadow: current ? `0 0 14px ${CYAN}` : undefined,
              }}
            >
              {w.w}
              {i < words.length - 1 ? " " : ""}
            </span>
          );
        })}
      </div>
    </div>
  );
};

export const DuoSpeakerChip: React.FC<{ speaker: string; large?: boolean }> = ({ speaker, large = false }) => {
  const { CYAN, IS_PORTRAIT, PINK } = useDeck();
  const col = speaker === "B" ? PINK : CYAN;
  const label = speaker === "A" ? "HOST" : speaker === "B" ? "EXPERT" : speaker;
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        padding: large ? "4px 14px" : "2px 10px",
        borderRadius: 999,
        marginRight: large ? 14 : 10,
        background: `${col}26`,
        border: `1.5px solid ${col}`,
        color: col,
        fontFamily: FONT_MONO,
        fontSize: large ? (IS_PORTRAIT ? 26 : 22) : IS_PORTRAIT ? 20 : 17,
        fontWeight: 900,
        verticalAlign: "middle",
      }}
    >
      <span
        style={{
          width: large ? 10 : 8,
          height: large ? 10 : 8,
          borderRadius: "50%",
          background: col,
          boxShadow: `0 0 10px ${col}`,
        }}
      />
      {label}
    </span>
  );
};

export const CaptionBoldLayer: React.FC<{ cue: CaptionCue }> = ({ cue }) => {
  const { IS_PORTRAIT, IS_SQUARE } = useDeck();
  return (
    <div style={captionWrapStyle(captionKind(IS_PORTRAIT, IS_SQUARE))}>
      <div
        style={{
          color: "#ffffff",
          fontFamily: FONT_SANS,
          fontSize: IS_PORTRAIT ? 58 : 46,
          fontWeight: 900,
          lineHeight: 1.12,
          textAlign: "center",
          maxWidth: "100%",
          textShadow: "0 0 4px #000, 0 0 10px #000, 0 4px 18px rgba(0,0,0,0.9)",
        }}
      >
        {cue.speaker && <DuoSpeakerChip speaker={cue.speaker} large />}
        {cue.text}
      </div>
    </div>
  );
};

export const CaptionMinimalLayer: React.FC<{ cue: CaptionCue }> = ({ cue }) => {
  const { IS_PORTRAIT, IS_SQUARE } = useDeck();
  return (
    <div style={captionWrapStyle(captionKind(IS_PORTRAIT, IS_SQUARE))}>
      <div
        style={{
          color: "#f8fafc",
          padding: IS_PORTRAIT ? "6px 14px" : "4px 12px",
          background: "rgba(3, 7, 18, 0.55)",
          borderRadius: 8,
          fontFamily: FONT_SANS,
          fontSize: IS_PORTRAIT ? 26 : 22,
          fontWeight: 500,
          lineHeight: 1.28,
          textAlign: "center",
          letterSpacing: "0.01em",
          textShadow: "0 2px 10px rgba(0,0,0,0.85)",
          maxWidth: "92%",
        }}
      >
        {cue.speaker && <DuoSpeakerChip speaker={cue.speaker} />}
        {cue.text}
      </div>
    </div>
  );
};

export const CaptionHighlightLayer: React.FC<{ cue: CaptionCue; sec: number }> = ({ cue, sec }) => {
  const { CYAN, IS_PORTRAIT, IS_SQUARE } = useDeck();
  const words = cue.words && cue.words.length > 0
    ? cue.words
    : cue.text.split(/\s+/).filter(Boolean).map((w) => ({ w, start: cue.start_sec, end: cue.end_sec }));
  return (
    <div style={captionWrapStyle(captionKind(IS_PORTRAIT, IS_SQUARE))}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: IS_PORTRAIT ? "8px 10px" : "6px 8px",
          maxWidth: "94%",
          fontFamily: FONT_SANS,
          fontSize: IS_PORTRAIT ? 34 : 28,
          fontWeight: 900,
          lineHeight: 1.2,
          textTransform: "uppercase",
          letterSpacing: "0.02em",
        }}
      >
        {words.map((w, i) => {
          const active = sec >= w.start && sec < w.end;
          return (
            <span
              key={`${i}-${w.start}`}
              style={{
                padding: active ? "3px 11px" : "3px 4px",
                borderRadius: 8,
                background: active ? CYAN : "rgba(4, 9, 20, 0.72)",
                color: active ? "#04101d" : "#f8fafc",
                boxShadow: active ? `0 0 22px ${CYAN}` : "0 4px 12px rgba(0,0,0,0.6)",
                transform: active ? "scale(1.06)" : undefined,
              }}
            >
              {w.w}
            </span>
          );
        })}
      </div>
    </div>
  );
};

export const CaptionOverlay: React.FC<{
  captions?: CaptionCue[];
  style?: "box" | "karaoke" | "bold" | "minimal" | "highlight";
}> = ({
  captions,
  style = "box",
}) => {
  const { FPS } = useDeck();
  const frame = useCurrentFrame();
  if (!captions || captions.length === 0) return null;
  const sec = frame / FPS;
  const cue = captions.find((c) => sec >= c.start_sec && sec <= c.end_sec);
  if (!cue) return null;
  if (style === "bold") return <CaptionBoldLayer cue={cue} />;
  if (style === "minimal") return <CaptionMinimalLayer cue={cue} />;
  if (style === "highlight") return <CaptionHighlightLayer cue={cue} sec={sec} />;
  // Every voiced cue carries word timings (audio_fx.build_word_captions). A cue without them is a defensive case, shown as box.
  if (style === "karaoke" && cue.words && cue.words.length > 0) return <CaptionKaraokeLayer cue={cue} sec={sec} />;
  return <CaptionOverlayBox captions={captions} />;
};

export const CaptionOverlayBox: React.FC<{ captions?: CaptionCue[] }> = ({ captions }) => {
  const { FPS, IS_PORTRAIT, IS_SQUARE, THEME } = useDeck();
  const kind = captionKind(IS_PORTRAIT, IS_SQUARE);
  const frame = useCurrentFrame();
  if (!captions || captions.length === 0) return null;
  const sec = frame / FPS;
  const active = captions.find((c) => sec >= c.start_sec && sec <= c.end_sec);
  if (!active) return null;

  return (
    <div
      style={{
        position: "absolute",
        left: kind === "portrait" ? 48 : kind === "square" ? SQUARE_CAPTION_SIDE : 120,
        right: kind === "portrait" ? PORTRAIT_CAPTION_RIGHT : kind === "square" ? SQUARE_CAPTION_SIDE : 120,
        bottom: kind === "portrait" ? PORTRAIT_CAPTION_BOTTOM : kind === "square" ? SQUARE_CAPTION_BOTTOM : 26,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          background: THEME.captionBg,
          color: THEME.captionText,
          padding: IS_PORTRAIT ? "14px 22px" : "10px 22px",
          borderRadius: 14,
          border: `1px solid ${THEME.cardBorder}`,
          fontFamily: FONT_SANS,
          fontSize: IS_PORTRAIT ? 28 : 24,
          fontWeight: 600,
          lineHeight: 1.32,
          textAlign: "center",
          maxWidth: "100%",
          boxShadow: "0 12px 30px rgba(0,0,0,0.45)",
        }}
      >
        {active.speaker && <DuoSpeakerChip speaker={active.speaker} />}
        {active.text}
      </div>
    </div>
  );
};

export const ProgressBar: React.FC = () => {
  const { BLUE, CYAN, DURATION, PINK, VIOLET } = useDeck();
  const frame = useCurrentFrame();
  const pct = (frame / Math.max(1, DURATION)) * 100;
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 7, background: "rgba(255,255,255,0.08)" }}>
      <div style={{ width: `${pct}%`, height: "100%", background: `linear-gradient(90deg, ${CYAN}, ${BLUE}, ${VIOLET}, ${PINK})`, boxShadow: `0 0 16px ${CYAN}` }} />
    </div>
  );
};

// Free stock clip behind a slide (Pexels / Pixabay). Dimmed by theme bg so text stays readable.
