import * as THREE from "three";
import {
  createFacetedGem,
  createHeavyGear,
  createPlasmaArc,
  createVolumetricBeam,
  makeCoreEmissiveMat,
  makeEngravedGoldMat,
  makeGunmetalMat,
  makeMirrorChromeMat,
} from "./geometryFactory";

export type ProductEmblemId =
  | "dup-protocol"
  | "dup-presenter"
  | "dup-market-radar"
  | "dup-skill-trust-plane"
  | "dup-lab"
  | "dup-policy-gate"
  | "dup-protocol-experimental"
  | "dup-evidence-graph"
  | "dup-labs-hub"
  | "dup-agent-skills"
  | "dup-content-engine"
  | "dup-market-ping"
  | "dup-radar-news-mcp"
  | "dup-skill-security-scan"
  | "dup-skills-eval";

export interface ProductEmblem {
  group: THREE.Group;
  update: (t: number) => void;
  /** Root names that cinemaShell should dress with main-film volume skins. */
  dressTargets: THREE.Object3D[];
}

// ---------------------------------------------------------------------------
 // Volumetric kit — thick sculpture language matching main-film frames
 // (interlocking chrome bands, nested glass, soft additive auras, neural cores)
 // ---------------------------------------------------------------------------

function makeVolumeGlassMat(color: number, emissive: number, transmission = 0.82): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color,
    emissive,
    emissiveIntensity: 0.35,
    transmission,
    transparent: true,
    opacity: 1,
    ior: 1.55,
    thickness: 1.35,
    roughness: 0.04,
    metalness: 0.05,
    clearcoat: 1,
    clearcoatRoughness: 0.04,
    iridescence: 0.55,
    iridescenceIOR: 1.35,
    attenuationColor: new THREE.Color(emissive),
    attenuationDistance: 0.85,
    envMapIntensity: 2.1,
  });
}

function makeSoftAuraMat(color: number, opacity = 0.1): THREE.MeshBasicMaterial {
  return new THREE.MeshBasicMaterial({
    color,
    transparent: true,
    opacity,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
}

/** Fat tube ribbon along a tilted elliptical path — main-film chrome band language. */
function createThickRibbonBand(
  radius: number,
  tube: number,
  tiltX: number,
  tiltY: number,
  mat: THREE.Material,
  name: string,
  segments = 96,
): THREE.Mesh {
  const pts: THREE.Vector3[] = [];
  for (let i = 0; i <= segments; i++) {
    const a = (i / segments) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(a) * radius, Math.sin(a * 2) * tube * 0.35, Math.sin(a) * radius));
  }
  const curve = new THREE.CatmullRomCurve3(pts, true, "catmullrom", 0.35);
  const geo = new THREE.TubeGeometry(curve, segments, tube, 14, true);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.rotation.x = tiltX;
  mesh.rotation.y = tiltY;
  mesh.name = name;
  return mesh;
}

/** Nested glass orb with thick chrome interlocking bands + luminous core + soft aura. */
function createVolumeOrb(
  radius: number,
  bandCount: number,
  chrome: THREE.Material,
  glassTint: number,
  coreColor: number,
  name: string,
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = name;

  const glass = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 0.92, 48, 36),
    makeVolumeGlassMat(glassTint, coreColor, 0.78),
  );
  glass.name = `${name}_glass`;
  group.add(glass);

  const core = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 0.38, 32, 24),
    makeCoreEmissiveMat(coreColor, 2.6),
  );
  core.name = `${name}_core`;
  group.add(core);

  const innerCrystal = createFacetedGem(
    radius * 0.28,
    glassTint,
    coreColor,
    0xffffff,
    "icosa",
    2.2,
    `${name}_inner_crystal`,
  );
  group.add(innerCrystal);

  const bands: THREE.Mesh[] = [];
  for (let i = 0; i < bandCount; i++) {
    const band = createThickRibbonBand(
      radius * (0.72 + (i % 3) * 0.1),
      radius * (0.085 + (i % 2) * 0.02),
      Math.PI / 2 + (i % 2 === 0 ? 0.35 : -0.45),
      (i * Math.PI) / bandCount,
      chrome,
      `${name}_band_${i}`,
    );
    group.add(band);
    bands.push(band);
  }

  // Secondary latitudinal chrome rails (machined interlocking look from main film)
  for (let i = 0; i < 3; i++) {
    const rail = new THREE.Mesh(
      new THREE.TorusGeometry(radius * (0.55 + i * 0.12), radius * 0.055, 16, 80),
      chrome,
    );
    rail.rotation.x = Math.PI / 2 + (i - 1) * 0.4;
    rail.rotation.z = i * 0.55;
    group.add(rail);
    bands.push(rail);
  }

  const aura = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 1.35, 24, 18),
    makeSoftAuraMat(coreColor, 0.14),
  );
  aura.name = `${name}_aura`;
  group.add(aura);

  // Micro sensor nodes (glass-domed sparks on the perimeter)
  const sensors: THREE.Mesh[] = [];
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const node = new THREE.Mesh(
      new THREE.SphereGeometry(radius * 0.09, 16, 12),
      makeVolumeGlassMat(0xe0f2fe, coreColor, 0.7),
    );
    node.position.set(Math.cos(a) * radius * 1.05, Math.sin(a * 1.5) * radius * 0.25, Math.sin(a) * radius * 1.05);
    const spark = new THREE.Mesh(
      new THREE.SphereGeometry(radius * 0.035, 10, 8),
      makeCoreEmissiveMat(coreColor, 2.4),
    );
    node.add(spark);
    group.add(node);
    sensors.push(node);
  }

  return {
    group,
    update: (t) => {
      glass.rotation.y = t * 0.15;
      core.scale.setScalar(1 + Math.sin(t * 2.4) * 0.05);
      innerCrystal.rotation.y = t * 0.9;
      bands.forEach((b, i) => {
        b.rotation.z = t * (0.25 + (i % 3) * 0.08) * (i % 2 === 0 ? 1 : -1);
      });
      aura.scale.setScalar(1 + Math.sin(t * 1.6) * 0.04);
      sensors.forEach((s, i) => {
        s.position.y = Math.sin(t * 1.8 + i) * radius * 0.22;
      });
    },
  };
}

