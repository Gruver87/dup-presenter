import * as THREE from "three";
import type { Universe3DSceneId } from "./cameraMath";
import {
  Universe3DPresetId,
  createCrystalSpireCluster,
  createCyberIrisDiaphragm,
  createEnergyTerrain,
  createFacetedGem,
  createGoldenPedestal,
  createHeavyGear,
  createHoloShieldRing,
  createMultiColorStarDust,
  createNebulaSkybox360,
  createPlanetaryOrb,
  createPlasmaArc,
  createVolumetricBeam,
  createZenithOrbitalRing,
  makeCoreEmissiveMat,
  makeEngravedGoldMat,
  makeGunmetalMat,
  makeMirrorChromeMat,
} from "./geometryFactory";
import {
  ProductEmblemId,
  OUTER_PRODUCT_EMBLEMS,
  buildProductEmblem,
} from "./productEmblems";
export { getPresetForScene } from "./geometryFactory";
export type { Universe3DPresetId } from "./geometryFactory";
export type { ProductEmblemId } from "./productEmblems";

export interface AnchorDef {
  id: string;
  label: string;
  sublabel?: string;
  color: string;
  obj: THREE.Object3D;
}

export interface BuiltChapterScene {
  root: THREE.Group;
  anchors: AnchorDef[];
  accentHex: string;
  skyTintHex: number;
  preset: Universe3DPresetId;
  nebulaPalette: [number, number, number];
  dustPalette: number[];
  update: (t: number, progress: number, spatialBlend: number) => void;
}

// ---------------------------------------------------------------------------
// Custom GLSL Shaders (Fresnel Shield + Thin Optical-Fiber Flow)
// ---------------------------------------------------------------------------

