import * as THREE from "three";

export type Universe3DSceneId =
  | "u0_genesis_universe"
  | "u1_protocol_l1"
  | "u2_presenter_studio"
  | "u3_market_radar"
  | "u4_trust_plane"
  | "u5_dup_lab"
  | "u6_policy_gate"
  | "u7_experimental_lab"
  | "u8_evidence_graph"
  | "u9_convergence"
  | "u10_constellation_15"
  | "u11_presenter_finale";

export interface CameraPose {
  position: THREE.Vector3;
  target: THREE.Vector3;
  fov: number;
  yawDeg: number;
  pitchDeg: number;
  radius: number;
  phase: "breach" | "orbit_360" | "handoff";
  /** 0 = pure fullscreen flat video, 1 = full 3D volumetric cutaway */
  spatialBlend: number;
  /** Which primary video portal is emphasized (0 = shot A, 1 = shot B) */
  portalBlend: number;
}

export interface ProjectedPoint {
  x: number;
  y: number;
  visible: boolean;
  depth: number;
  scale: number;
}

export const CSS3D_SCALE = 100; // 100 CSS pixels per 1 Three.js world unit

const clamp01 = (v: number): number => Math.max(0, Math.min(1, v));

const smoothstep = (edge0: number, edge1: number, x: number): number => {
  const t = clamp01((x - edge0) / Math.max(1e-6, edge1 - edge0));
  return t * t * (3 - 2 * t);
};

/**
 * Computes a deterministic, chapter-tailored 360-degree camera trajectory.
 *
 * - [0.00 .. 0.13] breach: pulls out from fullscreen video into the 3D chamber
 * - [0.13 .. 0.87] orbit_360: full 360-degree volumetric orbit + altitude sweep + inspection dive
 * - [0.87 .. 1.00] handoff: sweeps cleanly into the climax action portal
 */
