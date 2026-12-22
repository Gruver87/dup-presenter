/**
 * Wave 4C showcase slide templates:
 *   1. BentoGridSlide      (`bento_grid`)      — Apple/Linear-style adaptive bento card grid with sweep focus
 *   2. DeviceShowcaseSlide (`device_showcase`) — 3D perspective laptop/phone/browser mockup with live media & callouts
 *   3. AnimatedChartSlide  (`animated_chart`)  — Multi-series animated area & grouped bar data visualization
 *
 * Every animation is strictly frame-deterministic (`useCurrentFrame`, `spring`, `interpolate`).
 */

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Chart3DView } from "./composition/chart3d";
import { SceneVideo } from "./composition/sceneVideo";
import { FONT_MONO } from "./fonts";
import type { ThemePalette } from "./themes";
import type { ResolvedSlide } from "./types";
import { frameKind } from "./composition/frameSafe";

const showcasePad = (width: number, height: number, portrait: string, square: string, landscape: string): string => {
  const kind = frameKind(width, height);
  if (kind === "portrait") return portrait;
  if (kind === "square") return square;
  return landscape;
};

interface ShowcaseSlideProps {
  slide: ResolvedSlide;
  dur: number;
  theme: ThemePalette;
  isPortrait: boolean;
}

const VIDEO_EXTS = new Set([".mp4", ".webm", ".mov"]);

const isVideoPath = (src: string): boolean => {
  const clean = src.split("?")[0].toLowerCase();
  const dot = clean.lastIndexOf(".");
  return dot >= 0 && VIDEO_EXTS.has(clean.slice(dot));
};

const cardSurface = (accent: string, active: boolean, theme: ThemePalette): React.CSSProperties => {
  const isQuantum = theme.id === "quantum_ledger";
  if (isQuantum) {
    return {
      background: active
        ? `radial-gradient(ellipse at 50% -10%, rgba(255,255,255,0.22) 0%, transparent 52%), linear-gradient(155deg, ${accent}30 0%, rgba(7,16,42,0.94) 58%, rgba(3,8,24,0.97) 100%)`
        : `radial-gradient(ellipse at 50% -10%, rgba(255,255,255,0.12) 0%, transparent 48%), linear-gradient(155deg, rgba(12,24,58,0.88) 0%, rgba(5,12,32,0.94) 100%)`,
      border: `1.5px solid ${active ? accent : `${accent}48`}`,
      boxShadow: active
        ? `inset 0 2px 1px rgba(255,255,255,0.34), 0 14px 36px rgba(0,0,0,0.72), 0 0 34px ${accent}55`
        : `inset 0 1px 0 rgba(255,255,255,0.16), 0 12px 26px rgba(0,0,0,0.55)`,
    };
  }
  return {
    background: active ? `linear-gradient(145deg, ${accent}22 0%, ${theme.cardBg} 100%)` : theme.cardBg,
    border: `1.5px solid ${active ? accent : theme.cardBorder}`,
    boxShadow: active
      ? `0 18px 42px rgba(0,0,0,0.34), 0 0 26px ${accent}38`
      : `0 10px 24px rgba(0,0,0,0.18)`,
  };
};

const ShowcaseHeader: React.FC<{
  title: string;
  subtitle?: string;
  badge: string;
  theme: ThemePalette;
  isPortrait: boolean;
}> = ({ title, subtitle, badge, theme, isPortrait }) => (
  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 20 }}>
    <div style={{ flex: 1 }}>
      <div
        style={{
          fontSize: isPortrait ? 42 : 50,
          fontWeight: 900,
          lineHeight: 1.06,
          letterSpacing: -0.8,
          color: theme.text,
        }}
      >
        {title}
      </div>
      {subtitle && (
        <div style={{ fontSize: isPortrait ? 20 : 21, color: theme.muted, marginTop: 8, lineHeight: 1.32 }}>
          {subtitle}
        </div>
      )}
    </div>
    {!isPortrait && (
      <div
        style={{
          padding: "8px 18px",
          borderRadius: 999,
          border: `1.5px solid ${theme.accent1}`,
          background: `${theme.accent1}1a`,
          color: theme.accent1,
          fontFamily: FONT_MONO,
          fontSize: 13.5,
          fontWeight: 800,
          letterSpacing: 1.4,
          whiteSpace: "nowrap",
        }}
      >
        {badge}
      </div>
    )}
  </div>
);

