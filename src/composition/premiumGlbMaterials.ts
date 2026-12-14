/**
 * Premium offline materials for raw / Sculta / Tripo GLBs.
 * Used by `model_3d` and `universe_inside_3d` when `material_preset` ≠ `raw`.
 *
 * cyber_crystal is tuned for headless Chromium / SwiftShader: low env + soft bloom
 * so RoomEnvironment + glass + emissive do not crush into a white blob.
 */
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import type { MaterialPreset } from "../types";

export type { MaterialPreset };

export const MATERIAL_PRESETS: readonly MaterialPreset[] = [
  "cyber_crystal",
  "liquid_chrome",
  "neon_glass",
  "raw",
] as const;

/** Tunable constants — keep in sync with docs/DECK_SCHEMA.md + tests/test_cyber_crystal_tuning.py */
export const CYBER_CRYSTAL_TUNING = {
  backgroundTop: "#020617",
  backgroundBottom: "#09152b",
  environmentIntensity: 0.45,
  envMapIntensity: 0.45,
  bloomStrength: 0.16,
  bloomThreshold: 0.9,
  bloomRadius: 0.35,
  toneMappingExposure: 0.95,
  chromeColor: "#1e293b",
  chromeMetalness: 0.92,
  chromeRoughness: 0.14,
  glassColor: "#0284c7",
  glassEmissive: "#1e40af",
  glassEmissiveIntensity: 0.25,
  glassOpacity: 0.8,
  coreColor: "#0ea5e9",
  coreEmissive: "#00d4ff",
  coreEmissiveIntensity: 0.55,
  edgeColor: "#38bdf8",
  edgeOpacity: 0.55,
} as const;

export function isMaterialPreset(v: unknown): v is MaterialPreset {
  return typeof v === "string" && (MATERIAL_PRESETS as readonly string[]).includes(v);
}

export type MeshRole = "chrome" | "glass" | "core" | "keep";

// Underscore-safe: GLB nodes are often `iris_mesh_0` / `reactor_mesh_1` where `\b` fails on `_`.
const CORE_RE = /(^|[^a-z])(core|heart|nucleus|reactor|hub|emit|emissive|glow)([^a-z]|$)/i;
const CHROME_RE =
  /(^|[^a-z])(chrome|ring|rim|torus|gyro|orbit|cage|rail|band|frame|strap|gear|blade|iris|shell|hull|armor|strut|gimbal|hoop|wire|seal|braid|flare|spike)([^a-z]|$)/i;
const GLASS_RE =
  /(^|[^a-z])(glass|crystal|gem|shard|petal|cry|node|dome|lens|prism|facet|jewel|diamond|icosa|octa|sat)([^a-z]|$)/i;

/** Classify a mesh for premium materials (name-first, then centrality heuristic). */
export function classifyMeshRole(
  obj: THREE.Mesh,
  rootCenter: THREE.Vector3,
  rootRadius: number,
): MeshRole {
  const name = `${obj.name || ""} ${Array.isArray(obj.material) ? "" : (obj.material as THREE.Material)?.name || ""}`;
  if (CORE_RE.test(name)) return "core";
  if (CHROME_RE.test(name)) return "chrome";
  if (GLASS_RE.test(name)) return "glass";

  const box = new THREE.Box3().setFromObject(obj);
  const center = box.getCenter(new THREE.Vector3());
  const size = box.getSize(new THREE.Vector3());
  const dist = center.distanceTo(rootCenter);
  const longest = Math.max(size.x, size.y, size.z) || 1;
  const volumeProxy = size.x * size.y * size.z;

  if (rootRadius > 1e-6 && dist < rootRadius * 0.18 && longest < rootRadius * 0.45) {
    return "core";
  }
  const thin = Math.min(size.x, size.y, size.z) / longest < 0.22;
  if (thin && longest > rootRadius * 0.55) {
    return "chrome";
  }
  if (volumeProxy > 1e-6 && dist > rootRadius * 0.25) {
    return "glass";
  }
  return "chrome";
}

