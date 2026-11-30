import React, { useLayoutEffect, useRef } from "react";
import { spring, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { FONT_SANS } from "../fonts";

/**
 * 3D chart renderer for `chart_story` and `animated_chart` slides with `render_mode: "3d"` (W7-D).
 *
 * Architecture:
 * - Layer 1: transparent WebGL canvas (Three.js). Geometry is rebuilt from `frame` only, so every frame is a pure
 *   function of (props, frame): no wall-clock, no pointer state. Same inputs => same pixels.
 * - Layer 2: 2D canvas overlay with value and axis labels, drawn in the SAME synchronous pass as the WebGL frame,
 *   so labels can never drift from the camera projection.
 * - "Interactive" in a rendered MP4 means: bars grow in sequence, the camera drifts and dollies toward the
 *   highlighted category (`highlight_index`), and the highlighted bar is lit. Live drag-to-orbit is NOT part of the
 *   render path (a rendered frame cannot depend on pointer input).
 */

export type Chart3DMode = "bar" | "line" | "donut" | "area" | "grouped_bar";

export interface Chart3DSeries {
  name: string;
  color: string;
  values: number[];
}

export interface Chart3DProps {
  mode: Chart3DMode;
  /** Category labels (x axis for bar/line/area/grouped; slice labels for donut). */
  labels: string[];
  /** Single-series values (bar, line, donut). */
  values?: number[];
  /** Per-category colours for single-series modes. */
  colors?: string[];
  /** Optional display text per category for single-series modes (defaults to `${value} ${unit}`). */
  valueTexts?: string[];
  /** Multi-series data (area, grouped_bar). */
  series?: Chart3DSeries[];
  unit?: string;
  highlightIndex?: number;
  accent: string;
  textColor: string;
  mutedColor: string;
  /** Fallback pixel size when the container has not been laid out yet. */
  fallbackWidth: number;
  fallbackHeight: number;
  /** Slide length in frames (drives reveal timing). */
  durationFrames: number;
}

const BAR_MAX_HEIGHT = 3.2;
const X_STEP = 1.55;
const DONUT_OFFSET_X = -2.3;

interface GLState {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  root: THREE.Group;
  overlay: CanvasRenderingContext2D;
  overlayCanvas: HTMLCanvasElement;
  boxGeo: THREE.BoxGeometry;
  sphereGeo: THREE.SphereGeometry;
  materials: Map<string, THREE.MeshStandardMaterial>;
  width: number;
  height: number;
}

function material(st: GLState, color: string, highlighted: boolean, opacity = 1): THREE.MeshStandardMaterial {
  const key = `${color}|${highlighted ? "hi" : "std"}|${opacity}`;
  const hit = st.materials.get(key);
  if (hit) return hit;
  const m = new THREE.MeshStandardMaterial({
    color: new THREE.Color(color),
    emissive: new THREE.Color(color),
    emissiveIntensity: highlighted ? 0.55 : 0.16,
    roughness: 0.34,
    metalness: 0.12,
    // translucent fills let overlapping area series show through each other instead of occluding
    transparent: opacity < 1,
    opacity,
    depthWrite: opacity >= 1,
  });
  st.materials.set(key, m);
  return m;
}

function initState(gl: HTMLCanvasElement, overlayCanvas: HTMLCanvasElement, accent: string, width: number, height: number): GLState {
  const renderer = new THREE.WebGLRenderer({ canvas: gl, antialias: true, alpha: true, preserveDrawingBuffer: true });
  const dpr = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2);
  renderer.setPixelRatio(dpr);
  renderer.setClearColor(0x000000, 0);
  renderer.setSize(width, height, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xffffff, 0.6));
  const key = new THREE.DirectionalLight(0xffffff, 1.1);
  key.position.set(4, 8, 6);
  scene.add(key);
  const rim = new THREE.PointLight(new THREE.Color(accent), 1.2, 30);
  rim.position.set(-6, 4, 4);
  scene.add(rim);

  const grid = new THREE.GridHelper(16, 16, new THREE.Color(accent), new THREE.Color(accent));
  (grid.material as THREE.Material).transparent = true;
  (grid.material as THREE.Material).opacity = 0.14;
  grid.position.y = -0.001;
  scene.add(grid);

  const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100);
  const root = new THREE.Group();
  scene.add(root);

  const ctx = overlayCanvas.getContext("2d");
  if (!ctx) throw new Error("chart3d: 2D overlay context unavailable");

  return {
    renderer,
    scene,
    camera,
    root,
    overlay: ctx,
    overlayCanvas,
    boxGeo: new THREE.BoxGeometry(0.9, 1, 0.9),
    sphereGeo: new THREE.SphereGeometry(0.12, 20, 16),
    materials: new Map(),
    width,
    height,
  };
}

