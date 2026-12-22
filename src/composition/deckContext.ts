import React from "react";
import { FONT_SANS, FONT_SERIF, SERIF_THEMES } from "../fonts";
import { resolveTheme } from "../themes";
import { ResolvedDeck } from "../types";
import rawDeck from "../generated/deck_resolved.json";

export type Theme = ReturnType<typeof resolveTheme>;

export interface DeckRuntime {
  DECK: ResolvedDeck;
  THEME: Theme;
  FPS: number;
  WIDTH: number;
  HEIGHT: number;
  IS_PORTRAIT: boolean;
  IS_SQUARE: boolean;
  IS_NARROW: boolean;
  TRANSITION_STYLE: string;
  TRANSITION_FRAMES: number;
  COMPUTED_TOTAL_FRAMES: number;
  DURATION: number;
  GLOBAL_SPEECH_WINDOWS: [number, number][];
  computeDuckFactor: (frame: number, duckRatio: number) => number;
  BG: string;
  CYAN: string;
  BLUE: string;
  VIOLET: string;
  PINK: string;
  TEXT: string;
  MUTED: string;
  IS_COSMIC: boolean;
  IS_QUANTUM: boolean;
  IS_LIGHT: boolean;
  FONT_DISPLAY: string;
  GRADIENT_TITLE: React.CSSProperties;
}

export function deriveDeckRuntime(deck: ResolvedDeck): DeckRuntime {
  const THEME = resolveTheme(deck.theme);
  const FPS = deck.fps || 30;
  const WIDTH = deck.width || 1920;
  const HEIGHT = deck.height || 1080;
  const IS_PORTRAIT = HEIGHT > WIDTH;
  const IS_SQUARE = WIDTH === HEIGHT;
  const IS_NARROW = HEIGHT >= WIDTH;
  const TRANSITION_STYLE = deck.transition_style ?? "fade";
  const TRANSITION_FRAMES =
    TRANSITION_STYLE === "none" || deck.slides.length < 2
      ? 0
      : Math.max(0, Math.min(24, deck.transition_frames ?? 12));

  const COMPUTED_TOTAL_FRAMES =
    deck.slides.reduce((acc, s) => acc + Math.max(1, Math.round(s.duration_sec * FPS)), 0) -
    Math.max(0, deck.slides.length - 1) * TRANSITION_FRAMES;

  const DURATION = Math.max(1, deck.total_frames ?? COMPUTED_TOTAL_FRAMES);

  const GLOBAL_SPEECH_WINDOWS: [number, number][] = [];
  let cursorFrames = 0;
  for (let i = 0; i < deck.slides.length; i++) {
    const s = deck.slides[i];
    const slideStartSec = s.start_sec ?? cursorFrames / FPS;
    const wins = s.speech_windows;
    if (wins && wins.length > 0) {
      for (const [w0, w1] of wins) {
        GLOBAL_SPEECH_WINDOWS.push([slideStartSec + w0, slideStartSec + w1]);
      }
    } else if (s.captions && s.captions.length > 0) {
      for (const c of s.captions) {
        GLOBAL_SPEECH_WINDOWS.push([slideStartSec + c.start_sec, slideStartSec + c.end_sec]);
      }
    }
    cursorFrames += Math.max(1, Math.round(s.duration_sec * FPS)) - TRANSITION_FRAMES;
  }

  const computeDuckFactor = (frame: number, duckRatio: number): number => {
    if (GLOBAL_SPEECH_WINDOWS.length === 0 || duckRatio >= 0.999) return 1.0;
    const t = frame / FPS;
    const attack = 0.22;
    const release = 0.42;
    let maxDepth = 0;
    for (let i = 0; i < GLOBAL_SPEECH_WINDOWS.length; i++) {
      const [s, e] = GLOBAL_SPEECH_WINDOWS[i];
      if (t >= s && t <= e) {
        return duckRatio;
      }
      if (t >= s - attack && t < s) {
        const p = (t - (s - attack)) / attack;
        if (p > maxDepth) maxDepth = p;
      } else if (t > e && t <= e + release) {
        const p = 1 - (t - e) / release;
        if (p > maxDepth) maxDepth = p;
      }
    }
    return 1.0 - maxDepth * (1.0 - duckRatio);
  };

  const BG = THEME.bg;
  const CYAN = THEME.accent1;
  const BLUE = THEME.accent2;
  const VIOLET = THEME.accent3;
  const PINK = THEME.accent4;
  const TEXT = THEME.text;
  const MUTED = THEME.muted;
  const IS_COSMIC = THEME.id === "cosmic_radar";
  const IS_QUANTUM = THEME.id === "quantum_ledger";
  const IS_LIGHT = THEME.mode === "light";
  const FONT_DISPLAY = SERIF_THEMES.has(THEME.id) ? FONT_SERIF : FONT_SANS;
  const GRADIENT_TITLE: React.CSSProperties = {
    background: IS_COSMIC
      ? `linear-gradient(100deg, #ffffff 0%, ${CYAN} 32%, ${BLUE} 68%, ${VIOLET} 100%)`
      : `linear-gradient(95deg, ${CYAN} 0%, ${BLUE} 48%, ${VIOLET} 100%)`,
    WebkitBackgroundClip: "text",
    WebkitTextFillColor: "transparent",
  };

  return {
    DECK: deck,
    THEME,
    FPS,
    WIDTH,
    HEIGHT,
    IS_PORTRAIT,
    IS_SQUARE,
    IS_NARROW,
    TRANSITION_STYLE,
    TRANSITION_FRAMES,
    COMPUTED_TOTAL_FRAMES,
    DURATION,
    GLOBAL_SPEECH_WINDOWS,
    computeDuckFactor,
    BG,
    CYAN,
    BLUE,
    VIOLET,
    PINK,
    TEXT,
    MUTED,
    IS_COSMIC,
    IS_QUANTUM,
    IS_LIGHT,
    FONT_DISPLAY,
    GRADIENT_TITLE,
  };
}