/** Helical energy wisps (pink/gold smoke ribbons from presenter / main-film swirls). */
function createEnergyWisp(
  radius: number,
  turns: number,
  tube: number,
  color: number,
  name: string,
): THREE.Mesh {
  const pts: THREE.Vector3[] = [];
  const segs = 120;
  for (let i = 0; i <= segs; i++) {
    const t = i / segs;
    const a = t * Math.PI * 2 * turns;
    const r = radius * (0.7 + 0.3 * Math.sin(t * Math.PI));
    pts.push(new THREE.Vector3(Math.cos(a) * r, (t - 0.5) * radius * 1.6, Math.sin(a) * r));
  }
  const curve = new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.4);
  return new THREE.Mesh(
    new THREE.TubeGeometry(curve, segs, tube, 10, false),
    makeCoreEmissiveMat(color, 2.1),
  );
}

function emptyDress(): THREE.Object3D[] {
  return [];
}

// ===========================================================================
 // Product emblems — volumetric rebuild matching main-film sculptures
 // ===========================================================================

/** 01 — chrome ribbon constellation with cyan neural volume (main-film protocol). */
export function buildProtocolEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_protocol";
  const chrome = makeMirrorChromeMat(0xe8eef8, 0.1);
  const main = createVolumeOrb(1.05, 5, chrome, 0x0c4a6e, 0x38bdf8, "protocol_main_orb");
  group.add(main.group);

  const satellites: ReturnType<typeof createVolumeOrb>[] = [];
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI * 2) / 4 + 0.4;
    const sat = createVolumeOrb(0.38, 3, chrome, 0x075985, 0x7dd3fc, `protocol_sat_${i}`);
    sat.group.position.set(Math.cos(a) * 2.05, Math.sin(a * 1.5) * 0.4, Math.sin(a) * 2.05);
    group.add(sat.group);
    satellites.push(sat);
  }

  const halo = createThickRibbonBand(2.35, 0.045, Math.PI / 2.2, 0.2, makeCoreEmissiveMat(0x38bdf8, 1.7), "protocol_halo");
  group.add(halo);

  // Radial light streaks (main-film warp feel)
  const streaks: THREE.Mesh[] = [];
  for (let i = 0; i < 10; i++) {
    const a = (i * Math.PI * 2) / 10;
    const streak = createVolumetricBeam(
      new THREE.Vector3(Math.cos(a) * 0.4, 0, Math.sin(a) * 0.4),
      new THREE.Vector3(Math.cos(a) * 2.8, Math.sin(a * 3) * 0.3, Math.sin(a) * 2.8),
      0.012,
      0.08,
      0x38bdf8,
      1.5,
      `protocol_streak_${i}`,
    );
    group.add(streak.group);
    streaks.push(streak.group as unknown as THREE.Mesh);
  }

  return {
    group,
    dressTargets: [group, main.group, ...satellites.map((s) => s.group)],
    update: (t) => {
      main.update(t);
      satellites.forEach((s, i) => {
        s.update(t);
        s.group.rotation.y = -t * 0.7 + i;
        s.group.position.y = Math.sin(t * 1.4 + i) * 0.32;
      });
      halo.rotation.z = t * 0.22;
    },
  };
}

/** 02 — amber glass shell + golden clockwork core + magenta energy wisps. */
export function buildPresenterEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_presenter";

  const glassShell = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1.25, 1),
    makeVolumeGlassMat(0xb45309, 0xfbbf24, 0.72),
  );
  group.add(glassShell);

  const gem = createFacetedGem(0.72, 0x9a3412, 0xfbbf24, 0xffedd5, "diamond", 2.4, "presenter_gem");
  group.add(gem);

  const gold = makeEngravedGoldMat(0xf59e0b, 0.16);
  const gears: THREE.Group[] = [];
  for (let i = 0; i < 3; i++) {
    const g = createHeavyGear(0.42 - i * 0.06, 0.14, 16 - i * 2, 0.1, gold, 0xfb7185, `presenter_gear_${i}`);
    g.position.set((i - 1) * 0.35, (i % 2) * 0.2 - 0.1, 0.15 - i * 0.08);
    group.add(g);
    gears.push(g);
  }

  const wispA = createEnergyWisp(1.45, 2.2, 0.045, 0xfb7185, "presenter_wisp_a");
  const wispB = createEnergyWisp(1.65, 1.8, 0.035, 0xf59e0b, "presenter_wisp_b");
  wispB.rotation.y = Math.PI / 3;
  group.add(wispA, wispB);

  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.7, 24, 18), makeSoftAuraMat(0xfbbf24, 0.12));
  group.add(aura);

  const shards: THREE.Mesh[] = [];
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI * 2) / 8;
    const p = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.32, 0),
      makeVolumeGlassMat(0x9a3412, 0xfb923c, 0.75),
    );
    p.scale.set(0.4, 1.25, 0.18);
    p.position.set(Math.cos(a) * 1.2, 0, Math.sin(a) * 1.2);
    p.rotation.y = -a;
    group.add(p);
    shards.push(p);
  }

  return {
    group,
    dressTargets: [group],
    update: (t) => {
      glassShell.rotation.y = t * 0.25;
      gem.rotation.y = t * 0.7;
      gears.forEach((g, i) => {
        g.rotation.z = t * (0.8 + i * 0.2) * (i % 2 === 0 ? 1 : -1);
      });
      wispA.rotation.y = t * 0.55;
      wispB.rotation.y = -t * 0.4;
      aura.scale.setScalar(1 + Math.sin(t * 1.8) * 0.05);
      shards.forEach((p, i) => {
        p.rotation.z = 0.45 + Math.sin(t * 2 + i) * 0.12;
      });
    },
  };
}

