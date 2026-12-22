/** Frame safe areas. Portrait clearance stays above bold two-line captions. */

export const PORTRAIT_CAPTION_BOTTOM = 220;
export const PORTRAIT_CAPTION_RIGHT = 148;
export const PORTRAIT_CONTENT_BOTTOM = 400;
export const SQUARE_CAPTION_BOTTOM = 72;
export const SQUARE_CAPTION_SIDE = 56;
export const SQUARE_CONTENT_BOTTOM = 180;

export type FrameKind = "landscape" | "portrait" | "square";

export function frameKind(width: number, height: number): FrameKind {
  if (height > width) return "portrait";
  if (width === height) return "square";
  return "landscape";
}