/* ============================================================================
 * 1) BENTO_GRID: Adaptive 2/3-column bento showcase with active focus sweep
 * ============================================================================ */
export const BentoGridSlide: React.FC<ShowcaseSlideProps> = ({ slide, dur, theme, isPortrait }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const bento = slide.bento;
  if (!bento || !bento.cards.length) return null;

  const cards = bento.cards;
  const cols = isPortrait ? 2 : bento.columns ?? (cards.length <= 4 ? 2 : 3);
  const accents = [theme.accent1, theme.accent2, theme.accent3, theme.accent1, theme.accent2, theme.accent3];

  // Sweep active highlight gently across all cards over the slide duration.
  const sweepProgress = interpolate(frame, [10, Math.max(24, dur - 12)], [0, cards.length], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const activeIdx = Math.min(cards.length - 1, Math.floor(sweepProgress));

  return (
    <AbsoluteFill
      style={{
        padding: showcasePad(width, height, "92px 44px 400px", "56px 36px 180px", "82px 86px 118px"),
        display: "flex",
        flexDirection: "column",
        gap: isPortrait ? 22 : 28,
      }}
    >
      <ShowcaseHeader
        title={slide.title}
        subtitle={slide.subtitle}
        badge={slide.tag || "BENTO OVERVIEW"}
        theme={theme}
        isPortrait={isPortrait}
      />

      <div
        style={{
          flex: 1,
          display: "grid",
          gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
          gap: isPortrait ? 16 : 22,
          alignContent: "stretch",
        }}
      >
        {cards.map((card, idx) => {
          const accent = card.accent || accents[idx % accents.length];
          const enter = spring({
            frame: Math.max(0, frame - idx * 5),
            fps,
            config: { damping: 16, stiffness: 120, mass: 0.7 },
          });
          const isActive = idx === activeIdx;
          const lift = isActive ? -5 : 0;
          const colSpan = Math.min(cols, card.span === 2 ? 2 : 1);

          return (
            <div
              key={`${card.title}-${idx}`}
              style={{
                gridColumn: colSpan > 1 ? `span ${colSpan}` : undefined,
                borderRadius: 22,
                padding: isPortrait ? "20px 22px" : "26px 28px",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                position: "relative",
                overflow: "hidden",
                opacity: enter,
                transform: `translateY(${(1 - enter) * 28 + lift}px) scale(${0.95 + enter * 0.05})`,
                ...cardSurface(accent, isActive, theme),
              }}
            >
              {/* Subtle top highlight strip */}
              <div
                style={{
                  position: "absolute",
                  top: 0,
                  left: 0,
                  right: 0,
                  height: 3,
                  background: `linear-gradient(90deg, ${accent}, transparent 85%)`,
                  opacity: isActive ? 1 : 0.45,
                }}
              />

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 12.5,
                    fontWeight: 800,
                    letterSpacing: 1.3,
                    color: accent,
                    textTransform: "uppercase",
                  }}
                >
                  {card.badge || `0${idx + 1}`}
                </div>
                <div
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: 999,
                    background: accent,
                    boxShadow: isActive ? `0 0 14px ${accent}` : "none",
                    opacity: isActive ? 1 : 0.4,
                  }}
                />
              </div>

              <div style={{ marginTop: 10 }}>
                {card.value && /^#[0-9a-fA-F]{6}$/.test(card.value) && (
                  <div
                    style={{
                      height: isPortrait ? 28 : 36,
                      borderRadius: 10,
                      marginBottom: 12,
                      background: card.value,
                      border: `1px solid ${theme.cardBorder}`,
                      boxShadow: `inset 0 0 0 1px ${theme.mode === "light" ? "rgba(15,23,42,0.08)" : "rgba(255,255,255,0.08)"}`,
                    }}
                  />
                )}
                {card.value && (
                  <div
                    style={{
                      fontSize: colSpan === 2 ? (isPortrait ? 44 : 58) : isPortrait ? 34 : 44,
                      fontWeight: 900,
                      letterSpacing: -1.1,
                      lineHeight: 1.04,
                      color: theme.text,
                      marginBottom: 8,
                    }}
                  >
                    {card.value}
                  </div>
                )}
                <div
                  style={{
                    fontSize: isPortrait ? 21 : 24,
                    fontWeight: 800,
                    lineHeight: 1.2,
                    color: card.value ? theme.text : accent,
                  }}
                >
                  {card.title}
                </div>
                {card.subtitle && (
                  <div
                    style={{
                      fontSize: isPortrait ? 15.5 : 17,
                      lineHeight: 1.38,
                      color: theme.muted,
                      marginTop: 8,
                    }}
                  >
                    {card.subtitle}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {bento.footnote && (
        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: 14,
            color: theme.muted,
            textAlign: "right",
            letterSpacing: 0.4,
          }}
        >
          {bento.footnote}
        </div>
      )}
    </AbsoluteFill>
  );
};