function chromeMaterial(preset: Exclude<MaterialPreset, "raw">): THREE.MeshPhysicalMaterial {
  if (preset === "cyber_crystal") {
    return new THREE.MeshPhysicalMaterial({
      color: new THREE.Color(CYBER_CRYSTAL_TUNING.chromeColor),
      metalness: CYBER_CRYSTAL_TUNING.chromeMetalness,
      roughness: CYBER_CRYSTAL_TUNING.chromeRoughness,
      clearcoat: 1.0,
      clearcoatRoughness: 0.08,
      iridescence: 0.85,
      iridescenceIOR: 1.6,
      envMapIntensity: CYBER_CRYSTAL_TUNING.envMapIntensity,
      side: THREE.FrontSide,
    });
  }
  const base = new THREE.MeshPhysicalMaterial({
    // Brighter polished chrome — closer to director-cut crescent cages
    color: new THREE.Color(preset === "liquid_chrome" ? 0xd4dbe6 : 0x9aa3b2),
    metalness: 1.0,
    roughness: preset === "liquid_chrome" ? 0.05 : 0.08,
    clearcoat: 1.0,
    clearcoatRoughness: 0.04,
    iridescence: preset === "liquid_chrome" ? 0.55 : 0.85,
    iridescenceIOR: 1.6,
    envMapIntensity: preset === "liquid_chrome" ? 1.45 : 0.85,
    side: THREE.FrontSide,
  });
  if (preset === "neon_glass") {
    base.metalness = 0.85;
    base.roughness = 0.12;
    base.iridescence = 0.55;
    base.envMapIntensity = 0.7;
  }
  return base;
}

function glassMaterial(preset: Exclude<MaterialPreset, "raw">): THREE.MeshPhysicalMaterial {
  if (preset === "cyber_crystal") {
    // No MeshPhysical transmission on SwiftShader — opacity glass + edges keeps facets readable.
    return new THREE.MeshPhysicalMaterial({
      color: new THREE.Color(CYBER_CRYSTAL_TUNING.glassColor),
      metalness: 0.35,
      roughness: 0.1,
      emissive: new THREE.Color(CYBER_CRYSTAL_TUNING.glassEmissive),
      emissiveIntensity: CYBER_CRYSTAL_TUNING.glassEmissiveIntensity,
      iridescence: 1.0,
      iridescenceIOR: 1.5,
      transparent: true,
      opacity: CYBER_CRYSTAL_TUNING.glassOpacity,
      depthWrite: true,
      envMapIntensity: CYBER_CRYSTAL_TUNING.envMapIntensity,
      side: THREE.DoubleSide,
      toneMapped: true,
    });
  }
  const atten = new THREE.Color(preset === "neon_glass" ? 0xa78bfa : 0x38bdf8);
  return new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(0x7dd3fc),
    metalness: 0.05,
    roughness: 0.08,
    transmission: preset === "liquid_chrome" ? 0.45 : 0.65,
    ior: 1.52,
    thickness: 0.8,
    iridescence: 0.85,
    iridescenceIOR: 1.5,
    attenuationColor: atten,
    attenuationDistance: 2.0,
    transparent: true,
    opacity: 0.92,
    envMapIntensity: 0.7,
    side: THREE.DoubleSide,
    toneMapped: true,
  });
}

