import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { staticFile } from "remotion";
import {
  ProductEmblemId,
  PRODUCT_EMBLEM_CAPTURE_GLB_PATHS,
  PRODUCT_EMBLEM_GLB_PATHS,
  mountEmblemGlbIntoPivot,
} from "./productEmblems";

const loader = new GLTFLoader();
const texLoader = new THREE.TextureLoader();
const cache = new Map<string, Promise<THREE.Group>>();

/**
 * Layered PBR:
 *  - Poly Haven metal_plate (CC0) — real chrome albedo/normal/rough/metal
 *  - world3026 RadarHeart pack — gold / sapphire / crystal accents
 */
const PBR_PATHS = {
  // Poly Haven metal_plate 2K (CC0)
  metalDiff: "cinema/pbr/metal_plate/diff.jpg",
  metalNor: "cinema/pbr/metal_plate/nor_gl.jpg",
  metalRough: "cinema/pbr/metal_plate/rough.jpg",
  metalMetal: "cinema/pbr/metal_plate/metal.jpg",
  metalAo: "cinema/pbr/metal_plate/ao.jpg",
  metalArm: "cinema/pbr/metal_plate/arm.jpg",
  // Poly Haven metal_plate_02 accents
  metal2Diff: "cinema/pbr/metal_plate_02/diff.jpg",
  metal2Nor: "cinema/pbr/metal_plate_02/nor_gl.jpg",
  metal2Rough: "cinema/pbr/metal_plate_02/rough.jpg",
  // RadarHeart Year-3026 accents
  gold: "cinema/world3026/textures/liquid_gold.jpg",
  sapphire: "cinema/world3026/textures/sapphire_circuit.jpg",
  emerald: "cinema/world3026/textures/emerald_vein.jpg",
  ruby: "cinema/world3026/textures/ruby_magma.jpg",
  opal: "cinema/world3026/textures/opal_crystal.jpg",
  prism: "cinema/world3026/textures/iridescent_prism.jpg",
} as const;

type PbrPack = {
  metalDiff: THREE.Texture | null;
  metalNor: THREE.Texture | null;
  metalRough: THREE.Texture | null;
  metalMetal: THREE.Texture | null;
  metalAo: THREE.Texture | null;
  metalArm: THREE.Texture | null;
  metal2Diff: THREE.Texture | null;
  metal2Nor: THREE.Texture | null;
  metal2Rough: THREE.Texture | null;
  gold: THREE.Texture | null;
  sapphire: THREE.Texture | null;
  emerald: THREE.Texture | null;
  ruby: THREE.Texture | null;
  opal: THREE.Texture | null;
  prism: THREE.Texture | null;
};

let pbrPromise: Promise<PbrPack> | null = null;

function loadTex(rel: string, opts: { srgb: boolean }): Promise<THREE.Texture | null> {
  return new Promise((resolve) => {
    texLoader.load(
      staticFile(rel),
      (tx) => {
        tx.colorSpace = opts.srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
        tx.wrapS = THREE.RepeatWrapping;
        tx.wrapT = THREE.RepeatWrapping;
        tx.anisotropy = 8;
        tx.needsUpdate = true;
        resolve(tx);
      },
      undefined,
      () => resolve(null),
    );
  });
}

function tile(tx: THREE.Texture | null, u: number, v: number): THREE.Texture | null {
  if (!tx) return null;
  const c = tx.clone();
  c.wrapS = THREE.RepeatWrapping;
  c.wrapT = THREE.RepeatWrapping;
  c.repeat.set(u, v);
  c.needsUpdate = true;
  return c;
}

