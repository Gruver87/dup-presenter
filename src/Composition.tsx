import React from "react";
import {
  AbsoluteFill,
  Audio,
  CalculateMetadataFunction,
  Composition,
  Sequence,
  interpolate,
  staticFile,
} from "remotion";
import { TransitionSeries, linearTiming, TransitionPresentation } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { slide as slideTransition } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import { IllustratedBackdrop } from "./composition/illustratedBackdrop";
import { LedgerLayersSlide, MeshNetworkSlide, ProtocolCosmosSlide, TxJourneySlide } from "./StorySlides";
import { RadarArenaSlide } from "./RadarArenaSlides";
import { RadarHeart3DSlide } from "./RadarHeart3D";
import { UniverseInside3DSlide } from "./UniverseInside3D";
import { BrainGraph3DSlide } from "./BrainGraph3D";
import { SiliconInside3DSlide } from "./SiliconInside3D";
import { BRollCinematicSlide, ChartStorySlide, CinemaClipSlide, StatBurstSlide, VersusSplitSlide, computeSlideLocalDuck } from "./UniversalSlides";
import { AnimatedChartSlide, BentoGridSlide, DeviceShowcaseSlide } from "./ShowcaseSlides";
import { BeforeAfterSlide, LowerThirdOverlay } from "./BeforeAfterSlide";
import { ResolvedDeck, ResolvedSlide } from "./types";
import { CaptionOverlay, ProgressBar } from "./composition/captions";
import {
  DEFAULT_DECK,
  DEFAULT_RUNTIME,
  DeckProvider,
  deriveDeckRuntime,
} from "./composition/deckContext";
import { SlideChrome } from "./composition/primitives";
import { Model3DSlide } from "./composition/model3d";
import { CinemaStageSlide } from "./composition/cinemaStage";
import { VoiceBars } from "./composition/voiceBars";
import { ArchFlowSlide, CodeSplitSlide, Hero3DSlide, KpiSlide, Outro3DSlide, QuoteSlide, ScreenSplitSlide, TerminalSlide, TimelineSlide, UiRecordingSlide } from "./composition/slides3d";
import { StockBackdrop } from "./composition/stockBackdrop";
import { jlCaptionShiftSec, jlVoiceStartFrame, shiftCaptionCues } from "./composition/jlCut";

export type DupPresenterProps = {
  deck?: ResolvedDeck;
};

const calculateMetadata: CalculateMetadataFunction<DupPresenterProps> = ({ props }) => {
  const rt = deriveDeckRuntime(props.deck ?? DEFAULT_DECK);
  return {
    durationInFrames: rt.DURATION,
    fps: rt.FPS,
    width: rt.WIDTH,
    height: rt.HEIGHT,
  };
};