/** 03 — chrome armillary chronometer with emerald glass volume + crimson crescent. */
export function buildMarketRadarEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_market_radar";
  const chrome = makeMirrorChromeMat(0xe2e8f0, 0.1);

  const orb = createVolumeOrb(0.85, 4, chrome, 0x064e3b, 0x10b981, "radar_core");
  group.add(orb.group);

  const rings = [
    createThickRibbonBand(1.25, 0.07, Math.PI / 2.3, 0, chrome, "radar_ring_0"),
    createThickRibbonBand(1.05, 0.055, 0.7, 0.4, chrome, "radar_ring_1"),
    createThickRibbonBand(0.88, 0.04, Math.PI / 2, 0.2, makeCoreEmissiveMat(0x10b981, 1.9), "radar_ring_2"),
  ];
  group.add(...rings);

  const crescent = new THREE.Mesh(
    new THREE.TorusGeometry(0.95, 0.07, 14, 48, Math.PI * 1.2),
    makeCoreEmissiveMat(0xff1e42, 2.4),
  );
  crescent.rotation.x = Math.PI / 2;
  crescent.position.y = -1.05;
  group.add(crescent);

  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.55, 24, 18), makeSoftAuraMat(0x10b981, 0.13));
  group.add(aura);

  return {
    group,
    dressTargets: [group, orb.group],
    update: (t) => {
      orb.update(t);
      rings[0].rotation.z = t * 0.45;
      rings[1].rotation.x = t * 0.65;
      rings[2].rotation.z = -t * 0.85;
      crescent.rotation.z = Math.sin(t * 1.2) * 0.15;
      aura.scale.setScalar(1 + Math.sin(t * 2) * 0.04);
    },
  };
}

/** 04 — amethyst volume shard with chrome swirls over concentric rings. */
export function buildTrustPlaneEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_skill_trust_plane";

  const crystal = createFacetedGem(0.95, 0x4c1d95, 0xa855f7, 0xe9d5ff, "diamond", 2.35, "trust_crystal");
  crystal.scale.set(0.78, 1.65, 0.78);
  group.add(crystal);

  const glassCage = new THREE.Mesh(
    new THREE.OctahedronGeometry(1.35, 0),
    makeVolumeGlassMat(0x4c1d95, 0xa855f7, 0.7),
  );
  glassCage.scale.set(0.75, 1.4, 0.75);
  group.add(glassCage);

  const chrome = makeMirrorChromeMat(0xcbd5e1, 0.12);
  const swirl = new THREE.Mesh(new THREE.TorusKnotGeometry(0.65, 0.11, 140, 16, 2, 3), chrome);
  swirl.scale.set(1.15, 0.75, 1.15);
  group.add(swirl);

  const rings: THREE.Mesh[] = [];
  for (const [r, col] of [
    [1.25, 0xa855f7],
    [1.55, 0x34d399],
    [1.85, 0xc084fc],
  ] as const) {
    const ring = createThickRibbonBand(r, 0.04, Math.PI / 2, 0, makeCoreEmissiveMat(col, 1.8), `trust_ring_${r}`);
    ring.position.y = -1.15;
    group.add(ring);
    rings.push(ring);
  }

  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.6, 24, 18), makeSoftAuraMat(0xa855f7, 0.14));
  group.add(aura);

  return {
    group,
    dressTargets: [group],
    update: (t) => {
      crystal.rotation.y = t * 0.55;
      glassCage.rotation.y = -t * 0.2;
      swirl.rotation.y = -t * 0.7;
      swirl.rotation.x = t * 0.25;
      rings.forEach((r, i) => {
        r.rotation.z = t * (0.3 + i * 0.12) * (i % 2 === 0 ? 1 : -1);
      });
    },
  };
}

/** 05 — volumetric crystalline lotus with cyan core. */
export function buildLabLotusEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_lab";
  const petalMat = makeVolumeGlassMat(0x4c1d95, 0xa78bfa, 0.74);
  const petals: THREE.Mesh[] = [];
  for (let layer = 0; layer < 3; layer++) {
    const count = 8 + layer * 2;
    const rad = 0.6 + layer * 0.32;
    for (let i = 0; i < count; i++) {
      const a = (i * Math.PI * 2) / count + layer * 0.2;
      const petal = new THREE.Mesh(new THREE.OctahedronGeometry(0.48, 0), petalMat);
      petal.scale.set(0.38, 1.45 - layer * 0.15, 0.2);
      petal.position.set(Math.cos(a) * rad, -0.12 + layer * 0.14, Math.sin(a) * rad);
      petal.rotation.y = -a + Math.PI / 2;
      petal.rotation.z = 0.55 + layer * 0.12;
      group.add(petal);
      petals.push(petal);
    }
  }
  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.42, 1), makeCoreEmissiveMat(0x22d3ee, 2.6));
  group.add(core);
  const chrome = makeMirrorChromeMat(0xe0f2fe, 0.12);
  const orbitA = createThickRibbonBand(1.45, 0.05, Math.PI / 2.4, 0, chrome, "lab_orbit_a");
  const orbitB = createThickRibbonBand(1.7, 0.035, 0.75, 0.5, makeCoreEmissiveMat(0xa855f7, 1.85), "lab_orbit_b");
  group.add(orbitA, orbitB);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.85, 24, 18), makeSoftAuraMat(0x22d3ee, 0.12));
  group.add(aura);

  return {
    group,
    dressTargets: [group],
    update: (t) => {
      core.rotation.y = t * 0.9;
      orbitA.rotation.z = t * 0.4;
      orbitB.rotation.x = t * 0.55;
      petals.forEach((p, i) => {
        p.rotation.z = 0.55 + Math.sin(t * 1.5 + i * 0.4) * 0.08;
      });
    },
  };
}