export function computeChapterCamera(
  sceneId: Universe3DSceneId,
  progress: number,
  timeSec: number,
): CameraPose {
  const p = clamp01(progress);
  const enter3D = smoothstep(0.03, 0.15, p);
  const exit3D = 1 - smoothstep(0.86, 0.97, p);
  const spatialBlend = enter3D * exit3D;
  const portalBlend = smoothstep(0.42, 0.62, p);

  const phase: CameraPose["phase"] =
    p < 0.14 ? "breach" : p > 0.86 ? "handoff" : "orbit_360";

  // Smooth normalized 360-degree sweep parameter during the middle 74% of the chapter
  const orbitT = smoothstep(0.08, 0.92, p);
  const fullSpin = orbitT * Math.PI * 2;

  // Chapter-specific orbital signature so each chapter feels choreographed, not repetitive
  let yaw = fullSpin;
  let radius = 6.2;
  let height = 1.1;
  let targetY = 0.05;
  let fov = 46;

  switch (sceneId) {
    case "u0_genesis_universe":
      yaw = fullSpin * 1.05;
      radius = 7.2 - Math.sin(orbitT * Math.PI) * 1.6;
      height = 1.6 + Math.sin(orbitT * Math.PI * 2) * 1.1;
      fov = 48;
      break;
    case "u1_protocol_l1":
      // Helical inspection around the 4-layer Rust+Python stack & 3-node libp2p mesh
      yaw = fullSpin * 1.15;
      radius = 6.4 - Math.sin(orbitT * Math.PI * 2) * 1.1;
      height = -0.3 + orbitT * 2.4 + Math.sin(orbitT * Math.PI * 3) * 0.45;
      targetY = 0.1;
      break;
    case "u2_presenter_studio":
      // Sweep around optical aperture + dive close to the lens & 6-station ring
      yaw = -fullSpin;
      radius = 6.0 - Math.sin(orbitT * Math.PI) * 1.4;
      height = 0.9 + Math.cos(orbitT * Math.PI * 2) * 1.15;
      break;
    case "u3_market_radar":
      // High tactical orbit over radar dish, then low sweep showing the crimson NO-FUTURES barrier underneath
      yaw = fullSpin;
      radius = 7.4 - Math.sin(orbitT * Math.PI) * 0.9;
      height = 2.5 - Math.sin(orbitT * Math.PI * 1.25) * 1.9;
      targetY = 0.05;
      break;
    case "u4_trust_plane":
      yaw = -fullSpin * 1.1;
      radius = 6.1 - Math.sin(orbitT * Math.PI * 2) * 0.9;
      height = 1.1 + Math.sin(orbitT * Math.PI * 2) * 1.2;
      break;
    case "u5_dup_lab":
      // Rising spiral over the blooming lotus & 3 OS bridges
      yaw = fullSpin;
      radius = 6.5 - Math.sin(orbitT * Math.PI) * 1.2;
      height = 0.5 + Math.sin(orbitT * Math.PI) * 2.2;
      break;
    case "u6_policy_gate":
      // Dramatic low-to-high sweep across the titanium vault blast shield & emerald spot laser
      yaw = fullSpin * 0.95 - 0.35;
      radius = 7.2 - Math.sin(orbitT * Math.PI) * 0.9;
      height = 0.7 + Math.sin(orbitT * Math.PI * 2) * 1.2;
      break;
    case "u7_experimental_lab":
      // Orbit around the isolated containment dome and peek inside the EVM plasma reactor
      yaw = -fullSpin;
      radius = 6.7 - Math.sin(orbitT * Math.PI) * 1.5;
      height = 1.4 + Math.cos(orbitT * Math.PI * 2) * 1.0;
      break;
    case "u8_evidence_graph":
      // Sweeping orbital inspection of the golden geodesic astrolabe & Claim <-> Disk Pack proof links
      yaw = fullSpin;
      radius = 6.5 - Math.sin(orbitT * Math.PI) * 1.1;
      height = 1.5 + Math.sin(orbitT * Math.PI * 2) * 1.1;
      break;
    case "u9_convergence":
      // Grand soaring 360 helix as all 8 cores fire into the central sovereign supernova
      yaw = fullSpin * 1.2;
      radius = 7.4 - Math.sin(orbitT * Math.PI) * 1.7;
      height = 0.4 + orbitT * 2.6;
      fov = 50;
      break;
    case "u10_constellation_15":
      // Wide majestic 360 orbit around the 15-repository 3D galaxy
      yaw = fullSpin * 0.88;
      radius = 8.4 - Math.sin(orbitT * Math.PI) * 1.2;
      height = 2.6 - Math.sin(orbitT * Math.PI) * 1.1;
      fov = 48;
      break;
    case "u11_presenter_finale":
      // Pull back revealing the 3D camera rig orbiting the living galaxy inside dup-presenter
      yaw = -fullSpin * 0.75;
      radius = 5.4 + orbitT * 2.6;
      height = 0.8 + orbitT * 1.3;
      fov = 46;
      break;
  }

  // Blend smoothly from straight-on breach position (0, 0, 5.2) into the 360 orbit and back
  const orbitX = Math.sin(yaw) * radius;
  const orbitZ = Math.cos(yaw) * radius;
  const orbitY = height + Math.sin(timeSec * 0.7) * 0.08;

  const posX = THREE.MathUtils.lerp(0, orbitX, spatialBlend);
  const posY = THREE.MathUtils.lerp(0, orbitY, spatialBlend);
  const posZ = THREE.MathUtils.lerp(5.2, orbitZ, spatialBlend);

  const position = new THREE.Vector3(posX, posY, posZ);
  const target = new THREE.Vector3(
    Math.sin(timeSec * 0.35) * 0.12 * spatialBlend,
    targetY * spatialBlend,
    0,
  );

  const dist = position.length();
  const yawDeg = (((Math.atan2(position.x, position.z) * 180) / Math.PI) % 360 + 360) % 360;
  const pitchDeg = (Math.asin(Math.max(-1, Math.min(1, position.y / Math.max(0.001, dist)))) * 180) / Math.PI;

  return {
    position,
    target,
    fov,
    yawDeg,
    pitchDeg,
    radius: dist,
    phase,
    spatialBlend,
    portalBlend,
  };
}