/* ============================================================================
 * 2) DEVICE_SHOWCASE: 3D-tilted laptop / phone / browser mockup with live media
 * ============================================================================ */
export const DeviceShowcaseSlide: React.FC<ShowcaseSlideProps> = ({ slide, dur, theme, isPortrait }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const dev = slide.device;
  if (!dev) return null;

  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 95, mass: 0.9 } });
  const baseTilt = dev.tilt_deg ?? 10;
  // Gentle deterministic camera breathing across the slide duration.
  const drift = interpolate(frame, [0, Math.max(1, dur)], [-3.2, 3.2], { extrapolateRight: "clamp" });
  const rotY = baseTilt * (0.4 + 0.6 * enter) + drift;
  const rotX = 4.5 - drift * 0.45;
  const floatY = Math.sin((frame / fps) * 1.6) * 5;

  const mediaUrl = staticFile(dev.media_src);
  const videoMedia = isVideoPath(dev.media_src);
  const callouts = dev.callouts ?? [];
  const hasCallouts = callouts.length > 0;
  const accents = [theme.accent1, theme.accent2, theme.accent3, theme.accent1];

  const renderScreenContent = () =>
    videoMedia ? (
      <SceneVideo
        src={mediaUrl}
        muted
        style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
      />
    ) : (
      <Img src={mediaUrl} style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} />
    );

  const renderDeviceFrame = () => {
    if (dev.kind === "phone") {
      return (
        <div
          style={{
            width: isPortrait ? 410 : 345,
            height: isPortrait ? 800 : 685,
            borderRadius: 48,
            padding: 13,
            background: "linear-gradient(160deg, #2a3448 0%, #0d1322 65%, #1c2638 100%)",
            border: `2px solid ${theme.accent1}66`,
            boxShadow: `0 38px 80px rgba(0,0,0,0.68), 0 0 55px ${theme.accent1}2e`,
            position: "relative",
          }}
        >
          {/* Dynamic Island */}
          <div
            style={{
              position: "absolute",
              top: 22,
              left: "50%",
              transform: "translateX(-50%)",
              width: 108,
              height: 24,
              borderRadius: 999,
              background: "#05070e",
              zIndex: 4,
            }}
          />
          <div
            style={{
              width: "100%",
              height: "100%",
              borderRadius: 36,
              overflow: "hidden",
              background: "#040812",
              position: "relative",
            }}
          >
            {renderScreenContent()}
            <div
              style={{
                position: "absolute",
                inset: 0,
                background: "linear-gradient(125deg, rgba(255,255,255,0.16) 0%, transparent 42%)",
                pointerEvents: "none",
              }}
            />
          </div>
        </div>
      );
    }

    if (dev.kind === "browser") {
      return (
        <div
          style={{
            width: "100%",
            maxWidth: hasCallouts && !isPortrait ? 1020 : 1240,
            aspectRatio: "16 / 10",
            borderRadius: 20,
            overflow: "hidden",
            background: "#0d1322",
            border: `1.5px solid ${theme.accent1}5c`,
            boxShadow: `0 36px 78px rgba(0,0,0,0.62), 0 0 46px ${theme.accent1}24`,
            display: "flex",
            flexDirection: "column",
          }}
        >
          <div
            style={{
              height: 40,
              padding: "0 16px",
              display: "flex",
              alignItems: "center",
              gap: 10,
              background: "rgba(18,26,46,0.96)",
              borderBottom: "1px solid rgba(255,255,255,0.08)",
            }}
          >
            <div style={{ display: "flex", gap: 7 }}>
              <div style={{ width: 11, height: 11, borderRadius: 99, background: "#ff5f56" }} />
              <div style={{ width: 11, height: 11, borderRadius: 99, background: "#ffbd2e" }} />
              <div style={{ width: 11, height: 11, borderRadius: 99, background: "#27c93f" }} />
            </div>
            <div
              style={{
                flex: 1,
                marginLeft: 14,
                padding: "4px 14px",
                borderRadius: 8,
                background: "rgba(255,255,255,0.07)",
                color: "#cbd5e1",
                fontFamily: FONT_MONO,
                fontSize: 13,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}
            >
              {dev.url_bar || "https://app.dup-labs.local"}
            </div>
          </div>
          <div style={{ flex: 1, position: "relative", overflow: "hidden", background: "#050914" }}>
            {renderScreenContent()}
          </div>
        </div>
      );
    }

    // Default: laptop
    return (
      <div
        style={{
          width: "100%",
          maxWidth: hasCallouts && !isPortrait ? 980 : 1180,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
        }}
      >
        <div
          style={{
            width: "92%",
            aspectRatio: "16 / 10",
            borderRadius: "20px 20px 6px 6px",
            padding: 14,
            background: "linear-gradient(155deg, #273247 0%, #0d1424 100%)",
            border: `2px solid ${theme.accent1}58`,
            boxShadow: `0 34px 74px rgba(0,0,0,0.68), 0 0 48px ${theme.accent1}28`,
            position: "relative",
          }}
        >
          <div
            style={{
              width: "100%",
              height: "100%",
              borderRadius: 10,
              overflow: "hidden",
              position: "relative",
              background: "#040812",
            }}
          >
            {renderScreenContent()}
            <div
              style={{
                position: "absolute",
                inset: 0,
                background: "linear-gradient(118deg, rgba(255,255,255,0.14) 0%, transparent 38%)",
                pointerEvents: "none",
              }}
            />
          </div>
        </div>
        {/* Aluminum laptop deck */}
        <div
          style={{
            width: "100%",
            height: 20,
            borderRadius: "2px 2px 14px 14px",
            background: "linear-gradient(180deg, #4b5568 0%, #1e2738 100%)",
            boxShadow: "0 18px 34px rgba(0,0,0,0.6)",
            display: "flex",
            justifyContent: "center",
          }}
        >
          <div style={{ width: 110, height: 6, borderRadius: "0 0 6px 6px", background: "#111827" }} />
        </div>
      </div>
    );
  };

  return (
    <AbsoluteFill
      style={{
        padding: showcasePad(width, height, "88px 42px 400px", "56px 36px 180px", "76px 84px 114px"),
        display: "flex",
        flexDirection: "column",
        gap: isPortrait ? 24 : 26,
      }}
    >
      <ShowcaseHeader
        title={slide.title}
        subtitle={slide.subtitle}
        badge={slide.tag || `${dev.kind.toUpperCase()} SHOWCASE`}
        theme={theme}
        isPortrait={isPortrait}
      />

      <div
        style={{
          flex: 1,
          display: "flex",
          flexDirection: isPortrait ? "column" : "row",
          alignItems: "center",
          justifyContent: "center",
          gap: isPortrait ? 24 : 44,
        }}
      >
        <div
          style={{
            flex: hasCallouts && !isPortrait ? 1.45 : 1,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            perspective: 1600,
          }}
        >
          <div
            style={{
              width: "100%",
              display: "flex",
              justifyContent: "center",
              opacity: enter,
              transform: `translateY(${(1 - enter) * 34 + floatY}px) rotateY(${rotY}deg) rotateX(${rotX}deg) scale(${0.92 + enter * 0.08})`,
              transformStyle: "preserve-3d",
            }}
          >
            {renderDeviceFrame()}
          </div>
          {dev.caption && (
            <div style={{ marginTop: 18, fontSize: 17, color: theme.muted, textAlign: "center" }}>
              {dev.caption}
            </div>
          )}
        </div>

        {hasCallouts && (
          <div
            style={{
              flex: isPortrait ? undefined : 0.78,
              width: isPortrait ? "100%" : undefined,
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            {callouts.map((c, idx) => {
              const accent = c.accent || accents[idx % accents.length];
              const cEnter = spring({
                frame: Math.max(0, frame - 8 - idx * 6),
                fps,
                config: { damping: 16, stiffness: 125 },
              });
              return (
                <div
                  key={`${c.label}-${idx}`}
                  style={{
                    borderRadius: 16,
                    padding: "16px 20px",
                    opacity: cEnter,
                    transform: `translateX(${(1 - cEnter) * 32}px)`,
                    ...cardSurface(accent, idx === 0, theme),
                  }}
                >
                  {c.value && (
                    <div style={{ fontSize: 28, fontWeight: 900, color: accent, lineHeight: 1.1 }}>{c.value}</div>
                  )}
                  <div style={{ fontSize: 18, fontWeight: 700, color: theme.text, marginTop: c.value ? 4 : 0 }}>
                    {c.label}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

/* ============================================================================
 * 3) ANIMATED_CHART: Multi-series animated area or grouped bar chart
 * ============================================================================ */
export const AnimatedChartSlide: React.FC<ShowcaseSlideProps> = ({ slide, dur, theme, isPortrait }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const cfg = slide.animated_chart;
  if (!cfg || !cfg.series.length || !cfg.x_labels.length) return null;

  const palette = [theme.accent1, theme.accent2, theme.accent3, "#f59e0b"];
  const allVals = cfg.series.flatMap((s) => s.values);
  const rawMax = Math.max(1, ...allVals);
  const yMax = rawMax * 1.14;
  const unit = cfg.unit || "";

  const chartW = isPortrait ? 920 : 1580;
  const chartH = isPortrait ? 640 : 540;
  const padL = 86;
  const padR = 46;
  const padT = 44;
  const padB = 64;
  const innerW = chartW - padL - padR;
  const innerH = chartH - padT - padB;

  const reveal = interpolate(frame, [6, Math.min(48, Math.max(20, dur * 0.55))], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const yTicks = [0, 0.25, 0.5, 0.75, 1.0];
  const xCount = cfg.x_labels.length;
  const hiIdx =
    typeof cfg.highlight_index === "number" && cfg.highlight_index >= 0 && cfg.highlight_index < xCount
      ? cfg.highlight_index
      : -1;

  return (
    <AbsoluteFill
      style={{
        padding: showcasePad(width, height, "88px 44px 400px", "56px 36px 180px", "78px 84px 116px"),
        display: "flex",
        flexDirection: "column",
        gap: 20,
      }}
    >
      <ShowcaseHeader
        title={slide.title}
        subtitle={slide.subtitle}
        badge={slide.tag || (cfg.kind === "area" ? "MULTI-SERIES TREND" : "BENCHMARK COMPARISON")}
        theme={theme}
        isPortrait={isPortrait}
      />

      {/* Legend row */}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 22 }}>
        {cfg.series.map((s, sIdx) => {
          const col = s.color || palette[sIdx % palette.length];
          return (
            <div key={s.name} style={{ display: "flex", alignItems: "center", gap: 9 }}>
              <div
                style={{
                  width: 14,
                  height: 14,
                  borderRadius: 4,
                  background: col,
                  boxShadow: `0 0 12px ${col}88`,
                }}
              />
              <span style={{ fontSize: 18, fontWeight: 700, color: theme.text }}>{s.name}</span>
            </div>
          );
        })}
        {hiIdx >= 0 && cfg.highlight_label && (
          <div
            style={{
              marginLeft: "auto",
              padding: "6px 14px",
              borderRadius: 999,
              border: `1.5px solid ${theme.accent2}`,
              background: `${theme.accent2}1f`,
              color: theme.accent2,
              fontFamily: FONT_MONO,
              fontSize: 14,
              fontWeight: 800,
            }}
          >
            ★ {cfg.highlight_label}
          </div>
        )}
      </div>

      {/* Main chart surface */}
      <div
        style={{
          flex: 1,
          borderRadius: 24,
          padding: "20px 24px",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          ...cardSurface(theme.accent1, false, theme),
        }}
      >
        {cfg.render_mode === "3d" ? (
          <Chart3DView
            mode={cfg.kind}
            labels={cfg.x_labels}
            series={cfg.series.map((s, sIdx) => ({
              name: s.name,
              color: s.color || palette[sIdx % palette.length],
              values: s.values,
            }))}
            unit={cfg.unit}
            highlightIndex={hiIdx}
            accent={theme.accent1}
            textColor={theme.text}
            mutedColor={theme.muted}
            fallbackWidth={chartW}
            fallbackHeight={chartH}
            durationFrames={dur}
          />
        ) : (
        <svg viewBox={`0 0 ${chartW} ${chartH}`} style={{ width: "100%", height: "100%", overflow: "visible" }}>
          <defs>
            {cfg.series.map((s, sIdx) => {
              const col = s.color || palette[sIdx % palette.length];
              return (
                <linearGradient key={`grad-${sIdx}`} id={`areaGrad-${slide.id}-${sIdx}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={col} stopOpacity={0.42} />
                  <stop offset="100%" stopColor={col} stopOpacity={0.02} />
                </linearGradient>
              );
            })}
            <clipPath id={`revealClip-${slide.id}`}>
              <rect x={padL - 10} y={0} width={(innerW + 24) * reveal} height={chartH} />
            </clipPath>
          </defs>

          {/* Horizontal grid lines + Y labels */}
          {yTicks.map((t) => {
            const y = padT + innerH * (1 - t);
            const val = Math.round(yMax * t);
            return (
              <g key={`yt-${t}`}>
                <line
                  x1={padL}
                  y1={y}
                  x2={padL + innerW}
                  y2={y}
                  stroke={theme.cardBorder}
                  strokeDasharray={t === 0 ? undefined : "6 6"}
                  strokeWidth={t === 0 ? 2 : 1}
                />
                <text
                  x={padL - 14}
                  y={y + 5}
                  textAnchor="end"
                  fill={theme.muted}
                  fontFamily={FONT_MONO}
                  fontSize={14}
                >
                  {val}
                  {unit}
                </text>
              </g>
            );
          })}

          {cfg.kind === "area" ? (
            <>
              {/* Highlight vertical column */}
              {hiIdx >= 0 && (
                <line
                  x1={padL + (innerW * hiIdx) / Math.max(1, xCount - 1)}
                  y1={padT}
                  x2={padL + (innerW * hiIdx) / Math.max(1, xCount - 1)}
                  y2={padT + innerH}
                  stroke={theme.accent2}
                  strokeWidth={2}
                  strokeDasharray="6 4"
                  opacity={0.75}
                />
              )}

              <g clipPath={`url(#revealClip-${slide.id})`}>
                {cfg.series.map((s, sIdx) => {
                  const col = s.color || palette[sIdx % palette.length];
                  const pts = s.values.map((v, i) => {
                    const x = padL + (innerW * i) / Math.max(1, xCount - 1);
                    const y = padT + innerH * (1 - Math.max(0, v) / yMax);
                    return { x, y, v };
                  });
                  const lineD = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
                  const areaD = `${lineD} L ${pts[pts.length - 1].x.toFixed(1)} ${(padT + innerH).toFixed(1)} L ${pts[0].x.toFixed(1)} ${(padT + innerH).toFixed(1)} Z`;
                  return (
                    <g key={`area-${sIdx}`}>
                      <path d={areaD} fill={`url(#areaGrad-${slide.id}-${sIdx})`} />
                      <path d={lineD} fill="none" stroke={col} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" />
                      {pts.map((p, i) => (
                        <g key={`pt-${sIdx}-${i}`}>
                          <circle
                            cx={p.x}
                            cy={p.y}
                            r={i === hiIdx ? 8 : 5.5}
                            fill={i === hiIdx ? theme.text : col}
                            stroke={col}
                            strokeWidth={3}
                          />
                          {(i === hiIdx || i === pts.length - 1) && (
                            <text
                              x={p.x}
                              y={p.y - 14}
                              textAnchor="middle"
                              fill={theme.text}
                              fontFamily={FONT_MONO}
                              fontSize={14}
                              fontWeight={800}
                            >
                              {p.v}
                              {unit}
                            </text>
                          )}
                        </g>
                      ))}
                    </g>
                  );
                })}
              </g>

              {/* X labels */}
              {cfg.x_labels.map((lbl, i) => {
                const x = padL + (innerW * i) / Math.max(1, xCount - 1);
                return (
                  <text
                    key={`xl-${i}`}
                    x={x}
                    y={padT + innerH + 34}
                    textAnchor="middle"
                    fill={i === hiIdx ? theme.accent2 : theme.text}
                    fontFamily={FONT_MONO}
                    fontSize={15}
                    fontWeight={i === hiIdx ? 800 : 600}
                  >
                    {lbl}
                  </text>
                );
              })}
            </>
          ) : (
            /* grouped_bar */
            <>
              {cfg.x_labels.map((lbl, gIdx) => {
                const groupW = innerW / xCount;
                const groupX = padL + gIdx * groupW;
                const padGroup = groupW * 0.16;
                const usableW = groupW - padGroup * 2;
                const sCount = cfg.series.length;
                const barGap = 8;
                const barW = Math.max(14, (usableW - barGap * (sCount - 1)) / sCount);

                return (
                  <g key={`grp-${gIdx}`}>
                    {gIdx === hiIdx && (
                      <rect
                        x={groupX + padGroup * 0.4}
                        y={padT - 8}
                        width={groupW - padGroup * 0.8}
                        height={innerH + 14}
                        rx={12}
                        fill={`${theme.accent2}16`}
                        stroke={`${theme.accent2}66`}
                        strokeWidth={1.5}
                      />
                    )}
                    {cfg.series.map((s, sIdx) => {
                      const col = s.color || palette[sIdx % palette.length];
                      const val = Math.max(0, s.values[gIdx] ?? 0);
                      const grow = spring({
                        frame: Math.max(0, frame - gIdx * 4 - sIdx * 3),
                        fps,
                        config: { damping: 15, stiffness: 110 },
                      });
                      const h = (val / yMax) * innerH * grow;
                      const x = groupX + padGroup + sIdx * (barW + barGap);
                      const y = padT + innerH - h;
                      return (
                        <g key={`bar-${gIdx}-${sIdx}`}>
                          <rect x={x} y={y} width={barW} height={Math.max(2, h)} rx={8} fill={col} />
                          <text
                            x={x + barW / 2}
                            y={y - 10}
                            textAnchor="middle"
                            fill={theme.text}
                            fontFamily={FONT_MONO}
                            fontSize={13.5}
                            fontWeight={800}
                            opacity={grow}
                          >
                            {val}
                            {unit}
                          </text>
                        </g>
                      );
                    })}
                    <text
                      x={groupX + groupW / 2}
                      y={padT + innerH + 34}
                      textAnchor="middle"
                      fill={gIdx === hiIdx ? theme.accent2 : theme.text}
                      fontFamily={FONT_MONO}
                      fontSize={15}
                      fontWeight={gIdx === hiIdx ? 800 : 600}
                    >
                      {lbl}
                    </text>
                  </g>
                );
              })}
            </>
          )}
        </svg>
        )}
      </div>

      {cfg.source_note && (
        <div style={{ fontFamily: FONT_MONO, fontSize: 13.5, color: theme.muted, textAlign: "right" }}>
          {cfg.source_note}
        </div>
      )}
    </AbsoluteFill>
  );
};