/** 06 — dark portal volume with emerald laser + crimson spark burst. */
export function buildPolicyGateEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_policy_gate";
  const gunmetal = makeGunmetalMat(0x171c26, 0.2);

  const housing = new THREE.Mesh(new THREE.TorusGeometry(1.45, 0.28, 24, 72), gunmetal);
  housing.rotation.y = Math.PI / 2;
  group.add(housing);

  const glassRim = new THREE.Mesh(
    new THREE.TorusGeometry(1.25, 0.08, 16, 64),
    makeVolumeGlassMat(0x3f0a12, 0xff2e55, 0.55),
  );
  glassRim.rotation.y = Math.PI / 2;
  group.add(glassRim);

  const gear = createHeavyGear(1.1, 0.58, 22, 0.18, gunmetal, 0xff1e42, "policy_gear");
  gear.rotation.y = Math.PI / 2;
  group.add(gear);

  const core = new THREE.Mesh(
    new THREE.SphereGeometry(0.48, 28, 20),
    makeVolumeGlassMat(0x3f0a12, 0xff2e55, 0.45),
  );
  group.add(core);
  const inner = new THREE.Mesh(new THREE.SphereGeometry(0.22, 16, 12), makeCoreEmissiveMat(0xff1e42, 2.5));
  group.add(inner);

  const laser = createVolumetricBeam(
    new THREE.Vector3(-3.4, 0, 0),
    new THREE.Vector3(3.4, 0, 0),
    0.05,
    0.32,
    0x10b981,
    2.4,
    "policy_laser",
  );
  group.add(laser.group);

  const sparks: THREE.Mesh[] = [];
  for (let i = 0; i < 20; i++) {
    const s = new THREE.Mesh(
      new THREE.TetrahedronGeometry(0.09 + (i % 3) * 0.03, 0),
      makeCoreEmissiveMat(i % 2 === 0 ? 0xff1e42 : 0xfbbf24, 2.5),
    );
    group.add(s);
    sparks.push(s);
  }

  const arcs: ReturnType<typeof createPlasmaArc>[] = [];
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2;
    const arc = createPlasmaArc(
      new THREE.Vector3(Math.cos(a) * 0.95, Math.sin(a) * 0.95, 0.25),
      new THREE.Vector3(Math.cos(a + 1.2) * 1.3, Math.sin(a + 1.2) * 1.3, -0.1),
      0xff1e42,
      14,
      0.14,
      i + 3,
      `policy_arc_${i}`,
    );
    group.add(arc.group);
    arcs.push(arc);
  }

  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.85, 24, 18), makeSoftAuraMat(0xff1e42, 0.1));
  group.add(aura);

  return {
    group,
    dressTargets: [group],
    update: (t) => {
      gear.rotation.z = t * 0.7;
      core.rotation.y = t * 1.1;
      laser.update(t);
      arcs.forEach((a) => a.update(t));
      sparks.forEach((s, i) => {
        const a = (i / 20) * Math.PI * 2 + t * 2.2;
        const r = 0.6 + (i % 5) * 0.12 + Math.sin(t * 8 + i) * 0.08;
        s.position.set(Math.cos(a) * r * 0.4 + 0.55, Math.sin(a) * r, Math.sin(a * 2) * 0.4);
        s.rotation.set(t * 3, t * 2, t);
      });
    },
  };
}

/** 07 — indigo plasma knot inside glass isolation cage. */
export function buildExperimentalEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_protocol_experimental";
  const knot = new THREE.Mesh(
    new THREE.TorusKnotGeometry(0.78, 0.22, 160, 24, 2, 3),
    makeVolumeGlassMat(0x312e81, 0x818cf8, 0.62),
  );
  group.add(knot);
  const inner = new THREE.Mesh(
    new THREE.TorusKnotGeometry(0.55, 0.08, 100, 12, 2, 3),
    makeCoreEmissiveMat(0xa855f7, 2.2),
  );
  group.add(inner);
  const cage = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1.65, 1),
    makeVolumeGlassMat(0x1e1b4b, 0x818cf8, 0.55),
  );
  group.add(cage);
  const ring = createThickRibbonBand(2.15, 0.05, Math.PI / 2, 0, makeCoreEmissiveMat(0x10b981, 1.8), "exp_ring");
  group.add(ring);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.95, 24, 18), makeSoftAuraMat(0x818cf8, 0.13));
  group.add(aura);

  return {
    group,
    dressTargets: [group],
    update: (t) => {
      knot.rotation.x = t * 0.7;
      knot.rotation.y = t * 0.9;
      inner.rotation.y = -t * 1.1;
      cage.rotation.y = -t * 0.25;
      ring.rotation.z = t * 0.35;
    },
  };
}