/** Fail-soft: missing texture → null, polish still runs. */
export function loadEmblemPbrPack(): Promise<PbrPack> {
  if (!pbrPromise) {
    pbrPromise = Promise.all([
      loadTex(PBR_PATHS.metalDiff, { srgb: true }),
      loadTex(PBR_PATHS.metalNor, { srgb: false }),
      loadTex(PBR_PATHS.metalRough, { srgb: false }),
      loadTex(PBR_PATHS.metalMetal, { srgb: false }),
      loadTex(PBR_PATHS.metalAo, { srgb: false }),
      loadTex(PBR_PATHS.metalArm, { srgb: false }),
      loadTex(PBR_PATHS.metal2Diff, { srgb: true }),
      loadTex(PBR_PATHS.metal2Nor, { srgb: false }),
      loadTex(PBR_PATHS.metal2Rough, { srgb: false }),
      loadTex(PBR_PATHS.gold, { srgb: true }),
      loadTex(PBR_PATHS.sapphire, { srgb: true }),
      loadTex(PBR_PATHS.emerald, { srgb: true }),
      loadTex(PBR_PATHS.ruby, { srgb: true }),
      loadTex(PBR_PATHS.opal, { srgb: true }),
      loadTex(PBR_PATHS.prism, { srgb: true }),
    ]).then(
      ([
        metalDiff,
        metalNor,
        metalRough,
        metalMetal,
        metalAo,
        metalArm,
        metal2Diff,
        metal2Nor,
        metal2Rough,
        gold,
        sapphire,
        emerald,
        ruby,
        opal,
        prism,
      ]) => ({
        metalDiff,
        metalNor,
        metalRough,
        metalMetal,
        metalAo,
        metalArm,
        metal2Diff,
        metal2Nor,
        metal2Rough,
        gold,
        sapphire,
        emerald,
        ruby,
        opal,
        prism,
      }),
    );
  }
  return pbrPromise;
}

/** Deterministic brushed-metal micro normal for anisotropy when PBR bump missing. */
let brushedNormal: THREE.DataTexture | null = null;
function getBrushedNormal(): THREE.DataTexture {
  if (brushedNormal) return brushedNormal;
  const w = 256;
  const h = 64;
  const data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const n = 128 + Math.sin(x * 0.55 + y * 0.08) * 18 + Math.sin(x * 2.1) * 8;
      data[i] = 128;
      data[i + 1] = Math.max(0, Math.min(255, n));
      data[i + 2] = 255;
      data[i + 3] = 255;
    }
  }
  brushedNormal = new THREE.DataTexture(data, w, h);
  brushedNormal.wrapS = THREE.RepeatWrapping;
  brushedNormal.wrapT = THREE.RepeatWrapping;
  brushedNormal.needsUpdate = true;
  return brushedNormal;
}

export interface EmblemFilmSkin {
  filmA: THREE.Texture | null;
  filmB: THREE.Texture | null;
  card: THREE.Texture | null;
}

/**
 * Hard-surface cinema polish:
 *  - skeleton chrome/gold stays hard metal
 *  - flesh_panel / armor / hull get FILM/CARD skin (cinema pixels = product skin)
 *  - housing = gunmetal meat with Poly Haven PBR
 */