const makeCinematicPresentation = (
  kind: "whip-pan" | "light-leak" | "zoom-blur" | "flash-cut" | "glitch-cut",
): TransitionPresentation<Record<string, never>> => ({
  component: ({ children, presentationDirection, presentationProgress }) => {
    const p = Math.max(0, Math.min(1, presentationProgress));
    const entering = presentationDirection === "entering";
    const peak = Math.sin(p * Math.PI);

    if (kind === "glitch-cut") {
      const opacity = entering ? (p >= 0.45 ? 1 : 0) : (p < 0.45 ? 1 : 0);
      const jitterX = Math.sin(p * 47.0) * peak * 18;
      const skewX = Math.cos(p * 31.0) * peak * 5;
      return (
        <AbsoluteFill
          style={{
            opacity,
            transform: `translateX(${jitterX.toFixed(1)}px) skewX(${skewX.toFixed(1)}deg)`,
            filter: peak > 0.1 ? `contrast(${(1 + peak * 0.45).toFixed(2)}) saturate(${(1 + peak * 0.6).toFixed(2)})` : undefined,
          }}
        >
          {children}
          {entering && peak > 0.08 && (
            <AbsoluteFill
              style={{
                background:
                  "repeating-linear-gradient(0deg, rgba(0,224,198,0.18) 0px, rgba(0,224,198,0.18) 2px, transparent 2px, transparent 7px), linear-gradient(90deg, rgba(255,46,147,0.22), transparent 35%, rgba(0,224,198,0.22))",
                mixBlendMode: "screen",
                opacity: peak * 0.9,
                pointerEvents: "none",
              }}
            />
          )}
        </AbsoluteFill>
      );
    }

    if (kind === "whip-pan") {
      const tx = entering ? (1 - p) * 100 : -p * 100;
      const blur = Math.round(peak * 14 * 10) / 10;
      return (
        <AbsoluteFill
          style={{
            transform: `translateX(${tx}%) scaleX(${1 + peak * 0.08})`,
            filter: blur > 0.2 ? `blur(${blur}px)` : undefined,
          }}
        >
          {children}
        </AbsoluteFill>
      );
    }

    if (kind === "zoom-blur") {
      const scale = entering ? 1.18 - 0.18 * p : 1 + 0.14 * p;
      const opacity = entering ? p : 1 - p;
      const blur = Math.round(peak * 10 * 10) / 10;
      return (
        <AbsoluteFill
          style={{
            opacity,
            transform: `scale(${scale})`,
            filter: blur > 0.2 ? `blur(${blur}px)` : undefined,
          }}
        >
          {children}
        </AbsoluteFill>
      );
    }

    if (kind === "flash-cut") {
      const opacity = entering ? (p >= 0.45 ? 1 : 0) : (p < 0.45 ? 1 : 0);
      return (
        <AbsoluteFill style={{ opacity }}>
          {children}
          {entering && peak > 0.05 && (
            <AbsoluteFill
              style={{
                background: "radial-gradient(circle at 50% 50%, rgba(235,250,255,0.92), rgba(56,189,248,0.45))",
                opacity: peak * 0.85,
                pointerEvents: "none",
              }}
            />
          )}
        </AbsoluteFill>
      );
    }

    // light-leak: warm cyan/amber anamorphic flare sweep across the cut
    const opacity = entering ? p : 1 - p;
    const sweepX = -30 + p * 160;
    return (
      <AbsoluteFill style={{ opacity }}>
        {children}
        {entering && peak > 0.04 && (
          <AbsoluteFill
            style={{
              background: `linear-gradient(105deg, transparent ${sweepX - 30}%, rgba(251,191,36,0.55) ${sweepX - 6}%, rgba(0,224,198,0.62) ${sweepX + 8}%, transparent ${sweepX + 34}%)`,
              mixBlendMode: "screen",
              opacity: peak * 0.9,
              pointerEvents: "none",
            }}
          />
        )}
      </AbsoluteFill>
    );
  },
  props: {},
});

const renderSlideTransition = (idx: number, key: string, transitionStyle: string, transitionFrames: number) => {
  const timing = linearTiming({ durationInFrames: transitionFrames });
  if (transitionStyle === "slide") {
    return (
      <TransitionSeries.Transition
        key={key}
        presentation={slideTransition({ direction: idx % 2 === 0 ? "from-right" : "from-bottom" })}
        timing={timing}
      />
    );
  }
  if (transitionStyle === "wipe") {
    return <TransitionSeries.Transition key={key} presentation={wipe({ direction: "from-left" })} timing={timing} />;
  }
  if (
    transitionStyle === "whip-pan" ||
    transitionStyle === "light-leak" ||
    transitionStyle === "zoom-blur" ||
    transitionStyle === "flash-cut" ||
    transitionStyle === "glitch-cut"
  ) {
    return (
      <TransitionSeries.Transition
        key={key}
        presentation={makeCinematicPresentation(transitionStyle)}
        timing={timing}
      />
    );
  }
  return <TransitionSeries.Transition key={key} presentation={fade()} timing={timing} />;
};