function coreMaterial(preset: Exclude<MaterialPreset, "raw">): THREE.MeshPhysicalMaterial {
  if (preset === "cyber_crystal") {
    return new THREE.MeshPhysicalMaterial({
      color: new THREE.Color(CYBER_CRYSTAL_TUNING.coreColor),
      metalness: 0.15,
      roughness: 0.28,
      emissive: new THREE.Color(CYBER_CRYSTAL_TUNING.coreEmissive),
      emissiveIntensity: CYBER_CRYSTAL_TUNING.coreEmissiveIntensity,
      envMapIntensity: CYBER_CRYSTAL_TUNING.envMapIntensity,
      toneMapped: true,
    });
  }
  const emissive = new THREE.Color(
    preset === "neon_glass" ? 0xa855f7 : preset === "liquid_chrome" ? 0xffffff : 0x00e5ff,
  );
  return new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(preset === "liquid_chrome" ? 0xe0f2fe : 0x38bdf8),
    metalness: 0.15,
    roughness: 0.22,
    emissive,
    emissiveIntensity: preset === "liquid_chrome" ? 1.15 : 0.9,
    envMapIntensity: 0.55,
    toneMapped: true,
  });
}

function attachCrystalEdges(mesh: THREE.Mesh, preset: MaterialPreset): void {
  if (preset !== "cyber_crystal") return;
  // Avoid duplicating edges on re-apply
  const existing = mesh.children.find((c) => c.userData?.cyberCrystalEdge);
  if (existing) return;
  const edges = new THREE.EdgesGeometry(mesh.geometry, 20);
  const lines = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({
      color: new THREE.Color(CYBER_CRYSTAL_TUNING.edgeColor),
      transparent: true,
      opacity: CYBER_CRYSTAL_TUNING.edgeOpacity,
      depthWrite: false,
    }),
  );
  lines.userData.cyberCrystalEdge = true;
  mesh.add(lines);
}

/** Replace standard/grey materials with premium MeshPhysicalMaterial roles. */
export function applyMaterialPreset(root: THREE.Object3D, preset: MaterialPreset): void {
  if (preset === "raw") return;

  const box = new THREE.Box3().setFromObject(root);
  const rootCenter = box.getCenter(new THREE.Vector3());
  const rootSize = box.getSize(new THREE.Vector3());
  const rootRadius = Math.max(rootSize.x, rootSize.y, rootSize.z) * 0.5 || 1;

  const meshes: THREE.Mesh[] = [];
  root.traverse((obj) => {
    if (obj instanceof THREE.Mesh && !obj.userData?.cyberCrystalEdge) meshes.push(obj);
  });
  const singleMesh = meshes.length === 1;

  for (const obj of meshes) {
    if (obj.userData?.cyberCrystalEdge) continue;
    const role = singleMesh
      ? preset === "cyber_crystal"
        ? "chrome"
        : "chrome"
      : classifyMeshRole(obj, rootCenter, rootRadius);
    if (role === "keep") continue;

    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const old of mats) {
      if (old && typeof (old as THREE.Material).dispose === "function") {
        try {
          (old as THREE.Material).dispose();
        } catch {
          /* ignore */
        }
      }
    }

    let next: THREE.MeshPhysicalMaterial;
    if (role === "core") next = coreMaterial(preset);
    else if (role === "glass") next = glassMaterial(preset);
    else next = chromeMaterial(preset);

    if (singleMesh && preset === "cyber_crystal") {
      next.emissive = new THREE.Color(CYBER_CRYSTAL_TUNING.coreEmissive);
      next.emissiveIntensity = 0.35;
      next.toneMapped = true;
    }
    obj.material = next;
    if (role === "glass" || (singleMesh && preset === "cyber_crystal")) {
      attachCrystalEdges(obj, preset);
    }
  }
}

/** CPU RoomEnvironment via PMREM — offline, no HDRI files. */
export function attachRoomEnvironment(
  renderer: THREE.WebGLRenderer,
  scene: THREE.Scene,
  intensity: number = CYBER_CRYSTAL_TUNING.environmentIntensity,
): { pmrem: THREE.PMREMGenerator; envTex: THREE.Texture } {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  (scene as THREE.Scene & { environmentIntensity?: number }).environmentIntensity = intensity;
  return { pmrem, envTex };
}