export function polishEmblemMaterials(
  root: THREE.Object3D,
  skin?: EmblemFilmSkin,
  pbr?: PbrPack | null,
): void {
  const film = skin?.filmA ?? skin?.filmB ?? null;
  const card = skin?.card ?? null;
  if (film) {
    film.colorSpace = THREE.SRGBColorSpace;
    film.wrapS = THREE.ClampToEdgeWrapping;
    film.wrapT = THREE.ClampToEdgeWrapping;
  }
  if (card) {
    card.colorSpace = THREE.SRGBColorSpace;
    card.wrapS = THREE.ClampToEdgeWrapping;
    card.wrapT = THREE.ClampToEdgeWrapping;
  }

  let fleshIdx = 0;
  root.traverse((obj) => {
    if (!(obj instanceof THREE.Mesh)) return;
    const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
    const next = mats.map((mat) => {
      if (!(mat instanceof THREE.MeshStandardMaterial) && !(mat instanceof THREE.MeshPhysicalMaterial)) {
        return mat;
      }
      const name = `${mat.name || ""} ${obj.name || ""}`.toLowerCase();
      // SKIN tiles — clad with neural-cinema stills (not empty metal)
      const isFleshSkin = /flesh_skin|flesh_panel/.test(name);
      const isFleshMeat = /flesh_hull|housing|armor_flange/.test(name);
      const isFlesh = isFleshSkin || isFleshMeat;
      const isHousing = /housing/.test(name) && !isFlesh;
      const isChrome =
        !isFlesh &&
        !isHousing &&
        (/chrome|strap|cage|rail|band|knot|gyro|orbit|strand|gear|blade|swirl|ring|rim|torus|barrel|strut|lens/.test(
          name,
        ) ||
          mat.metalness > 0.55);
      const isGold = /gold|meridian/.test(name) && !/glass|liquid|plasma|flesh|armor/.test(name);
      const isLiquid = /liquid|plasma|inner|ray|beam|laser|wisp|crescent|spark|rung|emit/.test(name);
      const isGlass =
        (/glass|shell|dome|top|bot|wedge|node/.test(name) || (mat.transparent && mat.opacity < 0.98)) &&
        !isLiquid &&
        !isChrome &&
        !isFlesh;
      const isCrystal = /crystal|gem|tip|shard|petal|cry/.test(name) && !isChrome && !isLiquid && !isFlesh;
      const isEmit = isLiquid || mat.emissiveIntensity > 1.5;

      const phys = new THREE.MeshPhysicalMaterial({
        color: mat.color.clone(),
        map: null,
        metalness: mat.metalness,
        roughness: mat.roughness,
        emissive: mat.emissive?.clone?.() ?? new THREE.Color(0x000000),
        emissiveIntensity: mat.emissiveIntensity ?? 0,
        emissiveMap: null,
        transparent: mat.transparent,
        opacity: mat.opacity,
        side: THREE.FrontSide,
        envMapIntensity: 2.8,
      });

      if (isFleshSkin) {
        // SKIN: continuous cinema film on outer shell + large armor panels
        const skinTex = fleshIdx % 2 === 0 ? film ?? card : card ?? film;
        fleshIdx += 1;
        phys.metalness = 0.18;
        phys.roughness = 0.32;
        phys.clearcoat = 0.7;
        phys.clearcoatRoughness = 0.1;
        phys.envMapIntensity = 2.0;
        phys.transparent = /flesh_skin/.test(name);
        phys.opacity = /flesh_skin/.test(name) ? 0.92 : 1;
        phys.transmission = 0;
        phys.depthWrite = !/flesh_skin/.test(name);
        if (skinTex) {
          phys.map = skinTex;
          phys.emissiveMap = skinTex;
          phys.emissive = new THREE.Color(0xffffff);
          phys.emissiveIntensity = /flesh_skin/.test(name) ? 0.45 : 0.7;
          phys.color = new THREE.Color(0xffffff);
        } else if (pbr?.gold) {
          phys.map = tile(pbr.gold, 1.4, 1.4);
          phys.color = new THREE.Color(0xe0b84a);
          phys.metalness = 0.8;
        }
        if (pbr?.metalNor) {
          phys.normalMap = tile(pbr.metalNor, 2.0, 2.0);
          phys.normalScale = new THREE.Vector2(0.5, 0.5);
        }
      } else if (isFleshMeat) {
        // MEAT: dense gunmetal / gold body under the skeleton
        phys.metalness = 0.88;
        phys.roughness = 0.34;
        phys.clearcoat = 0.45;
        phys.envMapIntensity = 2.1;
        phys.transparent = false;
        phys.opacity = 1;
        if (pbr?.metalDiff) {
          phys.map = tile(pbr.metalDiff, 2.2, 2.2);
          phys.color = new THREE.Color(0x9aa8b8);
        } else {
          phys.color = new THREE.Color(0x2a3340);
        }
        if (pbr?.metalNor) {
          phys.normalMap = tile(pbr.metalNor, 2.2, 2.2);
          phys.normalScale = new THREE.Vector2(0.85, 0.85);
        }
        if (pbr?.sapphire) {
          phys.emissiveMap = tile(pbr.sapphire, 1.6, 1.6);
          phys.emissive = new THREE.Color(0xffffff);
          phys.emissiveIntensity = 0.35;
        }
        if (pbr?.gold && /flange/.test(name)) {
          phys.map = tile(pbr.gold, 1.8, 1.8);
          phys.color = new THREE.Color(0xd4a017);
          phys.metalness = 1.0;
          phys.roughness = 0.2;
        }
      } else if (isHousing) {
        // MEAT chunks — heavy gunmetal with Poly Haven plate
        phys.color = new THREE.Color(0x2a3340);
        phys.metalness = 0.92;
        phys.roughness = 0.38;
        phys.clearcoat = 0.4;
        phys.envMapIntensity = 2.0;
        if (pbr?.metalDiff) {
          phys.map = tile(pbr.metalDiff, 1.8, 1.8);
          phys.color = new THREE.Color(0x8a96a4);
        }
        if (pbr?.metalNor) {
          phys.normalMap = tile(pbr.metalNor, 1.8, 1.8);
          phys.normalScale = new THREE.Vector2(0.9, 0.9);
        }
        if (pbr?.metalRough) {
          phys.roughnessMap = tile(pbr.metalRough, 1.8, 1.8);
          phys.roughness = 0.85;
        }
      } else if (isChrome && !isGold) {
        phys.color = new THREE.Color(0xd8e2ec);
        phys.metalness = 1.0;
        phys.roughness = 0.12;
        phys.clearcoat = 1.0;
        phys.clearcoatRoughness = 0.06;
        phys.envMapIntensity = 3.6;
        if (pbr?.metalNor) {
          phys.normalMap = tile(pbr.metalNor, 3.2, 1.2);
          phys.normalScale = new THREE.Vector2(0.55, 0.55);
        } else {
          phys.normalMap = getBrushedNormal();
          phys.normalScale = new THREE.Vector2(0.7, 0.22);
        }
        phys.emissive = new THREE.Color(0x0a1520);
        phys.emissiveIntensity = 0.02;
        phys.specularIntensity = 1.0;
        phys.specularColor = new THREE.Color(0xe8f2ff);
        phys.transparent = false;
        phys.opacity = 1;
        phys.transmission = 0;
      } else if (isGold) {
        phys.color = new THREE.Color(0xe8c547);
        phys.metalness = 1.0;
        phys.roughness = 0.14;
        phys.clearcoat = 1.0;
        phys.clearcoatRoughness = 0.05;
        phys.envMapIntensity = 3.2;
        if (pbr?.gold) {
          phys.map = tile(pbr.gold, 2.0, 2.0);
          phys.color = new THREE.Color(0xffd56a);
        }
        if (pbr?.metal2Nor) {
          phys.normalMap = tile(pbr.metal2Nor, 2.4, 2.4);
          phys.normalScale = new THREE.Vector2(0.5, 0.5);
        } else {
          phys.normalMap = getBrushedNormal();
          phys.normalScale = new THREE.Vector2(0.55, 0.16);
        }
        phys.emissive = new THREE.Color(0x4a2808);
        phys.emissiveIntensity = 0.22;
        phys.transparent = false;
        phys.opacity = 1;
        phys.transmission = 0;
      } else if (isCrystal) {
        phys.metalness = 0.15;
        phys.roughness = 0.04;
        phys.transmission = 0.35;
        phys.thickness = 0.9;
        phys.ior = 2.1;
        phys.clearcoat = 1.0;
        phys.clearcoatRoughness = 0.02;
        phys.transparent = true;
        phys.opacity = 0.92;
        phys.envMapIntensity = 2.6;
        if (pbr?.ruby || pbr?.opal) {
          const bump = pbr.ruby ?? pbr.opal;
          phys.bumpMap = bump;
          phys.bumpScale = 0.04;
        }
        phys.emissiveIntensity = Math.max(phys.emissiveIntensity, 1.4);
        if (phys.emissive.getHex() === 0) phys.emissive = phys.color.clone();
      } else if (isGlass) {
        phys.metalness = 0.2;
        phys.roughness = 0.06;
        phys.transmission = 0;
        phys.transparent = false;
        phys.opacity = 1;
        phys.clearcoat = 1.0;
        phys.clearcoatRoughness = 0.04;
        phys.envMapIntensity = 2.8;
        if (pbr?.sapphire) {
          phys.emissiveMap = tile(pbr.sapphire, 1.5, 1.5);
          phys.emissive = new THREE.Color(0xffffff);
          phys.emissiveIntensity = 0.55;
        } else {
          phys.emissiveIntensity = Math.max(phys.emissiveIntensity, 1.4);
          if (phys.emissive.getHex() === 0) phys.emissive = phys.color.clone();
        }
      } else if (isEmit) {
        phys.map = null;
        phys.emissiveMap = pbr?.opal ? tile(pbr.opal, 2.0, 2.0) : null;
        phys.metalness = 0.05;
        phys.roughness = 0.22;
        phys.transmission = 0;
        phys.transparent = false;
        phys.opacity = 1;
        phys.clearcoat = 0.2;
        const capped = Math.min(Math.max(phys.emissiveIntensity * 0.55, 1.1), 2.2);
        phys.emissiveIntensity = capped;
        if (phys.emissive.getHex() === 0) phys.emissive = phys.color.clone();
      }

      mat.dispose();
      return phys;
    });
    obj.material = next.length === 1 ? next[0] : next;
    obj.castShadow = false;
    obj.receiveShadow = false;
  });
}

