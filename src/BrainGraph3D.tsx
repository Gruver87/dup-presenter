import React, { useEffect, useLayoutEffect, useRef } from "react";
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import * as THREE from "three";
import { FONT_MONO, FONT_SANS } from "./fonts";
import type { BrainGraphData, BrainGraphNode, ResolvedSlide } from "./types";
import type { ThemePalette } from "./themes";
import { useDeck } from "./composition/deckContext";

type Props = {
  slide: ResolvedSlide;
  dur: number;
  theme: ThemePalette;
  isPortrait: boolean;
};

type Pt = { x: number; y: number };

type Stage = {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  root: THREE.Group;
  hub: THREE.Group;
  beams: THREE.Group;
  sparks: THREE.Points;
  particles: THREE.Points;
  aurora: THREE.Mesh[];
  nodeAnchors: Map<string, THREE.Object3D>;
  textures: THREE.Texture[];
  dispose: () => void;
};

const TEX = {
  gold: "cinema/world3026/textures/liquid_gold.jpg",
  sapphire: "cinema/world3026/textures/sapphire_circuit.jpg",
  prism: "cinema/world3026/textures/iridescent_prism.jpg",
  ruby: "cinema/world3026/textures/ruby_magma.jpg",
} as const;

function hexToThree(hex: string): THREE.Color {
  try {
    return new THREE.Color(hex);
  } catch {
    return new THREE.Color("#22d3ee");
  }
}