function disposeTransient(root: THREE.Group): void {
  root.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (mesh.geometry && mesh.userData.transient) mesh.geometry.dispose();
  });
  root.clear();
}

function addTransient<T extends THREE.Object3D>(root: THREE.Group, obj: T): T {
  obj.userData.transient = true;
  root.add(obj);
  return obj;
}

function formatValue(v: number, unit?: string): string {
  const rounded = Number.isInteger(v) ? String(v) : v.toFixed(1);
  return unit ? `${rounded} ${unit}` : rounded;
}

function draw(st: GLState, frame: number, fps: number, p: Chart3DProps, width: number, height: number): void {
  if (width !== st.width || height !== st.height) {
    st.renderer.setSize(width, height, false);
    st.overlayCanvas.width = width;
    st.overlayCanvas.height = height;
    st.camera.aspect = width / height;
    st.camera.updateProjectionMatrix();
    st.width = width;
    st.height = height;
  }
  disposeTransient(st.root);
  st.overlay.clearRect(0, 0, width, height);

  const N = p.labels.length;
  const dur = Math.max(1, p.durationFrames);
  const hi = typeof p.highlightIndex === "number" && p.highlightIndex >= 0 && p.highlightIndex < N ? p.highlightIndex : -1;
  const ox = p.mode === "donut" ? DONUT_OFFSET_X : 0;
  const xOf = (i: number): number => (i - (N - 1) / 2) * X_STEP + ox;
  const textFs = Math.max(12, Math.round(height * 0.05));
  const labelFs = Math.max(11, Math.round(height * 0.04));
  const labels: { x: number; y: number; text: string; color: string; size: number; weight: number; baseline: CanvasTextBaseline }[] = [];

  const toScreen = (x: number, y: number, z: number): { sx: number; sy: number } => {
    const v = new THREE.Vector3(x, y, z).project(st.camera);
    return { sx: ((v.x + 1) / 2) * width, sy: ((1 - v.y) / 2) * height };
  };
  const pushLabel = (x: number, y: number, z: number, text: string, color: string, size: number, weight: number, baseline: CanvasTextBaseline) => {
    const { sx, sy } = toScreen(x, y, z);
    labels.push({ x: sx, y: sy, text, color, size, weight, baseline });
  };

  // camera: gentle drift from frame time, dolly toward the highlighted category with a spring.
  // Distance is fitted to the content and the canvas aspect so axis labels never leave the frame.
  const t = frame / fps;
  const drift = 0.16 * Math.sin(t * 0.45);
  const focusP = hi >= 0 && p.mode !== "donut" ? spring({ frame: Math.max(0, frame - Math.round(dur * 0.35)), fps, config: { damping: 18, stiffness: 70 } }) : 0;
  const focusX = hi >= 0 ? xOf(hi) : ox;
  const tanV = Math.tan((st.camera.fov * Math.PI) / 360);
  const tanH = tanV * (width / height);
  const fitDist = Math.max(2.2 / tanV, ((N - 1) / 2 * X_STEP + 1.1) / tanH) * 1.12;
  const baseDist = p.mode === "donut" ? 8.2 : fitDist;
  const camX = (p.mode === "donut" ? 0 : ox + (focusX - ox) * 0.55 * focusP) + drift;
  st.camera.position.set(camX, p.mode === "donut" ? 0.6 : 2.2, baseDist * (1 - 0.12 * focusP));
  st.camera.lookAt(p.mode === "donut" ? 0 : (focusX - ox) * 0.4 * focusP, p.mode === "donut" ? 0 : 1.5, 0);
  // labels are projected with this frame's camera, so the world matrices must be current before toScreen()
  st.camera.updateMatrixWorld();

  if (p.mode === "bar") {
    const vals = p.values ?? [];
    const maxV = Math.max(1, ...vals);
    for (let i = 0; i < N; i++) {
      const v = Math.max(0, vals[i] ?? 0);
      const grow = spring({ frame: Math.max(0, frame - 8 - i * 5), fps, config: { damping: 14, stiffness: 100 } });
      const h = Math.max(0.04, (v / maxV) * BAR_MAX_HEIGHT * grow);
      const color = p.colors?.[i] ?? p.series?.[0]?.color ?? p.accent;
      const mesh = addTransient(st.root, new THREE.Mesh(st.boxGeo, material(st, color, i === hi)));
      mesh.position.set(xOf(i), h / 2, 0);
      mesh.scale.set(1, h, 1);
      const text = p.valueTexts?.[i] || formatValue(v, p.unit);
      pushLabel(xOf(i), h + 0.42, 0, text, p.textColor, textFs, 900, "bottom");
      pushLabel(xOf(i), -0.42, 0.2, p.labels[i], p.mutedColor, labelFs, 700, "top");
    }
  } else if (p.mode === "line") {
    const vals = p.values ?? [];
    const maxV = Math.max(1, ...vals);
    const sweep = interpolate(frame, [8, Math.max(36, Math.floor(dur * 0.5))], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
    const visible = Math.min(N, 1 + Math.floor(sweep * (N - 1) + 1e-9));
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i < visible; i++) {
      const y = (Math.max(0, vals[i] ?? 0) / maxV) * BAR_MAX_HEIGHT;
      pts.push(new THREE.Vector3(xOf(i), y, 0));
    }
    if (pts.length >= 2) {
      const curve = new THREE.CatmullRomCurve3(pts, false, "centripetal");
      const tube = addTransient(
        st.root,
        new THREE.Mesh(new THREE.TubeGeometry(curve, Math.max(24, pts.length * 24), 0.07, 16, false), material(st, p.accent, false))
      );
      tube.userData.transient = true;
    }
    for (let i = 0; i < N; i++) {
      const y = (Math.max(0, vals[i] ?? 0) / maxV) * BAR_MAX_HEIGHT;
      const shown = i < visible;
      if (shown) {
        const dot = addTransient(st.root, new THREE.Mesh(st.sphereGeo, material(st, p.colors?.[i] ?? p.accent, i === hi)));
        dot.position.set(xOf(i), y, 0);
      }
      if (shown) {
        // value labels appear with their point; unrevealed points stay unlabelled (no floating text)
        const text = p.valueTexts?.[i] || formatValue(vals[i] ?? 0, p.unit);
        pushLabel(xOf(i), y + 0.42, 0, text, p.textColor, textFs, 900, "bottom");
      }
      pushLabel(xOf(i), -0.42, 0.2, p.labels[i], p.mutedColor, labelFs, 700, "top");
    }
  } else if (p.mode === "area" || p.mode === "grouped_bar") {
    const series = p.series ?? [];
    const S = Math.max(1, series.length);
    const allVals = series.flatMap((s) => s.values);
    const maxV = Math.max(1, ...allVals) * 1.12;
    if (p.mode === "area") {
      const reveal = interpolate(frame, [6, Math.max(20, Math.min(48, Math.floor(dur * 0.55)))], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
      series.forEach((s, sIdx) => {
        const z = (sIdx - (S - 1) / 2) * 0.7;
        const top: THREE.Vector3[] = s.values.map((v, i) => new THREE.Vector3(xOf(i), (Math.max(0, v) / maxV) * BAR_MAX_HEIGHT * reveal, z));
        if (top.length < 2) return;
        const shape = new THREE.Shape();
        shape.moveTo(top[0].x, 0);
        top.forEach((pt) => shape.lineTo(pt.x, pt.y));
        shape.lineTo(top[top.length - 1].x, 0);
        shape.closePath();
        const geo = new THREE.ExtrudeGeometry(shape, { depth: 0.32, bevelEnabled: false, curveSegments: 1 });
        const mesh = addTransient(st.root, new THREE.Mesh(geo, material(st, s.color, false, 0.55)));
        mesh.position.z = z - 0.16;
        const curve = new THREE.CatmullRomCurve3(top, false, "centripetal");
        addTransient(st.root, new THREE.Mesh(new THREE.TubeGeometry(curve, 96, 0.06, 12, false), material(st, s.color, true)));
      });
    } else {
      series.forEach((s, sIdx) => {
        const dx = (sIdx - (S - 1) / 2) * 0.42;
        s.values.forEach((v, i) => {
          const grow = spring({ frame: Math.max(0, frame - 8 - i * 4 - sIdx * 2), fps, config: { damping: 14, stiffness: 100 } });
          const h = Math.max(0.04, (Math.max(0, v) / maxV) * BAR_MAX_HEIGHT * grow);
          const isHi = i === hi;
          const mesh = addTransient(st.root, new THREE.Mesh(st.boxGeo, material(st, s.color, isHi)));
          mesh.position.set(xOf(i) + dx, h / 2, 0);
          mesh.scale.set(0.36, h, 0.36);
        });
      });
    }
    if (hi >= 0) {
      const top = Math.max(...series.map((s) => Math.max(0, s.values[hi] ?? 0)));
      pushLabel(xOf(hi), (top / maxV) * BAR_MAX_HEIGHT + 0.3, 0, p.labels[hi], p.textColor, textFs, 900, "bottom");
    }
    for (let i = 0; i < N; i++) pushLabel(xOf(i), -0.42, 0.2, p.labels[i], p.mutedColor, labelFs, 700, "top");
  } else if (p.mode === "donut") {
    const vals = (p.values ?? []).map((v) => Math.max(0, v));
    const total = Math.max(1e-9, vals.reduce((a, b) => a + b, 0));
    const grow = spring({ frame: Math.max(0, frame - 8), fps, config: { damping: 16, stiffness: 90 } });
    const R = 1.8;
    const r = 1.0;
    let theta = Math.PI / 2;
    vals.forEach((v, i) => {
      const span = Math.PI * 2 * (v / total) * grow;
      if (span <= 1e-6) return;
      const a0 = theta;
      const a1 = theta - span;
      const shape = new THREE.Shape();
      shape.moveTo(R * Math.cos(a0), R * Math.sin(a0));
      shape.absarc(0, 0, R, a0, a1, true);
      shape.lineTo(r * Math.cos(a1), r * Math.sin(a1));
      shape.absarc(0, 0, r, a1, a0, false);
      shape.closePath();
      const geo = new THREE.ExtrudeGeometry(shape, { depth: 0.42, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.03, bevelSegments: 2, curveSegments: 28 });
      const color = p.colors?.[i] ?? p.accent;
      const mesh = addTransient(st.root, new THREE.Mesh(geo, material(st, color, false)));
      mesh.position.x = ox;
      theta = a1;
    });
    const center = toScreen(ox, 0, 0);
    labels.push({ x: center.sx, y: center.sy - textFs * 0.1, text: formatValue(total, ""), color: p.textColor, size: textFs * 1.1, weight: 900, baseline: "bottom" });
    labels.push({ x: center.sx, y: center.sy + textFs * 0.15, text: (p.unit || "TOTAL").toUpperCase(), color: p.mutedColor, size: labelFs * 0.75, weight: 700, baseline: "top" });
    // legend (2D overlay, right half)
    const legendX = width * 0.66;
    const rowH = labelFs * 2.2;
    const top = height / 2 - (vals.length * rowH) / 2;
    vals.forEach((v, i) => {
      const y = top + i * rowH;
      const color = p.colors?.[i] ?? p.accent;
      st.overlay.fillStyle = color;
      st.overlay.fillRect(legendX, y + labelFs * 0.25, labelFs * 0.8, labelFs * 0.8);
      const pct = Math.round((v / total) * 100);
      const text = `${p.labels[i]}  ${p.valueTexts?.[i] || formatValue(v, p.unit)} (${pct}%)`;
      labels.push({ x: legendX + labelFs * 1.2, y: y + labelFs * 0.65, text, color: p.textColor, size: labelFs, weight: 700, baseline: "middle" });
    });
  }

  st.renderer.render(st.scene, st.camera);

  if (hi >= 0 && p.mode !== "donut") {
    // subtle highlight column behind the focused category (2D overlay, same frame)
    const c = toScreen(xOf(hi), 0, 0);
    st.overlay.fillStyle = `${p.accent}22`;
    st.overlay.fillRect(c.sx - width * 0.035, 0, width * 0.07, height);
  }

  for (const l of labels) {
    st.overlay.font = `${l.weight} ${l.size}px ${FONT_SANS}`;
    st.overlay.textBaseline = l.baseline;
    st.overlay.textAlign = p.mode === "donut" && l.baseline === "middle" ? "left" : "center";
    st.overlay.fillStyle = l.color;
    st.overlay.fillText(l.text, l.x, l.y);
  }
}

export const Chart3DView: React.FC<Chart3DProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const wrapRef = useRef<HTMLDivElement>(null);
  const glRef = useRef<HTMLCanvasElement>(null);
  const ovRef = useRef<HTMLCanvasElement>(null);
  const stateRef = useRef<GLState | null>(null);

  useLayoutEffect(() => {
    const gl = glRef.current;
    const ov = ovRef.current;
    if (!gl || !ov || stateRef.current) return;
    stateRef.current = initState(gl, ov, p.accent, p.fallbackWidth, p.fallbackHeight);
  }, [p.accent, p.fallbackHeight, p.fallbackWidth]);

  useLayoutEffect(() => {
    return () => {
      const st = stateRef.current;
      if (!st) return;
      disposeTransient(st.root);
      st.materials.forEach((m) => m.dispose());
      st.boxGeo.dispose();
      st.sphereGeo.dispose();
      st.renderer.dispose();
      st.renderer.forceContextLoss();
      stateRef.current = null;
    };
  }, []);

  // synchronous per-frame draw: runs after every render, before Remotion captures the frame
  useLayoutEffect(() => {
    const st = stateRef.current;
    const wrap = wrapRef.current;
    if (!st || !wrap) return;
    const w = Math.floor(wrap.clientWidth) >= 2 ? Math.floor(wrap.clientWidth) : p.fallbackWidth;
    const h = Math.floor(wrap.clientHeight) >= 2 ? Math.floor(wrap.clientHeight) : p.fallbackHeight;
    draw(st, frame, fps, p, w, h);
  });

  const layer: React.CSSProperties = { position: "absolute", inset: 0, width: "100%", height: "100%" };
  return (
    <div ref={wrapRef} style={{ position: "relative", width: "100%", height: "100%" }} data-chart3d-mode={p.mode}>
      <canvas ref={glRef} style={layer} />
      <canvas ref={ovRef} style={{ ...layer, pointerEvents: "none" }} width={p.fallbackWidth} height={p.fallbackHeight} />
    </div>
  );
};
