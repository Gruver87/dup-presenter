import React, { useEffect, useLayoutEffect, useRef } from "react";
import {
  AbsoluteFill,
  Img,
  continueRender,
  delayRender,
  interpolate,
  random,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { FONT_MONO, FONT_SANS } from "./fonts";
import type { ResolvedSlide, SiliconInsideData } from "./types";
import type { ThemePalette } from "./themes";

type Props = {
  slide: ResolvedSlide;
  dur: number;
  theme: ThemePalette;
  isPortrait: boolean;
};

type Stage = {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  root: THREE.Group;
  board: THREE.Object3D;
  electron: THREE.Mesh;
  trail: THREE.Points;
  path: THREE.CatmullRomCurve3;
  chips: THREE.Object3D[];
  laserHead: THREE.Group;
  laserBeam: THREE.Mesh;
  strikes: THREE.Points;
  dispose: () => void;
};

type WrapPlate = { file: string; at?: number; label?: string };

/** Replace-mode wrap: one base plate + one incoming plate (never stack all layers). */
function wrapReplaceState(progress: number, layers: WrapPlate[]) {
  if (!layers.length) {
    return { base: null as WrapPlate | null, incoming: null as WrapPlate | null, reveal: 0, activeIdx: 0 };
  }
  let idx = 0;
  for (let i = 0; i < layers.length; i++) {
    if (progress >= (layers[i].at ?? i / Math.max(1, layers.length))) idx = i;
  }
  const last = layers.length - 1;
  if (idx >= last) {
    return { base: layers[last], incoming: null, reveal: 1, activeIdx: last };
  }
  const from = layers[idx];
  const to = layers[idx + 1];
  const a0 = from.at ?? idx / layers.length;
  const a1 = to.at ?? (idx + 1) / layers.length;
  const reveal = Math.min(1, Math.max(0, (progress - a0) / Math.max(0.001, a1 - a0)));
  return { base: from, incoming: to, reveal, activeIdx: reveal >= 0.999 ? idx + 1 : idx };
}

const DEFAULT_MODEL = "cinema/silicon_inside/motherboard.glb";

const DEFAULT_WRAP = [
  { file: "cinema/silicon_inside/layers/L0_skeleton.png", at: 0.0, label: "SKELETON" },
  { file: "cinema/silicon_inside/layers/L1_pcb.png", at: 0.18, label: "PCB" },
  { file: "cinema/silicon_inside/layers/L2_metal.png", at: 0.36, label: "METAL" },
  { file: "cinema/silicon_inside/layers/L3_chips.png", at: 0.55, label: "CHIPS" },
  { file: "cinema/silicon_inside/layers/L4_beauty.png", at: 0.74, label: "BEAUTY" },
];

function resolveSilicon(data: SiliconInsideData | undefined): SiliconInsideData {
  if (data) {
    return {
      ...data,
      wrap_layers: data.wrap_layers?.length ? data.wrap_layers : DEFAULT_WRAP,
      wrap_mask: data.wrap_mask || "cinema/silicon_inside/textures/laser_burn_mask.jpg",
    };
  }
  return {
    stage_label: "PIPELINE",
    chip_focus: "CHIP_REMOTION",
    hud_title: "LAYER WRAP · FREE FAB",
    model: DEFAULT_MODEL,
    plate: "cinema/silicon_inside/hero_trace.png",
    ticker_lines: ["idea → json → doctor → tts → remotion → qa → mp4"],
    wrap_layers: DEFAULT_WRAP,
    wrap_mask: "cinema/silicon_inside/textures/laser_burn_mask.jpg",
  };
}


function loadGltf(url: string): Promise<THREE.Group> {
  return new Promise((resolve, reject) => {
    new GLTFLoader().load(
      url,
      (gltf) => resolve(gltf.scene),
      undefined,
      () => reject(new Error(`silicon_inside_3d: failed to load ${url}`))
    );
  });
}

function buildFallbackBoard(): THREE.Group {
  const g = new THREE.Group();
  const pcb = new THREE.Mesh(
    new THREE.BoxGeometry(13, 0.16, 8.4),
    new THREE.MeshStandardMaterial({ color: 0x0b1a12, metalness: 0.15, roughness: 0.55 })
  );
  g.add(pcb);
  const chipSpecs = [
    { name: "CHIP_BOOT", x: -4.2, z: 2.0, c: 0x5ac8fa },
    { name: "CHIP_IDEA", x: -2.0, z: 2.2, c: 0xffa500 },
    { name: "CHIP_JSON", x: 0.3, z: 2.0, c: 0xc8a24a },
    { name: "CHIP_DOCTOR", x: 2.5, z: 1.6, c: 0xe8e1c8 },
    { name: "CHIP_TTS", x: -3.5, z: -0.2, c: 0x5ac8fa },
    { name: "CHIP_REMOTION", x: 0.0, z: -0.4, c: 0xffa500 },
    { name: "CHIP_QA", x: 3.2, z: -0.2, c: 0x1f6b3a },
    { name: "CHIP_MP4", x: 4.6, z: -2.0, c: 0xc8a24a },
  ];
  for (const s of chipSpecs) {
    const m = new THREE.Mesh(
      new THREE.BoxGeometry(1.6, 0.45, 1.2),
      new THREE.MeshStandardMaterial({
        color: s.c,
        emissive: s.c,
        emissiveIntensity: 0.35,
        metalness: 0.7,
        roughness: 0.25,
      })
    );
    m.position.set(s.x, 0.35, s.z);
    m.name = s.name;
    g.add(m);
  }
  // copper traces as tubes
  const pts = chipSpecs.map((s) => new THREE.Vector3(s.x, 0.12, s.z));
  const curve = new THREE.CatmullRomCurve3(pts);
  const tube = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 120, 0.035, 8, false),
    new THREE.MeshBasicMaterial({
      color: 0xff8c1a,
      transparent: true,
      opacity: 0.8,
      blending: THREE.AdditiveBlending,
    })
  );
  g.add(tube);
  return g;
}