function seededRand(seed0: number): () => number {
  let seed = seed0 >>> 0;
  return () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

function resolveGraph(data: BrainGraphData | undefined, theme: ThemePalette): BrainGraphData {
  if (data?.nodes?.length) return data;
  return {
    hub_label: "PIPELINE",
    hub_sub: "DUP Presenter",
    desk_title: "BRAIN 3D",
    company_count_label: "8 NODES",
    nodes: [
      { id: "hub", label: "PIPELINE", short: "CORE", color: "#FFA500", x: 0.42, y: 0.48, z: 0.55, role: "hub" },
      { id: "json", label: "JSON DECK", short: "DECK", color: theme.accent1, x: 0.14, y: 0.28, z: 0.2, role: "cluster" },
      { id: "doctor", label: "DECK DOCTOR", short: "DOC", color: theme.accent2, x: 0.18, y: 0.62, z: 0.25, role: "cluster" },
      { id: "tts", label: "OFFLINE TTS", short: "TTS", color: theme.accent3, x: 0.68, y: 0.22, z: 0.3, role: "cluster" },
      { id: "render", label: "REMOTION 3D", short: "3D", color: theme.accent4, x: 0.78, y: 0.48, z: 0.35, role: "cluster" },
      { id: "qa", label: "MEDIA QA", short: "QA", color: "#34d399", x: 0.72, y: 0.74, z: 0.28, role: "cluster" },
    ],
    edges: [
      { from: "json", to: "hub" },
      { from: "doctor", to: "hub" },
      { from: "hub", to: "tts" },
      { from: "hub", to: "render" },
      { from: "hub", to: "qa" },
    ],
    ticker_lines: ["JSON → MP4 · offline neural desk"],
  };
}

/** Map normalized deck coords → Three.js world. */
function nodeWorld(n: BrainGraphNode, portrait: boolean): THREE.Vector3 {
  const spanX = portrait ? 5.2 : 8.4;
  const spanY = portrait ? 6.2 : 4.6;
  const x = (n.x - 0.5) * spanX;
  const y = (0.55 - n.y) * spanY;
  const z = ((n.z ?? 0.3) - 0.35) * 3.6;
  return new THREE.Vector3(x, y, z);
}

function makeGlowSprite(color: THREE.Color, size: number): THREE.Sprite {
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext("2d");
  if (ctx) {
    const g = ctx.createRadialGradient(64, 64, 4, 64, 64, 62);
    g.addColorStop(0, `rgba(${Math.round(color.r * 255)},${Math.round(color.g * 255)},${Math.round(color.b * 255)},0.95)`);
    g.addColorStop(0.35, `rgba(${Math.round(color.r * 255)},${Math.round(color.g * 255)},${Math.round(color.b * 255)},0.35)`);
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
  }
  const tex = new THREE.CanvasTexture(c);
  const mat = new THREE.SpriteMaterial({
    map: tex,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const spr = new THREE.Sprite(mat);
  spr.scale.set(size, size, 1);
  return spr;
}

function buildCurve(a: THREE.Vector3, b: THREE.Vector3, bend: number): THREE.QuadraticBezierCurve3 {
  const mid = a.clone().add(b).multiplyScalar(0.5);
  const side = new THREE.Vector3().subVectors(b, a).cross(new THREE.Vector3(0, 1, 0)).normalize();
  if (side.lengthSq() < 1e-6) side.set(1, 0, 0);
  mid.add(side.multiplyScalar(bend));
  mid.y += Math.abs(bend) * 0.22;
  return new THREE.QuadraticBezierCurve3(a, mid, b);
}

function loadTexture(path: string): Promise<THREE.Texture> {
  return new Promise((resolve, reject) => {
    const loader = new THREE.TextureLoader();
    loader.load(
      staticFile(path),
      (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
        resolve(tex);
      },
      undefined,
      () => reject(new Error(`brain_graph_3d: failed texture ${path}`))
    );
  });
}

function createStage(
  canvas: HTMLCanvasElement,
  width: number,
  height: number,
  data: BrainGraphData,
  portrait: boolean,
  textures: Record<keyof typeof TEX, THREE.Texture>
): Stage {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    preserveDrawingBuffer: true,
    powerPreference: "high-performance",
  });
  const dpr = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2);
  renderer.setPixelRatio(dpr);
  renderer.setSize(width, height, false);
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.18;

  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x02040a, 0.028);

  const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 80);
  camera.position.set(0, 1.2, 10.5);

  const root = new THREE.Group();
  scene.add(root);

  // Floor ring / desk plate
  const floorGeo = new THREE.RingGeometry(1.2, 6.8, 96);
  const floorMat = new THREE.MeshStandardMaterial({
    map: textures.sapphire,
    color: 0x0a1220,
    metalness: 0.85,
    roughness: 0.35,
    transparent: true,
    opacity: 0.55,
    side: THREE.DoubleSide,
  });
  const floor = new THREE.Mesh(floorGeo, floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -2.35;
  root.add(floor);

  const grid = new THREE.GridHelper(14, 28, 0x22d3ee, 0x111827);
  grid.position.y = -2.34;
  (grid.material as THREE.Material).transparent = true;
  (grid.material as THREE.Material).opacity = 0.22;
  root.add(grid);

  scene.add(new THREE.AmbientLight(0x6688aa, 0.55));
  const key = new THREE.PointLight(0xffa500, 2.4, 28, 2);
  key.position.set(0, 2.2, 2);
  scene.add(key);
  const fill = new THREE.PointLight(0x22d3ee, 1.6, 24, 2);
  fill.position.set(-4, 1.5, -2);
  scene.add(fill);
  const rim = new THREE.PointLight(0xe879f9, 1.3, 22, 2);
  rim.position.set(4, 0.8, -3);
  scene.add(rim);

  const nodeAnchors = new Map<string, THREE.Object3D>();
  const hubGroup = new THREE.Group();
  root.add(hubGroup);

  const hubNode = data.nodes.find((n) => n.role === "hub" || n.id === "hub") ?? data.nodes[0];
  hubGroup.position.copy(nodeWorld(hubNode, portrait));

  // Hub core
  const hubMat = new THREE.MeshPhysicalMaterial({
    map: textures.gold,
    color: hexToThree(data.hub_color ?? hubNode.color ?? "#FFA500"),
    emissive: hexToThree(hubNode.color ?? "#FFA500"),
    emissiveIntensity: 0.85,
    metalness: 0.7,
    roughness: 0.18,
    clearcoat: 1,
    clearcoatRoughness: 0.12,
  });
  const hubSphere = new THREE.Mesh(new THREE.SphereGeometry(0.55, 48, 48), hubMat);
  hubGroup.add(hubSphere);
  hubGroup.add(makeGlowSprite(hexToThree(hubNode.color ?? "#FFA500"), 3.4));

  // Corona rings
  for (let i = 0; i < 3; i++) {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.85 + i * 0.28, 0.025, 12, 96),
      new THREE.MeshBasicMaterial({
        color: i === 1 ? 0x22d3ee : i === 2 ? 0xe879f9 : 0xffa500,
        transparent: true,
        opacity: 0.55,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    ring.rotation.x = Math.PI / 2 + i * 0.35;
    ring.rotation.y = i * 0.7;
    hubGroup.add(ring);
  }
  nodeAnchors.set(hubNode.id, hubGroup);

  // Cluster nodes as glass crystals
  for (const n of data.nodes) {
    if (n.role === "hub" || n.id === hubNode.id) continue;
    const g = new THREE.Group();
    g.position.copy(nodeWorld(n, portrait));
    const col = hexToThree(n.color);
    const mat = new THREE.MeshPhysicalMaterial({
      map: textures.prism,
      color: col,
      emissive: col,
      emissiveIntensity: 0.35,
      metalness: 0.55,
      roughness: 0.22,
      transmission: 0.35,
      thickness: 0.6,
      transparent: true,
      opacity: 0.92,
    });
    const crystal = new THREE.Mesh(new THREE.IcosahedronGeometry(0.28, 1), mat);
    g.add(crystal);
    g.add(makeGlowSprite(col, 1.6));
    // orbiting micro-nodes
    const shell = new THREE.Group();
    for (let i = 0; i < 6; i++) {
      const m = new THREE.Mesh(
        new THREE.SphereGeometry(0.035, 10, 10),
        new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.85 })
      );
      const ang = (i / 6) * Math.PI * 2;
      m.position.set(Math.cos(ang) * 0.55, Math.sin(ang * 1.3) * 0.2, Math.sin(ang) * 0.55);
      shell.add(m);
    }
    g.add(shell);
    root.add(g);
    nodeAnchors.set(n.id, g);
  }

  // Beams as tubes
  const beams = new THREE.Group();
  root.add(beams);
  const palette = data.beam_palette?.length
    ? data.beam_palette
    : ["#00FFFF", "#FF00FF", "#FFA500", "#FFD700", "#FF4500"];
  data.edges.forEach((e, idx) => {
    const aObj = nodeAnchors.get(e.from);
    const bObj = nodeAnchors.get(e.to);
    if (!aObj || !bObj) return;
    const bend = (idx % 2 === 0 ? 1 : -1) * (0.9 + (idx % 3) * 0.45);
    const curve = buildCurve(aObj.position.clone(), bObj.position.clone(), bend);
    const tube = new THREE.Mesh(
      new THREE.TubeGeometry(curve, 64, 0.018 + (idx % 3) * 0.006, 10, false),
      new THREE.MeshBasicMaterial({
        color: hexToThree(e.color ?? palette[idx % palette.length]),
        transparent: true,
        opacity: 0.55,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    tube.userData.curve = curve;
    tube.userData.color = e.color ?? palette[idx % palette.length];
    beams.add(tube);
  });

  // Traveling spark particles along beams
  const sparkCount = Math.max(24, data.edges.length * 8);
  const sparkPos = new Float32Array(sparkCount * 3);
  const sparkCol = new Float32Array(sparkCount * 3);
  const sparkGeo = new THREE.BufferGeometry();
  sparkGeo.setAttribute("position", new THREE.BufferAttribute(sparkPos, 3));
  sparkGeo.setAttribute("color", new THREE.BufferAttribute(sparkCol, 3));
  const sparks = new THREE.Points(
    sparkGeo,
    new THREE.PointsMaterial({
      size: 0.12,
      vertexColors: true,
      transparent: true,
      opacity: 0.95,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      sizeAttenuation: true,
    })
  );
  sparks.userData.meta = data.edges.map((_, idx) => idx);
  root.add(sparks);

  // Nebula particle field
  const pCount = Math.min(4000, Math.max(800, data.particle_count ?? 2400));
  const pPos = new Float32Array(pCount * 3);
  const pCol = new Float32Array(pCount * 3);
  const rand = seededRand(0x51cf130b);
  const cols = palette.map((h) => hexToThree(h));
  for (let i = 0; i < pCount; i++) {
    const r = 2.5 + rand() * 9;
    const th = rand() * Math.PI * 2;
    const ph = (rand() - 0.5) * Math.PI * 0.85;
    pPos[i * 3] = r * Math.cos(th) * Math.cos(ph);
    pPos[i * 3 + 1] = r * Math.sin(ph) * 0.7;
    pPos[i * 3 + 2] = r * Math.sin(th) * Math.cos(ph);
    const c = cols[i % cols.length];
    pCol[i * 3] = c.r;
    pCol[i * 3 + 1] = c.g;
    pCol[i * 3 + 2] = c.b;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
  pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
  const particles = new THREE.Points(
    pGeo,
    new THREE.PointsMaterial({
      size: 0.035,
      vertexColors: true,
      transparent: true,
      opacity: 0.75,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  );
  root.add(particles);

  // Aurora ribbons
  const aurora: THREE.Mesh[] = [];
  const auroraColors = [0x22d3ee, 0xe879f9, 0xffa500, 0xa3e635];
  for (let i = 0; i < 4; i++) {
    const curve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(-7, -1 + i * 0.4, -4 - i),
      new THREE.Vector3(-2, 1.5 + Math.sin(i) * 0.8, -5 - i * 0.3),
      new THREE.Vector3(2, 0.6 + i * 0.25, -4.5),
      new THREE.Vector3(7, 1.2 - i * 0.2, -3.5 - i * 0.2),
    ]);
    const mesh = new THREE.Mesh(
      new THREE.TubeGeometry(curve, 80, 0.04 + i * 0.015, 8, false),
      new THREE.MeshBasicMaterial({
        color: auroraColors[i],
        transparent: true,
        opacity: 0.28 * (data.aurora_intensity ?? 0.8),
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    root.add(mesh);
    aurora.push(mesh);
  }

  // Soft backdrop plate with ruby magma (deep volumetric feel)
  const bg = new THREE.Mesh(
    new THREE.SphereGeometry(28, 48, 32),
    new THREE.MeshBasicMaterial({
      map: textures.ruby,
      side: THREE.BackSide,
      transparent: true,
      opacity: 0.22,
    })
  );
  scene.add(bg);

  return {
    renderer,
    scene,
    camera,
    root,
    hub: hubGroup,
    beams,
    sparks,
    particles,
    aurora,
    nodeAnchors,
    textures: Object.values(textures),
    dispose: () => {
      renderer.dispose();
      scene.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (mesh.geometry) mesh.geometry.dispose();
        const mat = mesh.material;
        if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
        else if (mat) (mat as THREE.Material).dispose();
      });
      Object.values(textures).forEach((t) => t.dispose());
    },
  };
}

function drawStage(
  stage: Stage,
  frame: number,
  fps: number,
  data: BrainGraphData,
  focusId: string | undefined
): void {
  const t = frame / fps;
  const orbit = (data.camera_orbit_deg_per_sec ?? 12.5) * (Math.PI / 180);
  const radius = data.camera_radius ?? 10.5;
  const ang = t * orbit;
  stage.camera.position.set(Math.sin(ang) * radius, 1.15 + Math.sin(t * 0.7) * 0.35, Math.cos(ang) * radius);
  stage.camera.lookAt(0, 0.2, 0);

  stage.hub.rotation.y = t * 0.9;
  stage.hub.rotation.x = Math.sin(t * 1.2) * 0.15;
  const pulse = 1 + 0.06 * Math.sin(t * 4.2);
  stage.hub.scale.setScalar(pulse);

  stage.particles.rotation.y = t * 0.08;
  stage.particles.rotation.x = Math.sin(t * 0.2) * 0.05;

  stage.nodeAnchors.forEach((obj, id) => {
    if (id === "hub") return;
    obj.rotation.y = t * 0.6;
    const shell = obj.children.find((c) => c.type === "Group");
    if (shell) shell.rotation.y = -t * 1.4;
    const focused = id === focusId;
    obj.scale.setScalar(focused ? 1.25 + 0.08 * Math.sin(t * 5) : 1);
  });

  stage.aurora.forEach((m, i) => {
    m.rotation.z = Math.sin(t * 0.4 + i) * 0.08;
    m.position.y = Math.sin(t * 0.9 + i * 0.7) * 0.15;
  });

  // Sparks along tubes
  const tubes = stage.beams.children as THREE.Mesh[];
  const pos = stage.sparks.geometry.getAttribute("position") as THREE.BufferAttribute;
  const col = stage.sparks.geometry.getAttribute("color") as THREE.BufferAttribute;
  const sparkCount = pos.count;
  for (let i = 0; i < sparkCount; i++) {
    if (!tubes.length) break;
    const tube = tubes[i % tubes.length];
    const curve = tube.userData.curve as THREE.QuadraticBezierCurve3;
    const u = (t * 0.35 + i * 0.07) % 1;
    const p = curve.getPoint(u);
    pos.setXYZ(i, p.x, p.y, p.z);
    const c = hexToThree(String(tube.userData.color ?? "#ffffff"));
    col.setXYZ(i, c.r, c.g, c.b);
  }
  pos.needsUpdate = true;
  col.needsUpdate = true;

  stage.renderer.render(stage.scene, stage.camera);
}

function projectAnchor(
  stage: Stage,
  id: string,
  width: number,
  height: number
): Pt | null {
  const obj = stage.nodeAnchors.get(id);
  if (!obj) return null;
  const v = obj.getWorldPosition(new THREE.Vector3());
  v.project(stage.camera);
  return {
    x: (v.x * 0.5 + 0.5) * width,
    y: (-v.y * 0.5 + 0.5) * height,
  };
}

export const BrainGraph3DSlide: React.FC<Props> = ({ slide, dur, theme, isPortrait }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const { IS_PORTRAIT } = useDeck();
  const portrait = isPortrait || IS_PORTRAIT;
  const data = resolveGraph(slide.brain, theme);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<Stage | null>(null);
  const labelsRef = useRef<Record<string, Pt>>({});

  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 80 } });
  const focusId = data.focus_id;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const handle = delayRender(`brain-graph-3d-${slide.id}`);
    let disposed = false;
    Promise.all([
      loadTexture(TEX.gold),
      loadTexture(TEX.sapphire),
      loadTexture(TEX.prism),
      loadTexture(TEX.ruby),
    ])
      .then(([gold, sapphire, prism, ruby]) => {
        if (disposed) return;
        const stage = createStage(
          canvas,
          width,
          height,
          data,
          portrait,
          { gold, sapphire, prism, ruby }
        );
        stageRef.current = stage;
        drawStage(stage, frame, fps, data, focusId);
        const labs: Record<string, Pt> = {};
        for (const n of data.nodes) {
          const p = projectAnchor(stage, n.id, width, height);
          if (p) labs[n.id] = p;
        }
        labelsRef.current = labs;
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
  }, [slide.id, width, height, portrait]);

  useLayoutEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    drawStage(stage, frame, fps, data, focusId);
    const labs: Record<string, Pt> = {};
    for (const n of data.nodes) {
      const p = projectAnchor(stage, n.id, width, height);
      if (p) labs[n.id] = p;
    }
    labelsRef.current = labs;
  });

  const labels = labelsRef.current;
  const ticker = data.ticker_lines.length ? data.ticker_lines : ["pipeline live"];
  const tickerText = ticker.join("   ·   ");
  const tickerX = interpolate((frame * 2.8) % (width + 1100), [0, width + 1100], [width, -1100]);
  const padTop = portrait ? 70 : 54;
  const padSide = portrait ? 16 : 26;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(ellipse at 40% 45%, ${theme.glow1} 0%, ${theme.bg} 50%, #000 100%)`,
        overflow: "hidden",
        fontFamily: FONT_SANS,
      }}
    >
      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
      />

      {/* Vignette + scanlines */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          background:
            "radial-gradient(ellipse at center, transparent 40%, rgba(0,0,0,0.55) 100%)",
          mixBlendMode: "multiply",
          zIndex: 2,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          opacity: 0.08,
          backgroundImage:
            "repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(255,255,255,0.04) 3px)",
          zIndex: 3,
        }}
      />

      {/* Desk chrome */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: padTop,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: `0 ${padSide}px`,
          background: "linear-gradient(180deg, rgba(0,0,0,0.9) 0%, rgba(0,0,0,0.2) 100%)",
          borderBottom: `1px solid ${theme.cardBorder}`,
          zIndex: 5,
          opacity: interpolate(enter, [0, 1], [0, 1]),
        }}
      >
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <span
            style={{
              fontFamily: FONT_MONO,
              fontSize: portrait ? 11 : 13,
              fontWeight: 800,
              letterSpacing: 1.6,
              color: "#fbbf24",
              padding: "6px 12px",
              borderRadius: 8,
              border: "1px solid rgba(251,191,36,0.7)",
              background: "rgba(251,191,36,0.12)",
              boxShadow: "0 0 18px rgba(251,191,36,0.35)",
            }}
          >
            {data.desk_title ?? "BRAIN 3D"}
          </span>
          <span style={{ fontFamily: FONT_MONO, fontSize: 11, color: theme.muted }}>HEAT MAP</span>
          <span style={{ fontFamily: FONT_MONO, fontSize: 12, color: theme.text, fontWeight: 700 }}>
            {data.company_count_label ?? `${data.nodes.length} NODES`}
          </span>
        </div>
        <div style={{ fontFamily: FONT_MONO, fontSize: 12, color: theme.muted }}>
          {slide.subtitle ?? "neural desk · offline"}
        </div>
      </div>

      {/* Title */}
      <div
        style={{
          position: "absolute",
          top: padTop + 12,
          left: padSide,
          right: padSide,
          zIndex: 6,
          opacity: interpolate(enter, [0, 1], [0, 1]),
          transform: `translateY(${interpolate(enter, [0, 1], [16, 0])}px)`,
        }}
      >
        <div
          style={{
            fontSize: portrait ? 28 : 44,
            fontWeight: 900,
            color: theme.text,
            letterSpacing: -0.7,
            textShadow: "0 0 32px rgba(251,191,36,0.45), 0 0 64px rgba(34,211,238,0.25)",
            maxWidth: portrait ? "100%" : "56%",
            lineHeight: 1.08,
          }}
        >
          {slide.title}
        </div>
        {slide.tag ? (
          <div
            style={{
              marginTop: 8,
              fontFamily: FONT_MONO,
              fontSize: 12,
              fontWeight: 800,
              letterSpacing: 2,
              color: theme.accent2,
            }}
          >
            {slide.tag}
          </div>
        ) : null}
      </div>

      {/* Projected node labels */}
      {data.nodes.map((n) => {
        const p = labels[n.id];
        if (!p) return null;
        const isHub = n.role === "hub" || n.id === "hub";
        const focused = n.id === focusId;
        if (isHub) {
          return (
            <div
              key={n.id}
              style={{
                position: "absolute",
                left: p.x,
                top: p.y + (portrait ? 42 : 54),
                transform: "translate(-50%, 0)",
                zIndex: 7,
                textAlign: "center",
                pointerEvents: "none",
              }}
            >
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontWeight: 900,
                  fontSize: portrait ? 13 : 16,
                  letterSpacing: 2,
                  color: "#fef3c7",
                  textShadow: "0 0 20px rgba(255,165,0,0.9)",
                }}
              >
                {data.hub_label || n.label}
              </div>
              {data.hub_sub ? (
                <div style={{ fontFamily: FONT_MONO, fontSize: 11, color: theme.muted }}>{data.hub_sub}</div>
              ) : null}
            </div>
          );
        }
        return (
          <div
            key={n.id}
            style={{
              position: "absolute",
              left: p.x,
              top: p.y,
              transform: "translate(-50%, -130%)",
              zIndex: focused ? 8 : 6,
              minWidth: portrait ? 100 : 132,
              padding: portrait ? "7px 9px" : "9px 12px",
              borderRadius: 10,
              background: focused ? "rgba(6,8,14,0.92)" : "rgba(4,6,12,0.72)",
              border: `1.5px solid ${n.color}`,
              boxShadow: focused
                ? `0 0 28px ${n.color}99, inset 0 0 16px ${n.color}33`
                : `0 0 14px ${n.color}55`,
              backdropFilter: "blur(6px)",
              pointerEvents: "none",
            }}
          >
            <div
              style={{
                fontFamily: FONT_MONO,
                fontSize: 10,
                fontWeight: 800,
                letterSpacing: 1.3,
                color: n.color,
              }}
            >
              {n.short ?? n.label}
            </div>
            <div style={{ fontSize: portrait ? 12 : 13, fontWeight: 800, color: theme.text, lineHeight: 1.15 }}>
              {n.label}
            </div>
          </div>
        );
      })}

      <div
        style={{
          position: "absolute",
          bottom: portrait ? 62 : 56,
          left: 0,
          right: 0,
          textAlign: "center",
          fontFamily: FONT_MONO,
          fontSize: 11,
          letterSpacing: 1.3,
          color: theme.muted,
          opacity: 0.75,
          zIndex: 6,
        }}
      >
        ORBIT · BLOOM · {data.particle_count ?? 2400} PARTICLES · DEEPSEEK ART-DIRECT
      </div>

      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: 0,
          height: portrait ? 42 : 46,
          background: "linear-gradient(90deg, #f59e0b 0%, #fbbf24 45%, #f59e0b 100%)",
          color: "#111827",
          display: "flex",
          alignItems: "center",
          overflow: "hidden",
          zIndex: 8,
          boxShadow: "0 -10px 28px rgba(245,158,11,0.4)",
        }}
      >
        <div
          style={{
            whiteSpace: "nowrap",
            fontFamily: FONT_MONO,
            fontWeight: 800,
            fontSize: portrait ? 12 : 14,
            transform: `translateX(${tickerX}px)`,
          }}
        >
          {tickerText}   ·   {tickerText}
        </div>
      </div>
    </AbsoluteFill>
  );
};