/** 08 — purple/cyan crystalline proof graph volume. */
export function buildEvidenceGraphEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_evidence_graph";
  const nodes: THREE.Group[] = [];
  const colors = [0xa855f7, 0x22d3ee, 0xc084fc, 0x67e8f9, 0xe879f9, 0x38bdf8];
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI * 2) / 8;
    const elev = (i % 2) * 0.55 - 0.2;
    const gem = createFacetedGem(
      0.32,
      colors[i % colors.length],
      colors[i % colors.length],
      0xffffff,
      i % 2 === 0 ? "icosa" : "octa",
      2.25,
      `evidence_node_${i}`,
    );
    const shell = new THREE.Mesh(
      new THREE.SphereGeometry(0.42, 20, 16),
      makeVolumeGlassMat(colors[i % colors.length], colors[i % colors.length], 0.7),
    );
    const wrap = new THREE.Group();
    wrap.add(gem, shell);
    wrap.position.set(Math.cos(a) * 1.45, elev, Math.sin(a) * 1.45);
    group.add(wrap);
    nodes.push(wrap);
  }
  const hub = createFacetedGem(0.55, 0xfbbf24, 0xfde68a, 0xffffff, "icosa", 2.4, "evidence_hub");
  const hubGlass = new THREE.Mesh(
    new THREE.SphereGeometry(0.72, 28, 20),
    makeVolumeGlassMat(0x78350f, 0xfbbf24, 0.68),
  );
  group.add(hub, hubGlass);

  const beams: ReturnType<typeof createVolumetricBeam>[] = [];
  nodes.forEach((n, i) => {
    const b = createVolumetricBeam(
      n.position.clone(),
      new THREE.Vector3(0, 0, 0),
      0.016,
      0.08,
      colors[i % colors.length],
      1.7,
      `evidence_link_${i}`,
    );
    group.add(b.group);
    beams.push(b);
  });
  const meridian = createThickRibbonBand(1.7, 0.04, Math.PI / 2.15, 0.15, makeEngravedGoldMat(0xf59e0b, 0.18), "evidence_meridian");
  group.add(meridian);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.95, 24, 18), makeSoftAuraMat(0xfbbf24, 0.1));
  group.add(aura);

  return {
    group,
    dressTargets: [group],
    update: (t) => {
      hub.rotation.y = t * 0.8;
      hubGlass.rotation.y = -t * 0.35;
      meridian.rotation.z = t * 0.35;
      nodes.forEach((n, i) => {
        n.rotation.y = t * 1.1 + i;
        n.position.y = ((i % 2) * 0.55 - 0.2) + Math.sin(t * 1.8 + i) * 0.12;
      });
      beams.forEach((b) => b.update(t));
    },
  };
}

/** Hub — chrome/cyan sovereign volume core. */
export function buildLabsHubEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_labs_hub";
  const chrome = makeMirrorChromeMat(0xe8eef8, 0.1);
  const main = createVolumeOrb(1.15, 6, chrome, 0x0c4a6e, 0x38e8ff, "labs_hub_core");
  group.add(main.group);
  const gold = createThickRibbonBand(1.55, 0.07, Math.PI / 2.4, 0.1, makeEngravedGoldMat(0xfbbf24, 0.14), "hub_gold");
  const cyan = createThickRibbonBand(1.8, 0.045, 0.55, 0.4, makeCoreEmissiveMat(0x38bdf8, 1.95), "hub_cyan");
  group.add(gold, cyan);
  return {
    group,
    dressTargets: [group, main.group],
    update: (t) => {
      main.update(t);
      gold.rotation.z = t * 0.4;
      cyan.rotation.x = -t * 0.55;
    },
  };
}

/** Outer — chrome DNA helix with purple crystal ladder. */
export function buildAgentSkillsEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_agent_skills";
  const chrome = makeMirrorChromeMat(0xe2e8f0, 0.1);
  const helix = new THREE.Group();
  const ptsA: THREE.Vector3[] = [];
  const ptsB: THREE.Vector3[] = [];
  for (let i = 0; i <= 64; i++) {
    const t = i / 64;
    const y = (t - 0.5) * 2.4;
    const a = t * Math.PI * 4.2;
    const r = 0.48;
    ptsA.push(new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r));
    ptsB.push(new THREE.Vector3(Math.cos(a + Math.PI) * r, y, Math.sin(a + Math.PI) * r));
  }
  const tubeA = new THREE.Mesh(
    new THREE.TubeGeometry(new THREE.CatmullRomCurve3(ptsA), 64, 0.07, 10, false),
    chrome,
  );
  const tubeB = new THREE.Mesh(
    new THREE.TubeGeometry(new THREE.CatmullRomCurve3(ptsB), 64, 0.07, 10, false),
    chrome,
  );
  helix.add(tubeA, tubeB);
  for (let i = 0; i < 12; i++) {
    const t = i / 11;
    const y = (t - 0.5) * 2.2;
    const a = t * Math.PI * 4.2;
    const r = 0.48;
    const rung = createVolumetricBeam(
      new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r),
      new THREE.Vector3(Math.cos(a + Math.PI) * r, y, Math.sin(a + Math.PI) * r),
      0.015,
      0.05,
      0x34d399,
      1.9,
      `helix_rung_${i}`,
    );
    helix.add(rung.group);
  }
  const core = new THREE.Mesh(
    new THREE.CylinderGeometry(0.16, 0.16, 2.15, 16),
    makeVolumeGlassMat(0x4c1d95, 0xa855f7, 0.65),
  );
  helix.add(core);
  group.add(helix);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.5, 20, 16), makeSoftAuraMat(0xa855f7, 0.1));
  group.add(aura);
  return {
    group,
    dressTargets: [group],
    update: (t) => {
      helix.rotation.y = t * 0.7;
    },
  };
}