/** Soft triad — kept dim so SwiftShader does not wash materials. */
export function addPremiumStudioLights(scene: THREE.Scene, opts?: { cyber?: boolean }): void {
  const cyber = opts?.cyber !== false;
  const amb = cyber ? 0.12 : 0.22;
  const keyI = cyber ? 1.05 : 2.0;
  const fillI = cyber ? 0.55 : 1.2;
  const rimI = cyber ? 0.45 : 1.0;
  scene.add(new THREE.AmbientLight(0x334155, amb));
  const key = new THREE.DirectionalLight(0x38bdf8, keyI);
  key.position.set(-3.2, 5.5, 2.8);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x1d4ed8, fillI);
  fill.position.set(1.2, -3.5, 2.0);
  scene.add(fill);
  const rimGold = new THREE.DirectionalLight(0xf59e0b, rimI);
  rimGold.position.set(4.5, 2.0, -3.5);
  scene.add(rimGold);
  const rimViolet = new THREE.DirectionalLight(0xa855f7, rimI * 0.85);
  rimViolet.position.set(-2.5, 1.5, -4.5);
  scene.add(rimViolet);
  const coreGlow = new THREE.PointLight(0x00d4ff, cyber ? 0.55 : 1.2, 12, 2);
  coreGlow.position.set(0, 0.2, 0.5);
  scene.add(coreGlow);
}

export type BloomBundle = {
  composer: EffectComposer;
  bloom: UnrealBloomPass;
  dispose: () => void;
};

/** Delicate UnrealBloom — default values avoid white crush on SwiftShader. */
export function createPremiumBloomComposer(
  renderer: THREE.WebGLRenderer,
  scene: THREE.Scene,
  camera: THREE.Camera,
  width: number,
  height: number,
  opts?: { threshold?: number; strength?: number; radius?: number },
): BloomBundle {
  const rw = Math.max(1, Math.floor(width));
  const rh = Math.max(1, Math.floor(height));
  const dpr = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2);
  const renderTarget = new THREE.WebGLRenderTarget(rw * dpr, rh * dpr, {
    type: THREE.HalfFloatType,
    format: THREE.RGBAFormat,
    samples: 0,
  });
  const composer = new EffectComposer(renderer, renderTarget);
  composer.setSize(rw, rh);
  composer.setPixelRatio(dpr);
  const renderPass = new RenderPass(scene, camera);
  renderPass.clearAlpha = 0;
  composer.addPass(renderPass);
  const bloom = new UnrealBloomPass(
    new THREE.Vector2(rw, rh),
    opts?.strength ?? CYBER_CRYSTAL_TUNING.bloomStrength,
    opts?.radius ?? CYBER_CRYSTAL_TUNING.bloomRadius,
    opts?.threshold ?? CYBER_CRYSTAL_TUNING.bloomThreshold,
  );
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
  return {
    composer,
    bloom,
    dispose: () => {
      renderTarget.dispose();
      composer.dispose();
    },
  };
}

export function wantsPremiumLook(preset: MaterialPreset | undefined | null): boolean {
  return preset != null && preset !== "raw";
}

export function wantsBloom(preset: MaterialPreset | undefined | null): boolean {
  return preset === "cyber_crystal" || preset === "neon_glass" || preset === "liquid_chrome";
}

export type CosmicBackgroundStyle = {
  backgroundColor: string;
  backgroundImage: string;
};

export function cosmicBackgroundStyle(): CosmicBackgroundStyle {
  return {
    backgroundColor: CYBER_CRYSTAL_TUNING.backgroundTop,
    backgroundImage: [
      `radial-gradient(ellipse 70% 55% at 50% 42%, rgba(14,165,233,0.12) 0%, transparent 55%)`,
      `radial-gradient(ellipse 90% 70% at 18% 85%, rgba(30,64,175,0.35) 0%, transparent 50%)`,
      `linear-gradient(160deg, ${CYBER_CRYSTAL_TUNING.backgroundTop} 0%, ${CYBER_CRYSTAL_TUNING.backgroundBottom} 100%)`,
    ].join(", "),
  };
}