export const DEFAULT_DECK = rawDeck as unknown as ResolvedDeck;
export const DEFAULT_RUNTIME = deriveDeckRuntime(DEFAULT_DECK);

const DeckReactContext = React.createContext<DeckRuntime>(DEFAULT_RUNTIME);

export const DeckProvider: React.FC<{ value: DeckRuntime; children: React.ReactNode }> = ({
  value,
  children,
}) => React.createElement(DeckReactContext.Provider, { value }, children);

export const useDeck = (): DeckRuntime => React.useContext(DeckReactContext);

// Legacy static exports kept as fallback for Remotion Studio default props.
export const DECK = DEFAULT_RUNTIME.DECK;
export const THEME = DEFAULT_RUNTIME.THEME;
export const FPS = DEFAULT_RUNTIME.FPS;
export const WIDTH = DEFAULT_RUNTIME.WIDTH;
export const HEIGHT = DEFAULT_RUNTIME.HEIGHT;
export const IS_PORTRAIT = DEFAULT_RUNTIME.IS_PORTRAIT;
export const IS_SQUARE = DEFAULT_RUNTIME.IS_SQUARE;
export const IS_NARROW = DEFAULT_RUNTIME.IS_NARROW;
export const TRANSITION_STYLE = DEFAULT_RUNTIME.TRANSITION_STYLE;
export const TRANSITION_FRAMES = DEFAULT_RUNTIME.TRANSITION_FRAMES;
export const COMPUTED_TOTAL_FRAMES = DEFAULT_RUNTIME.COMPUTED_TOTAL_FRAMES;
export const DURATION = DEFAULT_RUNTIME.DURATION;
export const GLOBAL_SPEECH_WINDOWS = DEFAULT_RUNTIME.GLOBAL_SPEECH_WINDOWS;
export const computeDuckFactor = DEFAULT_RUNTIME.computeDuckFactor;
export const BG = DEFAULT_RUNTIME.BG;
export const CYAN = DEFAULT_RUNTIME.CYAN;
export const BLUE = DEFAULT_RUNTIME.BLUE;
export const VIOLET = DEFAULT_RUNTIME.VIOLET;
export const PINK = DEFAULT_RUNTIME.PINK;
export const TEXT = DEFAULT_RUNTIME.TEXT;
export const MUTED = DEFAULT_RUNTIME.MUTED;
export const IS_COSMIC = DEFAULT_RUNTIME.IS_COSMIC;
export const IS_QUANTUM = DEFAULT_RUNTIME.IS_QUANTUM;
export const IS_LIGHT = DEFAULT_RUNTIME.IS_LIGHT;
export const GRADIENT_TITLE = DEFAULT_RUNTIME.GRADIENT_TITLE;
