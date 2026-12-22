import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { MaterialPreset, ResolvedSlide } from "../types";
import { FONT_SANS } from "../fonts";
import { useDeck } from "./deckContext";
import {
  CYBER_CRYSTAL_TUNING,
  addPremiumStudioLights,
  applyMaterialPreset,
  attachRoomEnvironment,
  createPremiumBloomComposer,
  wantsBloom,
  wantsPremiumLook,
  type BloomBundle,
} from "./premiumGlbMaterials";

/**
 * `model_3d` slide: local .glb turntable (deterministic spin from frame index).
 * Optional `material_preset` upgrades raw/Sculta geometry to chrome / glass / neon + RoomEnvironment + Bloom.
 */
export const Model3DSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const { IS_LIGHT, IS_PORTRAIT } = useDeck();
  const cfg = slide.model3d;
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<Stage | null>(null);
  const [loadError, setLoadError] = useState<Error | null>(null);
  const modelFile = cfg?.model ?? "";
  const scaleFactor = cfg?.scale ?? 1;
  const spinDegPerSec = cfg?.rotate_deg_per_sec ?? 20;
  const look = cfg?.look ?? "studio";
  const cinema = look === "cinema_nexus";
  const materialPreset: MaterialPreset = cfg?.material_preset ?? "raw";
  const premium = wantsPremiumLook(materialPreset);
  const bloomOn = wantsBloom(materialPreset);
  const timing = useRef({ frame, fps, spinDegPerSec });
  timing.current = { frame, fps, spinDegPerSec };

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
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = premium
      ? CYBER_CRYSTAL_TUNING.toneMappingExposure
      : cinema
        ? 1.05
        : 1.0;

    const scene = new THREE.Scene();
    let pmrem: THREE.PMREMGenerator | null = null;
    let envTex: THREE.Texture | null = null;
    let bloom: BloomBundle | null = null;

    if (premium) {
      const envIntensity =
        materialPreset === "liquid_chrome"
          ? 0.85
          : materialPreset === "neon_glass"
            ? 0.55
            : CYBER_CRYSTAL_TUNING.environmentIntensity;
      const env = attachRoomEnvironment(renderer, scene, envIntensity);
      pmrem = env.pmrem;
      envTex = env.envTex;
      addPremiumStudioLights(scene, { cyber: materialPreset === "cyber_crystal" });
      if (materialPreset === "liquid_chrome") {
        const violetCore = new THREE.PointLight(0xa855f7, 1.4, 10, 2);
        violetCore.position.set(0, -0.15, 0.2);
        scene.add(violetCore);
        const whiteCore = new THREE.PointLight(0xffffff, 0.9, 6, 2);
        whiteCore.position.set(0, 0.05, 0.15);
        scene.add(whiteCore);
      }
      scene.fog = new THREE.FogExp2(0x020617, materialPreset === "liquid_chrome" ? 0.018 : 0.028);
    } else {
      const env = attachRoomEnvironment(renderer, scene, IS_LIGHT ? 0.42 : 0.7);
      pmrem = env.pmrem;
      envTex = env.envTex;
      if (cinema && !IS_LIGHT) {
        scene.fog = new THREE.FogExp2(0x050818, 0.028);
        scene.add(new THREE.AmbientLight(0x6a7cff, 0.28));
        const key = new THREE.DirectionalLight(0xfff2e0, 1.7);
        key.position.set(4.2, 5.5, 3.2);
        scene.add(key);
        const rim = new THREE.DirectionalLight(0x38dcff, 1.05);
        rim.position.set(-5.5, 1.8, -3.5);
        scene.add(rim);
        const fill = new THREE.DirectionalLight(0xa78bfa, 0.45);
        fill.position.set(-1.5, -2.5, 4);
        scene.add(fill);
      } else if (IS_LIGHT) {
        scene.add(new THREE.AmbientLight(0xfff6ea, 0.38));
        const key = new THREE.DirectionalLight(0xfff4e4, 1.15);
        key.position.set(3.2, 4.6, 4.2);
        scene.add(key);
        const fill = new THREE.DirectionalLight(0xd7e6f5, 0.7);
        fill.position.set(-3.4, 1.2, 2.4);
        scene.add(fill);
        const rim = new THREE.DirectionalLight(0xffe0b0, 0.55);
        rim.position.set(-1.5, 2.4, -3.2);
        scene.add(rim);
      } else {
        scene.add(new THREE.AmbientLight(0xffffff, 0.72));
        const key = new THREE.DirectionalLight(0xfff6ea, 2.3);
        key.position.set(3.4, 4.8, 4.4);
        scene.add(key);
        const fill = new THREE.DirectionalLight(0x9ec9e8, 0.55);
        fill.position.set(-3.6, 1.4, 2.6);
        scene.add(fill);
        const rim = new THREE.DirectionalLight(0xffd7a1, 0.7);
        rim.position.set(-2.2, 2.2, -3.4);
        scene.add(rim);
      }
    }

    const camera = new THREE.PerspectiveCamera(cinema || premium ? 32 : 35, width / height, 0.1, 100);
    camera.position.set(0, cinema || premium ? 0.85 : 0.6, cinema || premium ? 5.4 : 6);
    camera.lookAt(0, cinema || premium ? 0.05 : 0, 0);

    if (bloomOn) {
      bloom = createPremiumBloomComposer(renderer, scene, camera, width, height);
    }

    const pivot = new THREE.Group();
    scene.add(pivot);

    new GLTFLoader().load(
      staticFile(modelFile),
      (gltf) => {
        if (disposed) return;
        const root = gltf.scene;
        if (premium) {
          applyMaterialPreset(root, materialPreset);
        }
        const box = new THREE.Box3().setFromObject(root);
        const size = box.getSize(new THREE.Vector3());
        const centre = box.getCenter(new THREE.Vector3());
        const longest = Math.max(size.x, size.y, size.z) || 1;
        root.position.sub(centre);
        const camZ = camera.position.z;
        const visH = 2 * camZ * Math.tan(THREE.MathUtils.degToRad(camera.fov) * 0.5);
        const visW = visH * camera.aspect;
        const safe = Math.min(visW, visH) * (IS_PORTRAIT ? 0.5 : 0.5);
        let fit = ((cinema || premium ? 2.45 : 2.2) / longest) * scaleFactor;
        if (longest * fit > safe) fit = safe / longest;
        pivot.add(root);
        pivot.scale.setScalar(fit);
        pivot.position.y = -0.08;
        const stage: Stage = {
          renderer,
          scene,
          camera,
          pivot,
          cinema,
          premium,
          bloom,
          dispose: () => {
            bloom?.dispose();
            envTex?.dispose();
            pmrem?.dispose();
            renderer.dispose();
          },
        };
        stageRef.current = stage;
        const t = timing.current;
        drawStage(stage, t.frame, t.fps, t.spinDegPerSec);
        continueRender(handle);
      },
      undefined,
      () => {
        renderer.dispose();
        bloom?.dispose();
        envTex?.dispose();
        pmrem?.dispose();
        setLoadError(new Error(`model_3d: failed to load ${modelFile} for slide ${slide.id}`));
        continueRender(handle);
      }
    );

    return () => {
      disposed = true;
      stageRef.current?.dispose();
      stageRef.current = null;
    };
  }, [modelFile, slide.id, scaleFactor, width, height, cinema, materialPreset, premium, bloomOn, IS_LIGHT, IS_PORTRAIT]);

  useLayoutEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    drawStage(stage, frame, fps, spinDegPerSec);
  });

  if (loadError) throw loadError;

  const background = { background: "transparent" };

  return (
    <AbsoluteFill style={background}>
      {!IS_LIGHT && (cinema || premium) ? <StarDust width={width} height={height} frame={frame} fps={fps} /> : null}
      <canvas ref={canvasRef} width={width} height={height} style={{ position: "absolute", inset: 0, width, height }} />
      {!IS_LIGHT && (cinema || premium) ? (
        <>
          <div
            style={{
              position: "absolute",
              inset: 0,
              pointerEvents: "none",
              background: "radial-gradient(circle at 50% 45%, rgba(56,220,255,0.14) 0%, transparent 42%)",
              mixBlendMode: "screen",
            }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              pointerEvents: "none",
              background:
                "linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.05) 48%, rgba(56,220,255,0.1) 50%, rgba(255,255,255,0.05) 52%, transparent 100%)",
              mixBlendMode: "screen",
              opacity: 0.5,
            }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              pointerEvents: "none",
              boxShadow: "inset 0 0 120px rgba(3,5,14,0.65)",
            }}
          />
        </>
      ) : null}
      {cfg?.headline ? (
        <div
          style={{
            position: "absolute",
            top: Math.round(height * 0.06),
            left: 0,
            right: 0,
            textAlign: "center",
            color: IS_LIGHT ? "#1f2937" : "#f5f7fb",
            fontFamily: FONT_SANS,
            fontWeight: 800,
            fontSize: Math.round(height * 0.055),
            textShadow: IS_LIGHT ? "0 1px 0 rgba(255,255,255,0.7)" : "0 2px 16px rgba(0,0,0,0.75)",
            zIndex: 2,
          }}
        >
          {cfg.headline}
        </div>
      ) : null}
      {cfg?.caption ? (
        <div
          style={{
            position: "absolute",
            bottom: Math.round(height * 0.045),
            left: 0,
            right: 0,
            textAlign: "center",
            color: IS_LIGHT ? "#6b5344" : "#e8eef6",
            fontFamily: FONT_SANS,
            fontSize: Math.round(height * 0.032),
            zIndex: 2,
          }}
        >
          {cfg.caption}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

const StarDust: React.FC<{ width: number; height: number; frame: number; fps: number }> = ({
  width,
  height,
  frame,
  fps,
}) => {
  const stars = React.useMemo(() => {
    const out: { x: number; y: number; s: number; a: number }[] = [];
    let seed = 87;
    const rnd = () => {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      return seed / 0x7fffffff;
    };
    for (let i = 0; i < 90; i++) {
      out.push({ x: rnd(), y: rnd(), s: 0.8 + rnd() * 2.2, a: 0.25 + rnd() * 0.55 });
    }
    return out;
  }, []);
  const twinkle = 0.65 + 0.35 * Math.sin((frame / fps) * Math.PI * 2 * 0.35);
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      {stars.map((st, i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            left: st.x * width,
            top: st.y * height,
            width: st.s,
            height: st.s,
            borderRadius: "50%",
            background: i % 7 === 0 ? "#9ae6ff" : "#e8f0ff",
            opacity: st.a * twinkle,
            boxShadow: i % 11 === 0 ? "0 0 6px rgba(56,220,255,0.8)" : undefined,
          }}
        />
      ))}
    </AbsoluteFill>
  );
};

type Stage = {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  pivot: THREE.Group;
  cinema: boolean;
  premium: boolean;
  bloom: BloomBundle | null;
  dispose: () => void;
};

function drawStage(stage: Stage, frame: number, fps: number, spinDegPerSec: number): void {
  const angle = THREE.MathUtils.degToRad((frame / fps) * spinDegPerSec);
  if (stage.cinema || stage.premium) {
    stage.pivot.rotation.set(0.12, angle, 0.04);
  } else {
    stage.pivot.rotation.set(0, angle, 0);
  }
  if (stage.bloom) {
    stage.bloom.composer.render();
  } else {
    stage.renderer.render(stage.scene, stage.camera);
  }
}