export function makeFresnelShieldMaterial(
  colorA: number,
  colorB: number,
  opacity = 0.34,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uPulse: { value: 0 },
      uColorA: { value: new THREE.Color(colorA) },
      uColorB: { value: new THREE.Color(colorB) },
      uOpacity: { value: opacity },
    },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vViewDir;
      varying vec3 vPos;
      uniform float uTime;
      uniform float uPulse;
      void main() {
        vPos = position;
        float ripple = sin(position.y * 5.0 - uTime * 3.4 + position.x * 3.0) * (0.012 + uPulse * 0.03);
        vec3 displaced = position + normal * ripple;
        vec4 mvPos = modelViewMatrix * vec4(displaced, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vViewDir = normalize(-mvPos.xyz);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      varying vec3 vNormal;
      varying vec3 vViewDir;
      varying vec3 vPos;
      uniform float uTime;
      uniform float uPulse;
      uniform vec3 uColorA;
      uniform vec3 uColorB;
      uniform float uOpacity;
      void main() {
        float ndotv = abs(dot(normalize(vNormal), normalize(vViewDir)));
        float fresnel = pow(1.0 - clamp(ndotv, 0.0, 1.0), 2.3);
        float scan = 0.5 + 0.5 * sin(vPos.y * 12.0 - uTime * 4.2);
        float grid = 0.5 + 0.5 * cos(atan(vPos.z, vPos.x) * 16.0 + vPos.y * 6.0);
        vec3 col = mix(uColorA, uColorB, clamp(scan * 0.6 + grid * 0.4, 0.0, 1.0));
        float alpha = clamp((fresnel * 1.15 + scan * 0.12 + uPulse * 0.25) * uOpacity, 0.0, 0.85);
        gl_FragColor = vec4(col * (1.2 + fresnel * 1.3 + uPulse), alpha);
      }
    `,
  });
}

export function makeFlowBeamMaterial(baseHex: number, pulseHex: number, speed = 1.2): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uBase: { value: new THREE.Color(baseHex) },
      uPulse: { value: new THREE.Color(pulseHex) },
      uSpeed: { value: speed },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec2 vUv;
      uniform float uTime;
      uniform vec3 uBase;
      uniform vec3 uPulse;
      uniform float uSpeed;
      void main() {
        float core = exp(-pow((vUv.x - 0.5) * 3.8, 2.0));
        float p1 = smoothstep(0.0, 0.06, fract(vUv.y * 2.0 - uTime * uSpeed))
                 * (1.0 - smoothstep(0.06, 0.22, fract(vUv.y * 2.0 - uTime * uSpeed)));
        float p2 = smoothstep(0.0, 0.04, fract(vUv.y * 4.5 - uTime * uSpeed * 1.7 + 0.37))
                 * (1.0 - smoothstep(0.04, 0.14, fract(vUv.y * 4.5 - uTime * uSpeed * 1.7 + 0.37)));
        vec3 col = mix(uBase * 0.6, uPulse * 1.5, clamp(p1 * 1.15 + p2 * 0.85, 0.0, 1.0));
        float alpha = clamp((0.24 + p1 * 0.72 + p2 * 0.45) * (0.45 + 0.55 * core), 0.0, 0.96);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function addAnchor(
  parent: THREE.Object3D,
  anchors: AnchorDef[],
  id: string,
  label: string,
  sublabel: string | undefined,
  color: string,
  x: number,
  y: number,
  z: number,
): THREE.Object3D {
  const anchor = new THREE.Object3D();
  anchor.position.set(x, y, z);
  parent.add(anchor);
  anchors.push({ id, label, sublabel, color, obj: anchor });
  return anchor;
}

// ---------------------------------------------------------------------------
// Shared 360-Degree Cosmic Surround (Procedural Nebula + Multi-Color Star Dust + Gallery)
// ---------------------------------------------------------------------------

export function build360Chamber(
  skyboxTex: THREE.Texture | null,
  galleryTexA: THREE.Texture | null,
  galleryTexB: THREE.Texture | null,
  accentHex: number,
  skyTintHex: number,
  nebulaPalette: [number, number, number] = [0x1e3a8a, 0x6d28d9, 0xf59e0b],
  dustPalette: number[] = [0xfbbf24, 0x38bdf8, 0x10b981, 0xf43f5e, 0xa855f7],
): { group: THREE.Group; update: (t: number, spatialBlend: number) => void } {
  const group = new THREE.Group();
  group.name = "universe3d_chamber_360";

  // 1) Seamless 360° procedural cosmic nebula dome (blue-violet-gold clouds + star clusters)
  const nebula = createNebulaSkybox360(nebulaPalette[0], nebulaPalette[1], nebulaPalette[2]);
  nebula.mesh.name = "universe3d_chamber_nebula";
  group.add(nebula.mesh);

  // Optional subtle equirectangular observatory texture layered cleanly on top
  let skyMat: THREE.MeshBasicMaterial | null = null;
  if (skyboxTex) {
    skyboxTex.colorSpace = THREE.SRGBColorSpace;
    skyMat = new THREE.MeshBasicMaterial({
      map: skyboxTex,
      side: THREE.BackSide,
      color: skyTintHex,
      transparent: true,
      opacity: 0.28,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const skyMesh = new THREE.Mesh(new THREE.SphereGeometry(41, 48, 32), skyMat);
    skyMesh.renderOrder = -20;
    group.add(skyMesh);
  }

  // 2) Deep orbital horizon compass rails (subtle spatial reference below the scene)
  const horizonGroup = new THREE.Group();
  horizonGroup.name = "universe3d_chamber_horizon";
  horizonGroup.position.y = -3.05;
  for (const [idx, r] of [3.8, 6.4, 9.8].entries()) {
    const rail = new THREE.Mesh(
      new THREE.TorusGeometry(r, idx === 0 ? 0.016 : 0.01, 8, 96),
      new THREE.MeshBasicMaterial({
        color: accentHex,
        transparent: true,
        opacity: idx === 0 ? 0.28 : 0.14,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    rail.rotation.x = Math.PI / 2;
    horizonGroup.add(rail);
  }
  group.add(horizonGroup);

  // 3) Distant 360° curved cinema gallery panels — shell of the main film around the skeleton
  const galleryGroup = new THREE.Group();
  const panelCount = 8;
  const panelRadius = 11.2;
  const panelArc = 0.48;
  const textures = [galleryTexA, galleryTexB].filter(Boolean) as THREE.Texture[];
  if (textures.length > 0) {
    textures.forEach((tx) => {
      tx.colorSpace = THREE.SRGBColorSpace;
    });
    for (let i = 0; i < panelCount; i++) {
      const ang = (i * Math.PI * 2) / panelCount + Math.PI / 8;
      const geo = new THREE.CylinderGeometry(
        panelRadius,
        panelRadius,
        3.4,
        28,
        1,
        true,
        ang - panelArc * 0.5,
        panelArc,
      );
      const uv = geo.attributes.uv;
      for (let k = 0; k < uv.count; k++) uv.setX(k, 1.0 - uv.getX(k));
      uv.needsUpdate = true;
      const panel = new THREE.Mesh(
        geo,
        new THREE.MeshPhysicalMaterial({
          map: textures[i % textures.length],
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.92,
          roughness: 0.1,
          metalness: 0.04,
          clearcoat: 0.8,
          depthWrite: false,
          emissiveMap: textures[i % textures.length],
          emissive: new THREE.Color(0xffffff),
          emissiveIntensity: 0.8,
        }),
      );
      panel.position.y = 0.35 + (i % 2 === 0 ? 0.3 : -0.25);
      galleryGroup.add(panel);
    }
  }
  group.add(galleryGroup);

  // 4) Rich 3D multi-color star dust & sparkling particles (gold, emerald, cyan, crimson)
  const dust = createMultiColorStarDust(840, dustPalette, 2.2, 14.5, 9.5);
  group.add(dust.points);

  return {
    group,
    update: (t, spatialBlend) => {
      group.visible = spatialBlend > 0.01;
      nebula.mat.uniforms.uTime.value = t;
      nebula.mat.uniforms.uOpacity.value = 0.78 * spatialBlend;
      if (skyMat) skyMat.opacity = 0.28 * spatialBlend;
      dust.mat.uniforms.uTime.value = t;
      dust.points.rotation.y = -t * 0.03;
      galleryGroup.rotation.y = t * 0.035;
      horizonGroup.rotation.y = t * 0.015;
    },
  };
}

// ---------------------------------------------------------------------------
// 8 Core Systems Metadata + 7 Outer Repos
// ---------------------------------------------------------------------------

const EIGHT_CORES: { name: string; emblem: ProductEmblemId; color: number; hex: string }[] = [
  { name: "dup-protocol", emblem: "dup-protocol", color: 0x38bdf8, hex: "#38bdf8" },
  { name: "dup-presenter", emblem: "dup-presenter", color: 0xfbbf24, hex: "#fbbf24" },
  { name: "dup-market-radar", emblem: "dup-market-radar", color: 0x10b981, hex: "#10b981" },
  { name: "dup-skill-trust-plane", emblem: "dup-skill-trust-plane", color: 0xa855f7, hex: "#a855f7" },
  { name: "dup-lab", emblem: "dup-lab", color: 0x06b6d4, hex: "#06b6d4" },
  { name: "dup-policy-gate", emblem: "dup-policy-gate", color: 0xf43f5e, hex: "#f43f5e" },
  { name: "dup-protocol-experimental", emblem: "dup-protocol-experimental", color: 0x6366f1, hex: "#6366f1" },
  { name: "dup-evidence-graph", emblem: "dup-evidence-graph", color: 0xf59e0b, hex: "#f59e0b" },
];

const OUTER_SEVEN_REPOS = [
  "dup-agent-skills",
  "dup-content-engine",
  "dup-market-ping",
  "dup-radar-news-mcp",
  "dup-skill-security-scan",
  "dup-skills-eval",
  "absolute-trading-bot-final",
];

// ---------------------------------------------------------------------------
// Dispatcher across all 12 chapters -> 6 Thematic Cinema 3D Presets
// ---------------------------------------------------------------------------

export function buildChapterScene(sceneId: Universe3DSceneId): BuiltChapterScene {
  switch (sceneId) {
    case "u0_genesis_universe":
      return buildPrologueVortex(false);
    case "u7_experimental_lab":
      return buildPrologueVortex(true);
    case "u1_protocol_l1":
      return buildProtocolMesh(false);
    case "u4_trust_plane":
      return buildProtocolMesh(true);
    case "u3_market_radar":
      return buildMarketRadar();
    case "u6_policy_gate":
      return buildPolicyGate(false);
    case "u2_presenter_studio":
      return buildPolicyGate(true);
    case "u8_evidence_graph":
      return buildEvidenceGraph(false);
    case "u5_dup_lab":
      return buildEvidenceGraph(true);
    case "u9_convergence":
      return buildUniverseFinale("u9_convergence");
    case "u10_constellation_15":
      return buildUniverseFinale("u10_constellation_15");
    case "u11_presenter_finale":
    default:
      return buildUniverseFinale("u11_presenter_finale");
  }
}

// ===========================================================================
// PRESET 1: prologue_vortex (u0_genesis_universe + u7_experimental_lab)
// Central blue-white chrome portal ring, swirling golden-cyan light vortex,
// orbiting faceted ruby/diamond crystals & fail-closed Fresnel energy dome.
// ===========================================================================

function buildPrologueVortex(experimentalVariant: boolean): BuiltChapterScene {
  const root = new THREE.Group();
  const anchors: AnchorDef[] = [];
  const updaters: ((t: number) => void)[] = [];

  const primaryCol = experimentalVariant ? 0x6366f1 : 0x38bdf8;
  const secondaryCol = experimentalVariant ? 0xa855f7 : 0xfbbf24;
  const chrome = makeMirrorChromeMat(0xe2e8f0, 0.14);
  const gunmetal = makeGunmetalMat(0x161f2e, 0.24);

  // Massive chrome vertical portal ring + glowing inner rim (Ref #1)
  const portalOuter = new THREE.Mesh(new THREE.TorusGeometry(1.82, 0.16, 20, 96), chrome);
  portalOuter.name = experimentalVariant ? "u7_portal_ring" : "u0_portal_ring";
  root.add(portalOuter);

  const portalFrame = new THREE.Mesh(new THREE.TorusGeometry(2.02, 0.05, 14, 96), gunmetal);
  root.add(portalFrame);

  const portalInnerGlow = new THREE.Mesh(
    new THREE.TorusGeometry(1.66, 0.032, 12, 96),
    makeCoreEmissiveMat(experimentalVariant ? 0x818cf8 : 0xe0f2fe, 2.25),
  );
  root.add(portalInnerGlow);

  // Product emblem hero inside the portal (experimental knot / labs hub) — main-film scale
  const heroEmblem = buildProductEmblem(experimentalVariant ? "dup-protocol-experimental" : "dup-labs-hub");
  heroEmblem.group.scale.setScalar(1.0);
  heroEmblem.group.name = experimentalVariant ? "emblem_u7_core" : "emblem_u0_core";
  root.add(heroEmblem.group);
  updaters.push(heroEmblem.update);

  // Horizontal swirling fire-gold & electric-cyan accretion vortex rings (Ref #1)
  const vortexGroup = new THREE.Group();
  vortexGroup.rotation.z = 0.16;
  root.add(vortexGroup);
  const vortexRings: THREE.Mesh[] = [];
  const vSpecs = [
    { r: 2.35, tube: 0.045, col: secondaryCol, em: 1.75 },
    { r: 2.85, tube: 0.035, col: primaryCol, em: 1.85 },
    { r: 3.45, tube: 0.025, col: 0x38bdf8, em: 1.55 },
    { r: 4.05, tube: 0.018, col: secondaryCol, em: 1.45 },
  ];
  vSpecs.forEach((vs, i) => {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(vs.r, vs.tube, 12, 128),
      makeCoreEmissiveMat(vs.col, vs.em),
    );
    ring.rotation.x = Math.PI / 2 + (i % 2 === 0 ? 0.06 : -0.08);
    vortexGroup.add(ring);
    vortexRings.push(ring);
  });

  // Translucent Fail-Closed Fresnel energy barrier
  const shieldMat = makeFresnelShieldMaterial(primaryCol, secondaryCol, 0.34);
  const shield = new THREE.Mesh(new THREE.SphereGeometry(2.25, 36, 28), shieldMat);
  root.add(shield);

  // Zenith orbital ring anchoring the 360° top skyline
  const zenith = createZenithOrbitalRing(4.2, 2.75, primaryCol, experimentalVariant ? "u7_zenith_ring" : "u0_zenith_ring");
  root.add(zenith.group);
  updaters.push(zenith.update);

  // All 8 product emblems orbiting the vortex (full card set, not placeholders)
  const orbitGroup = new THREE.Group();
  orbitGroup.name = experimentalVariant ? "u7_orbit_group" : "u0_orbit_track";
  root.add(orbitGroup);
  const sats: { group: THREE.Group; update: (t: number) => void }[] = [];
  EIGHT_CORES.forEach((c, idx) => {
    const ang = (idx * Math.PI * 2) / 8;
    const r = 3.25 + (idx % 2) * 0.45;
    const y = Math.sin(ang * 2) * 0.5;
    const sat = buildProductEmblem(c.emblem);
    sat.group.scale.setScalar(0.38);
    sat.group.position.set(Math.cos(ang) * r, y, Math.sin(ang) * r);
    sat.group.name = `u0_sat_${idx}`;
    orbitGroup.add(sat.group);
    sats.push(sat);
    if (!experimentalVariant && (idx === 0 || idx === 2 || idx === 5)) {
      addAnchor(sat.group, anchors, `sat-${idx}`, c.name.toUpperCase(), undefined, c.hex, 0, 0.56, 0);
    }
  });

  // 14 floating faceted crimson ruby shards deflecting off the Fail-Closed barrier
  const shards: { mesh: THREE.Group; dir: THREE.Vector3; phase: number }[] = [];
  for (let i = 0; i < 14; i++) {
    const sh = createFacetedGem(0.18, 0x991b1b, 0xff1e42, 0xff6b81, "diamond", 2.1, `u0_ruby_${i}`);
    const phi = (i * 2.39996) % (Math.PI * 2);
    const elev = ((i % 5) - 2) * 0.3;
    const dir = new THREE.Vector3(Math.cos(phi) * Math.cos(elev), Math.sin(elev), Math.sin(phi) * Math.cos(elev)).normalize();
    root.add(sh);
    shards.push({ mesh: sh, dir, phase: i / 14 });
  }

  // Dual axial volumetric light rays bursting from the portal center
  const rayTop = createVolumetricBeam(
    new THREE.Vector3(0, 0.2, 0),
    new THREE.Vector3(0, 3.6, 0),
    0.045,
    0.42,
    primaryCol,
    1.85,
    "u0_portal_ray_top",
  );
  const rayBot = createVolumetricBeam(
    new THREE.Vector3(0, -0.2, 0),
    new THREE.Vector3(0, -3.2, 0),
    0.045,
    0.42,
    secondaryCol,
    1.75,
    "u0_portal_ray_bot",
  );
  root.add(rayTop.group, rayBot.group);
  updaters.push(rayTop.update, rayBot.update);

  if (experimentalVariant) {
    // Clearly separated emerald PROD PIN isolation ring
    const prodRing = new THREE.Mesh(
      new THREE.TorusGeometry(4.45, 0.055, 14, 96),
      makeCoreEmissiveMat(0x10b981, 1.8),
    );
    prodRing.rotation.x = Math.PI / 2;
    root.add(prodRing);
    addAnchor(root, anchors, "evm", "EVM + ФАЗЗИНГ + РЕОРГИ", "R&D РЕАКТОР", "#818cf8", 0, 1.85, 0);
    addAnchor(root, anchors, "dome", "ИЗОЛИРОВАННЫЙ КУПОЛ", "ЗАЩИТА ОТ ДАЛЬНИХ АТАК", "#38bdf8", 2.25, 0.65, 0);
    addAnchor(root, anchors, "prod", "ПРОМЫШЛЕННАЯ СЕТЬ ОТДЕЛЕНА", "FEATURE_LONG_RANGE = OFF", "#34d399", -3.9, -0.2, 0.8);
  } else {
    addAnchor(root, anchors, "core", "СУВЕРЕННОЕ ЯДРО", "DUP LABS · FAIL-CLOSED", "#38e8ff", 0, 2.05, 0);
    addAnchor(root, anchors, "shield", "БАРЬЕР FAIL-CLOSED", "ОТКАЗ ВМЕСТО ЛОЖНОГО ЗЕЛЁНОГО", "#7dd3fc", 2.35, 0.65, 0.35);
  }

  return {
    root,
    anchors,
    accentHex: experimentalVariant ? "#818cf8" : "#38e8ff",
    skyTintHex: experimentalVariant ? 0x3f438c : 0x4862a8,
    preset: "prologue_vortex",
    nebulaPalette: experimentalVariant ? [0x312e81, 0x7e22ce, 0x38bdf8] : [0x1d4ed8, 0x7e22ce, 0xf59e0b],
    dustPalette: [0x38bdf8, 0xfbbf24, 0xf43f5e, 0xa855f7, 0xffffff],
    update: (t, _p, spatialBlend) => {
      root.scale.setScalar(0.01 + spatialBlend * 0.99);
      portalOuter.rotation.y = Math.sin(t * 0.35) * 0.25;
      portalInnerGlow.rotation.y = portalOuter.rotation.y;
      vortexGroup.rotation.y = t * 0.42;
      vortexRings.forEach((r, i) => {
        r.rotation.z = t * (i % 2 === 0 ? 0.5 : -0.35);
      });
      orbitGroup.rotation.y = t * 0.24;
      sats.forEach((s) => s.update(t));
      shieldMat.uniforms.uTime.value = t;
      shieldMat.uniforms.uPulse.value = 0.22 + 0.25 * Math.sin(t * 3.8);
      shards.forEach((sh) => {
        const cyc = (t * 0.52 + sh.phase) % 1;
        const r = cyc < 0.55 ? THREE.MathUtils.lerp(4.95, 2.35, cyc / 0.55) : THREE.MathUtils.lerp(2.35, 4.65, (cyc - 0.55) / 0.45);
        sh.mesh.position.copy(sh.dir).multiplyScalar(r);
        sh.mesh.rotation.set(t * 2.4, t * 1.9, t);
        sh.mesh.scale.setScalar(cyc < 0.55 ? 1.0 : Math.max(0.15, 1.0 - (cyc - 0.55) * 1.7));
      });
      updaters.forEach((fn) => fn(t));
    },
  };
}

// ===========================================================================
// PRESET 2: protocol_mesh (u1_protocol_l1 + u4_trust_plane)
// Dark gunmetal mechanical platform with heavy beveled gears around perimeter,
// golden interlocking clockwork gears, and 3 faceted sapphire/amethyst icosahedra
// connected by jagged crackling plasma lightning arcs (Refs #3, #5, #9).
// ===========================================================================

function buildProtocolMesh(trustVariant: boolean): BuiltChapterScene {
  const root = new THREE.Group();
  const anchors: AnchorDef[] = [];
  const updaters: ((t: number) => void)[] = [];

  const gunmetal = makeGunmetalMat(0x131a26, 0.24);
  const chrome = makeMirrorChromeMat(0xcbd5e1, 0.16);
  const gold = makeEngravedGoldMat(0xd99b26, 0.22);

  const mainCol = trustVariant ? 0xa855f7 : 0x0ea5e9;
  const edgeCol = trustVariant ? 0x34d399 : 0x38e8ff;

  // Heavy dark mechanical base deck with 4 massive perimeter gears (Ref #5)
  const deck = new THREE.Mesh(new THREE.CylinderGeometry(3.55, 3.85, 0.28, 12), gunmetal);
  deck.position.y = -1.62;
  deck.name = trustVariant ? "u4_mech_platform" : "u1_reactor_platform";
  root.add(deck);

  const deckNeon = new THREE.Mesh(
    new THREE.TorusGeometry(3.48, 0.025, 10, 72),
    makeCoreEmissiveMat(mainCol, 1.8),
  );
  deckNeon.rotation.x = Math.PI / 2;
  deckNeon.position.y = -1.46;
  root.add(deckNeon);

  const perimeterGears: THREE.Group[] = [];
  for (let i = 0; i < 4; i++) {
    const ang = (i * Math.PI) / 2 + Math.PI / 4;
    const pg = createHeavyGear(1.18, 0.42, 22, 0.24, gunmetal, mainCol, `u1_deck_gear_${i}`);
    pg.rotation.x = Math.PI / 2;
    pg.position.set(Math.cos(ang) * 3.1, -1.38, Math.sin(ang) * 3.1);
    root.add(pg);
    perimeterGears.push(pg);
  }

  // Side gears only (scaffold) — chrome ribbon GLB owns the center
  const gearSideA = createHeavyGear(
    0.72,
    0.26,
    18,
    0.16,
    trustVariant ? gunmetal : gold,
    mainCol,
    "u1_gear_2",
  );
  gearSideA.position.set(-2.05, 0.55, -0.55);
  const gearSideB = createHeavyGear(
    0.72,
    0.26,
    18,
    0.16,
    chrome,
    edgeCol,
    "u1_gear_3",
  );
  gearSideB.position.set(2.05, -0.45, -0.55);
  root.add(gearSideA, gearSideB);

  // Product emblem hero — REAL chrome-ribbon mass (camera must see straps, not sit inside plasma)
  const heartEmblem = buildProductEmblem(trustVariant ? "dup-skill-trust-plane" : "dup-protocol");
  heartEmblem.group.scale.setScalar(1.65);
  heartEmblem.group.position.y = 0.45;
  heartEmblem.group.name = trustVariant ? "emblem_u4_heart_crystal" : "emblem_u1_core_crystal";
  root.add(heartEmblem.group);
  updaters.push(heartEmblem.update);

  // Sacred holographic calibration dial around the central mechanism (Ref #9)
  const holo = createHoloShieldRing(1.38, edgeCol, mainCol, trustVariant ? "u4_holo_dial" : "u1_holo_dial");
  root.add(holo.mesh);
  updaters.push(holo.update);

  // 3 large faceted blue/amethyst icosahedral validator crystals on 360° orbit (Ref #5)
  const meshPts: THREE.Vector3[] = [];
  const meshNodes: THREE.Group[] = [];
  for (let i = 0; i < 3; i++) {
    const ang = (i * Math.PI * 2) / 3 + Math.PI / 6;
    const pt = new THREE.Vector3(Math.cos(ang) * 2.75, 0.12 + (i - 1) * 0.25, Math.sin(ang) * 2.75);
    meshPts.push(pt);

    const ped = createGoldenPedestal(0.42, 0.45, mainCol, `u1_node_ped_${i}`);
    ped.position.set(pt.x, -1.48, pt.z);
    root.add(ped);

    const nodeGem = createFacetedGem(
      0.52,
      trustVariant ? 0x4c1d95 : 0x075985,
      mainCol,
      edgeCol,
      "icosa",
      2.25,
      `u1_mesh_node_${i}`,
    );
    nodeGem.position.copy(pt);
    root.add(nodeGem);
    meshNodes.push(nodeGem);

    // Vertical volumetric stabilizer beam from pedestal to crystal
    const vBeam = createVolumetricBeam(
      new THREE.Vector3(pt.x, -1.02, pt.z),
      pt,
      0.025,
      0.18,
      mainCol,
      1.65,
      `u1_node_beam_${i}`,
    );
    root.add(vBeam.group);
    updaters.push(vBeam.update);
  }

  // Crackling jagged plasma lightning arcs linking all 3 icosahedra & the center (Ref #5)
  for (let i = 0; i < 3; i++) {
    const a = meshPts[i];
    const b = meshPts[(i + 1) % 3];
    const arcOuter = createPlasmaArc(a, b, edgeCol, 18, 0.22, i + 1, `u1_mesh_link_${i}`);
    const arcInner = createPlasmaArc(new THREE.Vector3(0, 0, 0), a, mainCol, 14, 0.16, i + 10, `u1_core_arc_${i}`);
    root.add(arcOuter.group, arcInner.group);
    updaters.push(arcOuter.update, arcInner.update);
  }

  // Zenith mechanical orbital halo above the mesh
  const zenith = createZenithOrbitalRing(3.6, 2.55, mainCol, "u1_zenith_ring");
  root.add(zenith.group);
  updaters.push(zenith.update);

  if (trustVariant) {
    addAnchor(root, anchors, "vault", "SKILL TRUST PLANE", "АМЕТИСТОВОЕ ХРАНИЛИЩЕ", "#c084fc", 0, 1.85, 0);
    addAnchor(meshNodes[0], anchors, "valid", "АТТЕСТОВАННЫЙ ПАСПОРТ", "ZERO-KEY VERIFIED", "#34d399", 0, 0.72, 0);
    addAnchor(meshNodes[2], anchors, "reject", "ПОДДЕЛЬНЫЙ ОСКОЛОК", "ЗАБЛОКИРОВАНО НА ВХОДЕ", "#ff4d6d", 0, 0.72, 0);
  } else {
    addAnchor(root, anchors, "rust", "RUST HOTPATH + ROCKSDB", "ТОЧНАЯ КРИПТО-МЕХАНИКА", "#38e8ff", 0, 1.75, 0);
    addAnchor(meshNodes[0], anchors, "mesh0", "LIBP2P NODE 01", "3-NODE QUORUM MESH", "#38bdf8", 0, 0.72, 0);
    addAnchor(meshNodes[1], anchors, "mesh1", "LIBP2P NODE 02", "FAIL-CLOSED CONSENSUS", "#7dd3fc", 0, 0.72, 0);
  }

  return {
    root,
    anchors,
    accentHex: trustVariant ? "#a855f7" : "#38bdf8",
    skyTintHex: trustVariant ? 0x5c368a : 0x2f5f9e,
    preset: "protocol_mesh",
    nebulaPalette: trustVariant ? [0x4c1d95, 0x0f766e, 0xc084fc] : [0x0c4a6e, 0x312e81, 0x38bdf8],
    dustPalette: trustVariant ? [0xa855f7, 0x34d399, 0xfbbf24, 0xffffff] : [0x38bdf8, 0xfbbf24, 0x60a5fa, 0xffffff],
    update: (t, _p, spatialBlend) => {
      root.scale.setScalar(0.01 + spatialBlend * 0.99);
      gearSideA.rotation.z = -t * 1.05;
      gearSideB.rotation.z = -t * 1.05;
      perimeterGears.forEach((g, i) => {
        g.rotation.z = t * (i % 2 === 0 ? 0.35 : -0.35);
      });
      meshNodes.forEach((nd, i) => {
        nd.rotation.y = t * 0.85 + i * 1.1;
        nd.rotation.x = Math.sin(t * 0.6 + i) * 0.25;
      });
      updaters.forEach((fn) => fn(t));
    },
  };
}

// ===========================================================================
// PRESET 3: market_radar (u3_market_radar)
// Sculpted glowing emerald wave terrain + hard crimson perimeter barrier with
// crackling red discharges, 5 faceted emerald crystal spire clusters (ZERO
// smooth cylinders), zenith metallic orbital ring with vertical golden/red
// volumetric scanner beams & criss-crossing green lasers (Refs #7, #8).
// ===========================================================================

function buildMarketRadar(): BuiltChapterScene {
  const root = new THREE.Group();
  const anchors: AnchorDef[] = [];
  const updaters: ((t: number) => void)[] = [];

  // 1) Wave-sculpted glowing emerald energy terrain + crimson perimeter lightning barrier (Ref #8)
  const terrain = createEnergyTerrain(3.35, 0x10b981, 0xff1e42, "u3_reactor_platform");
  terrain.group.position.y = -1.35;
  root.add(terrain.group);
  updaters.push(terrain.update);

  // 2) Market-radar product emblem — thick chrome/emerald volume matching main film
  const radarEmblem = buildProductEmblem("dup-market-radar");
  radarEmblem.group.position.y = 0.55;
  radarEmblem.group.scale.setScalar(1.05);
  radarEmblem.group.name = "emblem_u3_gyro_outer";
  root.add(radarEmblem.group);
  updaters.push(radarEmblem.update);

  // 3) 5 faceted emerald crystal spire clusters emerging from the wave landscape (replaces smooth cylinders!)
  const assets = [
    { sym: "BTC", h: 1.85, r: 0.28 },
    { sym: "ETH", h: 1.55, r: 0.25 },
    { sym: "SOL", h: 2.05, r: 0.3 },
    { sym: "HYPE", h: 1.68, r: 0.26 },
    { sym: "BNB", h: 1.42, r: 0.24 },
  ];
  const towers: THREE.Group[] = [];
  assets.forEach((a, i) => {
    const ang = (i * Math.PI * 2) / 5;
    const rad = 2.28;
    const rx = Math.cos(ang) * rad;
    const rz = Math.sin(ang) * rad;
    const cluster = createCrystalSpireCluster(
      a.h,
      a.r,
      0x064e3b,
      0x10b981,
      0x34d399,
      i * 17 + 3,
      `u3_tower_${i}`,
      false,
    );
    cluster.position.set(rx, -1.28, rz);
    root.add(cluster);
    towers.push(cluster);

    // Golden energy ring halo + vertical volumetric scanner ray dropping from zenith onto each spire (Ref #8)
    const skyHalo = new THREE.Mesh(
      new THREE.TorusGeometry(0.48, 0.022, 10, 48),
      makeCoreEmissiveMat(i === 2 ? 0xff3b5c : 0xfbbf24, 1.9),
    );
    skyHalo.rotation.x = Math.PI / 2;
    skyHalo.position.set(rx, 2.15 + (i % 2) * 0.25, rz);
    root.add(skyHalo);

    const dropRay = createVolumetricBeam(
      new THREE.Vector3(rx, -1.15 + a.h, rz),
      new THREE.Vector3(rx, 2.35, rz),
      0.028,
      0.24,
      i === 2 ? 0xff2e55 : 0xfbbf24,
      1.75,
      `u3_scanner_ray_${i}`,
    );
    root.add(dropRay.group);
    updaters.push(dropRay.update);

    if (i === 0 || i === 2) {
      addAnchor(cluster, anchors, `asset-${i}`, `SPOT ${a.sym}`, "ИМПУЛЬС + ФАНДИНГ", "#34d399", 0, a.h + 0.45, 0);
    }
  });

  // 4) Massive metallic zenith orbital ring overhead + central vertical golden beacon (Ref #8)
  const zenith = createZenithOrbitalRing(3.45, 2.55, 0xfbbf24, "u3_zenith_ring");
  root.add(zenith.group);
  updaters.push(zenith.update);

  const centralGoldBeam = createVolumetricBeam(
    new THREE.Vector3(0, -1.25, 0),
    new THREE.Vector3(0, 3.35, 0),
    0.055,
    0.38,
    0xfbbf24,
    2.05,
    "u3_central_golden_beam",
  );
  root.add(centralGoldBeam.group);
  updaters.push(centralGoldBeam.update);

  // 5) Criss-crossing green volumetric scanning lasers sweeping across the crystal field (Ref #8)
  const crossLaserA = createVolumetricBeam(
    new THREE.Vector3(-3.4, -0.35, -1.2),
    new THREE.Vector3(3.4, 2.1, 1.4),
    0.022,
    0.16,
    0x10b981,
    2.1,
    "u3_laser_a",
  );
  const crossLaserB = createVolumetricBeam(
    new THREE.Vector3(3.2, -0.25, -1.6),
    new THREE.Vector3(-3.1, 1.9, 1.8),
    0.022,
    0.16,
    0x34d399,
    2.1,
    "u3_laser_b",
  );
  root.add(crossLaserA.group, crossLaserB.group);
  updaters.push(crossLaserA.update, crossLaserB.update);

  // 6) Floating faceted telemetry crystal relays for Telegram & PWA (replaces flat rectangular boxes)
  const tgPos = new THREE.Vector3(-1.9, 1.95, -0.85);
  const pwaPos = new THREE.Vector3(1.9, 1.95, 0.85);
  for (const [id, pos, lbl] of [
    ["tg", tgPos, "TELEGRAM ДАЙДЖЕСТ"],
    ["pwa", pwaPos, "МОБИЛЬНЫЙ PWA КОКПИТ"],
  ] as const) {
    const relay = createFacetedGem(0.26, 0x0c4a6e, 0x38bdf8, 0x7dd3fc, "diamond", 2.15, `u3_terminal_${id}`);
    relay.position.copy(pos);
    root.add(relay);
    const fiber = createVolumetricBeam(new THREE.Vector3(0, 0.2, 0), pos, 0.012, 0.065, 0x34d399, 1.7, `u3_fiber_${id}`);
    root.add(fiber.group);
    updaters.push(fiber.update);
    addAnchor(relay, anchors, id, lbl, undefined, "#38e8ff", 0, 0.5, 0);
  }

  addAnchor(root, anchors, "nofut", "NO FUTURES AUTO", "КРАСНЫЙ КОНТУР · ЗАБЛОКИРОВАНО", "#ff4d6d", 0, -1.35, 3.15);

  return {
    root,
    anchors,
    accentHex: "#10b981",
    skyTintHex: 0x1d5e4c,
    preset: "market_radar",
    nebulaPalette: [0x064e3b, 0x0f172a, 0xfbbf24],
    dustPalette: [0x10b981, 0xfbbf24, 0xff2e55, 0x34d399, 0xffffff],
    update: (t, _p, spatialBlend) => {
      root.scale.setScalar(0.01 + spatialBlend * 0.99);
      towers.forEach((tw, i) => {
        tw.scale.y = 0.92 + 0.14 * Math.sin(t * 2.2 + i * 1.2);
      });
      updaters.forEach((fn) => fn(t));
    },
  };
}

// ===========================================================================
// PRESET 4: policy_gate (u6_policy_gate + u2_presenter_studio)
// Dark concentric 18-blade gunmetal cyber-diaphragm with crimson energy conduits,
// central golden-emerald holographic shield & piercing green volumetric laser
// (Ref #11) | Golden clockwork optics variant inside amber crystal (Refs #4, #6).
// ===========================================================================

function buildPolicyGate(presenterVariant: boolean): BuiltChapterScene {
  const root = new THREE.Group();
  const anchors: AnchorDef[] = [];
  const updaters: ((t: number) => void)[] = [];

  const accent = presenterVariant ? 0xfbbf24 : 0xff1e42;
  const laserCol = presenterVariant ? 0xfbbf24 : 0x10b981;

  // Thin dark iris RIM only — chrome GLB is the hero, not plastic blades
  const iris = createCyberIrisDiaphragm(
    3.15,
    18,
    accent,
    presenterVariant ? "u2_optics_iris" : "u6_iris_diaphragm",
  );
  iris.group.scale.setScalar(1.0);
  root.add(iris.group);

  // REAL chrome-ribbon / amber cage emblem — framed in view, straps readable
  const gateEmblem = buildProductEmblem(presenterVariant ? "dup-presenter" : "dup-policy-gate");
  gateEmblem.group.scale.setScalar(presenterVariant ? 1.7 : 1.45);
  gateEmblem.group.position.z = 0.05;
  gateEmblem.group.name = presenterVariant ? "emblem_u2_optics_lens" : "emblem_u6_holo_shield";
  root.add(gateEmblem.group);
  updaters.push(gateEmblem.update);

  // Thin holographic calibration dial framing the emblem (behind sculpture)
  const holoShield = createHoloShieldRing(
    2.05,
    0xfbbf24,
    laserCol,
    presenterVariant ? "u2_optics_dial" : "u6_holo_dial",
  );
  holoShield.mesh.position.z = -0.45;
  root.add(holoShield.mesh);
  updaters.push(holoShield.update);

  // Soft side rays only — NO white piercing beam through chrome core
  const mainLaser = createVolumetricBeam(
    new THREE.Vector3(0, 0, 4.6),
    new THREE.Vector3(0, 0, -4.6),
    0.018,
    0.12,
    laserCol,
    0.55,
    presenterVariant ? "u2_cinema_beam" : "u6_spot_laser",
  );
  root.add(mainLaser.group);
  updaters.push(mainLaser.update);

  // Surrounding kinetic armor gears & amber/crimson energy conduits
  const goldMat = makeEngravedGoldMat(0xd99b26, 0.2);
  const gunmetal = makeGunmetalMat(0x141b26, 0.25);
  const flankGears: THREE.Group[] = [];
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2 + Math.PI / 4;
    const fg = createHeavyGear(
      0.88,
      0.32,
      20,
      0.18,
      presenterVariant ? goldMat : gunmetal,
      accent,
      `u6_flank_gear_${i}`,
    );
    fg.position.set(Math.cos(a) * 2.85, Math.sin(a) * 2.85, -0.25);
    root.add(fg);
    flankGears.push(fg);
  }

  // Faceted perimeter crystals / deflecting leveraged-order crimson shards
  const projectiles: { mesh: THREE.Group; x: number; y: number; phase: number }[] = [];
  for (let i = 0; i < 12; i++) {
    const ang = (i * Math.PI * 2) / 12;
    const rad = 1.05 + (i % 3) * 0.42;
    const shard = createFacetedGem(
      0.16,
      presenterVariant ? 0xb45309 : 0x991b1b,
      accent,
      0xffffff,
      "diamond",
      2.2,
      `u6_shard_${i}`,
    );
    root.add(shard);
    projectiles.push({ mesh: shard, x: Math.cos(ang) * rad, y: Math.sin(ang) * rad, phase: i / 12 });
  }

  // Radial plasma arcs crackling along the outer diaphragm frame
  for (let i = 0; i < 4; i++) {
    const a0 = (i * Math.PI) / 2;
    const a1 = a0 + Math.PI / 2;
    const arc = createPlasmaArc(
      new THREE.Vector3(Math.cos(a0) * 2.45, Math.sin(a0) * 2.45, 0.18),
      new THREE.Vector3(Math.cos(a1) * 2.45, Math.sin(a1) * 2.45, 0.18),
      accent,
      14,
      0.15,
      i + 5,
      `u6_arc_${i}`,
    );
    root.add(arc.group);
    updaters.push(arc.update);
  }

  if (presenterVariant) {
    // No soft amber octahedron cage — REAL chrome-ribbon GLB is the hero silhouette
    addAnchor(root, anchors, "optics", "3D OPTICS & CLOCKWORK", "ЗОЛОТАЯ ДИАФРАГМА", "#fbbf24", 0, 2.55, 0);
    addAnchor(root, anchors, "master", "FULL HD + AUDIO QA", "АВТОНОМНЫЙ РЕНДЕР", "#38e8ff", 0, -2.15, 0);
  } else {
    addAnchor(root, anchors, "vault", "КИБЕР-ДИАФРАГМА", "HARD PRE-ORDER FIREWALL", "#f43f5e", 0, 2.55, 0);
    addAnchor(root, anchors, "blocked", "ПЛЕЧО И ФЬЮЧЕРСЫ", "ОТКЛОНЕНО ЗАТВОРОМ", "#ff4d6d", -2.35, -1.35, 1.1);
    addAnchor(root, anchors, "spot", "СПОТОВЫЙ ЛУЧ + ПЕЧАТЬ АУДИТА", "В ПРЕДЕЛАХ ЛИМИТОВ", "#34d399", 0, 0.95, -1.6);
  }

  return {
    root,
    anchors,
    accentHex: presenterVariant ? "#fbbf24" : "#f43f5e",
    skyTintHex: presenterVariant ? 0x80551d : 0x732032,
    preset: "policy_gate",
    nebulaPalette: presenterVariant ? [0x78350f, 0x9a3412, 0xfbbf24] : [0x4c0519, 0x0f172a, 0x10b981],
    dustPalette: presenterVariant ? [0xfbbf24, 0xf59e0b, 0x38bdf8, 0xffffff] : [0xff2e55, 0x10b981, 0xfbbf24, 0xffffff],
    update: (t, _p, spatialBlend) => {
      root.scale.setScalar(0.01 + spatialBlend * 0.99);
      const openFactor = 0.5 + 0.5 * Math.sin(t * 1.4);
      iris.update(t, openFactor);
      flankGears.forEach((g, i) => {
        g.rotation.z = t * (i % 2 === 0 ? 0.85 : -0.85);
      });
      projectiles.forEach((pr) => {
        const cyc = (t * 0.72 + pr.phase) % 1;
        const z = cyc < 0.55 ? THREE.MathUtils.lerp(4.2, 0.45, cyc / 0.55) : THREE.MathUtils.lerp(0.45, 3.2, (cyc - 0.55) / 0.45);
        const spread = cyc < 0.55 ? 1.0 : 1.0 + (cyc - 0.55) * 1.75;
        pr.mesh.position.set(pr.x * spread, pr.y * spread, z);
        pr.mesh.rotation.set(t * 2.5, t * 2.0, t);
        pr.mesh.scale.setScalar(cyc < 0.55 ? 1.0 : Math.max(0.15, 1.0 - (cyc - 0.55) * 1.8));
      });
      updaters.forEach((fn) => fn(t));
    },
  };
}

// ===========================================================================
// PRESET 5: evidence_graph (u8_evidence_graph + u5_dup_lab)
// Engraved golden hexagonal pedestals firing powerful vertical golden volumetric
// scanner beams, floating amethyst & turquoise diamond crystals, central emerald
// energy sphere in golden astrolabe (Ref #10 & Evidence Graph).
// ===========================================================================

function buildEvidenceGraph(labLotusVariant: boolean): BuiltChapterScene {
  const root = new THREE.Group();
  const anchors: AnchorDef[] = [];
  const updaters: ((t: number) => void)[] = [];

  const gold = makeEngravedGoldMat(0xd99b26, 0.2);
  const chrome = makeMirrorChromeMat(0xe2e8f0, 0.14);

  // Outer astrolabe rings framing the product emblem hero
  const astro1 = new THREE.Mesh(new THREE.TorusGeometry(1.95, 0.048, 14, 96), labLotusVariant ? chrome : gold);
  const astro2 = new THREE.Mesh(new THREE.TorusGeometry(1.62, 0.036, 14, 96), gold);
  astro2.rotation.x = Math.PI / 2;
  root.add(astro1, astro2);

  // Lab lotus / Evidence graph product emblem — volumetric main-film hero
  const graphEmblem = buildProductEmblem(labLotusVariant ? "dup-lab" : "dup-evidence-graph");
  graphEmblem.group.scale.setScalar(1.05);
  graphEmblem.group.name = labLotusVariant ? "emblem_u5_lotus_core" : "emblem_u8_emerald_sphere";
  root.add(graphEmblem.group);
  updaters.push(graphEmblem.update);

  // Central vertical pillar beam shooting skyward
  const centerBeam = createVolumetricBeam(
    new THREE.Vector3(0, -1.65, 0),
    new THREE.Vector3(0, 3.65, 0),
    0.055,
    0.42,
    labLotusVariant ? 0x06b6d4 : 0xfbbf24,
    2.0,
    labLotusVariant ? "u5_portal_beam" : "u8_central_scanner",
  );
  root.add(centerBeam.group);
  updaters.push(centerBeam.update);

  // 6 engraved golden hexagonal pedestals in 360° ring with vertical golden scanner beams
  // + floating amethyst & turquoise diamond crystals (or blue crystal obelisks in u5_dup_lab)
  const floatingGems: THREE.Group[] = [];
  for (let i = 0; i < 6; i++) {
    const ang = (i * Math.PI * 2) / 6 + Math.PI / 6;
    const rad = 2.95;
    const px = Math.cos(ang) * rad;
    const pz = Math.sin(ang) * rad;

    const beamCol = labLotusVariant ? 0x38bdf8 : 0xfbbf24;
    const ped = createGoldenPedestal(0.46, 0.68, beamCol, `u8_pedestal_${i}`);
    ped.position.set(px, -1.75, pz);
    root.add(ped);

    // Tall vertical volumetric golden/cyan scanner column rising from each pedestal
    const scanner = createVolumetricBeam(
      new THREE.Vector3(px, -1.05, pz),
      new THREE.Vector3(px, 2.85, pz),
      0.036,
      0.28,
      beamCol,
      1.85,
      `u8_scanner_beam_${i}`,
    );
    root.add(scanner.group);
    updaters.push(scanner.update);

    if (labLotusVariant) {
      // Faceted glowing sapphire crystal obelisk seated on the pedestal (Ref #10)
      const spire = createCrystalSpireCluster(1.25, 0.26, 0x075985, 0x38bdf8, 0xe0f2fe, i * 11, `u5_crystal_${i}`, true);
      spire.position.set(px, -1.12, pz);
      root.add(spire);
      floatingGems.push(spire);
    } else {
      // Alternating amethyst purple & turquoise diamond crystals levitating inside each golden beam
      const isAmethyst = i % 2 === 0;
      const gem = createFacetedGem(
        0.42,
        isAmethyst ? 0x581c87 : 0x0f766e,
        isAmethyst ? 0xa855f7 : 0x2dd4bf,
        0xffffff,
        "diamond",
        2.3,
        `u8_diamond_${i}`,
      );
      gem.position.set(px, 0.35 + (i % 2) * 0.45, pz);
      root.add(gem);
      floatingGems.push(gem);
    }

    // Optical-fiber verification link into center sphere
    const link = createVolumetricBeam(
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3(px, 0.2, pz),
      0.012,
      0.06,
      beamCol,
      1.45,
      `u8_proof_link_${i}`,
    );
    root.add(link.group);
    updaters.push(link.update);
  }

  // Zenith golden orbital ring tying the 6 scanner columns together
  const zenith = createZenithOrbitalRing(3.35, 2.75, labLotusVariant ? 0x38bdf8 : 0xfbbf24, "u8_zenith_ring");
  root.add(zenith.group);
  updaters.push(zenith.update);

  if (labLotusVariant) {
    addAnchor(root, anchors, "lotus", "DUP-LAB PORTAL", "ХРУСТАЛЬНЫЙ ЛОТОС · 1 КОМАНДА", "#00f5d4", 0, 1.95, 0);
    addAnchor(floatingGems[0], anchors, "mcp", "ЛОКАЛЬНЫЙ MCP УЗЕЛ", "WIN / LINUX / MACOS", "#38bdf8", 0, 1.55, 0);
  } else {
    addAnchor(root, anchors, "judge", "EVIDENCE GRAPH", "CLAIM ↔ DISK PACK PROOF", "#fbbf24", 0, 2.05, 0);
    addAnchor(floatingGems[0], anchors, "claim", "ЗАЯВЛЕНИЕ (CLAIM)", "ПОДТВЕРЖДЕНО ПАКОМ", "#c084fc", 0, 0.65, 0);
    addAnchor(floatingGems[1], anchors, "pack", "DISK PACK (48H SOAK)", "ФАЙЛ НА ДИСКЕ", "#2dd4bf", 0, 0.65, 0);
  }

  return {
    root,
    anchors,
    accentHex: labLotusVariant ? "#00f5d4" : "#f59e0b",
    skyTintHex: labLotusVariant ? 0x2b3e78 : 0x735622,
    preset: "evidence_graph",
    nebulaPalette: labLotusVariant ? [0x3b0764, 0x0e7490, 0x38bdf8] : [0x78350f, 0x4c1d95, 0x10b981],
    dustPalette: [0xfbbf24, 0x10b981, 0xa855f7, 0x2dd4bf, 0xffffff],
    update: (t, _p, spatialBlend) => {
      root.scale.setScalar(0.01 + spatialBlend * 0.99);
      astro1.rotation.y = t * 0.35;
      astro2.rotation.z = -t * 0.45;
      floatingGems.forEach((g, i) => {
        if (!labLotusVariant) {
          g.rotation.y = t * 1.05 + i;
          g.position.y = 0.35 + (i % 2) * 0.45 + Math.sin(t * 1.9 + i) * 0.16;
        }
      });
      updaters.forEach((fn) => fn(t));
    },
  };
}

// ===========================================================================
// PRESET 6: universe_finale (u9_convergence, u10_constellation_15, u11_presenter_finale)
// Mirror-gold & chrome central sovereign core surrounded by 15 vibrant luminous
// planetary spheres & faceted gems on golden orbital rings with criss-crossing
// volumetric beams against a galactic disc (Ref #2 & Finale).
// ===========================================================================

function buildUniverseFinale(mode: "u9_convergence" | "u10_constellation_15" | "u11_presenter_finale"): BuiltChapterScene {
  const root = new THREE.Group();
  const anchors: AnchorDef[] = [];
  const updaters: ((t: number) => void)[] = [];

  const gold = makeEngravedGoldMat(0xeab308, 0.16);
  const chrome = makeMirrorChromeMat(0xe2e8f0, 0.12);

  // DUP Labs hub product emblem as the sovereign core
  const hubEmblem = buildProductEmblem(
    mode === "u11_presenter_finale" ? "dup-presenter" : "dup-labs-hub",
  );
  hubEmblem.group.scale.setScalar(1.05);
  hubEmblem.group.name = `emblem_${mode}_core`;
  root.add(hubEmblem.group);
  updaters.push(hubEmblem.update);

  const shellRingA = new THREE.Mesh(new THREE.TorusGeometry(1.55, 0.06, 16, 80), chrome);
  const shellRingB = new THREE.Mesh(new THREE.TorusGeometry(1.75, 0.045, 16, 80), gold);
  shellRingB.rotation.x = Math.PI / 2.4;
  const shellRingC = new THREE.Mesh(new THREE.TorusGeometry(1.95, 0.03, 14, 80), makeCoreEmissiveMat(0x38bdf8, 1.85));
  shellRingC.rotation.y = Math.PI / 3;
  root.add(shellRingA, shellRingB, shellRingC);

  // Galactic disc orbital rings (golden concentric tracks)
  const innerGroup = new THREE.Group();
  innerGroup.name = "u10_inner_orbit";
  innerGroup.rotation.x = 0.16;
  root.add(innerGroup);

  const outerGroup = new THREE.Group();
  outerGroup.name = "u10_outer_orbit";
  outerGroup.rotation.x = -0.14;
  root.add(outerGroup);

  const trackIn = new THREE.Mesh(new THREE.TorusGeometry(3.15, 0.016, 10, 128), gold);
  trackIn.rotation.x = Math.PI / 2;
  innerGroup.add(trackIn);

  const trackOut = new THREE.Mesh(new THREE.TorusGeometry(4.75, 0.014, 10, 128), makeCoreEmissiveMat(0xfbbf24, 1.35));
  trackOut.rotation.x = Math.PI / 2;
  outerGroup.add(trackOut);

  // Inner ring: all 8 product emblems (full card set)
  const emblemNodes: { group: THREE.Group; update: (t: number) => void }[] = [];
  const planetNodes: THREE.Group[] = [];
  EIGHT_CORES.forEach((c, i) => {
    const ang = (i * Math.PI * 2) / 8;
    const pos = new THREE.Vector3(Math.cos(ang) * 3.15, Math.sin(ang * 2) * 0.32, Math.sin(ang) * 3.15);
    const emblem = buildProductEmblem(c.emblem);
    emblem.group.scale.setScalar(0.42);
    emblem.group.position.copy(pos);
    emblem.group.name = `u10_repo_in_${i}`;
    innerGroup.add(emblem.group);
    emblemNodes.push(emblem);
    planetNodes.push(emblem.group);

    const ray = createVolumetricBeam(pos, new THREE.Vector3(0, 0, 0), 0.014, 0.085, c.color, 1.7, `u10_beam_in_${i}`);
    innerGroup.add(ray.group);
    updaters.push(ray.update);

    if (mode !== "u11_presenter_finale" && i % 2 === 0) {
      addAnchor(emblem.group, anchors, `in-${i}`, c.name.toUpperCase(), undefined, c.hex, 0, 0.56, 0);
    }
  });

  // Outer ring: 6 card emblems + 1 planetary orb for trading-bot (no card on disk)
  const outerEmblemByRepo = new Map(OUTER_PRODUCT_EMBLEMS.map((e) => [e.repo, e]));
  OUTER_SEVEN_REPOS.forEach((repo, i) => {
    const ang = (i * Math.PI * 2) / 7 + 0.35;
    const pos = new THREE.Vector3(Math.cos(ang) * 4.75, Math.cos(ang * 2) * 0.48, Math.sin(ang) * 4.75);
    const mapped = outerEmblemByRepo.get(repo);
    if (mapped) {
      const emblem = buildProductEmblem(mapped.emblem);
      emblem.group.scale.setScalar(0.36);
      emblem.group.position.copy(pos);
      emblem.group.name = `u10_repo_out_${i}`;
      outerGroup.add(emblem.group);
      emblemNodes.push(emblem);
      planetNodes.push(emblem.group);
      if (mode === "u10_constellation_15" && i % 2 === 0) {
        addAnchor(emblem.group, anchors, `out-${i}`, repo.toUpperCase(), undefined, "#e2e8f0", 0, 0.5, 0);
      }
    } else {
      const orb = createPlanetaryOrb(0.28, 0x818cf8, 0x38bdf8, true, `u10_repo_out_${i}`);
      orb.position.copy(pos);
      outerGroup.add(orb);
      planetNodes.push(orb);
      if (mode === "u10_constellation_15" && i % 2 === 0) {
        addAnchor(orb, anchors, `out-${i}`, repo.toUpperCase(), undefined, "#e2e8f0", 0, 0.5, 0);
      }
    }
  });

  // Twin axial volumetric supernova beams
  const axisTop = createVolumetricBeam(
    new THREE.Vector3(0, 0.3, 0),
    new THREE.Vector3(0, 3.8, 0),
    0.05,
    0.45,
    mode === "u11_presenter_finale" ? 0xfbbf24 : 0x38bdf8,
    1.95,
    `${mode}_axis_top`,
  );
  const axisBot = createVolumetricBeam(
    new THREE.Vector3(0, -0.3, 0),
    new THREE.Vector3(0, -3.4, 0),
    0.05,
    0.45,
    0xfbbf24,
    1.85,
    `${mode}_axis_bot`,
  );
  root.add(axisTop.group, axisBot.group);
  updaters.push(axisTop.update, axisBot.update);

  if (mode === "u9_convergence") {
    addAnchor(root, anchors, "nova", "ВЕЛИКОЕ ОБЪЕДИНЕНИЕ", "8 ЯДЕР В ЕДИНОМ РЕЗОНАНСЕ", "#ffffff", 0, 1.95, 0);
  } else if (mode === "u10_constellation_15") {
    addAnchor(root, anchors, "hub", "GITHUB.COM/GRUVER87", "ЦЕНТРАЛЬНОЕ ЯДРО · 15 РЕПОЗИТОРИЕВ", "#38e8ff", 0, 1.75, 0);
  } else {
    addAnchor(root, anchors, "pres", "DUP-PRESENTER", "GITHUB.COM/GRUVER87/DUP-PRESENTER", "#fbbf24", 0, 1.85, 0);
  }

  return {
    root,
    anchors,
    accentHex: mode === "u11_presenter_finale" ? "#fbbf24" : "#38e8ff",
    skyTintHex: mode === "u11_presenter_finale" ? 0x7a5c22 : 0x3f5e9e,
    preset: "universe_finale",
    nebulaPalette: mode === "u11_presenter_finale" ? [0x78350f, 0x312e81, 0xfbbf24] : [0x1e3a8a, 0x581c87, 0xfbbf24],
    dustPalette: [0xfbbf24, 0x38bdf8, 0x10b981, 0xa855f7, 0xf43f5e, 0xffffff],
    update: (t, _p, spatialBlend) => {
      root.scale.setScalar(0.01 + spatialBlend * 0.99);
      shellRingA.rotation.y = t * 0.45;
      shellRingA.rotation.x = t * 0.22;
      shellRingB.rotation.z = -t * 0.55;
      shellRingC.rotation.y = -t * 0.7;
      innerGroup.rotation.y = t * 0.22;
      outerGroup.rotation.y = -t * 0.14;
      emblemNodes.forEach((e) => e.update(t));
      planetNodes.forEach((p, i) => {
        if (i >= 8) p.rotation.y = t * 0.95 + i * 0.6;
      });
      updaters.forEach((fn) => fn(t));
    },
  };
}