/**
 * Rim lights only. Never add soft film/card spheres — those read as soapy balls
 * and bury the chrome straps.
 */
export function wrapEmblemWithFilmVolumes(
  pivot: THREE.Object3D,
  skin: EmblemFilmSkin,
  _targetSize = 2.35,
): void {
  if (pivot.getObjectByName("__film_rim")) return;
  void _targetSize;
  const card = skin.card;

  // Strip any leftover soap shells from prior mounts
  for (const child of [...pivot.children]) {
    const n = (child.name || "").toLowerCase();
    if (n.startsWith("__film_volume")) {
      pivot.remove(child);
      child.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry?.dispose?.();
          const mats = Array.isArray(o.material) ? o.material : [o.material];
          mats.forEach((m) => m?.dispose?.());
        }
      });
    }
  }

  const rimA = new THREE.PointLight(0x66e8ff, 1.8, 6.0);
  rimA.position.set(0.7, 0.85, 1.35);
  rimA.name = "__film_rim";
  pivot.add(rimA);
  const rimB = new THREE.PointLight(0xa78bfa, 0.7, 4.6);
  rimB.position.set(-1.05, -0.45, 0.85);
  rimB.name = "__film_rim_b";
  pivot.add(rimB);
  if (card) {
    const rimC = new THREE.PointLight(0xff9a3c, 0.55, 4.0);
    rimC.position.set(0.35, -0.9, 1.1);
    rimC.name = "__film_rim_c";
    pivot.add(rimC);
  }
}

