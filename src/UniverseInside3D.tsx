import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  AbsoluteFill,
  Loop,
  OffthreadVideo,
  continueRender,
  delayRender,
  interpolate,
  staticFile,
  useCurrentFrame,
  useCurrentScale,
  useVideoConfig,
} from "remotion";
import * as THREE from "three";
import { RGBELoader } from "three/examples/jsm/loaders/RGBELoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { FONT_MONO, FONT_SANS } from "./fonts";
import type { ResolvedSlide, UniverseInside3DData } from "./types";
import {
  CSS3D_SCALE,
  Universe3DSceneId,
  computeCameraCssTransform,
  computeChapterCamera,
  computePlaneCssTransform,
  projectWorldPoint,
} from "./universe3d/cameraMath";
import { createMultiColorStarDust } from "./universe3d/geometryFactory";
import { dressChapterWithCinemaShell, reinforceChamberCinemaGallery } from "./universe3d/cinemaShell";
import { swapChapterEmblemsToGlb } from "./universe3d/emblemGlbLoader";
import {
  PRODUCT_EMBLEM_LOOK_PATHS,
  PRODUCT_EMBLEM_CARD_PATHS,
  SCENE_HERO_EMBLEM,
} from "./universe3d/productEmblems";
import { BuiltChapterScene, build360Chamber, buildChapterScene } from "./universe3d/scenes";
import { applySpatialDeckFloor } from "./universe3d/spatialDeckFloor";
import {
  CYBER_CRYSTAL_TUNING,
  addPremiumStudioLights,
  applyMaterialPreset,
  wantsBloom,
  wantsPremiumLook,
} from "./composition/premiumGlbMaterials";

interface StageState {
  mode: "cinema_dominant" | "spatial_3d";
  renderer: THREE.WebGLRenderer;
  composer: EffectComposer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  pmrem: THREE.PMREMGenerator | null;
  envTex: THREE.Texture | null;
  chapter: BuiltChapterScene | null;
  chamber: { group: THREE.Group; update: (t: number, spatialBlend: number) => void } | null;
  shellUpdate: ((t: number) => void) | null;
  overlayUpdate: ((t: number, progress: number) => void) | null;
  skyMat: THREE.MeshBasicMaterial | null;
  dispose: () => void;
}

const SKYBOX_PATH = "cinema/universe3d_skybox_360.jpg";
// Poly Haven studio_small_09 (CC0) — real metal reflections; old studio hdr was too soft
const STUDIO_HDRI_PATH = "cinema/pbr/hdri/studio_small_09_2k.hdr";

function loadOptionalTexture(path: string | undefined): Promise<THREE.Texture | null> {
  if (!path) return Promise.resolve(null);
  return new Promise((resolve, reject) => {
    new THREE.TextureLoader().load(
      staticFile(path),
      (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.anisotropy = 16;
        tex.generateMipmaps = true;
        tex.minFilter = THREE.LinearMipmapLinearFilter;
        tex.magFilter = THREE.LinearFilter;
        tex.needsUpdate = true;
        resolve(tex);
      },
      undefined,
      () => reject(new Error(`universe_inside_3d: failed to load texture ${path}`)),
    );
  });
}

function loadHdriEnvironment(path: string): Promise<THREE.DataTexture> {
  return new Promise((resolve, reject) => {
    new RGBELoader().load(
      staticFile(path),
      (hdrTex) => {
        hdrTex.mapping = THREE.EquirectangularReflectionMapping;
        resolve(hdrTex);
      },
      undefined,
      () => reject(new Error(`universe_inside_3d: failed to load HDRI ${path}`)),
    );
  });
}

/**
 * Builds a lightweight, non-occluding 3D atmospheric overlay layer for `cinema_dominant` mode:
 * multi-color parallax 3D star dust, delicate peripheral volumetric edge light shafts,
 * and a whisper-thin optical outer ring — leaving 100% of the center HD cinema video untouched.
 */
