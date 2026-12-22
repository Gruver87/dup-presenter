/**
 * Offline bundled fonts for deterministic cross-platform rendering (Windows / Linux / Docker).
 *
 * Importing @fontsource-variable/* causes Rspack/Webpack to embed the local .woff2 files
 * (including full Cyrillic + Latin subsets, weights 100..900) directly into the Remotion bundle.
 * No outbound network requests are made during rendering.
 */
import "@fontsource-variable/inter";
import "@fontsource-variable/jetbrains-mono";
import "@fontsource-variable/literata";
import { continueRender, delayRender } from "remotion";

export const FONT_SANS = "'Inter Variable', 'Inter', 'Segoe UI', Arial, sans-serif";
export const FONT_SERIF = "'Literata Variable', 'Literata', Georgia, serif";
export const FONT_MONO = "'JetBrains Mono Variable', 'JetBrains Mono', 'Cascadia Code', Consolas, monospace";

export const SERIF_THEMES = new Set([
  "obsidian_gold",
  "porcelain_ink",
  "ember_ink",
  "paper_warm",
  "sage_studio",
]);

let fontsInitialized = false;

export function ensureFontsLoaded(): void {
  if (fontsInitialized || typeof document === "undefined" || !("fonts" in document)) {
    return;
  }
  fontsInitialized = true;
  const handle = delayRender("Loading bundled Inter, Literata, and JetBrains Mono fonts");
  Promise.all([
    document.fonts.load("400 24px 'Inter Variable'"),
    document.fonts.load("700 24px 'Inter Variable'"),
    document.fonts.load("900 48px 'Inter Variable'"),
    document.fonts.load("400 20px 'JetBrains Mono Variable'"),
    document.fonts.load("700 20px 'JetBrains Mono Variable'"),
    document.fonts.load("600 48px 'Literata Variable'"),
    document.fonts.load("700 64px 'Literata Variable'"),
  ])
    .then(() => document.fonts.ready)
    .catch(() => undefined)
    .finally(() => {
      continueRender(handle);
    });
}