/** Hide peripheral glass soap-orbs; keep woven chrome + tight plasma core. */
export function stripSoapOrbs(root: THREE.Object3D): void {
  root.traverse((obj) => {
    if (!(obj instanceof THREE.Mesh)) return;
    const n = (obj.name || "").toLowerCase();
    const isSoap =
      /_shell$/.test(n) ||
      /node_\d+_shell/.test(n) ||
      /node_\d+_liquid/.test(n) ||
      /__film_volume/.test(n);
    if (isSoap) obj.visible = false;
  });
}

/**
 * After real GLBs mount: chrome sculpture owns the frame.
 * Hide every direct chapter child that is NOT a product emblem pivot.
 * (Gears / iris / beams / mesh-nodes were washing the hero into a soft blob.)
 */
export function muteSkeletonCompetitors(chapterRoot: THREE.Object3D): void {
  for (const child of [...chapterRoot.children]) {
    const n = (child.name || "").toLowerCase();
    if (child.userData?.productEmblemId) continue;
    if (child.userData?.productEmblemMounted) continue;
    if (n.startsWith("emblem_")) continue;
    // Keep only emblem heroes — skeleton scaffold off
    child.visible = false;
  }
  // Also sweep nested non-emblem leftovers that may have been reparented
  chapterRoot.traverse((obj) => {
    if (obj === chapterRoot) return;
    if (obj.userData?.productEmblemId || obj.userData?.productEmblemMounted) return;
    const n = (obj.name || "").toLowerCase();
    if (n.startsWith("emblem_") || n.startsWith("__film_rim") || n.startsWith("__film_volume")) return;
    // Nested under emblem? keep
    let p: THREE.Object3D | null = obj.parent;
    while (p) {
      if (p.userData?.productEmblemId || (p.name || "").toLowerCase().startsWith("emblem_")) return;
      p = p.parent;
    }
    if (
      n.includes("gear") ||
      n.includes("iris") ||
      n.includes("holo") ||
      n.includes("beam") ||
      n.includes("laser") ||
      n.includes("mesh_node") ||
      n.includes("zenith") ||
      n.includes("terrain") ||
      n.includes("platform") ||
      n.includes("pedestal") ||
      n.includes("spire") ||
      n.includes("tower")
    ) {
      obj.visible = false;
    }
  });
}