const eps = (v: number): number => (Math.abs(v) < 1e-8 ? 0 : v);

/**
 * Exact CSS3DRenderer camera matrix transform synchronized to Three.js PerspectiveCamera.
 */
export function computeCameraCssTransform(
  camera: THREE.PerspectiveCamera,
  width: number,
  height: number,
): { fovPx: number; cameraCss: string } {
  const fovPx = (0.5 * height) / Math.tan(THREE.MathUtils.degToRad(camera.fov * 0.5));
  const e = camera.matrixWorldInverse.elements;
  const m = [
    eps(e[0]), eps(-e[1]), eps(e[2]), eps(e[3]),
    eps(e[4]), eps(-e[5]), eps(e[6]), eps(e[7]),
    eps(e[8]), eps(-e[9]), eps(e[10]), eps(e[11]),
    eps(e[12] * CSS3D_SCALE), eps(-e[13] * CSS3D_SCALE), eps(e[14] * CSS3D_SCALE), eps(e[15]),
  ];
  const cameraCss = `translateZ(${fovPx.toFixed(2)}px) matrix3d(${m.map((n) => n.toFixed(6)).join(",")})`;
  return { fovPx, cameraCss };
}

/**
 * Exact CSS3DRenderer object matrix transform for a 3D video/HTML plane.
 * Returns visibility/fade factor so planes behind the camera plane never invert CSS perspective.
 */
export function computePlaneCssTransform(
  objMatrixWorld: THREE.Matrix4,
  camera: THREE.PerspectiveCamera,
): { transform: string; viewDepth: number; fade: number } {
  const worldPos = new THREE.Vector3().setFromMatrixPosition(objMatrixWorld);
  const viewPos = worldPos.clone().applyMatrix4(camera.matrixWorldInverse);
  const viewDepth = -viewPos.z; // positive when in front of camera
  const fade = smoothstep(0.9, 2.2, viewDepth);

  const e = objMatrixWorld.elements;
  const m = [
    eps(e[0]), eps(e[1]), eps(e[2]), eps(e[3]),
    eps(-e[4]), eps(-e[5]), eps(-e[6]), eps(-e[7]),
    eps(e[8]), eps(e[9]), eps(e[10]), eps(e[11]),
    eps(e[12] * CSS3D_SCALE), eps(e[13] * CSS3D_SCALE), eps(e[14] * CSS3D_SCALE), eps(e[15]),
  ];
  return {
    transform: `translate(-50%, -50%) matrix3d(${m.map((n) => n.toFixed(6)).join(",")})`,
    viewDepth,
    fade,
  };
}

/**
 * Projects a 3D world-space anchor into 2D viewport pixel coordinates using the live camera.
 */
export function projectWorldPoint(
  worldPos: THREE.Vector3,
  camera: THREE.PerspectiveCamera,
  width: number,
  height: number,
): ProjectedPoint {
  const viewPos = worldPos.clone().applyMatrix4(camera.matrixWorldInverse);
  const depth = -viewPos.z;
  const ndc = worldPos.clone().project(camera);
  const visible = depth > 0.6 && ndc.z >= -1 && ndc.z <= 1 && Math.abs(ndc.x) <= 1.05 && Math.abs(ndc.y) <= 1.05;
  const x = (ndc.x * 0.5 + 0.5) * width;
  const y = (-ndc.y * 0.5 + 0.5) * height;
  const scale = clamp01(6.5 / Math.max(2.2, depth)) * 0.45 + 0.62;
  return { x, y, visible, depth, scale };
}