function createStage(
  canvas: HTMLCanvasElement,
  width: number,
  height: number,
  board: THREE.Object3D
): Stage {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    preserveDrawingBuffer: true,
    powerPreference: "high-performance",
  });
  renderer.setPixelRatio(Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2));
  renderer.setSize(width, height, false);
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;

  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x020805, 0.035);
  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 80);

  const root = new THREE.Group();
  scene.add(root);
  root.add(board);

  // Normalize board
  const box = new THREE.Box3().setFromObject(board);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  board.position.sub(center);
  const longest = Math.max(size.x, size.y, size.z) || 1;
  root.scale.setScalar(10 / longest);

  scene.add(new THREE.AmbientLight(0x99bbdd, 0.65));
  const key = new THREE.DirectionalLight(0xffe0b0, 2.1);
  key.position.set(4, 8, 3);
  scene.add(key);
  const fill = new THREE.PointLight(0x5ac8fa, 2.6, 40);
  fill.position.set(-5, 4, -2);
  scene.add(fill);
  const rim = new THREE.PointLight(0xff8c1a, 2.2, 35);
  rim.position.set(5, 2, 4);
  scene.add(rim);
  const laserLight = new THREE.PointLight(0xff6400, 3.5, 18);
  laserLight.position.set(0, 3, 0);
  scene.add(laserLight);

  // Boost mesh physical response if textures present
  board.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (!mesh.isMesh) return;
    const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const m of mats) {
      const sm = m as THREE.MeshStandardMaterial;
      if (!sm) continue;
      if ("envMapIntensity" in sm) sm.envMapIntensity = 1.35;
      if ("metalness" in sm && sm.map) sm.metalness = Math.min(1, (sm.metalness ?? 0.2) + 0.05);
      sm.needsUpdate = true;
    }
  });

  const chips: THREE.Object3D[] = [];
  board.traverse((o) => {
    if (/^CHIP_[A-Z0-9]+$/.test(o.name)) chips.push(o);
  });

  // Path through chip positions (or fallback ellipse)
  let pathPts: THREE.Vector3[] = [];
  if (chips.length >= 3) {
    pathPts = chips.map((c) => c.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0, 0.4, 0)));
  } else {
    pathPts = [
      new THREE.Vector3(-4, 0.6, 2),
      new THREE.Vector3(-1.5, 0.7, 1.5),
      new THREE.Vector3(1, 0.8, 0.5),
      new THREE.Vector3(2.5, 0.7, -0.5),
      new THREE.Vector3(4, 0.6, -1.5),
    ];
  }
  const path = new THREE.CatmullRomCurve3(pathPts, false, "catmullrom", 0.35);

  const electron = new THREE.Mesh(
    new THREE.SphereGeometry(0.18, 24, 24),
    new THREE.MeshStandardMaterial({
      color: 0xffe08a,
      emissive: 0xffa500,
      emissiveIntensity: 2.2,
      metalness: 0.4,
      roughness: 0.2,
    })
  );
  root.add(electron);

  const trailN = 80;
  const trailPos = new Float32Array(trailN * 3);
  const trailGeo = new THREE.BufferGeometry();
  trailGeo.setAttribute("position", new THREE.BufferAttribute(trailPos, 3));
  const trail = new THREE.Points(
    trailGeo,
    new THREE.PointsMaterial({
      color: 0x5ac8fa,
      size: 0.08,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  root.add(trail);

  // Dust
  const dustN = 900;
  const dustPos = new Float32Array(dustN * 3);
  for (let i = 0; i < dustN; i++) {
    // Remotion-deterministic dust (frame-stable); not Math.random.
    dustPos[i * 3] = (random(`silicon-dust-x-${i}`) - 0.5) * 16;
    dustPos[i * 3 + 1] = random(`silicon-dust-y-${i}`) * 4;
    dustPos[i * 3 + 2] = (random(`silicon-dust-z-${i}`) - 0.5) * 12;
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPos, 3));
  root.add(
    new THREE.Points(
      dustGeo,
      new THREE.PointsMaterial({
        color: 0x8fd3ff,
        size: 0.03,
        transparent: true,
        opacity: 0.45,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    )
  );

  // Laser gantry + beam + point-strike field
  const laserHead = new THREE.Group();
  const gantry = new THREE.Mesh(
    new THREE.BoxGeometry(0.45, 0.2, 0.45),
    new THREE.MeshStandardMaterial({
      color: 0xff6400,
      emissive: 0xff3b00,
      emissiveIntensity: 2.2,
      metalness: 0.9,
      roughness: 0.2,
    })
  );
  const nozzle = new THREE.Mesh(
    new THREE.CylinderGeometry(0.06, 0.1, 0.35, 16),
    new THREE.MeshStandardMaterial({
      color: 0xffd080,
      emissive: 0xff6400,
      emissiveIntensity: 1.6,
      metalness: 0.85,
      roughness: 0.18,
    })
  );
  nozzle.position.y = -0.28;
  laserHead.add(gantry);
  laserHead.add(nozzle);
  laserHead.position.set(0, 2.8, 0);
  root.add(laserHead);

  const laserBeam = new THREE.Mesh(
    new THREE.CylinderGeometry(0.02, 0.045, 2.2, 12),
    new THREE.MeshBasicMaterial({
      color: 0xff6a00,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  laserBeam.position.y = -1.35;
  laserHead.add(laserBeam);

  const strikeN = 220;
  const strikePos = new Float32Array(strikeN * 3);
  const strikeGeo = new THREE.BufferGeometry();
  strikeGeo.setAttribute("position", new THREE.BufferAttribute(strikePos, 3));
  const strikes = new THREE.Points(
    strikeGeo,
    new THREE.PointsMaterial({
      color: 0xffe08a,
      size: 0.09,
      transparent: true,
      opacity: 0.95,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      sizeAttenuation: true,
    })
  );
  root.add(strikes);

  return {
    renderer,
    scene,
    camera,
    root,
    board,
    electron,
    trail,
    path,
    chips,
    laserHead,
    laserBeam,
    strikes,
    dispose: () => {
      renderer.dispose();
      scene.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (mesh.geometry) mesh.geometry.dispose();
        const mat = mesh.material as THREE.Material | THREE.Material[];
        if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
        else if (mat) mat.dispose();
      });
    },
  };
}

function drawStage(stage: Stage, frame: number, fps: number, data: SiliconInsideData, progress: number): void {
  const t = frame / fps;
  const u = Math.min(0.999, Math.max(0, progress));
  // Wrap mode: hide textured board — beauty comes from Blender plates (no double image).
  // Keep only electron / laser / strikes as live HUD over the stills.
  const wrapOn = Boolean(data.wrap_layers && data.wrap_layers.length > 0);
  stage.board.visible = !wrapOn;
  const pos = stage.path.getPointAt(u);
  const look = stage.path.getPointAt(Math.min(0.999, u + 0.02));
  stage.electron.position.copy(pos);
  stage.electron.scale.setScalar(1 + 0.15 * Math.sin(t * 8));

  const trailPos = stage.trail.geometry.getAttribute("position") as THREE.BufferAttribute;
  for (let i = 0; i < trailPos.count; i++) {
    const tu = Math.max(0, u - i * 0.008);
    const p = stage.path.getPointAt(tu);
    trailPos.setXYZ(i, p.x, p.y, p.z);
  }
  trailPos.needsUpdate = true;

  // Laser head tracks focus / electron — point strikes like photolithography
  const focus = (data.chip_focus || "").toUpperCase();
  let target = pos.clone();
  for (const c of stage.chips) {
    const hot = focus && c.name.toUpperCase().includes(focus.replace("CHIP_", ""));
    const mat = (c as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined;
    if (mat && "emissiveIntensity" in mat) {
      mat.emissiveIntensity = hot ? 1.6 + 0.5 * Math.sin(t * 7) : 0.2;
    }
    if (hot) {
      target = c.getWorldPosition(new THREE.Vector3());
      target.y += 0.35;
      c.scale.setScalar(1.1 + 0.04 * Math.sin(t * 5));
    } else {
      c.scale.setScalar(1);
    }
  }

  const lx = target.x + Math.sin(t * 9.5) * 0.55;
  const lz = target.z + Math.cos(t * 8.2) * 0.45;
  stage.laserHead.position.set(lx, target.y + 2.15, lz);
  stage.laserBeam.scale.set(1, 1 + 0.08 * Math.sin(t * 40), 1);
  (stage.laserBeam.material as THREE.MeshBasicMaterial).opacity = 0.55 + 0.35 * Math.abs(Math.sin(t * 28));

  const strikeAttr = stage.strikes.geometry.getAttribute("position") as THREE.BufferAttribute;
  for (let i = 0; i < strikeAttr.count; i++) {
    // Spiral / raster point strikes under the laser
    const a = t * 14 + i * 0.37;
    const rad = (i % 24) * 0.045 + (frame % 7) * 0.01;
    const sx = lx + Math.cos(a) * rad;
    const sz = lz + Math.sin(a * 1.1) * rad;
    const sy = target.y + 0.02 + ((i * 13 + frame) % 5) * 0.01;
    // Only illuminate recent strikes
    const age = (i + frame) % strikeAttr.count;
    if (age < 40) strikeAttr.setXYZ(i, sx, sy, sz);
    else strikeAttr.setXYZ(i, sx, sy - 4, sz);
  }
  strikeAttr.needsUpdate = true;

  const mode = data.camera_mode || "fly";
  if (mode === "macro") {
    stage.camera.position.set(target.x + 1.4, target.y + 1.8, target.z + 2.4);
    stage.camera.lookAt(target);
  } else if (mode === "top") {
    stage.camera.position.set(0, 11, 0.01);
    stage.camera.lookAt(0, 0, 0);
  } else if (mode === "orbit") {
    stage.camera.position.set(Math.sin(t * 0.35) * 9, 4.5, Math.cos(t * 0.35) * 9);
    stage.camera.lookAt(0, 0.2, 0);
  } else {
    const back = stage.path.getPointAt(Math.max(0, u - 0.08));
    stage.camera.position.set(back.x + Math.sin(t * 0.4) * 0.4, back.y + 2.5, back.z + 3.3);
    stage.camera.lookAt(look.x, look.y + 0.25, look.z);
  }

  stage.root.rotation.y = mode === "orbit" ? t * 0.12 : Math.sin(t * 0.15) * 0.06;
  stage.renderer.render(stage.scene, stage.camera);
}

export const SiliconInside3DSlide: React.FC<Props> = ({ slide, dur, theme, isPortrait }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const data = resolveSilicon(slide.silicon);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<Stage | null>(null);
  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 90 } });
  const progress = interpolate(frame, [0, Math.max(1, dur - 6)], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const handle = delayRender(`silicon-inside-${slide.id}`);
    let disposed = false;
    const modelPath = staticFile(data.model || DEFAULT_MODEL);
    loadGltf(modelPath)
      .catch(() => buildFallbackBoard())
      .then((board) => {
        if (disposed) return;
        const stage = createStage(canvas, width, height, board);
        stageRef.current = stage;
        drawStage(stage, frame, fps, data, progress);
        continueRender(handle);
      })
      .catch((err) => {
        continueRender(handle);
        throw err;
      });
    return () => {
      disposed = true;
      stageRef.current?.dispose();
      stageRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slide.id, width, height, data.model]);

  useLayoutEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    drawStage(stage, frame, fps, data, progress);
  });

  const ticker = (data.ticker_lines || []).join("   ·   ") || "SILICON PIPELINE";
  const tickerX = interpolate((frame * 2.6) % (width + 1000), [0, width + 1000], [width, -1000]);
  const pad = isPortrait ? 16 : 28;
  const etchPct = Math.min(100, Math.round(progress * 100));
  const strikePulse = 0.35 + 0.65 * Math.abs(Math.sin(frame * 0.45));
  const wrapLayers = data.wrap_layers || DEFAULT_WRAP;
  const wrapMask = data.wrap_mask || "cinema/silicon_inside/textures/laser_burn_mask.jpg";
  const wrapOn = wrapLayers.length > 0;
  const wrap = wrapReplaceState(progress, wrapLayers);
  const activeLayerIdx = wrap.activeIdx;
  const activeLabel = wrapLayers[activeLayerIdx]?.label || `L${activeLayerIdx}`;

  // Motion-Brush style: slow reticle (low intensity — Runway pro tip)
  const reticleX = interpolate((frame * 3.2) % (width - 200), [0, width - 200], [120, width - 120]);
  const reticleY = interpolate(Math.sin(frame * 0.045), [-1, 1], [height * 0.32, height * 0.58]);
  // Director knobs (skeleton_cinema_director → deck.silicon)
  const soft = Math.min(1, Math.max(0.15, data.mask_softness ?? 0.45));
  const dollyAmt = Math.min(1, Math.max(0, data.dolly_strength ?? 0.7));
  // Soft lithography reveal — grows with ease (mask_softness)
  const maskSize = interpolate(wrap.reveal, [0, 0.35, 1], [12 * soft, 55 * soft, 120 + 90 * soft], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  // ONE camera move: slow dolly-in (Runway/Kling — never stack orbit+pan+zoom)
  const dolly = interpolate(progress, [0, 1], [1.0, 1.0 + 0.14 * dollyAmt], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const truckX = interpolate(progress, [0, 1], [0, -width * 0.022 * dollyAmt], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const hudFade = interpolate(enter, [0, 1], [0, 0.88]);
  const grainFile = "cinema/silicon_inside/textures/film_grain.png";
  const focusGlow = 0.25 + 0.2 * Math.abs(Math.sin(frame * 0.08));
  // Fake anamorphic streak tied to reticle (cinema lens language)
  const streakOp = interpolate(wrap.reveal, [0, 0.4, 1], [0.05, 0.35, 0.12]);
  const grade = data.cinema_grade || "teal_orange";
  const neonMode = data.neon_mode || "off";
  const neonOn = neonMode !== "off";
  const glow = Math.min(1, Math.max(0, data.glow_strength ?? (neonOn ? 0.78 : 0)));
  const glassOn = Boolean(data.glass_stack ?? neonOn);
  const neonPulse = 0.85 + 0.15 * Math.abs(Math.sin(frame * 0.07));
  const gradeBg =
    grade === "warm_fab"
      ? "linear-gradient(125deg, rgba(40,20,10,0.2) 0%, transparent 40%, rgba(255,140,40,0.14) 100%)"
      : grade === "neutral"
        ? "linear-gradient(125deg, rgba(20,20,24,0.12) 0%, transparent 50%, rgba(20,20,24,0.1) 100%)"
        : grade === "neon_cyan"
          ? "linear-gradient(145deg, rgba(0,30,60,0.45) 0%, transparent 42%, rgba(0,180,255,0.18) 100%)"
          : grade === "neon_purple"
            ? "linear-gradient(145deg, rgba(30,0,50,0.42) 0%, transparent 40%, rgba(200,60,255,0.16) 100%)"
            : "linear-gradient(125deg, rgba(20,60,80,0.22) 0%, transparent 40%, rgba(255,120,40,0.1) 100%)";
  const plateFilter = neonOn
    ? activeLayerIdx >= 3
      ? "saturate(1.35) contrast(1.18) brightness(0.88) hue-rotate(-8deg)"
      : "saturate(1.2) contrast(1.12) brightness(0.9)"
    : activeLayerIdx === 0
      ? "contrast(1.12) saturate(0.85) brightness(0.95)"
      : activeLayerIdx >= 3
        ? "saturate(1.14) contrast(1.08) brightness(1.02)"
        : "saturate(1.05) contrast(1.04)";

  return (
    <AbsoluteFill style={{ background: neonOn ? "#01040c" : "#020805", fontFamily: FONT_SANS, overflow: "hidden" }}>
      {/* Beauty wrap: ONE base + ONE masked incoming (Motion Brush / replace) */}
      {wrapOn && wrap.base ? (
        <AbsoluteFill style={{ zIndex: 1, overflow: "hidden" }}>
          <div
            style={{
              position: "absolute",
              inset: "-6%",
              width: "112%",
              height: "112%",
              transform: `translateX(${truckX}px) scale(${dolly})`,
              transformOrigin: "50% 45%",
            }}
          >
            <Img
              src={staticFile(wrap.base.file)}
              style={{
                position: "absolute",
                inset: 0,
                width: "100%",
                height: "100%",
                objectFit: "cover",
                filter: plateFilter,
              }}
            />
            {wrap.incoming ? (
              <AbsoluteFill
                style={{
                  zIndex: 2,
                  WebkitMaskImage: `radial-gradient(circle at ${((reticleX / width) * 100).toFixed(2)}% ${((reticleY / height) * 100).toFixed(2)}%, #000 ${maskSize * 0.1}%, transparent ${maskSize}%), url(${staticFile(wrapMask)})`,
                  maskImage: `radial-gradient(circle at ${((reticleX / width) * 100).toFixed(2)}% ${((reticleY / height) * 100).toFixed(2)}%, #000 ${maskSize * 0.1}%, transparent ${maskSize}%), url(${staticFile(wrapMask)})`,
                  WebkitMaskSize: "100% 100%, 125% 125%",
                  maskSize: "100% 100%, 125% 125%",
                  WebkitMaskPosition: "center, center",
                  maskPosition: "center, center",
                  WebkitMaskComposite: "source-in",
                  maskComposite: "intersect",
                  WebkitMaskRepeat: "no-repeat",
                  maskRepeat: "no-repeat",
                  opacity: interpolate(wrap.reveal, [0, 0.12, 1], [0, 1, 1]),
                }}
              >
                <Img
                  src={staticFile(wrap.incoming.file)}
                  style={{
                    position: "absolute",
                    inset: 0,
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    filter: neonOn ? "saturate(1.3) contrast(1.1) brightness(0.92)" : "saturate(1.12) contrast(1.06)",
                  }}
                />
              </AbsoluteFill>
            ) : null}

            {/* Stock neon: emissive traces baked from Blender edge (screen) */}
            {neonOn && (neonMode === "cyan" || neonMode === "dual") ? (
              <Img
                src={staticFile("cinema/silicon_inside/overlays/neon_traces_cyan.png")}
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  opacity: glow * 0.92 * neonPulse,
                  mixBlendMode: "screen",
                  pointerEvents: "none",
                  zIndex: 3,
                }}
              />
            ) : null}
            {neonOn && (neonMode === "magenta" || neonMode === "dual") ? (
              <Img
                src={staticFile("cinema/silicon_inside/overlays/neon_traces_magenta.png")}
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  opacity: glow * (neonMode === "dual" ? 0.55 : 0.9) * neonPulse,
                  mixBlendMode: "screen",
                  pointerEvents: "none",
                  zIndex: 3,
                }}
              />
            ) : null}
            {glassOn ? (
              <Img
                src={staticFile("cinema/silicon_inside/overlays/glass_stack.png")}
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  opacity: glow * 0.55,
                  mixBlendMode: "screen",
                  pointerEvents: "none",
                  zIndex: 4,
                  transform: `translateX(${Math.sin(frame * 0.02) * 8}px)`,
                }}
              />
            ) : null}
            {neonOn ? (
              <Img
                src={staticFile("cinema/silicon_inside/overlays/data_nodes.png")}
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  opacity: glow * 0.7 * neonPulse,
                  mixBlendMode: "screen",
                  pointerEvents: "none",
                  zIndex: 5,
                }}
              />
            ) : null}
          </div>
        </AbsoluteFill>
      ) : null}

      {/* Live laser / electron only — low intensity over plates (no double PCB) */}
      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        style={{
          position: "absolute",
          inset: 0,
          width: "100%",
          height: "100%",
          opacity: wrapOn ? (neonOn ? 0.35 : 0.55) : 1,
          zIndex: 6,
          pointerEvents: "none",
          mixBlendMode: wrapOn ? "screen" : "normal",
        }}
      />

      {/* Cinema grade from LLM director (+ neon_cyan / neon_purple stock looks) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          zIndex: 7,
          pointerEvents: "none",
          background: gradeBg,
          mixBlendMode: neonOn ? "color-dodge" : "soft-light",
          opacity: neonOn ? 0.55 : 1,
        }}
      />

      {/* Edge DOF feel — soft radial blur via layered vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          zIndex: 8,
          pointerEvents: "none",
          background: neonOn
            ? `radial-gradient(ellipse at 50% 45%, transparent 22%, rgba(0,10,30,${0.2 + focusGlow * 0.2}) 58%, rgba(0,0,0,0.88) 100%)`
            : `radial-gradient(ellipse at 50% 45%, transparent 28%, rgba(2,8,5,${0.15 + focusGlow * 0.15}) 62%, rgba(0,0,0,0.78) 100%)`,
        }}
      />

      {/* Chromatic fringe (stronger in neon stock look) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          zIndex: 9,
          pointerEvents: "none",
          boxShadow: neonOn
            ? "inset 0 0 90px rgba(0,200,255,0.22), inset 0 0 140px rgba(200,40,255,0.12)"
            : "inset 0 0 80px rgba(0,180,255,0.08), inset 0 0 120px rgba(255,80,0,0.06)",
          mixBlendMode: "screen",
          opacity: neonOn ? 0.85 : 0.65,
        }}
      />

      {/* Anamorphic horizontal streak through focus point */}
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: reticleY,
          height: neonOn ? 3 : 2,
          transform: "translateY(-50%)",
          background: neonOn
            ? `linear-gradient(90deg, transparent 5%, rgba(80,220,255,${streakOp + 0.15}) 45%, rgba(220,80,255,${streakOp}) 55%, transparent 95%)`
            : `linear-gradient(90deg, transparent 5%, rgba(255,160,60,${streakOp}) 45%, rgba(120,200,255,${streakOp * 0.8}) 55%, transparent 95%)`,
          boxShadow: neonOn
            ? `0 0 ${22 + focusGlow * 40}px rgba(40,200,255,${0.35 + streakOp})`
            : `0 0 ${18 + focusGlow * 30}px rgba(255,140,40,${0.25 + streakOp})`,
          zIndex: 10,
          pointerEvents: "none",
          opacity: 0.85,
        }}
      />

      {/* Film grain */}
      <Img
        src={staticFile(grainFile)}
        style={{
          position: "absolute",
          inset: 0,
          width: "100%",
          height: "100%",
          objectFit: "cover",
          opacity: neonOn ? 0.18 : 0.28,
          zIndex: 11,
          pointerEvents: "none",
          mixBlendMode: "overlay",
        }}
      />

      {/* Plate only when NOT wrapping (avoids third ghost image) */}
      {!wrapOn && data.plate ? (
        <Img
          src={staticFile(data.plate)}
          style={{
            position: "absolute",
            inset: 0,
            width: "100%",
            height: "100%",
            objectFit: "cover",
            opacity: 0.1,
            filter: "saturate(1.15) contrast(1.08)",
            zIndex: 1,
            mixBlendMode: "screen",
          }}
        />
      ) : null}

      <div
        style={{
          position: "absolute",
          inset: 0,
          background: "radial-gradient(ellipse at center, transparent 32%, rgba(0,0,0,0.72) 100%)",
          pointerEvents: "none",
          zIndex: 10,
        }}
      />

      {/* HTML laser fab HUD */}
      <div
        style={{
          position: "absolute",
          top: pad,
          left: pad,
          right: pad,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          opacity: hudFade,
          zIndex: 12,
        }}
      >
        <div>
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 12,
              letterSpacing: 2,
              color: "#ff8c1a",
              fontWeight: 800,
              marginBottom: 8,
              textShadow: "0 0 12px rgba(255,100,0,0.6)",
            }}
          >
            CINEMA WRAP {activeLayerIdx + 1}/{wrapLayers.length} · {activeLabel} · {data.chip_focus || "CORE"}
          </div>
          <div
            style={{
              fontSize: isPortrait ? 28 : 42,
              fontWeight: 900,
              color: "#f8fafc",
              textShadow: "0 0 28px rgba(255,120,40,0.45)",
              maxWidth: isPortrait ? "100%" : "58%",
              lineHeight: 1.08,
            }}
          >
            {slide.title}
          </div>
          {slide.subtitle ? (
            <div style={{ marginTop: 8, fontFamily: FONT_MONO, fontSize: 13, color: "#c8a24a" }}>{slide.subtitle}</div>
          ) : null}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-end" }}>
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 12,
              color: "#e8e1c8",
              border: "1px solid rgba(200,162,74,0.5)",
              padding: "8px 12px",
              borderRadius: 8,
              background: "rgba(11,26,18,0.8)",
            }}
          >
            STAGE {data.stage_label}
          </div>
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 11,
              color: "#04140c",
              background: `linear-gradient(90deg,#ff6a00 ${etchPct}%, rgba(255,255,255,0.15) ${etchPct}%)`,
              padding: "8px 12px",
              borderRadius: 8,
              minWidth: 180,
              fontWeight: 800,
              boxShadow: `0 0 ${12 + strikePulse * 20}px rgba(255,100,0,0.55)`,
            }}
          >
            DOLLY+BRUSH {etchPct}% · OFFLINE
          </div>
          {/* Layer stack legend */}
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 10,
              color: "#cbd5e1",
              background: "rgba(0,0,0,0.45)",
              border: "1px solid rgba(255,255,255,0.1)",
              borderRadius: 8,
              padding: "8px 10px",
              minWidth: 160,
              opacity: 0.88,
            }}
          >
            {wrapLayers.map((l, i) => (
              <div key={l.file} style={{ color: i <= activeLayerIdx ? "#ffb86b" : "#64748b", marginBottom: 2 }}>
                {i <= activeLayerIdx ? "●" : "○"} L{i} {l.label || l.file.split("/").pop()}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Laser reticle HTML */}
      <div
        style={{
          position: "absolute",
          left: reticleX,
          top: reticleY,
          width: 72,
          height: 72,
          transform: "translate(-50%, -50%)",
          border: `1px solid rgba(255,140,40,${0.45 + strikePulse * 0.4})`,
          borderRadius: 4,
          boxShadow: `0 0 ${10 + strikePulse * 30}px rgba(255,80,0,0.55), inset 0 0 12px rgba(255,160,40,0.25)`,
          zIndex: 13,
          pointerEvents: "none",
        }}
      >
        <div style={{ position: "absolute", left: "50%", top: 0, bottom: 0, width: 1, background: "rgba(255,180,60,0.7)" }} />
        <div style={{ position: "absolute", top: "50%", left: 0, right: 0, height: 1, background: "rgba(255,180,60,0.7)" }} />
        <div
          style={{
            position: "absolute",
            left: "50%",
            top: "50%",
            width: 8,
            height: 8,
            transform: "translate(-50%, -50%)",
            borderRadius: "50%",
            background: `rgba(255,120,0,${strikePulse})`,
            boxShadow: "0 0 16px #ff6400",
          }}
        />
      </div>

      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          opacity: 0.1,
          backgroundImage:
            "repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(255,200,120,0.08) 3px)",
          zIndex: 11,
        }}
      />

      <div
        style={{
          position: "absolute",
          bottom: 54,
          left: pad,
          right: pad,
          display: "flex",
          justifyContent: "space-between",
          fontFamily: FONT_MONO,
          fontSize: 11,
          color: theme.muted,
          zIndex: 12,
        }}
      >
        <span>RUNWAY/KLING OFFLINE · DOLLY · u={progress.toFixed(2)} · r={wrap.reveal.toFixed(2)}</span>
        <span>CLEARCOAT · MIST · CYCLES L4 · GRAIN</span>
      </div>

      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: 0,
          height: 44,
          background: "linear-gradient(90deg,#1f6b3a,#ff8c1a 35%,#5ac8fa 70%,#1f6b3a)",
          color: "#04140c",
          overflow: "hidden",
          zIndex: 14,
          display: "flex",
          alignItems: "center",
        }}
      >
        <div
          style={{
            whiteSpace: "nowrap",
            fontFamily: FONT_MONO,
            fontWeight: 800,
            fontSize: 13,
            transform: `translateX(${tickerX}px)`,
          }}
        >
          {ticker}   ·   LAYER WRAP FREE FAB · NO RUNWAY · {activeLabel} · {ticker}
        </div>
      </div>
    </AbsoluteFill>
  );
};