/** Outer — dark iris with molten cinema core. */
export function buildContentEngineEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_content_engine";
  const gunmetal = makeGunmetalMat(0x1a1520, 0.2);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(1.2, 0.18, 20, 56), gunmetal);
  ring.rotation.x = Math.PI / 2;
  group.add(ring);
  const blades: THREE.Mesh[] = [];
  for (let i = 0; i < 10; i++) {
    const a = (i * Math.PI * 2) / 10;
    const blade = new THREE.Mesh(
      new THREE.BoxGeometry(0.62, 0.1, 0.22),
      makeEngravedGoldMat(0xd97706, 0.2),
    );
    blade.position.set(Math.cos(a) * 0.78, 0, Math.sin(a) * 0.78);
    blade.rotation.y = -a;
    group.add(blade);
    blades.push(blade);
  }
  const core = new THREE.Mesh(new THREE.SphereGeometry(0.45, 28, 20), makeCoreEmissiveMat(0xfb7185, 2.8));
  const glass = new THREE.Mesh(new THREE.SphereGeometry(0.62, 28, 20), makeVolumeGlassMat(0x9a3412, 0xfbbf24, 0.7));
  group.add(core, glass);
  const halo = createThickRibbonBand(0.7, 0.04, Math.PI / 2, 0, makeCoreEmissiveMat(0xfbbf24, 2.1), "content_halo");
  group.add(halo);
  return {
    group,
    dressTargets: [group],
    update: (t) => {
      blades.forEach((b, i) => {
        b.rotation.z = Math.sin(t * 1.5 + i) * 0.15;
      });
      ring.rotation.z = t * 0.35;
      core.scale.setScalar(1 + Math.sin(t * 3) * 0.07);
      halo.rotation.z = -t * 0.8;
    },
  };
}

/** Outer — stacked translucent teal pulse volumes. */
export function buildMarketPingEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_market_ping";
  const rings: THREE.Mesh[] = [];
  for (let i = 0; i < 9; i++) {
    const t = i / 8;
    const y = (t - 0.5) * 2.0;
    const r = 0.4 + Math.sin(t * Math.PI) * 0.6;
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(r, 0.055, 14, 56),
      makeVolumeGlassMat(0x0f766e, 0x2dd4bf, 0.7),
    );
    ring.rotation.x = Math.PI / 2;
    ring.position.y = y;
    group.add(ring);
    rings.push(ring);
  }
  const beam = createVolumetricBeam(
    new THREE.Vector3(0, -1.1, 0),
    new THREE.Vector3(0, 1.1, 0),
    0.04,
    0.24,
    0x2dd4bf,
    2.3,
    "ping_beam",
  );
  group.add(beam.group);
  return {
    group,
    dressTargets: [group],
    update: (t) => {
      rings.forEach((r, i) => {
        r.scale.setScalar(1 + Math.sin(t * 2.5 + i * 0.5) * 0.08);
      });
      beam.update(t);
    },
  };
}

/** Outer — emerald crystalline petals in chrome orbits. */
export function buildRadarNewsMcpEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_radar_news_mcp";
  const petalMat = makeVolumeGlassMat(0x064e3b, 0x10b981, 0.72);
  const petals: THREE.Mesh[] = [];
  for (let i = 0; i < 3; i++) {
    const a = (i * Math.PI * 2) / 3;
    const p = new THREE.Mesh(new THREE.OctahedronGeometry(0.62, 0), petalMat);
    p.scale.set(0.38, 1.5, 0.22);
    p.position.set(Math.cos(a) * 0.28, 0, Math.sin(a) * 0.28);
    p.rotation.y = -a;
    group.add(p);
    petals.push(p);
  }
  const chrome = makeMirrorChromeMat(0xe2e8f0, 0.12);
  const orbits = [
    createThickRibbonBand(1.05, 0.045, 0.7, 0, chrome, "news_orbit_0"),
    createThickRibbonBand(1.25, 0.035, 0, 0.9, chrome, "news_orbit_1"),
  ];
  group.add(...orbits);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.45, 20, 16), makeSoftAuraMat(0x10b981, 0.12));
  group.add(aura);
  return {
    group,
    dressTargets: [group],
    update: (t) => {
      petals.forEach((p, i) => {
        p.rotation.z = 0.2 + Math.sin(t * 1.8 + i) * 0.1;
      });
      orbits[0].rotation.z = t * 0.55;
      orbits[1].rotation.x = t * 0.4;
    },
  };
}

/** Outer — split glass sphere with crimson crystal + gold scan beam. */
export function buildSecurityScanEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_skill_security_scan";
  const shellMat = makeVolumeGlassMat(0x4a044e, 0xf472b6, 0.8);
  const top = new THREE.Mesh(new THREE.SphereGeometry(0.95, 36, 20, 0, Math.PI * 2, 0, Math.PI / 2), shellMat);
  const bot = new THREE.Mesh(new THREE.SphereGeometry(0.95, 36, 20, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), shellMat);
  top.position.y = 0.05;
  bot.position.y = -0.05;
  group.add(top, bot);
  const crystal = createFacetedGem(0.45, 0x7f1d1d, 0xff1e42, 0xfbbf24, "diamond", 2.2, "sec_core");
  group.add(crystal);
  const scan = createVolumetricBeam(
    new THREE.Vector3(-1.55, 0, 0),
    new THREE.Vector3(1.55, 0, 0),
    0.04,
    0.26,
    0xfbbf24,
    2.5,
    "sec_scan",
  );
  group.add(scan.group);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.35, 20, 16), makeSoftAuraMat(0xff1e42, 0.12));
  group.add(aura);
  return {
    group,
    dressTargets: [group],
    update: (t) => {
      top.rotation.y = t * 0.35;
      bot.rotation.y = -t * 0.35;
      crystal.rotation.y = t * 1.1;
      scan.update(t);
    },
  };
}