function loadGlbRaw(relPath: string): Promise<THREE.Group> {
  const hit = cache.get(relPath);
  if (hit) return hit.then((g) => g.clone(true));
  const p = new Promise<THREE.Group>((resolve, reject) => {
    loader.load(
      staticFile(relPath),
      (gltf) => resolve(gltf.scene),
      undefined,
      () => reject(new Error(`product emblem GLB failed: ${relPath}`)),
    );
  });
  cache.set(relPath, p);
  return p.then((g) => g.clone(true));
}

function makeHardChromeMat(colorHex: number): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color: colorHex,
    metalness: 1.0,
    roughness: 0.1,
    clearcoat: 1.0,
    clearcoatRoughness: 0.05,
    envMapIntensity: 3.8,
    specularIntensity: 1.0,
    specularColor: new THREE.Color(0xf0f6ff),
  });
}

/**
 * CENTER hero: the SAME pixels as product cards / film emblems (not Blender GLB tangles).
 * Circular disc + thin chrome rings — look target is the card emblem itself.
 */
export function mountCardChromeHero(
  pivot: THREE.Object3D,
  skin: EmblemFilmSkin,
  targetSize: number,
  accentHex = 0x38e8ff,
): boolean {
  // Prefer emblem crop (card object only) → film still → full card
  const tex = skin.filmA ?? skin.filmB ?? skin.card;
  if (!tex) return false;
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.anisotropy = 8;

  while (pivot.children.length > 0) {
    const ch = pivot.children[0];
    pivot.remove(ch);
  }
  pivot.scale.set(1, 1, 1);

  const root = new THREE.Group();
  root.name = "__card_chrome_hero";

  const r = targetSize * 0.52;
  const faceMat = new THREE.MeshBasicMaterial({
    map: tex,
    toneMapped: false,
    side: THREE.FrontSide,
  });
  // Face camera (+Z): card/film emblem pixels exactly
  const disc = new THREE.Mesh(new THREE.CircleGeometry(r, 64), faceMat);
  disc.name = "__emblem_disc";
  const discBack = new THREE.Mesh(new THREE.CircleGeometry(r, 64), faceMat.clone());
  discBack.rotation.y = Math.PI;
  discBack.name = "__emblem_disc_back";
  root.add(disc, discBack);

  const chrome = makeHardChromeMat(0xdce6f0);
  const gold = makeHardChromeMat(0xe0b84a);
  const rings: Array<{ rr: number; tube: number; rot: [number, number, number]; mat: THREE.MeshPhysicalMaterial }> = [
    { rr: r * 1.08, tube: targetSize * 0.022, rot: [Math.PI / 2, 0.12, 0], mat: chrome },
    { rr: r * 1.02, tube: targetSize * 0.016, rot: [0.35, Math.PI / 2, 0.2], mat: chrome },
    { rr: r * 1.14, tube: targetSize * 0.014, rot: [0.9, 0.4, -0.25], mat: gold },
  ];
  rings.forEach((spec, i) => {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(spec.rr, spec.tube, 12, 96), spec.mat);
    ring.rotation.set(...spec.rot);
    ring.name = `__chrome_ring_${i}`;
    root.add(ring);
  });

  const core = new THREE.PointLight(accentHex, 2.4, targetSize * 2.6);
  core.position.set(0, 0, 0.2);
  core.name = "__film_rim";
  root.add(core);

  pivot.add(root);
  pivot.userData.productEmblemMounted = "card_film_emblem";
  return true;
}