export const DupPresenter: React.FC<DupPresenterProps> = ({ deck }) => {
  const rt = React.useMemo(() => deriveDeckRuntime(deck ?? DEFAULT_DECK), [deck]);
  const {
    BG,
    DECK,
    DURATION,
    FPS,
    IS_NARROW,
    IS_PORTRAIT,
    IS_SQUARE,
    THEME,
    TRANSITION_FRAMES,
    TRANSITION_STYLE,
    WIDTH,
    computeDuckFactor,
  } = rt;
  const showCaptions = DECK.burn_captions !== false;
  const sfxEnabled = DECK.sfx_enabled !== false;
  const sfxVolume = DECK.sfx_volume ?? 0.22;
  const duckRatio = DECK.music_duck_ratio ?? 0.36;

  // Transition SFX trigger frames on the master timeline
  const transitionSoundFrames: number[] = [];
  if (sfxEnabled && DECK.sfx_transition_file && TRANSITION_FRAMES > 0) {
    let cursor = 0;
    for (let i = 0; i < DECK.slides.length - 1; i++) {
      cursor += Math.max(1, Math.round(DECK.slides[i].duration_sec * FPS)) - TRANSITION_FRAMES;
      transitionSoundFrames.push(Math.max(0, cursor - 2));
    }
  }

  const renderSlideBody = (slide: ResolvedSlide, durationInFrames: number): React.ReactNode => {
    if (slide.type === "hero_3d") return <Hero3DSlide slide={slide} />;
    if (slide.type === "code_split") return <CodeSplitSlide slide={slide} />;
    if (slide.type === "screen_split") return <ScreenSplitSlide slide={slide} dur={durationInFrames} />;
    if (slide.type === "ui_recording") return <UiRecordingSlide slide={slide} />;
    if (slide.type === "arch_flow") return <ArchFlowSlide slide={slide} />;
    if (slide.type === "outro_3d") return <Outro3DSlide slide={slide} />;
    if (slide.type === "timeline") return <TimelineSlide slide={slide} />;
    if (slide.type === "terminal") return <TerminalSlide slide={slide} />;
    if (slide.type === "kpi") return <KpiSlide slide={slide} />;
    if (slide.type === "quote") return <QuoteSlide slide={slide} />;
    if (slide.type === "ledger_layers") {
      return <LedgerLayersSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} lang={DECK.lang} />;
    }
    if (slide.type === "tx_journey") {
      return <TxJourneySlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "mesh_network") {
      return <MeshNetworkSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "protocol_cosmos") {
      return <ProtocolCosmosSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "versus_split") {
      return <VersusSplitSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "chart_story") {
      return <ChartStorySlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "stat_burst") {
      return <StatBurstSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "broll_cinematic") {
      return <BRollCinematicSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "cinema_clip") {
      return (
        <CinemaClipSlide
          slide={slide}
          dur={durationInFrames}
          theme={THEME}
          isPortrait={IS_NARROW}
          duckRatio={duckRatio}
        />
      );
    }
    if (slide.type === "radar_arena") {
      return <RadarArenaSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "radar_heart_3d") {
      return <RadarHeart3DSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "model_3d") {
      return <Model3DSlide slide={slide} />;
    }
    if (slide.type === "bento_grid") {
      return <BentoGridSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "device_showcase") {
      return <DeviceShowcaseSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "animated_chart") {
      return <AnimatedChartSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "cinema_stage") {
      return <CinemaStageSlide slide={slide} />;
    }
    if (slide.type === "before_after") {
      return <BeforeAfterSlide slide={slide} dur={durationInFrames} />;
    }
    if (slide.type === "universe_inside_3d") {
      return <UniverseInside3DSlide slide={slide} dur={durationInFrames} />;
    }
    if (slide.type === "brain_graph_3d") {
      return <BrainGraph3DSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    if (slide.type === "silicon_inside_3d") {
      return <SiliconInside3DSlide slide={slide} dur={durationInFrames} theme={THEME} isPortrait={IS_NARROW} />;
    }
    return null;
  };

  const renderSlideContent = (slide: ResolvedSlide, durationInFrames: number, hasTransition: boolean) => {
    const voiceDelayFrames = Math.max(0, Math.round((slide.voice_delay_sec ?? 0) * FPS));
    const wantsPop =
      sfxEnabled &&
      Boolean(DECK.sfx_pop_file) &&
      (slide.type === "kpi" ||
        slide.type === "terminal" ||
        slide.type === "hero_3d" ||
        slide.type === "bento_grid" ||
        slide.type === "animated_chart");
    const slideSfxCues = slide.sfx ?? [];
    const slideIndex = Math.max(0, DECK.slides.findIndex((item) => item.id === slide.id));
    const cameraMoves = {
      center_push: { scale: 1.035, x: "0%", y: "0%", rotate: "0deg" },
      left_orbit: { scale: 1.07, x: "-1.6%", y: "0%", rotate: "-0.35deg" },
      right_orbit: { scale: 1.07, x: "1.6%", y: "0%", rotate: "0.35deg" },
      low_drift: { scale: 1.045, x: "0%", y: "1.3%", rotate: "0deg" },
    } as const;
    const composition = (slide.camera_variant && cameraMoves[slide.camera_variant]) || { scale: 1, x: "0%", y: "0%", rotate: "0deg" };
    return (
      <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <div style={{ position: "absolute", inset: "-4%", transform: `translate(${composition.x}, ${composition.y}) scale(${composition.scale}) rotate(${composition.rotate})`, transformOrigin: "center center" }}>
        <IllustratedBackdrop slideIndex={slideIndex} />
        {slide.type === "cinema_clip" || slide.type === "radar_heart_3d" || slide.type === "model_3d" || slide.type === "cinema_stage" || slide.type === "universe_inside_3d" || slide.type === "brain_graph_3d" || slide.type === "silicon_inside_3d" ? (
          renderSlideBody(slide, durationInFrames)
        ) : (
          <>
            <StockBackdrop slide={slide} dur={durationInFrames} />
            <SlideChrome
              brand={DECK.brand}
              num={slide.num}
              tag={slide.tag}
              dur={durationInFrames}
              hasTransition={hasTransition}
            >
              {renderSlideBody(slide, durationInFrames)}
            </SlideChrome>
          </>
        )}
        {slide.lower_third && <LowerThirdOverlay data={slide.lower_third} dur={durationInFrames} />}
        {showCaptions && (
          <CaptionOverlay
            captions={shiftCaptionCues(slide.captions, jlCaptionShiftSec(slide))}
            style={DECK.caption_style ?? "box"}
          />
        )}
        {jlVoiceStartFrame(slide, FPS) === null ? (
          <Sequence from={voiceDelayFrames}>
            <Audio src={staticFile(slide.voice_file)} startFrom={0} />
            {slide.audio_viz === "bars" && <VoiceBars voiceFile={slide.voice_file} />}
          </Sequence>
        ) : (
          // J/L-cut slide: voice is placed on the absolute timeline below (not clipped at the picture end).
          slide.audio_viz === "bars" && (
            <Sequence from={voiceDelayFrames}>
              <VoiceBars voiceFile={slide.voice_file} />
            </Sequence>
          )
        )}
        {wantsPop && DECK.sfx_pop_file && (
          <Sequence from={Math.min(8, Math.max(0, durationInFrames - 6))} durationInFrames={15}>
            <Audio src={staticFile(DECK.sfx_pop_file)} volume={sfxVolume * 0.7} />
          </Sequence>
        )}
        {slideSfxCues.map((cue, qIdx) => {
          const fromFrame = Math.min(Math.max(0, Math.round(cue.at_sec * FPS)), Math.max(0, durationInFrames - 1));
          const maxAvail = Math.max(1, durationInFrames - fromFrame);
          const cueDur =
            typeof cue.duration_sec === "number" && cue.duration_sec > 0
              ? Math.min(maxAvail, Math.max(1, Math.round(cue.duration_sec * FPS)))
              : maxAvail;
          const baseVol = typeof cue.volume === "number" && cue.volume > 0 ? cue.volume : 0.4;
          const sfxDuck = Math.max(0.45, duckRatio);
          return (
            <Sequence key={`slide-sfx-${slide.id}-${qIdx}`} from={fromFrame} durationInFrames={cueDur}>
              <Audio
                src={staticFile(cue.src)}
                volume={(f) => baseVol * computeSlideLocalDuck(cue.at_sec + f / FPS, slide.speech_windows, sfxDuck)}
              />
            </Sequence>
          );
        })}
      </div>
      </div>
    );
  };

  return (
    <>
      <DeckProvider value={rt}>
        <AbsoluteFill style={{ backgroundColor: BG }}>
          <Audio
            src={staticFile(DECK.ambient_file)}
            volume={(f) => (DECK.voice?.ambient_volume ?? 0.16) * computeDuckFactor(f, Math.max(0.55, duckRatio))}
          />
          {DECK.music_file && (
            <Audio
              src={staticFile(DECK.music_file)}
              volume={(f) => {
                const v = DECK.music_volume ?? 0.12;
                const fadeLen = Math.min(2 * FPS, Math.floor(DURATION / 3));
                const env =
                  fadeLen > 0
                    ? interpolate(f, [0, fadeLen, DURATION - fadeLen, DURATION], [0, v, v, 0], {
                        extrapolateLeft: "clamp",
                        extrapolateRight: "clamp",
                      })
                    : v;
                return env * computeDuckFactor(f, duckRatio);
              }}
            />
          )}
          {transitionSoundFrames.map((tf, idx) => (
            <Sequence key={`sfx-tr-${idx}`} from={tf} durationInFrames={Math.max(12, TRANSITION_FRAMES + 6)}>
              <Audio src={staticFile(DECK.sfx_transition_file!)} volume={sfxVolume} />
            </Sequence>
          ))}
          {TRANSITION_FRAMES > 0 ? (
            <TransitionSeries>
              {DECK.slides.map((slide, idx) => {
                const durationInFrames = Math.max(TRANSITION_FRAMES * 2 + 1, Math.round(slide.duration_sec * FPS));
                return (
                  <React.Fragment key={slide.id}>
                    <TransitionSeries.Sequence durationInFrames={durationInFrames}>
                      {renderSlideContent(slide, durationInFrames, true)}
                    </TransitionSeries.Sequence>
                    {idx < DECK.slides.length - 1 &&
                      renderSlideTransition(idx, `tr-${slide.id}`, slide.transition || TRANSITION_STYLE, TRANSITION_FRAMES)}
                  </React.Fragment>
                );
              })}
            </TransitionSeries>
          ) : (
            (() => {
              let offset = 0;
              return DECK.slides.map((slide) => {
                const from = offset;
                const durationInFrames = Math.max(1, Math.round(slide.duration_sec * FPS));
                offset += durationInFrames;
                return (
                  <Sequence key={slide.id} from={from} durationInFrames={durationInFrames}>
                    {renderSlideContent(slide, durationInFrames, false)}
                  </Sequence>
                );
              });
            })()
          )}
          {DECK.slides.map((slide) => {
            const voiceFrom = jlVoiceStartFrame(slide, FPS);
            if (voiceFrom === null) return null;
            return (
              <Sequence key={`jl-voice-${slide.id}`} from={voiceFrom}>
                <Audio src={staticFile(slide.voice_file)} startFrom={0} />
              </Sequence>
            );
          })}
          {DECK.credits_lines && DECK.credits_lines.length > 0 && DURATION > 0 && (
            <Sequence
              from={Math.max(0, DURATION - Math.min(DURATION, Math.round(4 * FPS)))}
              durationInFrames={Math.min(DURATION, Math.round(4 * FPS))}
            >
              <div
                style={{
                  position: "absolute",
                  right: IS_PORTRAIT ? 148 : IS_SQUARE ? 56 : 28,
                  bottom: IS_PORTRAIT ? 360 : IS_SQUARE ? 96 : 24,
                  maxWidth: IS_PORTRAIT ? WIDTH - 56 : Math.round(WIDTH * 0.48),
                  padding: "8px 14px",
                  borderRadius: 8,
                  backgroundColor: "rgba(6, 9, 22, 0.78)",
                  border: "1px solid rgba(148, 163, 184, 0.28)",
                  color: "rgba(226, 232, 240, 0.92)",
                  fontFamily: "Inter, sans-serif",
                  fontSize: IS_PORTRAIT ? 15 : 13,
                  lineHeight: 1.4,
                  pointerEvents: "none",
                }}
              >
                <div style={{ fontWeight: 600, marginBottom: 2, opacity: 0.85 }}>Credits / Attribution</div>
                {DECK.credits_lines.slice(0, 6).map((line, i) => (
                  <div key={i} style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                    {line}
                  </div>
                ))}
              </div>
            </Sequence>
          )}
          <ProgressBar />
        </AbsoluteFill>
      </DeckProvider>
    </>
  );
};

export const DupPresenterComposition = () => (
  <Composition
    id="DupPresenter"
    component={DupPresenter}
    durationInFrames={DEFAULT_RUNTIME.DURATION}
    fps={DEFAULT_RUNTIME.FPS}
    width={DEFAULT_RUNTIME.WIDTH}
    height={DEFAULT_RUNTIME.HEIGHT}
    defaultProps={{}}
    calculateMetadata={calculateMetadata}
  />
);