/** Outer — purple glass crown cage with emerald nodes. */
export function buildSkillsEvalEmblem(): ProductEmblem {
  const group = new THREE.Group();
  group.name = "emblem_dup_skills_eval";
  const tubes = new THREE.Mesh(
    new THREE.TorusKnotGeometry(0.78, 0.1, 120, 14, 2, 5),
    makeVolumeGlassMat(0x4c1d95, 0xc084fc, 0.65),
  );
  group.add(tubes);
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(1.15, 0)),
    new THREE.LineBasicMaterial({ color: 0xe2e8f0 }),
  );
  edges.scale.set(1, 1.2, 1);
  group.add(edges);
  const nodes: THREE.Mesh[] = [];
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const n = new THREE.Mesh(new THREE.SphereGeometry(0.1, 14, 12), makeCoreEmissiveMat(0x10b981, 2.4));
    n.position.set(Math.cos(a) * 0.95, Math.sin(a * 2) * 0.4, Math.sin(a) * 0.95);
    group.add(n);
    nodes.push(n);
  }
  const tip = createFacetedGem(0.32, 0x4c1d95, 0xa855f7, 0xffffff, "diamond", 2.25, "eval_tip");
  tip.position.y = 1.25;
  group.add(tip);
  const aura = new THREE.Mesh(new THREE.SphereGeometry(1.5, 20, 16), makeSoftAuraMat(0xc084fc, 0.12));
  group.add(aura);
  return {
    group,
    dressTargets: [group],
    update: (t) => {
      tubes.rotation.y = t * 0.6;
      edges.rotation.y = -t * 0.25;
      tip.rotation.y = t * 1.2;
      nodes.forEach((n, i) => {
        n.scale.setScalar(1 + Math.sin(t * 3 + i) * 0.2);
      });
    },
  };
}

/** Real Blender-exported mesh sculptures (Stage 2). Prefer these over procedural fallback. */
export const PRODUCT_EMBLEM_GLB_PATHS: Record<ProductEmblemId, string> = {
  "dup-protocol": "cinema/product_emblems/glb/dup-protocol.glb",
  "dup-presenter": "cinema/product_emblems/glb/dup-presenter.glb",
  "dup-market-radar": "cinema/product_emblems/glb/dup-market-radar.glb",
  "dup-skill-trust-plane": "cinema/product_emblems/glb/dup-skill-trust-plane.glb",
  "dup-lab": "cinema/product_emblems/glb/dup-lab.glb",
  "dup-policy-gate": "cinema/product_emblems/glb/dup-policy-gate.glb",
  "dup-protocol-experimental": "cinema/product_emblems/glb/dup-protocol-experimental.glb",
  "dup-evidence-graph": "cinema/product_emblems/glb/dup-evidence-graph.glb",
  "dup-labs-hub": "cinema/product_emblems/glb/dup-labs-hub.glb",
  "dup-agent-skills": "cinema/product_emblems/glb/dup-agent-skills.glb",
  "dup-content-engine": "cinema/product_emblems/glb/dup-content-engine.glb",
  "dup-market-ping": "cinema/product_emblems/glb/dup-market-ping.glb",
  "dup-radar-news-mcp": "cinema/product_emblems/glb/dup-radar-news-mcp.glb",
  "dup-skill-security-scan": "cinema/product_emblems/glb/dup-skill-security-scan.glb",
  "dup-skills-eval": "cinema/product_emblems/glb/dup-skills-eval.glb",
};

/**
 * Tripo image-to-3D from card emblem crops (when baked).
 * CENTER prefers these over flat card disc / Blender tangles.
 */
export const PRODUCT_EMBLEM_CAPTURE_GLB_PATHS: Partial<Record<ProductEmblemId, string>> = {
  "dup-protocol": "cinema/product_emblems/capture/dup-protocol.glb",
  "dup-presenter": "cinema/product_emblems/capture/dup-presenter.glb",
  "dup-market-radar": "cinema/product_emblems/capture/dup-market-radar.glb",
  "dup-skill-trust-plane": "cinema/product_emblems/capture/dup-skill-trust-plane.glb",
  "dup-lab": "cinema/product_emblems/capture/dup-lab.glb",
  "dup-policy-gate": "cinema/product_emblems/capture/dup-policy-gate.glb",
  "dup-protocol-experimental": "cinema/product_emblems/capture/dup-protocol-experimental.glb",
  "dup-evidence-graph": "cinema/product_emblems/capture/dup-evidence-graph.glb",
  "dup-labs-hub": "cinema/product_emblems/capture/dup-labs-hub.glb",
  "dup-agent-skills": "cinema/product_emblems/capture/dup-agent-skills.glb",
  "dup-content-engine": "cinema/product_emblems/capture/dup-content-engine.glb",
  "dup-market-ping": "cinema/product_emblems/capture/dup-market-ping.glb",
  "dup-radar-news-mcp": "cinema/product_emblems/capture/dup-radar-news-mcp.glb",
  "dup-skill-security-scan": "cinema/product_emblems/capture/dup-skill-security-scan.glb",
  "dup-skills-eval": "cinema/product_emblems/capture/dup-skills-eval.glb",
};

export function buildProductEmblem(id: ProductEmblemId): ProductEmblem {
  const built = buildProductEmblemProcedural(id);
  built.group.userData.productEmblemId = id;
  built.group.userData.productEmblemGlb = PRODUCT_EMBLEM_GLB_PATHS[id];
  return built;
}

function buildProductEmblemProcedural(id: ProductEmblemId): ProductEmblem {
  switch (id) {
    case "dup-protocol":
      return buildProtocolEmblem();
    case "dup-presenter":
      return buildPresenterEmblem();
    case "dup-market-radar":
      return buildMarketRadarEmblem();
    case "dup-skill-trust-plane":
      return buildTrustPlaneEmblem();
    case "dup-lab":
      return buildLabLotusEmblem();
    case "dup-policy-gate":
      return buildPolicyGateEmblem();
    case "dup-protocol-experimental":
      return buildExperimentalEmblem();
    case "dup-evidence-graph":
      return buildEvidenceGraphEmblem();
    case "dup-agent-skills":
      return buildAgentSkillsEmblem();
    case "dup-content-engine":
      return buildContentEngineEmblem();
    case "dup-market-ping":
      return buildMarketPingEmblem();
    case "dup-radar-news-mcp":
      return buildRadarNewsMcpEmblem();
    case "dup-skill-security-scan":
      return buildSecurityScanEmblem();
    case "dup-skills-eval":
      return buildSkillsEvalEmblem();
    case "dup-labs-hub":
    default:
      return buildLabsHubEmblem();
  }
}