function buildCinemaDominantOverlay(
  accentHex: number,
  dustPalette: number[],
  cleanTextSlide: boolean,
): { group: THREE.Group; update: (t: number, progress: number) => void } {
  const group = new THREE.Group();
  group.name = "cinema_dominant_3d_overlay";

  // 1) Multi-color 3D depth star dust & sparks drifting in true 3D foreground/midground parallax
  const dust = createMultiColorStarDust(cleanTextSlide ? 260 : 480, dustPalette, 2.4, 11.2, 6.4);
  group.add(dust.points);

  // 2) Whisper-thin wide optical perimeter ring (disabled on link-card slides u10/u11 for 100% text clarity)
  let outerRing: THREE.Mesh | null = null;
  if (!cleanTextSlide) {
    outerRing = new THREE.Mesh(
      new THREE.TorusGeometry(5.1, 0.008, 10, 128),
      new THREE.MeshBasicMaterial({
        color: accentHex,
        transparent: true,
        opacity: 0.14,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    outerRing.position.z = -2.4;
    group.add(outerRing);
  }

  return {
    group,
    update: (t, progress) => {
      dust.mat.uniforms.uTime.value = t;
      dust.points.rotation.y = t * 0.05;
      dust.points.rotation.x = Math.sin(t * 0.24) * 0.055;
      if (outerRing) {
        outerRing.rotation.z = t * 0.07;
        outerRing.rotation.y = Math.sin(progress * Math.PI * 2) * 0.18;
      }
    },
  };
}

function buildMonolithMatrix(
  targetPos: THREE.Vector3,
  targetEuler: THREE.Euler,
  fullscreenBlend: number,
  camera: THREE.PerspectiveCamera,
  worldW: number,
  worldH: number,
): THREE.Matrix4 {
  const matTarget = new THREE.Matrix4().compose(
    targetPos,
    new THREE.Quaternion().setFromEuler(targetEuler),
    new THREE.Vector3(1, 1, 1),
  );
  if (fullscreenBlend <= 0.001) return matTarget;

  const dist = 4.2;
  const fullH = 2 * dist * Math.tan(THREE.MathUtils.degToRad(camera.fov * 0.5));
  const fullW = fullH * camera.aspect;
  const sx = fullW / worldW;
  const sy = fullH / worldH;

  const camForward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
  const fullPos = camera.position.clone().addScaledVector(camForward, dist);
  const fullQuat = camera.quaternion.clone();

  const curPos = new THREE.Vector3().lerpVectors(targetPos, fullPos, fullscreenBlend);
  const curQuat = new THREE.Quaternion().slerpQuaternions(
    new THREE.Quaternion().setFromEuler(targetEuler),
    fullQuat,
    fullscreenBlend,
  );
  const curScale = new THREE.Vector3(
    THREE.MathUtils.lerp(1, sx, fullscreenBlend),
    THREE.MathUtils.lerp(1, sy, fullscreenBlend),
    1,
  );
  return new THREE.Matrix4().compose(curPos, curQuat, curScale);
}

export const UniverseInside3DSlide: React.FC<{ slide: ResolvedSlide; dur: number }> = ({
  slide,
  dur,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  // Remotion --scale / Studio zoom: render WebGL at real pixel size (not soft 1x upscale)
  const remotionScale = useCurrentScale();
  const cfg = slide.universe3d as UniverseInside3DData;
  const sceneId = cfg.scene as Universe3DSceneId;
  const overlayMode: "cinema_dominant" | "spatial_3d" = cfg.overlay_mode ?? "spatial_3d";
  const isCinemaDominant = overlayMode === "cinema_dominant";
  const materialPreset = cfg.material_preset ?? "raw";
  const premiumMaterials = wantsPremiumLook(materialPreset);
  const premiumBloom = wantsBloom(materialPreset);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<StageState | null>(null);
  const cssWorldRef = useRef<HTMLDivElement | null>(null);
  const cssPerspectiveRef = useRef<HTMLDivElement | null>(null);
  const monolithARef = useRef<HTMLDivElement | null>(null);
  const monolithBRef = useRef<HTMLDivElement | null>(null);
  const floorDiscRef = useRef<HTMLDivElement | null>(null);
  const anchorRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const telemetryRef = useRef<HTMLDivElement | null>(null);

  const [loadError, setLoadError] = useState<Error | null>(null);
  const [anchorList, setAnchorList] = useState<
    { id: string; label: string; sublabel?: string; color: string }[]
  >([]);

  const timeSec = frame / Math.max(1, fps);
  const progress = Math.max(0, Math.min(1, frame / Math.max(1, dur - 1)));
  const isLinkFinale = sceneId === "u10_constellation_15" || sceneId === "u11_presenter_finale";

  const latestFrameRef = useRef({ timeSec, progress, width, height, isLinkFinale });
  latestFrameRef.current = { timeSec, progress, width, height, isLinkFinale };

  const shots = cfg.shots ?? [];
  const shotA = shots[0];
  const shotB = shots[1] ?? shots[0];
  const hasDistinctB = shots.length > 1;

  const MONO_W = 4.8;
  const MONO_H = 2.7;
  const FLOOR_SIZE = 9.4;
  const liveFloor = cfg.deck_floor === "cinema_live";
  const floorVideoSrc =
    cfg.deck_floor_video ??
    (sceneId === "u3_market_radar"
      ? "cinema/radar3d/radar_3d_06_integer_core.mp4"
      : shotA?.src);
  const floorClipFrames = Math.max(
    30,
    Math.round((cfg.deck_floor_clip_sec ?? 10.04) * fps),
  );

  const drawFrame = (stage: StageState) => {
    const { timeSec: t, progress: p, width: w, height: h, isLinkFinale: finaleMode } = latestFrameRef.current;

    if (stage.mode === "cinema_dominant") {
      // Gentle 3D camera breathing synced to the fullscreen HD video parallax
      const sway = finaleMode ? Math.max(0, 1 - p * 1.45) : 1.0;
      const camX = Math.sin(p * Math.PI * 2) * 0.42 * sway;
      const camY = Math.cos(p * Math.PI * 1.5) * 0.22 * sway;
      stage.camera.fov = 46;
      stage.camera.aspect = w / h;
      stage.camera.position.set(camX, camY, 5.8);
      stage.camera.lookAt(0, 0, 0);
      stage.camera.updateProjectionMatrix();
      stage.camera.updateMatrixWorld(true);

      stage.overlayUpdate?.(t, p);
      stage.scene.updateMatrixWorld(true);
      stage.composer.render();

      // Place up to 3 clean glassmorphism callout plaques strictly in safe peripheral margins
      const fadeIn = Math.max(0, Math.min(1, (p - 0.04) / 0.07));
      const fadeOut = Math.max(0, Math.min(1, (0.94 - p) / 0.08));
      const baseOp = finaleMode ? 0 : fadeIn * fadeOut;

      const slots: [number, number][] = [
        [w * 0.145, h * 0.25],
        [w * 0.855, h * 0.28],
        [w * 0.145, h * 0.64],
      ];
      let idx = 0;
      for (const [, el] of anchorRefs.current) {
        if (idx >= slots.length || baseOp <= 0.01) {
          el.style.opacity = "0";
        } else {
          const [sx, sy] = slots[idx];
          const px = sx - camX * 18;
          const py = sy + camY * 14 + Math.sin(t * 1.1 + idx * 1.6) * 4;
          el.style.opacity = (baseOp * 0.94).toFixed(3);
          el.style.transform = `translate3d(${px.toFixed(1)}px, ${py.toFixed(1)}px, 0) translate(-50%, -50%)`;
        }
        idx++;
      }

      if (telemetryRef.current) {
        telemetryRef.current.style.opacity = (fadeIn * fadeOut * 0.88).toFixed(3);
        telemetryRef.current.textContent = "DUP LABS · 3D DEPTH LAYER";
      }
      return;
    }

    // Standard `spatial_3d` mode (360° orbit inside full 3D presets + floating CSS3D video monoliths)
    const effectiveP = finaleMode ? Math.min(1, p * 1.12) : p;
    const pose = computeChapterCamera(sceneId, effectiveP, t);

    stage.camera.fov = pose.fov;
    stage.camera.aspect = w / h;
    stage.camera.position.copy(pose.position);
    stage.camera.lookAt(pose.target);
    stage.camera.updateProjectionMatrix();
    stage.camera.updateMatrixWorld(true);

    stage.chamber?.update(t, pose.spatialBlend);
    stage.chapter?.update(t, effectiveP, pose.spatialBlend);
    // Camera orbit (pose) + clockwise self-spin of Tripo emblems (independent).
    // Three.js +Y: negative yaw = clockwise when viewed from above.
    if (stage.chapter?.root) {
      stage.chapter.root.traverse((obj) => {
        const kind = obj.userData?.productEmblemMounted as string | undefined;
        if (!kind) return;
        if (kind === "tripo_card_emblem_v1" || kind === "capture_override_lab") {
          obj.rotation.y = -t * 0.42;
        } else if (kind === "tripo_card_emblem_satellite") {
          obj.rotation.y = -t * 0.28;
        }
      });
    }
    stage.shellUpdate?.(t);
    stage.scene.updateMatrixWorld(true);

    if (stage.skyMat) {
      // glass_deck (B): keep void pure black — never revive additive sky wash
      stage.skyMat.opacity = cfg.deck_floor === "glass_deck" ? 0 : 0.28 * pose.spatialBlend;
    }
    stage.composer.render();

    if (cssPerspectiveRef.current && cssWorldRef.current) {
      const { fovPx, cameraCss } = computeCameraCssTransform(stage.camera, w, h);
      cssPerspectiveRef.current.style.perspective = `${fovPx.toFixed(2)}px`;
      cssWorldRef.current.style.transform = cameraCss;

      const enterFull = Math.max(0, Math.min(1, 1 - (effectiveP - 0.02) / 0.12));
      const exitStart = finaleMode ? 0.76 : 0.86;
      const exitFull = Math.max(0, Math.min(1, (effectiveP - exitStart) / 0.11));

      // Side cinema plates only — CENTER hero is the real 3D GLB emblem in WebGL
      if (monolithARef.current) {
        const matA = buildMonolithMatrix(
          new THREE.Vector3(-5.4, 0.55, -5.8),
          new THREE.Euler(0, 0.55, 0),
          hasDistinctB ? enterFull : Math.max(enterFull, exitFull),
          stage.camera,
          MONO_W * 0.85,
          MONO_H * 0.85,
        );
        const { transform, fade } = computePlaneCssTransform(matA, stage.camera);
        const baseOp =
          0.92 *
          fade *
          (hasDistinctB
            ? enterFull > 0.01
              ? 1.0
              : 1 - exitFull * 0.9
            : Math.max(enterFull, exitFull, 0.9));
        monolithARef.current.style.transform = transform;
        monolithARef.current.style.opacity = baseOp.toFixed(3);
        monolithARef.current.style.borderRadius = "8px";
        monolithARef.current.style.borderColor = `${accentHex}66`;
      }

      // Living cinema floor disc (radar integer-core rings) — spins clockwise under Tripo hero
      if (floorDiscRef.current && liveFloor && floorVideoSrc) {
        const spinY = -t * 0.38;
        const matFloor = new THREE.Matrix4().compose(
          new THREE.Vector3(0, -1.42, 0),
          new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, spinY, 0, "XYZ")),
          new THREE.Vector3(1, 1, 1),
        );
        const { transform, fade } = computePlaneCssTransform(matFloor, stage.camera);
        floorDiscRef.current.style.transform = transform;
        floorDiscRef.current.style.opacity = (0.94 * fade * pose.spatialBlend).toFixed(3);
      }

      if (monolithBRef.current && hasDistinctB) {
        const matB = buildMonolithMatrix(
          new THREE.Vector3(5.4, 0.45, 5.6),
          new THREE.Euler(0, Math.PI + 0.55, 0),
          exitFull,
          stage.camera,
          MONO_W * 0.85,
          MONO_H * 0.85,
        );
        const { transform, fade } = computePlaneCssTransform(matB, stage.camera);
        const baseOp = 0.92 * fade * (exitFull > 0.01 ? Math.max(exitFull, 0.9) : 1 - enterFull * 0.95);
        monolithBRef.current.style.transform = transform;
        monolithBRef.current.style.opacity = baseOp.toFixed(3);
        monolithBRef.current.style.borderRadius = "8px";
        monolithBRef.current.style.borderColor = `${accentHex}66`;
      }
    }

    const worldTmp = new THREE.Vector3();
    const labelFade = Math.max(0, Math.min(1, (pose.spatialBlend - 0.18) / 0.35));
    const placed: { id: string; x: number; y: number; depth: number; scale: number; op: number }[] = [];
    for (const anchor of stage.chapter?.anchors ?? []) {
      anchor.obj.getWorldPosition(worldTmp);
      const proj = projectWorldPoint(worldTmp, stage.camera, w, h);
      const inSafeBand = proj.y > h * 0.1 && proj.y < h * 0.8 && proj.x > w * 0.07 && proj.x < w * 0.93;
      const op = proj.visible && inSafeBand ? labelFade * Math.min(1, 0.35 + proj.scale * 0.65) : 0;
      placed.push({ id: anchor.id, x: proj.x, y: proj.y, depth: proj.depth, scale: proj.scale, op });
    }
    const visiblePlaced = placed.filter((it) => it.op > 0.05).sort((a, b) => a.y - b.y);
    for (let pass = 0; pass < 4; pass++) {
      for (let i = 0; i < visiblePlaced.length; i++) {
        for (let j = i + 1; j < visiblePlaced.length; j++) {
          const a = visiblePlaced[i];
          const b = visiblePlaced[j];
          if (Math.abs(a.x - b.x) < 210) {
            const dy = b.y - a.y;
            const minGap = 52;
            if (dy < minGap) {
              const push = (minGap - dy) * 0.5;
              a.y = Math.max(h * 0.11, a.y - push);
              b.y = Math.min(h * 0.79, b.y + push);
            }
          }
        }
      }
    }
    for (const it of placed) {
      const el = anchorRefs.current.get(it.id);
      if (!el) continue;
      el.style.opacity = it.op.toFixed(3);
      el.style.transform = `translate3d(${it.x.toFixed(1)}px, ${it.y.toFixed(1)}px, 0) translate(-50%, -50%) scale(${it.scale.toFixed(3)})`;
    }

    if (telemetryRef.current) {
      telemetryRef.current.style.opacity = (pose.spatialBlend * 0.92).toFixed(3);
      telemetryRef.current.textContent = `CAM 360° · YAW ${String(Math.round(pose.yawDeg)).padStart(3, "0")}° · PITCH ${pose.pitchDeg >= 0 ? "+" : ""}${Math.round(pose.pitchDeg)}° · R ${pose.radius.toFixed(1)}m · INSIDE 3D`;
    }
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const handle = delayRender(`universe-inside-3d-${slide.id}`);
    let disposed = false;

    const pxScale = Math.max(1, remotionScale || 1);
    const rw = Math.max(1, Math.round(width * pxScale));
    const rh = Math.max(1, Math.round(height * pxScale));

    const renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(1);
    renderer.setSize(rw, rh, false);
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    // Max punch: vivid cinema panels + readable chrome
    renderer.toneMappingExposure = premiumMaterials
      ? CYBER_CRYSTAL_TUNING.toneMappingExposure
      : isCinemaDominant
        ? 1.18
        : 1.12;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 120);

    const renderTarget = new THREE.WebGLRenderTarget(rw, rh, {
      type: THREE.HalfFloatType,
      format: THREE.RGBAFormat,
      samples: 4,
    });
    const composer = new EffectComposer(renderer, renderTarget);
    composer.setSize(rw, rh);
    const renderPass = new RenderPass(scene, camera);
    renderPass.clearAlpha = 0;
    composer.addPass(renderPass);
    // cinema_dominant: soft bloom; spatial_3d: bloom only for cyber_crystal / neon_glass presets
    if (isCinemaDominant) {
      const bloomPass = new UnrealBloomPass(new THREE.Vector2(rw, rh), 0.22, 0.35, 0.88);
      composer.addPass(bloomPass);
    } else if (premiumBloom) {
      const bloomPass = new UnrealBloomPass(
        new THREE.Vector2(rw, rh),
        CYBER_CRYSTAL_TUNING.bloomStrength,
        CYBER_CRYSTAL_TUNING.bloomRadius,
        CYBER_CRYSTAL_TUNING.bloomThreshold,
      );
      composer.addPass(bloomPass);
    }
    composer.addPass(new OutputPass());

    // Build chapter metadata (anchors, accent, dust palette) without polluting `cinema_dominant` scene
    const chapter = buildChapterScene(sceneId);
    const selectedAnchors = isCinemaDominant ? chapter.anchors.slice(0, 3) : chapter.anchors;
    setAnchorList(
      selectedAnchors.map((a) => ({
        id: a.id,
        label: a.label,
        sublabel: a.sublabel,
        color: a.color,
      })),
    );

    if (isCinemaDominant) {
      const accentNum = parseInt(chapter.accentHex.replace("#", ""), 16) || 0x38bdf8;
      const overlay = buildCinemaDominantOverlay(accentNum, chapter.dustPalette, isLinkFinale);
      scene.add(overlay.group);

      const stage: StageState = {
        mode: "cinema_dominant",
        renderer,
        composer,
        scene,
        camera,
        pmrem: null,
        envTex: null,
        chapter: null,
        chamber: null,
        shellUpdate: null,
        overlayUpdate: overlay.update,
        skyMat: null,
        dispose: () => {
          renderTarget.dispose();
          composer.dispose();
          renderer.dispose();
        },
      };
      stageRef.current = stage;
      drawFrame(stage);
      continueRender(handle);

      return () => {
        disposed = true;
        stageRef.current?.dispose();
        stageRef.current = null;
      };
    }

    // Full `spatial_3d` mode — max clarity: near-zero fog, hot keys, bright panels
    scene.fog = new THREE.FogExp2(0x000000, 0.006);
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();

    scene.add(new THREE.AmbientLight(0x94a3b8, 0.28));
    const keyLight = new THREE.DirectionalLight(0xffffff, 3.6);
    keyLight.position.set(6.5, 9.0, 4.0);
    scene.add(keyLight);
    const backRim = new THREE.DirectionalLight(0x5eead4, 2.85);
    backRim.position.set(-6.0, 2.5, -8.0);
    scene.add(backRim);
    const sideRimCool = new THREE.DirectionalLight(0x93c5fd, 2.2);
    sideRimCool.position.set(8.0, 1.5, -2.5);
    scene.add(sideRimCool);
    const underFill = new THREE.PointLight(0x38bdf8, 1.15, 18);
    underFill.position.set(0, -4.0, 3.5);
    scene.add(underFill);
    const emblemKey = new THREE.PointLight(0xffffff, 1.45, 12);
    emblemKey.position.set(2.4, 3.2, 4.2);
    scene.add(emblemKey);

    scene.add(chapter.root);

    const galleryA = cfg.gallery_frames?.[0];
    const galleryB = cfg.gallery_frames?.[1];
    const heroEmblemId = SCENE_HERO_EMBLEM[sceneId];
    // Fail-closed: chapter hero needs the card/film emblem look texture
    const heroLookPath = heroEmblemId ? PRODUCT_EMBLEM_LOOK_PATHS[heroEmblemId] : undefined;
    const heroCardPath = heroEmblemId ? PRODUCT_EMBLEM_CARD_PATHS[heroEmblemId] : undefined;
    if (heroEmblemId && !heroLookPath && !heroCardPath && !galleryA) {
      throw new Error(
        `universe_inside_3d: missing emblem look for ${heroEmblemId} (emblem_crops / card / gallery)`,
      );
    }

    Promise.all([
      loadHdriEnvironment(STUDIO_HDRI_PATH),
      loadOptionalTexture(SKYBOX_PATH),
      loadOptionalTexture(galleryA),
      loadOptionalTexture(galleryB),
      loadOptionalTexture(heroLookPath),
      loadOptionalTexture(heroCardPath),
    ])
      .then(async ([hdrRaw, skyTex, galA, galB, lookTex, cardTex]) => {
        if (disposed) {
          hdrRaw.dispose();
          return;
        }
        // CENTER = card/film emblem pixels (same models as cards) — not Blender GLB tangles
        const mountedCount = await swapChapterEmblemsToGlb(chapter.root, {
          targetSize: 3.4,
          skin: { filmA: lookTex ?? galA, filmB: galB, card: cardTex },
          heroId: heroEmblemId,
          accentHex: parseInt(chapter.accentHex.replace("#", ""), 16) || 0x38bdf8,
        });
        if (mountedCount < 1) {
          throw new Error(`universe_inside_3d: no product emblem GLBs mounted for ${sceneId}`);
        }
        chapter.root.traverse((obj) => {
          if (!obj.userData?.productEmblemId) return;
          obj.visible = true;
        });
        if (premiumMaterials) {
          applyMaterialPreset(chapter.root, materialPreset);
          addPremiumStudioLights(scene, { cyber: materialPreset === "cyber_crystal" });
        }
        // Reflections: premium presets use CPU RoomEnvironment; else film/HDRI path
        const hdriEnv = pmrem.fromEquirectangular(hdrRaw).texture;
        hdrRaw.dispose();
        const roomEnv = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
        if (premiumMaterials) {
          scene.environment = roomEnv;
          (scene as THREE.Scene & { environmentIntensity?: number }).environmentIntensity =
            CYBER_CRYSTAL_TUNING.environmentIntensity;
          void hdriEnv;
        } else if (galA) {
          const filmEq = galA.clone();
          filmEq.mapping = THREE.EquirectangularReflectionMapping;
          filmEq.needsUpdate = true;
          const filmEnv = pmrem.fromEquirectangular(filmEq).texture;
          scene.environment = filmEnv;
          (scene as THREE.Scene & { environmentIntensity?: number }).environmentIntensity = 3.35;
          void hdriEnv;
          void roomEnv;
        } else {
          scene.environment = hdriEnv;
          (scene as THREE.Scene & { environmentIntensity?: number }).environmentIntensity = 3.05;
        }

        const accentNum = parseInt(chapter.accentHex.replace("#", ""), 16) || 0x38bdf8;
        const chamber = build360Chamber(
          skyTex,
          galA,
          galB,
          accentNum,
          chapter.skyTintHex,
          chapter.nebulaPalette,
          chapter.dustPalette,
        );
        // Photorealistic cinema stills as continuous surround around the 360° orbit
        reinforceChamberCinemaGallery(chamber.group, galA, galB, accentNum);

        // Dress skeleton + real GLB emblems with main-film / card volumetric cinema skins
        const shell = dressChapterWithCinemaShell(chapter.root, galA, galB, accentNum, cardTex);
        scene.add(shell.group);

        // Optional A/B deck floor preview (obsidian plinth | glass engineering deck)
        if (
          cfg.deck_floor === "obsidian_plinth" ||
          cfg.deck_floor === "glass_deck" ||
          cfg.deck_floor === "techno_circuit" ||
          cfg.deck_floor === "reactor_pit" ||
          cfg.deck_floor === "cinema_live"
        ) {
          applySpatialDeckFloor(scene, chapter.root, chamber.group, cfg.deck_floor, accentNum);
        }
        // Variant B: plain black void behind glass deck (no starfield wash)
        if (cfg.deck_floor === "glass_deck") {
          scene.background = new THREE.Color(0x000000);
        }

        let skyMat: THREE.MeshBasicMaterial | null = null;
        chamber.group.traverse((obj) => {
          if (obj instanceof THREE.Mesh && obj.renderOrder === -20 && obj.material instanceof THREE.MeshBasicMaterial) {
            skyMat = obj.material;
          }
        });

        scene.add(chamber.group);
        const stage: StageState = {
          mode: "spatial_3d",
          renderer,
          composer,
          scene,
          camera,
          pmrem,
          envTex: hdriEnv,
          chapter,
          chamber,
          shellUpdate: shell.update,
          overlayUpdate: null,
          skyMat,
          dispose: () => {
            skyTex?.dispose();
            galA?.dispose();
            galB?.dispose();
            cardTex?.dispose();
            hdriEnv.dispose();
            roomEnv.dispose();
            pmrem.dispose();
            renderTarget.dispose();
            composer.dispose();
            renderer.dispose();
          },
        };
        stageRef.current = stage;
        drawFrame(stage);
        continueRender(handle);
      })
      .catch((err) => {
        renderTarget.dispose();
        composer.dispose();
        pmrem.dispose();
        renderer.dispose();
        setLoadError(err instanceof Error ? err : new Error(String(err)));
        continueRender(handle);
      });

    return () => {
      disposed = true;
      stageRef.current?.dispose();
      stageRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slide.id, sceneId, width, height, overlayMode, remotionScale, materialPreset, premiumMaterials, premiumBloom]);

  useLayoutEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    drawFrame(stage);
  });

  if (loadError) throw loadError;

  const accentHex = useMemo(() => {
    switch (sceneId) {
      case "u2_presenter_studio":
      case "u11_presenter_finale":
        return "#fbbf24";
      case "u3_market_radar":
        return "#10b981";
      case "u4_trust_plane":
        return "#a855f7";
      case "u5_dup_lab":
        return "#00f5d4";
      case "u6_policy_gate":
        return "#f43f5e";
      case "u7_experimental_lab":
        return "#818cf8";
      case "u8_evidence_graph":
        return "#f59e0b";
      default:
        return "#38e8ff";
    }
  }, [sceneId]);

  const badgeOpacity = interpolate(frame, [0, 18, Math.max(24, dur - 20), Math.max(25, dur)], [0, 0.94, 0.94, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const clipFramesA = Math.max(30, Math.round((shotA?.clip_duration_sec ?? 12) * fps));
  const clipFramesB = Math.max(30, Math.round((shotB?.clip_duration_sec ?? 12) * fps));

  // Fullscreen cinema-dominant crossfade + gentle 3D camera parallax (zero black edge bleed)
  const crossfadeB = hasDistinctB
    ? interpolate(progress, [0.47, 0.54], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 0;
  const parallaxWeight = isLinkFinale
    ? interpolate(progress, [0.0, 0.65], [0.45, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 1.0;
  const rotY = Math.sin(progress * Math.PI * 2) * 1.75 * parallaxWeight;
  const rotX = Math.cos(progress * Math.PI * 1.5) * 0.85 * parallaxWeight;
  const zoomScale = isLinkFinale
    ? interpolate(progress, [0, 0.65, 1], [1.035, 1.0, 1.0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 1.055 + Math.sin(progress * Math.PI) * 0.035;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at 50% 45%, #0c1733 0%, #050a18 58%, #02040a 100%)`,
        overflow: "hidden",
      }}
    >
      {/* LAYER 1: Live 1080p Photorealistic Original Cinema Clips */}
      {isCinemaDominant ? (
        <AbsoluteFill style={{ perspective: "1400px", overflow: "hidden", pointerEvents: "none" }}>
          <AbsoluteFill
            style={{
              transform: `rotateY(${rotY.toFixed(3)}deg) rotateX(${rotX.toFixed(3)}deg) scale(${zoomScale.toFixed(4)})`,
              transformStyle: "preserve-3d",
            }}
          >
            {shotA && (
              <AbsoluteFill style={{ opacity: hasDistinctB ? 1 - crossfadeB : 1 }}>
                <Loop durationInFrames={clipFramesA}>
                  <OffthreadVideo
                    src={staticFile(shotA.src)}
                    muted
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </Loop>
              </AbsoluteFill>
            )}
            {hasDistinctB && shotB && crossfadeB > 0.002 && (
              <AbsoluteFill style={{ opacity: crossfadeB }}>
                <Loop durationInFrames={clipFramesB}>
                  <OffthreadVideo
                    src={staticFile(shotB.src)}
                    muted
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </Loop>
              </AbsoluteFill>
            )}
          </AbsoluteFill>
        </AbsoluteFill>
      ) : (
        <div
          ref={cssPerspectiveRef}
          style={{
            position: "absolute",
            inset: 0,
            overflow: "hidden",
            transformStyle: "preserve-3d",
            pointerEvents: "none",
          }}
        >
          <div
            ref={cssWorldRef}
            style={{
              position: "absolute",
              inset: 0,
              transformStyle: "preserve-3d",
            }}
          >
            {shotA && (
              <div
                ref={monolithARef}
                style={{
                  position: "absolute",
                  left: "50%",
                  top: "50%",
                  width: `${MONO_W * CSS3D_SCALE}px`,
                  height: `${MONO_H * CSS3D_SCALE}px`,
                  borderRadius: 10,
                  overflow: "hidden",
                  border: `2px solid ${accentHex}aa`,
                  boxShadow: `0 0 36px ${accentHex}55, inset 0 0 18px ${accentHex}33`,
                  backgroundColor: "#020612",
                }}
              >
                <Loop durationInFrames={clipFramesA}>
                  <OffthreadVideo
                    src={staticFile(shotA.src)}
                    muted
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </Loop>
              </div>
            )}

            {hasDistinctB && shotB && (
              <div
                ref={monolithBRef}
                style={{
                  position: "absolute",
                  left: "50%",
                  top: "50%",
                  width: `${MONO_W * CSS3D_SCALE}px`,
                  height: `${MONO_H * CSS3D_SCALE}px`,
                  borderRadius: 10,
                  overflow: "hidden",
                  border: `2px solid ${accentHex}aa`,
                  boxShadow: `0 0 36px ${accentHex}55, inset 0 0 18px ${accentHex}33`,
                  backgroundColor: "#020612",
                }}
              >
                <Loop durationInFrames={clipFramesB}>
                  <OffthreadVideo
                    src={staticFile(shotB.src)}
                    muted
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </Loop>
              </div>
            )}

            {liveFloor && floorVideoSrc && (
              <div
                ref={floorDiscRef}
                style={{
                  position: "absolute",
                  left: "50%",
                  top: "50%",
                  width: `${FLOOR_SIZE * CSS3D_SCALE}px`,
                  height: `${FLOOR_SIZE * CSS3D_SCALE}px`,
                  borderRadius: "50%",
                  overflow: "hidden",
                  border: `2px solid ${accentHex}55`,
                  boxShadow: `0 0 48px ${accentHex}33`,
                  backgroundColor: "#02060e",
                }}
              >
                <Loop durationInFrames={floorClipFrames}>
                  <OffthreadVideo
                    src={staticFile(floorVideoSrc)}
                    muted
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </Loop>
              </div>
            )}
          </div>
        </div>
      )}

      {/* LAYER 2: Transparent Hardware WebGL2 3D Overlay (Star Dust + Volumetric Rays + Optical Depth) */}
      <canvas
        ref={canvasRef}
        width={Math.max(1, Math.round(width * Math.max(1, remotionScale || 1)))}
        height={Math.max(1, Math.round(height * Math.max(1, remotionScale || 1)))}
        style={{
          position: "absolute",
          inset: 0,
          width: "100%",
          height: "100%",
          pointerEvents: "none",
        }}
      />

      {/* Subtle top/bottom vignette for caption readability without dimming center cinema imagery */}
      <AbsoluteFill
        style={{
          background: isCinemaDominant
            ? "linear-gradient(180deg, rgba(2,6,18,0.44) 0%, rgba(2,6,18,0.0) 16%, rgba(2,6,18,0.0) 76%, rgba(2,6,18,0.70) 100%)"
            : "linear-gradient(180deg, rgba(2,6,18,0.42) 0%, rgba(2,6,18,0.0) 18%, rgba(2,6,18,0.0) 72%, rgba(2,6,18,0.72) 100%)",
          pointerEvents: "none",
        }}
      />

      {/* LAYER 3: Strict Glassmorphism Callout Plaques */}
      <AbsoluteFill style={{ pointerEvents: "none" }}>
        {anchorList.map((a) => (
          <div
            key={a.id}
            ref={(el) => {
              if (el) anchorRefs.current.set(a.id, el);
              else anchorRefs.current.delete(a.id);
            }}
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              opacity: 0,
              willChange: "transform, opacity",
              display: "flex",
              alignItems: "center",
              gap: 10,
              padding: "7px 14px 7px 11px",
              borderRadius: 8,
              background: "linear-gradient(180deg, rgba(10, 16, 30, 0.66) 0%, rgba(4, 8, 18, 0.76) 100%)",
              border: "1px solid rgba(226, 232, 240, 0.16)",
              boxShadow: `0 12px 32px rgba(0, 0, 0, 0.62), inset 0 1px 0 rgba(255, 255, 255, 0.14)`,
              backdropFilter: "blur(14px) saturate(140%)",
              whiteSpace: "nowrap",
            }}
          >
            <div
              style={{
                width: 2.5,
                height: a.sublabel ? 24 : 14,
                borderRadius: 2,
                backgroundColor: a.color,
                boxShadow: `0 0 8px ${a.color}aa`,
                flexShrink: 0,
              }}
            />
            <div style={{ display: "flex", flexDirection: "column", lineHeight: 1.18 }}>
              <span
                style={{
                  fontFamily: FONT_SANS,
                  fontSize: 13,
                  fontWeight: 700,
                  letterSpacing: 0.55,
                  color: "#f8fafc",
                }}
              >
                {a.label}
              </span>
              {a.sublabel && (
                <span
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 10,
                    fontWeight: 600,
                    letterSpacing: 0.95,
                    color: "rgba(203, 213, 225, 0.82)",
                    marginTop: 1,
                  }}
                >
                  {a.sublabel}
                </span>
              )}
            </div>
          </div>
        ))}
      </AbsoluteFill>

      {/* Top-Left Glassmorphism Chapter Plaque + Top-Right Indicator */}
      {cfg.badge && (
        <div
          style={{
            position: "absolute",
            top: 24,
            left: 32,
            opacity: badgeOpacity,
            padding: "8px 16px",
            borderRadius: 8,
            background: "linear-gradient(180deg, rgba(10, 16, 30, 0.72) 0%, rgba(4, 8, 18, 0.80) 100%)",
            border: "1px solid rgba(226, 232, 240, 0.16)",
            borderLeft: `2px solid ${accentHex}`,
            color: "#f1f5f9",
            fontFamily: FONT_MONO,
            fontSize: 12.5,
            fontWeight: 600,
            letterSpacing: 1.4,
            backdropFilter: "blur(14px) saturate(140%)",
            boxShadow: "0 10px 28px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.12)",
          }}
        >
          {cfg.badge}
        </div>
      )}

      <div
        ref={telemetryRef}
        style={{
          position: "absolute",
          top: 24,
          right: 32,
          opacity: 0,
          padding: "8px 15px",
          borderRadius: 8,
          background: "linear-gradient(180deg, rgba(10, 16, 30, 0.68) 0%, rgba(4, 8, 18, 0.76) 100%)",
          border: "1px solid rgba(226, 232, 240, 0.14)",
          borderRight: `2px solid ${accentHex}`,
          color: "rgba(226, 232, 240, 0.9)",
          fontFamily: FONT_MONO,
          fontSize: 12,
          fontWeight: 600,
          letterSpacing: 1.2,
          backdropFilter: "blur(14px) saturate(140%)",
          boxShadow: "0 10px 28px rgba(0, 0, 0, 0.52), inset 0 1px 0 rgba(255, 255, 255, 0.10)",
        }}
      />
    </AbsoluteFill>
  );
};
