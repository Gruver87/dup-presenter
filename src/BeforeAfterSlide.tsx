import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame } from "remotion";
import { FONT_MONO, FONT_SANS } from "./fonts";
import { LowerThirdData, ResolvedSlide } from "./types";
import { useDeck } from "./composition/deckContext";
import { PORTRAIT_CONTENT_BOTTOM, SQUARE_CONTENT_BOTTOM } from "./composition/frameSafe";

/** Broadcast speaker Lower Third chyron overlay (slides in smoothly, holds, exits cleanly). */
export const LowerThirdOverlay: React.FC<{ data: LowerThirdData; dur: number }> = ({ data, dur }) => {
  const { CYAN, FPS, IS_NARROW, IS_PORTRAIT, IS_SQUARE, THEME } = useDeck();
  const frame = useCurrentFrame();
  const startF = Math.max(0, Math.round((data.start_sec ?? 0.45) * FPS));
  const holdDur = Math.max(1.5, data.duration_sec ?? 5.0);
  const endF = Math.min(dur - 4, startF + Math.round(holdDur * FPS));
  if (frame < startF || frame > endF + 12) return null;

  const enter = spring({ frame: frame - startF, fps: FPS, config: { damping: 16, stiffness: 140 } });
  const exit = frame > endF ? interpolate(frame, [endF, endF + 12], [1, 0], { extrapolateRight: "clamp" }) : 1;
  const opacity = Math.max(0, Math.min(1, enter * exit));
  const tx = (1 - enter) * -64;
  const accent = data.accent || CYAN;

  return (
    <div
      style={{
        position: "absolute",
        left: IS_NARROW ? 48 : 72,
        bottom: IS_PORTRAIT ? PORTRAIT_CONTENT_BOTTOM : IS_SQUARE ? SQUARE_CONTENT_BOTTOM : 108,
        zIndex: 35,
        opacity,
        transform: `translateX(${tx}px)`,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "stretch",
          background: "rgba(7, 13, 28, 0.88)",
          border: `1px solid ${THEME.cardBorder}`,
          borderRadius: 12,
          overflow: "hidden",
          boxShadow: "0 14px 36px rgba(0, 0, 0, 0.55)",
          backdropFilter: "blur(10px)",
        }}
      >
        <div
          style={{
            width: 6,
            background: accent,
            boxShadow: `0 0 18px ${accent}`,
          }}
        />
        <div style={{ padding: IS_NARROW ? "12px 18px" : "10px 20px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span
              style={{
                fontFamily: FONT_SANS,
                fontSize: IS_NARROW ? 28 : 26,
                fontWeight: 800,
                color: "#f8fafc",
                letterSpacing: "-0.01em",
              }}
            >
              {data.name}
            </span>
            {data.badge && (
              <span
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: IS_NARROW ? 14 : 13,
                  fontWeight: 700,
                  color: accent,
                  background: `${accent}22`,
                  border: `1px solid ${accent}66`,
                  borderRadius: 999,
                  padding: "2px 9px",
                  textTransform: "uppercase",
                }}
              >
                {data.badge}
              </span>
            )}
          </div>
          {data.role && (
            <div
              style={{
                fontFamily: FONT_SANS,
                fontSize: IS_NARROW ? 20 : 18,
                fontWeight: 500,
                color: "#94a3b8",
                marginTop: 3,
              }}
            >
              {data.role}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

/** Split-Screen Before/After slide with animated wipe divider (images or structured bullet cards). */
export const BeforeAfterSlide: React.FC<{ slide: ResolvedSlide; dur: number }> = ({ slide, dur }) => {
  const { CYAN, FPS, IS_NARROW, PINK, THEME } = useDeck();
  const frame = useCurrentFrame();
  const ba = slide.before_after;
  if (!ba) return null;

  const hasImages = Boolean(ba.before_image && ba.after_image);
  const t1 = Math.max(12, Math.round(dur * 0.16));
  const t2 = Math.max(t1 + 12, Math.round(dur * 0.55));
  const t3 = Math.max(t2 + 12, Math.round(dur * 0.82));
  const splitPct = interpolate(frame, [0, t1, t2, t3, dur], [22, 22, 80, 50, 50], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const cardEnter = spring({ frame, fps: FPS, config: { damping: 18, stiffness: 110 } });

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        width: "100%",
        height: "100%",
        gap: IS_NARROW ? 18 : 22,
        paddingBottom: slide.lower_third ? (IS_NARROW ? 140 : 108) : 12,
        boxSizing: "border-box",
        opacity: cardEnter,
      }}
    >
      <div>
        <div
          style={{
            fontFamily: FONT_SANS,
            fontSize: IS_NARROW ? 44 : 46,
            fontWeight: 800,
            color: THEME.text,
            lineHeight: 1.12,
          }}
        >
          {slide.title}
        </div>
        {slide.subtitle && (
          <div style={{ fontFamily: FONT_SANS, fontSize: IS_NARROW ? 24 : 22, color: THEME.muted, marginTop: 6 }}>
            {slide.subtitle}
          </div>
        )}
      </div>

      {hasImages ? (
        <div
          style={{
            position: "relative",
            flex: 1,
            borderRadius: 18,
            overflow: "hidden",
            border: `1px solid ${THEME.cardBorder}`,
            background: "#050914",
            boxShadow: "0 20px 50px rgba(0,0,0,0.5)",
          }}
        >
          <Img
            src={staticFile(ba.before_image!)}
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              clipPath: `inset(0 0 0 ${splitPct}%)`,
            }}
          >
            <Img
              src={staticFile(ba.after_image!)}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
            />
          </div>
          <div
            style={{
              position: "absolute",
              top: 0,
              bottom: 0,
              left: `${splitPct}%`,
              width: 4,
              background: CYAN,
              boxShadow: `0 0 22px ${CYAN}`,
              transform: "translateX(-2px)",
            }}
          />
          <div
            style={{
              position: "absolute",
              top: 18,
              left: 18,
              background: "rgba(7,13,28,0.85)",
              border: `1px solid ${PINK}`,
              color: PINK,
              fontFamily: FONT_MONO,
              fontSize: 18,
              fontWeight: 700,
              padding: "6px 14px",
              borderRadius: 999,
            }}
          >
            {ba.before_label}
          </div>
          <div
            style={{
              position: "absolute",
              top: 18,
              right: 18,
              background: "rgba(7,13,28,0.85)",
              border: `1px solid ${CYAN}`,
              color: CYAN,
              fontFamily: FONT_MONO,
              fontSize: 18,
              fontWeight: 700,
              padding: "6px 14px",
              borderRadius: 999,
            }}
          >
            {ba.after_label}
          </div>
        </div>
      ) : (
        <div
          style={{
            display: "grid",
            width: "100%",
            gridTemplateColumns: IS_NARROW ? "1fr" : "1fr 1fr",
            gap: 28,
            flex: 1,
            alignContent: "stretch",
          }}
        >
          {[
            { label: ba.before_label, points: ba.before_points ?? [], color: PINK },
            { label: ba.after_label, points: ba.after_points ?? [], color: CYAN },
          ].map((side, idx) => (
            <div
              key={idx}
              style={{
                background: THEME.cardBg,
                border: `1px solid ${side.color}66`,
                borderRadius: 18,
                padding: IS_NARROW ? "24px 26px" : "30px 36px",
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
                gap: 20,
              }}
            >
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 22,
                  fontWeight: 800,
                  color: side.color,
                  textTransform: "uppercase",
                  letterSpacing: "0.06em",
                }}
              >
                {side.label}
              </div>
              {side.points.map((pt, pIdx) => (
                <div
                  key={pIdx}
                  style={{
                    fontFamily: FONT_SANS,
                    fontSize: IS_NARROW ? 25 : 28,
                    color: THEME.text,
                    lineHeight: 1.38,
                    paddingLeft: 16,
                    borderLeft: `3px solid ${side.color}`,
                  }}
                >
                  {pt}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}

      {ba.verdict && (
        <div
          style={{
            alignSelf: "center",
            fontFamily: FONT_MONO,
            fontSize: IS_NARROW ? 20 : 21,
            fontWeight: 700,
            color: CYAN,
            background: `${CYAN}18`,
            border: `1px solid ${CYAN}66`,
            borderRadius: 999,
            padding: "8px 22px",
          }}
        >
          {ba.verdict}
        </div>
      )}
    </div>
  );
};