/**
 * Fit a loaded GLB into an emblem pivot: centre at origin, normalize longest axis
 * to `targetSize`, then parent under `pivot` (replacing procedural children).
 */
export function mountEmblemGlbIntoPivot(
  pivot: THREE.Object3D,
  glbRoot: THREE.Object3D,
  targetSize = 2.2,
): void {
  while (pivot.children.length > 0) {
    pivot.remove(pivot.children[0]);
  }
  const root = glbRoot;
  root.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3());
  const centre = box.getCenter(new THREE.Vector3());
  const longest = Math.max(size.x, size.y, size.z) || 1;
  root.position.sub(centre);
  root.scale.setScalar(targetSize / longest);
  pivot.add(root);
}

export const PRODUCT_EMBLEM_CARD_PATHS: Record<ProductEmblemId, string> = {
  "dup-protocol": "cinema/product_emblems/card-dup-protocol.png",
  "dup-presenter": "cinema/product_emblems/card-dup-presenter.png",
  "dup-market-radar": "cinema/product_emblems/card-dup-market-radar.png",
  "dup-skill-trust-plane": "cinema/product_emblems/card-dup-skill-trust-plane.png",
  "dup-lab": "cinema/product_emblems/card-dup-lab.png",
  "dup-policy-gate": "cinema/product_emblems/card-dup-policy-gate.png",
  "dup-protocol-experimental": "cinema/product_emblems/card-dup-protocol-experimental.png",
  "dup-evidence-graph": "cinema/product_emblems/card-dup-evidence-graph.png",
  "dup-labs-hub": "cinema/product_emblems/hero-dup-labs.png",
  "dup-agent-skills": "cinema/product_emblems/card-dup-agent-skills.png",
  "dup-content-engine": "cinema/product_emblems/card-dup-content-engine.png",
  "dup-market-ping": "cinema/product_emblems/card-dup-market-ping.png",
  "dup-radar-news-mcp": "cinema/product_emblems/card-dup-radar-news-mcp.png",
  "dup-skill-security-scan": "cinema/product_emblems/card-dup-skill-security-scan.png",
  "dup-skills-eval": "cinema/product_emblems/card-dup-skills-eval.png",
};

/**
 * Emblem-only crops from product cards (no title text) — the actual models from cards/film.
 * CENTER spatial_3d uses these pixels in chrome cage (not Blender GLB tangles).
 */
export const PRODUCT_EMBLEM_LOOK_PATHS: Partial<Record<ProductEmblemId, string>> = {
  "dup-protocol": "cinema/product_emblems/emblem_crops/dup-protocol.png",
  "dup-presenter": "cinema/product_emblems/emblem_crops/dup-presenter.png",
  "dup-market-radar": "cinema/product_emblems/emblem_crops/dup-market-radar.png",
  "dup-skill-trust-plane": "cinema/product_emblems/emblem_crops/dup-skill-trust-plane.png",
  "dup-lab": "cinema/product_emblems/emblem_crops/dup-lab.png",
  "dup-policy-gate": "cinema/product_emblems/emblem_crops/dup-policy-gate.png",
  "dup-protocol-experimental": "cinema/product_emblems/emblem_crops/dup-protocol-experimental.png",
  "dup-evidence-graph": "cinema/product_emblems/emblem_crops/dup-evidence-graph.png",
  "dup-labs-hub": "cinema/product_emblems/emblem_crops/dup-labs-hub.png",
  "dup-agent-skills": "cinema/product_emblems/emblem_crops/dup-agent-skills.png",
  "dup-content-engine": "cinema/product_emblems/emblem_crops/dup-content-engine.png",
  "dup-market-ping": "cinema/product_emblems/emblem_crops/dup-market-ping.png",
  "dup-radar-news-mcp": "cinema/product_emblems/emblem_crops/dup-radar-news-mcp.png",
  "dup-skill-security-scan": "cinema/product_emblems/emblem_crops/dup-skill-security-scan.png",
  "dup-skills-eval": "cinema/product_emblems/emblem_crops/dup-skills-eval.png",
};

/** Map chapter scene id → hero product card for cinema skin loading. */
export const SCENE_HERO_EMBLEM: Record<string, ProductEmblemId> = {
  u0_genesis_universe: "dup-labs-hub",
  u1_protocol_l1: "dup-protocol",
  u2_presenter_studio: "dup-presenter",
  u3_market_radar: "dup-market-radar",
  u4_trust_plane: "dup-skill-trust-plane",
  u5_dup_lab: "dup-lab",
  u6_policy_gate: "dup-policy-gate",
  u7_experimental_lab: "dup-protocol-experimental",
  u8_evidence_graph: "dup-evidence-graph",
  u9_convergence: "dup-labs-hub",
  u10_constellation_15: "dup-labs-hub",
  u11_presenter_finale: "dup-presenter",
};

export const OUTER_PRODUCT_EMBLEMS: { repo: string; emblem: ProductEmblemId; color: number }[] = [
  { repo: "dup-agent-skills", emblem: "dup-agent-skills", color: 0xa855f7 },
  { repo: "dup-content-engine", emblem: "dup-content-engine", color: 0xf59e0b },
  { repo: "dup-market-ping", emblem: "dup-market-ping", color: 0x2dd4bf },
  { repo: "dup-radar-news-mcp", emblem: "dup-radar-news-mcp", color: 0x10b981 },
  { repo: "dup-skill-security-scan", emblem: "dup-skill-security-scan", color: 0xf43f5e },
  { repo: "dup-skills-eval", emblem: "dup-skills-eval", color: 0xc084fc },
];

/** Suppress unused helper warning when dressTargets empty path unused. */
void emptyDress;
