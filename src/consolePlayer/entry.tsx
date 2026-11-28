/**
 * Browser entry for the console live preview (`npm run build:player` -> scripts/console_static/player.js).
 *
 * The same `DupPresenter` component that the final render uses is mounted in `@remotion/player`, with
 * timing taken from `deriveDeckRuntime`, so the preview frame count matches the rendered video.
 * Assets resolve through `staticFile()` under `/public/`, which console_server.py serves.
 */
import { createRoot, type Root } from "react-dom/client";
import { Player } from "@remotion/player";
import { DupPresenter } from "../Composition";
import { deriveDeckRuntime } from "../composition/deckContext";
import type { ResolvedDeck } from "../types";

// staticFile("voice/x.wav") -> "/public/voice/x.wav" in the console.
window.remotion_staticBase = "/public";

const roots = new WeakMap<HTMLElement, Root>();

export function mountPreview(host: HTMLElement, deck: ResolvedDeck): void {
  const rt = deriveDeckRuntime(deck);
  let root = roots.get(host);
  if (!root) {
    root = createRoot(host);
    roots.set(host, root);
  }
  root.render(
    <Player
      component={DupPresenter}
      inputProps={{ deck }}
      durationInFrames={rt.DURATION}
      fps={rt.FPS}
      compositionWidth={rt.WIDTH}
      compositionHeight={rt.HEIGHT}
      controls
      loop={false}
      style={{ width: "100%", aspectRatio: `${rt.WIDTH} / ${rt.HEIGHT}` }}
    />,
  );
}

export function unmountPreview(host: HTMLElement): void {
  roots.get(host)?.unmount();
  roots.delete(host);
}

declare global {
  interface Window {
    DupPlayer?: { mount: typeof mountPreview; unmount: typeof unmountPreview };
  }
}

window.DupPlayer = { mount: mountPreview, unmount: unmountPreview };
