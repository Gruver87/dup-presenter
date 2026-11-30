import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { ResolvedSlide } from "../types";
import { FONT_SANS } from "../fonts";

/**
 * `model_3d` slide: shows a local .glb model (public/ relative path from deck `model3d.model`).
 *
 * Loading is wrapped in delayRender/continueRender, so a frame is never captured before the
 * model is parsed. Each frame is drawn synchronously from the frame number, which keeps the
 * rotation deterministic: angle = frame / fps * rotate_deg_per_sec. The draw also runs inside
 * the load callback: continueRender alone does not re-render React, so without that draw the
 * first captured frame would be an empty canvas.
 */
export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const cfg = slide.model3d;
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<Stage | null>(null);
  const [loadError, setLoadError] = useState<Error | null>(null);
  const modelFile = cfg?.model ?? "";
  const scaleFactor = cfg?.scale ?? 1;
  const spinDegPerSec = cfg?.rotate_deg_per_sec ?? 20;
  // Latest timing values, read by the async load callback (which runs outside React render).
  const timing = useRef({ frame, fps, spinDegPerSec });
  timing.current = { frame, fps, spinDegPerSec };

  // Load the model once per slide. The handle keeps Remotion from capturing an unloaded scene.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !modelFile) return;
    const handle = delayRender(`model-3d-${slide.id}`);
    let disposed = false;
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
    const dpr = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(width, height, false);
    renderer.setClearColor(0x000000, 0);

    const scene = new THREE.Scene();
    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(3, 4, 5);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0x66ccff, 0.9);
    rim.position.set(-4, 2, -3);
    scene.add(rim);
    const camera = new THREE.PerspectiveCamera(35, width / height, 0.1, 100);
    camera.position.set(0, 0.6, 6);
    camera.lookAt(0, 0, 0);

    const pivot = new THREE.Group();
    scene.add(pivot);

    new GLTFLoader().load(
      staticFile(modelFile),
      (gltf) => {
        if (disposed) return;
        const root = gltf.scene;
        // Normalise: centre the model at the origin and fit its largest side to 2.2 units.
        const box = new THREE.Box3().setFromObject(root);
        const size = box.getSize(new THREE.Vector3());
        const centre = box.getCenter(new THREE.Vector3());
        const longest = Math.max(size.x, size.y, size.z) || 1;
        root.position.sub(centre);
        const fit = (2.2 / longest) * scaleFactor;
        pivot.add(root);
        pivot.scale.setScalar(fit);
        const stage: Stage = { renderer, scene, camera, pivot, dispose: () => renderer.dispose() };
        stageRef.current = stage;
        const t = timing.current;
        drawStage(stage, t.frame, t.fps, t.spinDegPerSec);
        continueRender(handle);
      },
      undefined,
      () => {
        // Fail closed: record the error and rethrow it during render, so the render fails
        // instead of capturing empty frames.
        renderer.dispose();
        setLoadError(new Error(`model_3d: failed to load ${modelFile} for slide ${slide.id}`));
        continueRender(handle);
      }
    );

    return () => {
      disposed = true;
      stageRef.current?.dispose();
      stageRef.current = null;
    };
  }, [modelFile, slide.id, scaleFactor, width, height]);

  // Deterministic per-frame draw. Runs after every render so the canvas matches the current frame.
  useLayoutEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    drawStage(stage, frame, fps, spinDegPerSec);
  });

  if (loadError) throw loadError;

  return (
    <AbsoluteFill style={{ background: "linear-gradient(160deg, #05070d 0%, #0b1220 100%)" }}>
      <canvas ref={canvasRef} width={width} height={height} style={{ position: "absolute", inset: 0, width, height }} />
      {cfg?.headline ? (
        <div
          style={{
            position: "absolute",
            top: Math.round(height * 0.06),
            left: 0,
            right: 0,
            textAlign: "center",
            color: "#f5f7fb",
            fontFamily: FONT_SANS,
            fontWeight: 800,
            fontSize: Math.round(height * 0.055),
          }}
        >
          {cfg.headline}
        </div>
      ) : null}
      {cfg?.caption ? (
        <div
          style={{
            position: "absolute",
            bottom: Math.round(height * 0.06),
            left: 0,
            right: 0,
            textAlign: "center",
            color: "#9fb3c8",
            fontFamily: FONT_SANS,
            fontSize: Math.round(height * 0.032),
          }}
        >
          {cfg.caption}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

type Stage = {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  pivot: THREE.Group;
  dispose: () => void;
};

/** Deterministic draw for one frame: rotation depends only on the frame index. */
function drawStage(stage: Stage, frame: number, fps: number, spinDegPerSec: number): void {
  const angle = THREE.MathUtils.degToRad((frame / fps) * spinDegPerSec);
  stage.pivot.rotation.set(0, angle, 0);
  stage.renderer.render(stage.scene, stage.camera);
}