/**
 * Optional capture override (disabled by default). Kept for lab experiments only.
 * Production center path = real sculpture GLB + film skin.
 */
export async function mountCaptureHero(
  pivot: THREE.Object3D,
  captureRel: string,
  targetSize: number,
): Promise<void> {
  const scene = await loadGlbRaw(captureRel);
  mountEmblemGlbIntoPivot(pivot, scene, targetSize);
  pivot.scale.set(1, 1, 1);
  pivot.userData.productEmblemMounted = "capture_override_lab";
}

/**
 * Chapter emblems:
 *  - CENTER = Tripo card-emblem GLB when on disk; else card-pixel disc fallback
 *  - satellites = sculpture GLBs (smaller)
 */
export async function swapChapterEmblemsToGlb(
  chapterRoot: THREE.Object3D,
  opts?: { targetSize?: number; skin?: EmblemFilmSkin; heroId?: ProductEmblemId; accentHex?: number },
): Promise<number> {
  const targetSize = opts?.targetSize ?? 2.35;
  const skin = opts?.skin;
  const heroId = opts?.heroId;
  const accentHex = opts?.accentHex ?? 0x38e8ff;
  const pivots: THREE.Object3D[] = [];
  chapterRoot.traverse((obj) => {
    const id = obj.userData?.productEmblemId as ProductEmblemId | undefined;
    if (id && PRODUCT_EMBLEM_GLB_PATHS[id]) pivots.push(obj);
  });
  if (pivots.length === 0) return 0;

  const pbr = await loadEmblemPbrPack();
  let mounted = 0;

  await Promise.all(
    pivots.map(async (pivot) => {
      const id = pivot.userData.productEmblemId as ProductEmblemId;
      const isHero = !heroId || id === heroId;
      const tripoRel = PRODUCT_EMBLEM_CAPTURE_GLB_PATHS[id];

      // Prefer Tripo card-emblem GLB for hero AND satellites when listed — fail-closed
      if (tripoRel) {
        try {
          const size = isHero ? targetSize : Math.min(targetSize * 0.55, 1.6);
          await mountCaptureHero(pivot, tripoRel, size);
          pivot.userData.productEmblemMounted = isHero
            ? "tripo_card_emblem_v1"
            : "tripo_card_emblem_satellite";
          mounted += 1;
          return;
        } catch (err) {
          const detail = err instanceof Error ? err.message : String(err);
          throw new Error(
            `universe_inside_3d: Tripo capture required for ${id} (${tripoRel}): ${detail}`,
          );
        }
      }

      if (isHero && skin && mountCardChromeHero(pivot, skin, targetSize, accentHex)) {
        mounted += 1;
        return;
      }

      const rel = (pivot.userData.productEmblemGlb as string) || PRODUCT_EMBLEM_GLB_PATHS[id];
      if (!rel) {
        throw new Error(`universe_inside_3d: no sculpture path for ${id}`);
      }
      const scene = await loadGlbRaw(rel);
      polishEmblemMaterials(scene, undefined, pbr);
      stripSoapOrbs(scene);
      const size = Math.min(targetSize * 0.55, 1.6);
      mountEmblemGlbIntoPivot(pivot, scene, size);
      pivot.scale.set(1, 1, 1);
      stripSoapOrbs(pivot);
      pivot.userData.productEmblemMounted = "glb_satellite_cage";
      mounted += 1;
    }),
  );
  muteSkeletonCompetitors(chapterRoot);
  return mounted;
}
