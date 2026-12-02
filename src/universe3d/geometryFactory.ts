import * as THREE from "three";
import type { Universe3DSceneId } from "./cameraMath";

/**
 * 6 thematic cinema-grade 3D architectural presets aligned to DUP Labs reference frames.
 * Every one of the 12 chapters (`u0`..`u11`) maps deterministically onto one of these presets
 * while preserving unique chapter palettes, canonical object names, and 100% Blender sync.
 */
export type Universe3DPresetId =
  | "prologue_vortex"
  | "protocol_mesh"
  | "market_radar"
  | "policy_gate"
  | "evidence_graph"
  | "universe_finale";

export function getPresetForScene(sceneId: Universe3DSceneId): Universe3DPresetId {
  switch (sceneId) {
    case "u0_genesis_universe":
    case "u7_experimental_lab":
      return "prologue_vortex";
    case "u1_protocol_l1":
    case "u4_trust_plane":
      return "protocol_mesh";
    case "u3_market_radar":
      return "market_radar";
    case "u6_policy_gate":
    case "u2_presenter_studio":
      return "policy_gate";
    case "u8_evidence_graph":
    case "u5_dup_lab":
      return "evidence_graph";
    case "u9_convergence":
    case "u10_constellation_15":
    case "u11_presenter_finale":
    default:
      return "universe_finale";
  }
}

// ---------------------------------------------------------------------------
// Deterministic PRNG + Procedural Micro-Relief Normal Map
// ---------------------------------------------------------------------------

export function seededRand(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453123;
  return x - Math.floor(x);
}

let _microMetalNormal: THREE.DataTexture | null = null;

/** Deterministic anisotropic brushed-metal micro-relief normal map. */
export function getBrushedMetalNormalMap(): THREE.DataTexture {
  if (_microMetalNormal) return _microMetalNormal;
  const w = 128;
  const h = 32;
  const data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const streak = Math.sin(y * 1.9 + seededRand(y * 13.7) * 6.28) * 0.22;
      const grain = (seededRand(x * 3.1 + y * 97.3) - 0.5) * 0.14;
      const nx = grain;
      const ny = streak;
      const nz = Math.sqrt(Math.max(0.05, 1.0 - nx * nx - ny * ny));
      const idx = (y * w + x) * 4;
      data[idx] = Math.round((nx * 0.5 + 0.5) * 255);
      data[idx + 1] = Math.round((ny * 0.5 + 0.5) * 255);
      data[idx + 2] = Math.round((nz * 0.5 + 0.5) * 255);
      data[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.needsUpdate = true;
  _microMetalNormal = tex;
  return tex;
}

// ---------------------------------------------------------------------------
// Physical PBR Material Library (High-IOR Crystals, Gunmetal, Engraved Bronze/Gold)
// ---------------------------------------------------------------------------

/** Faceted crystal/gem PBR material with high IOR (1.6-2.4), sharp flat facets, and inner emissive. */
export function makeGemCrystalMat(
  color: number,
  emissive: number,
  emissiveIntensity = 0.42,
  ior = 2.15,
  transmission = 0.66,
): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color,
    emissive,
    emissiveIntensity: Math.min(emissiveIntensity, 0.72),
    transmission,
    transparent: true,
    opacity: 0.96,
    ior,
    thickness: 0.65,
    roughness: 0.09,
    metalness: 0.14,
    flatShading: true,
    clearcoat: 1.0,
    clearcoatRoughness: 0.05,
    iridescence: 0.45,
    iridescenceIOR: 1.4,
    attenuationColor: new THREE.Color(emissive),
    attenuationDistance: 1.2,
    envMapIntensity: 1.85,
  });
}

/** Dark gunmetal / brushed titanium with micro-relief normal map for heavy gears and irises. */
export function makeGunmetalMat(tint = 0x151c28, roughness = 0.25): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color: tint,
    metalness: 0.91,
    roughness,
    clearcoat: 0.42,
    clearcoatRoughness: 0.2,
    normalMap: getBrushedMetalNormalMap(),
    normalScale: new THREE.Vector2(0.28, 0.28),
    envMapIntensity: 1.65,
  });
}

/** Mirror-polished chrome/steel for portal rings, astrolabes, and optical mounts. */
export function makeMirrorChromeMat(tint = 0xdbeafe, roughness = 0.14): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color: tint,
    metalness: 0.96,
    roughness,
    clearcoat: 0.85,
    clearcoatRoughness: 0.08,
    envMapIntensity: 1.9,
  });
}

/** Burnished gold / bronze for ceremonial pedestals, clockwork gears, and orbital rings. */
export function makeEngravedGoldMat(tint = 0xd99b26, roughness = 0.22): THREE.MeshPhysicalMaterial {
  return new THREE.MeshPhysicalMaterial({
    color: tint,
    metalness: 0.93,
    roughness,
    clearcoat: 0.65,
    clearcoatRoughness: 0.14,
    normalMap: getBrushedMetalNormalMap(),
    normalScale: new THREE.Vector2(0.22, 0.22),
    envMapIntensity: 1.75,
  });
}

/** Calibrated emissive core material that triggers Bloom cleanly without acid blowout. */
export function makeCoreEmissiveMat(color: number, intensity = 1.65): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    color,
    emissive: color,
    emissiveIntensity: intensity,
    roughness: 0.16,
    metalness: 0.2,
  });
}

// ---------------------------------------------------------------------------
// 1) Faceted Crystals, Diamonds & Crystal Spire Clusters (Zero Smooth Cylinders)
// ---------------------------------------------------------------------------

/** Builds a faceted diamond/icosahedron/octahedron gem with an inner glowing core and crisp edges. */
export function createFacetedGem(
  radius: number,
  color: number,
  emissive: number,
  edgeColor: number,
  shape: "icosa" | "octa" | "diamond" = "icosa",
  ior = 2.15,
  name = "crystal_gem",
): THREE.Group {
  const g = new THREE.Group();
  g.name = name;

  let geo: THREE.BufferGeometry;
  if (shape === "octa") {
    geo = new THREE.OctahedronGeometry(radius, 0);
  } else if (shape === "diamond") {
    geo = new THREE.OctahedronGeometry(radius, 0);
    geo.scale(0.82, 1.48, 0.82);
  } else {
    geo = new THREE.IcosahedronGeometry(radius, 0);
  }

  const outer = new THREE.Mesh(geo, makeGemCrystalMat(color, emissive, 0.42, ior, 0.68));
  outer.name = `${name}_shell`;
  g.add(outer);

  const innerGeo =
    shape === "octa" || shape === "diamond"
      ? new THREE.OctahedronGeometry(radius * 0.44, 0)
      : new THREE.IcosahedronGeometry(radius * 0.46, 0);
  if (shape === "diamond") innerGeo.scale(0.8, 1.42, 0.8);
  const inner = new THREE.Mesh(innerGeo, makeCoreEmissiveMat(edgeColor, 2.05));
  inner.name = `${name}_core`;
  g.add(inner);

  const edges = new THREE.EdgesGeometry(geo, 10);
  const wire = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({
      color: edgeColor,
      transparent: true,
      opacity: 0.72,
      blending: THREE.AdditiveBlending,
    }),
  );
  g.add(wire);
  return g;
}

/** Builds a pointed hexagonal faceted quartz/emerald spire obelisk geometry. */
function makePointedSpireGeometry(baseR: number, height: number, sides = 6): THREE.BufferGeometry {
  const shaftH = height * 0.72;
  const tipH = height * 0.28;
  const positions: number[] = [];

  for (let i = 0; i < sides; i++) {
    const a0 = (i / sides) * Math.PI * 2;
    const a1 = ((i + 1) / sides) * Math.PI * 2;
    const x0 = Math.cos(a0) * baseR;
    const z0 = Math.sin(a0) * baseR;
    const x1 = Math.cos(a1) * baseR;
    const z1 = Math.sin(a1) * baseR;
    const topScale = 0.74;
    const tx0 = x0 * topScale;
    const tz0 = z0 * topScale;
    const tx1 = x1 * topScale;
    const tz1 = z1 * topScale;

    // Shaft quad (2 triangles)
    positions.push(x0, 0, z0, x1, 0, z1, tx1, shaftH, tz1);
    positions.push(x0, 0, z0, tx1, shaftH, tz1, tx0, shaftH, tz0);
    // Pointed pyramid tip
    positions.push(tx0, shaftH, tz0, tx1, shaftH, tz1, 0, shaftH + tipH, 0);
    // Bottom cap
    positions.push(0, 0, 0, x1, 0, z1, x0, 0, z0);
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.computeVertexNormals();
  return geo;
}

/**
 * Multi-shard faceted crystal spire cluster on a beveled hexagonal titanium/bronze plinth.
 * Replaces smooth cylinders across Market Radar, Evidence Graph, and DUP-Lab.
 */
export function createCrystalSpireCluster(
  height: number,
  baseR: number,
  color: number,
  emissive: number,
  edgeColor: number,
  seed: number,
  name: string,
  goldPlinth = false,
): THREE.Group {
  const g = new THREE.Group();
  g.name = name;

  const crystalMat = makeGemCrystalMat(color, emissive, 0.44, 2.05, 0.64);
  const coreMat = makeCoreEmissiveMat(edgeColor, 2.1);
  const plinthMat = goldPlinth ? makeEngravedGoldMat(0xc88a22, 0.24) : makeGunmetalMat(0x161f2e, 0.26);

  // Beveled hexagonal pedestal base
  const baseGeo = new THREE.CylinderGeometry(baseR * 1.45, baseR * 1.75, 0.16, 6);
  const base = new THREE.Mesh(baseGeo, plinthMat);
  base.position.y = 0.08;
  base.name = `${name}_base`;
  g.add(base);

  const collarRing = new THREE.Mesh(
    new THREE.TorusGeometry(baseR * 1.25, 0.014, 10, 6),
    makeCoreEmissiveMat(edgeColor, 1.55),
  );
  collarRing.rotation.x = Math.PI / 2;
  collarRing.position.y = 0.165;
  g.add(collarRing);

  // Main central pointed faceted spire
  const mainGeo = makePointedSpireGeometry(baseR, height, 6);
  const mainSpire = new THREE.Mesh(mainGeo, crystalMat);
  mainSpire.position.y = 0.12;
  mainSpire.name = `${name}_glass`;
  g.add(mainSpire);

  const mainEdges = new THREE.LineSegments(
    new THREE.EdgesGeometry(mainGeo, 14),
    new THREE.LineBasicMaterial({
      color: edgeColor,
      transparent: true,
      opacity: 0.62,
      blending: THREE.AdditiveBlending,
    }),
  );
  mainEdges.position.y = 0.12;
  g.add(mainEdges);

  // Inner glowing filament spine visible inside crystal
  const coreGeo = makePointedSpireGeometry(baseR * 0.28, height * 0.84, 5);
  const coreMesh = new THREE.Mesh(coreGeo, coreMat);
  coreMesh.position.y = 0.15;
  coreMesh.name = `${name}_core`;
  g.add(coreMesh);

  // 3-4 angled secondary crystal shards hugging the main obelisk
  const shardCount = 4;
  for (let i = 0; i < shardCount; i++) {
    const ang = (i * Math.PI * 2) / shardCount + seededRand(seed + i * 7.3) * 0.5;
    const sH = height * (0.34 + seededRand(seed + i * 19.1) * 0.28);
    const sR = baseR * (0.42 + seededRand(seed + i * 5.7) * 0.2);
    const sGeo = makePointedSpireGeometry(sR, sH, 5);
    const shard = new THREE.Mesh(sGeo, crystalMat);
    shard.position.set(Math.cos(ang) * baseR * 0.72, 0.11, Math.sin(ang) * baseR * 0.72);
    shard.rotation.z = -Math.cos(ang) * 0.22;
    shard.rotation.x = Math.sin(ang) * 0.22;
    g.add(shard);
  }

  return g;
}

// ---------------------------------------------------------------------------
// 2) Heavy Toothed Gears, Cyber Iris Diaphragm & Zenith Orbital Megastructure
// ---------------------------------------------------------------------------

/** Heavy extruded metallic toothed gear with beveled edges, inner hub, and structural spokes. */
export function createHeavyGear(
  outerR: number,
  innerR: number,
  teeth: number,
  thickness: number,
  material: THREE.Material,
  accentHex?: number,
  name = "heavy_gear",
): THREE.Group {
  const g = new THREE.Group();
  g.name = name;

  const shape = new THREE.Shape();
  const rootR = outerR * 0.85;
  const step = (Math.PI * 2) / teeth;
  for (let i = 0; i < teeth; i++) {
    const a0 = i * step;
    const a1 = a0 + step * 0.16;
    const a2 = a0 + step * 0.48;
    const a3 = a0 + step * 0.64;
    if (i === 0) shape.moveTo(Math.cos(a0) * rootR, Math.sin(a0) * rootR);
    else shape.lineTo(Math.cos(a0) * rootR, Math.sin(a0) * rootR);
    shape.lineTo(Math.cos(a1) * outerR, Math.sin(a1) * outerR);
    shape.lineTo(Math.cos(a2) * outerR, Math.sin(a2) * outerR);
    shape.lineTo(Math.cos(a3) * rootR, Math.sin(a3) * rootR);
  }
  shape.closePath();

  const hole = new THREE.Path();
  hole.absarc(0, 0, innerR, 0, Math.PI * 2, true);
  shape.holes.push(hole);

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: thickness,
    bevelEnabled: true,
    bevelThickness: thickness * 0.16,
    bevelSize: outerR * 0.018,
    bevelSegments: 2,
  });
  geo.center();
  const mesh = new THREE.Mesh(geo, material);
  g.add(mesh);

  // Structural bevel rim & recessed neon energy vein if requested
  if (accentHex !== undefined) {
    const vein = new THREE.Mesh(
      new THREE.TorusGeometry((rootR + innerR) * 0.5, thickness * 0.14, 10, 64),
      makeCoreEmissiveMat(accentHex, 1.65),
    );
    g.add(vein);
  }

  return g;
}

/**
 * 18-blade concentric dark gunmetal cyber-diaphragm (Policy-Gate & Presenter optics).
 * Returns animated handle to open/close iris blades deterministically.
 */
export function createCyberIrisDiaphragm(
  outerR: number,
  bladeCount: number,
  accentHex: number,
  name: string,
): { group: THREE.Group; update: (t: number, openFactor: number) => void } {
  const group = new THREE.Group();
  group.name = name;

  const gunmetal = makeGunmetalMat(0x131924, 0.24);
  const chrome = makeMirrorChromeMat(0x94a3b8, 0.18);

  // Outer heavy containment housing rings
  const housing = new THREE.Mesh(new THREE.TorusGeometry(outerR, 0.22, 16, 72), gunmetal);
  housing.name = `${name}_housing`;
  group.add(housing);

  const innerBezel = new THREE.Mesh(new THREE.TorusGeometry(outerR * 0.72, 0.075, 14, 64), chrome);
  group.add(innerBezel);

  // 2 concentric neon veins (crimson/amber energy conduits)
  const veinOuter = new THREE.Mesh(
    new THREE.TorusGeometry(outerR * 0.86, 0.022, 10, 72),
    makeCoreEmissiveMat(accentHex, 1.8),
  );
  veinOuter.position.z = 0.12;
  group.add(veinOuter);

  const veinInner = new THREE.Mesh(
    new THREE.TorusGeometry(outerR * 0.56, 0.02, 10, 64),
    makeCoreEmissiveMat(accentHex, 2.0),
  );
  veinInner.position.z = 0.14;
  group.add(veinInner);

  // Overlapping beveled armor shutter blades arranged in a 360° iris
  const bladeGeo = new THREE.BoxGeometry(outerR * 0.44, outerR * 0.22, 0.12);
  const blades: { pivot: THREE.Group; baseAng: number }[] = [];
  for (let i = 0; i < bladeCount; i++) {
    const a = (i * Math.PI * 2) / bladeCount;
    const pivot = new THREE.Group();
    pivot.position.set(Math.cos(a) * outerR * 0.84, Math.sin(a) * outerR * 0.84, (i % 2) * 0.04 - 0.02);
    pivot.rotation.z = a;
    const mesh = new THREE.Mesh(bladeGeo, i % 3 === 0 ? chrome : gunmetal);
    mesh.position.x = -outerR * 0.2;
    pivot.add(mesh);
    group.add(pivot);
    blades.push({ pivot, baseAng: a });
  }

  // Dual counter-rotating armored inner gears
  const gearA = createHeavyGear(outerR * 0.64, outerR * 0.44, 24, 0.14, gunmetal, accentHex, `${name}_gear_a`);
  gearA.position.z = -0.14;
  const gearB = createHeavyGear(outerR * 0.44, outerR * 0.25, 18, 0.16, chrome, accentHex, `${name}_gear_b`);
  gearB.position.z = 0.08;
  group.add(gearA, gearB);

  return {
    group,
    update: (t, openFactor) => {
      gearA.rotation.z = t * 0.45;
      gearB.rotation.z = -t * 0.72;
      const swing = 0.22 + openFactor * 0.42;
      for (const b of blades) {
        b.pivot.rotation.z = b.baseAng + swing;
      }
    },
  };
}

/** Massive multi-tiered orbital mechanical ring suspended in the zenith (360° skyline anchor). */
export function createZenithOrbitalRing(
  radius: number,
  yPos: number,
  accentHex: number,
  name: string,
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = name;
  group.position.y = yPos;

  const gunmetal = makeGunmetalMat(0x161f2d, 0.26);
  const gold = makeEngravedGoldMat(0xc58b28, 0.24);
  const glow = makeCoreEmissiveMat(accentHex, 1.75);

  const mainRing = new THREE.Mesh(new THREE.TorusGeometry(radius, 0.11, 14, 96), gunmetal);
  mainRing.rotation.x = Math.PI / 2;
  group.add(mainRing);

  const innerTrack = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.84, 0.045, 12, 80), gold);
  innerTrack.rotation.x = Math.PI / 2;
  innerTrack.position.y = -0.06;
  group.add(innerTrack);

  const energyRail = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.92, 0.018, 10, 96), glow);
  energyRail.rotation.x = Math.PI / 2;
  energyRail.position.y = -0.11;
  group.add(energyRail);

  // 12 radial architectural fins / emitter pods around the zenith halo
  for (let i = 0; i < 12; i++) {
    const a = (i * Math.PI * 2) / 12;
    const fin = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.14, 0.52), i % 2 === 0 ? gunmetal : gold);
    fin.position.set(Math.cos(a) * radius * 0.92, 0, Math.sin(a) * radius * 0.92);
    fin.rotation.y = -a + Math.PI / 2;
    group.add(fin);
  }

  return {
    group,
    update: (t) => {
      group.rotation.y = t * 0.12;
    },
  };
}

// ---------------------------------------------------------------------------
// 3) Sculpted Glowing Energy Landscape + Perimeter Crimson Barrier (Market Radar)
// ---------------------------------------------------------------------------

/**
 * Replaces flat floor circles with a 3D wave-sculpted glowing energy landscape
 * surrounded by a hard crimson containment ring with crackling perimeter discharges.
 */
export function createEnergyTerrain(
  radius: number,
  waveHex: number,
  rimHex: number,
  name: string,
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = name;

  // Sculpted radial wave mesh (64x64 grid trimmed to circular basin in vertex+fragment shader)
  const segs = 64;
  const geo = new THREE.PlaneGeometry(radius * 2.02, radius * 2.02, segs, segs);
  geo.rotateX(-Math.PI / 2);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const z = pos.getZ(i);
    const r = Math.sqrt(x * x + z * z);
    const nr = Math.min(1, r / radius);
    const ridge =
      (Math.sin(x * 1.45) * Math.cos(z * 1.35) * 0.22 +
        Math.sin(r * 2.8 - Math.atan2(z, x) * 2.0) * 0.14) *
      (1.0 - nr * nr * 0.85);
    pos.setY(i, ridge);
  }
  geo.computeVertexNormals();

  const terrainMat = new THREE.ShaderMaterial({
    transparent: true,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uRadius: { value: radius },
      uWaveCol: { value: new THREE.Color(waveHex) },
      uRimCol: { value: new THREE.Color(rimHex) },
    },
    vertexShader: `
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying float vElev;
      uniform float uTime;
      void main() {
        vec3 p = position;
        float r = length(p.xz);
        float liveWave = sin(r * 2.6 - uTime * 2.2) * 0.045 * smoothstep(4.2, 0.5, r);
        p.y += liveWave;
        vElev = p.y;
        vWorldPos = p;
        vNormal = normalize(normalMatrix * normal);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying float vElev;
      uniform float uTime;
      uniform float uRadius;
      uniform vec3 uWaveCol;
      uniform vec3 uRimCol;
      void main() {
        float r = length(vWorldPos.xz);
        float nr = r / uRadius;
        if (nr > 1.0) discard;

        float ang = atan(vWorldPos.z, vWorldPos.x);
        float veins = pow(abs(sin(vWorldPos.x * 5.2 + sin(vWorldPos.z * 3.8 + uTime * 1.1))), 8.0)
                    + pow(abs(sin(vWorldPos.z * 4.7 - cos(vWorldPos.x * 3.4 - uTime * 0.9))), 8.0);
        float pulseRings = pow(0.5 + 0.5 * sin(r * 7.5 - uTime * 3.2), 5.0) * (1.0 - nr * 0.4);
        float rimZone = smoothstep(0.76, 0.99, nr);
        float rimSparks = pow(0.5 + 0.5 * sin(ang * 24.0 + uTime * 5.5), 10.0) * rimZone;

        vec3 baseDark = vec3(0.015, 0.055, 0.052);
        vec3 ridgeGlow = uWaveCol * (clamp(vElev * 2.2 + 0.35, 0.0, 1.2) * 0.85 + veins * 0.9 + pulseRings * 0.55);
        vec3 crimsonEdge = uRimCol * (rimZone * 1.35 + rimSparks * 2.2);
        vec3 col = baseDark + ridgeGlow * (1.0 - rimZone * 0.65) + crimsonEdge;
        float alpha = clamp(0.88 - smoothstep(0.95, 1.0, nr) * 0.88, 0.0, 0.96);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });

  const terrainMesh = new THREE.Mesh(geo, terrainMat);
  terrainMesh.name = `${name}_surface`;
  group.add(terrainMesh);

  // Heavy dark titanium + glowing crimson perimeter containment barrier
  const tiMat = makeGunmetalMat(0x181c26, 0.25);
  const outerRing = new THREE.Mesh(new THREE.TorusGeometry(radius, 0.11, 16, 96), tiMat);
  outerRing.rotation.x = Math.PI / 2;
  outerRing.name = `${name}_titanium_ring`;
  group.add(outerRing);

  const crimsonTube = new THREE.Mesh(
    new THREE.TorusGeometry(radius * 0.985, 0.045, 14, 96),
    makeCoreEmissiveMat(rimHex, 2.2),
  );
  crimsonTube.rotation.x = Math.PI / 2;
  crimsonTube.position.y = 0.05;
  crimsonTube.name = `${name}_rim_barrier`;
  group.add(crimsonTube);

  // 12 radial crimson lightning discharges crackling outward along perimeter
  const bolts: THREE.Line[] = [];
  const boltMat = new THREE.LineBasicMaterial({
    color: rimHex,
    transparent: true,
    opacity: 0.92,
    blending: THREE.AdditiveBlending,
  });
  for (let i = 0; i < 12; i++) {
    const pts: THREE.Vector3[] = [];
    for (let k = 0; k < 6; k++) pts.push(new THREE.Vector3());
    const bGeo = new THREE.BufferGeometry().setFromPoints(pts);
    const line = new THREE.Line(bGeo, boltMat);
    group.add(line);
    bolts.push(line);
  }

  return {
    group,
    update: (t) => {
      terrainMat.uniforms.uTime.value = t;
      bolts.forEach((line, idx) => {
        const baseAng = (idx * Math.PI * 2) / 12 + Math.sin(t * 1.4 + idx) * 0.08;
        const attr = line.geometry.attributes.position as THREE.BufferAttribute;
        for (let k = 0; k < 6; k++) {
          const frac = k / 5;
          const r = radius * (0.94 + frac * 0.34);
          const jitter = Math.sin(t * 18.0 + idx * 5.1 + k * 2.7) * 0.16 * frac;
          const a = baseAng + jitter * 0.22;
          const y = 0.06 - frac * 0.32 + Math.cos(t * 22.0 + k * 3.9 + idx) * 0.07;
          attr.setXYZ(k, Math.cos(a) * r, y, Math.sin(a) * r);
        }
        attr.needsUpdate = true;
      });
    },
  };
}

// ---------------------------------------------------------------------------
// 4) Volumetric Multi-Layer Scanner Beams + Dynamic Plasma Lightning Arcs
// ---------------------------------------------------------------------------

/**
 * Multi-layer volumetric beam/scanner:
 * Layer A: razor-bright inner photon core cylinder
 * Layer B: soft Fresnel-attenuated outer volumetric cone (no hard plastic tube edge)
 */
export function createVolumetricBeam(
  a: THREE.Vector3,
  b: THREE.Vector3,
  coreR: number,
  outerR: number,
  colorHex: number,
  intensity = 1.8,
  name = "volumetric_beam",
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = name;

  const dir = new THREE.Vector3().subVectors(b, a);
  const len = Math.max(0.01, dir.length());
  const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
  const quat = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());

  const coreMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(coreR, coreR, len, 10, 1, true),
    makeCoreEmissiveMat(colorHex, intensity),
  );
  coreMesh.position.copy(mid);
  coreMesh.quaternion.copy(quat);
  group.add(coreMesh);

  const coneMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uColor: { value: new THREE.Color(colorHex) },
    },
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vViewDir = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      uniform float uTime;
      uniform vec3 uColor;
      void main() {
        float facing = abs(dot(normalize(vNormal), normalize(vViewDir)));
        float softCone = pow(clamp(facing, 0.0, 1.0), 2.1);
        float endFade = smoothstep(0.0, 0.14, vUv.y) * (1.0 - smoothstep(0.86, 1.0, vUv.y));
        float pulse = 0.78 + 0.22 * sin(vUv.y * 12.0 - uTime * 5.0);
        float alpha = clamp(softCone * endFade * pulse * 0.42, 0.0, 0.65);
        gl_FragColor = vec4(uColor * 1.45, alpha);
      }
    `,
  });

  const outerMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(outerR * 0.72, outerR, len, 16, 1, true),
    coneMat,
  );
  outerMesh.position.copy(mid);
  outerMesh.quaternion.copy(quat);
  group.add(outerMesh);

  return {
    group,
    update: (t) => {
      coneMat.uniforms.uTime.value = t;
    },
  };
}

/** Dynamic jagged plasma lightning arc between two 3D nodes (deterministic per-frame animation). */
export function createPlasmaArc(
  a: THREE.Vector3,
  b: THREE.Vector3,
  colorHex: number,
  segments = 16,
  jitterAmp = 0.16,
  seed = 1,
  name = "plasma_arc",
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = name;

  const makeStrand = (opacity: number, tint: number) => {
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= segments; i++) pts.push(new THREE.Vector3());
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    return new THREE.Line(
      geo,
      new THREE.LineBasicMaterial({
        color: tint,
        transparent: true,
        opacity,
        blending: THREE.AdditiveBlending,
      }),
    );
  };

  const mainStrand = makeStrand(0.95, 0xffffff);
  const glowStrand = makeStrand(0.75, colorHex);
  group.add(mainStrand, glowStrand);

  const axis = new THREE.Vector3().subVectors(b, a).normalize();
  const upRef = Math.abs(axis.y) < 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(1, 0, 0);
  const perpA = new THREE.Vector3().crossVectors(axis, upRef).normalize();
  const perpB = new THREE.Vector3().crossVectors(axis, perpA).normalize();
  const tmp = new THREE.Vector3();

  const updateStrand = (line: THREE.Line, t: number, ampMul: number, phaseShift: number) => {
    const attr = line.geometry.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i <= segments; i++) {
      const f = i / segments;
      tmp.lerpVectors(a, b, f);
      const env = Math.sin(f * Math.PI);
      const wave1 = Math.sin(f * 13.0 + t * 14.0 + seed * 3.7 + phaseShift);
      const wave2 = Math.cos(f * 23.0 - t * 19.0 + seed * 7.1 - phaseShift);
      tmp.addScaledVector(perpA, wave1 * jitterAmp * env * ampMul);
      tmp.addScaledVector(perpB, wave2 * jitterAmp * env * ampMul);
      attr.setXYZ(i, tmp.x, tmp.y, tmp.z);
    }
    attr.needsUpdate = true;
  };

  return {
    group,
    update: (t) => {
      updateStrand(mainStrand, t, 1.0, 0.0);
      updateStrand(glowStrand, t, 1.45, 1.7);
    },
  };
}

/** Sacred-geometry holographic shield disc with rotating tick rings and hexagonal lattice. */
export function createHoloShieldRing(
  radius: number,
  colorA: number,
  colorB: number,
  name: string,
): { mesh: THREE.Mesh; update: (t: number) => void } {
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uColA: { value: new THREE.Color(colorA) },
      uColB: { value: new THREE.Color(colorB) },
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
      uniform vec3 uColA;
      uniform vec3 uColB;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        if (r > 1.0) discard;
        float ang = atan(p.y, p.x);

        float ring1 = smoothstep(0.025, 0.0, abs(r - 0.92));
        float ring2 = smoothstep(0.02, 0.0, abs(r - 0.68));
        float ring3 = smoothstep(0.018, 0.0, abs(r - 0.42));
        float ticks = smoothstep(0.4, 0.95, sin(ang * 36.0 + uTime * 1.6))
                    * smoothstep(0.66, 0.72, r) * (1.0 - smoothstep(0.86, 0.90, r));
        float hex = smoothstep(0.03, 0.0, abs(cos(mod(ang + uTime * 0.4, 1.0472) - 0.5236) * r - 0.52));
        float coreGlow = exp(-r * r * 5.0) * 0.45;

        float mask = clamp(ring1 + ring2 * 0.9 + ring3 * 0.8 + ticks * 0.75 + hex * 0.85 + coreGlow, 0.0, 1.0);
        vec3 col = mix(uColA, uColB, smoothstep(0.25, 0.9, r));
        gl_FragColor = vec4(col * 1.45, mask * 0.78);
      }
    `,
  });
  const mesh = new THREE.Mesh(new THREE.CircleGeometry(radius, 64), mat);
  mesh.name = name;
  return {
    mesh,
    update: (t) => {
      mat.uniforms.uTime.value = t;
    },
  };
}

/** Multi-tiered engraved golden/bronze hexagonal pedestal with glowing emitter crown. */
export function createGoldenPedestal(
  radius: number,
  height: number,
  accentHex: number,
  name: string,
): THREE.Group {
  const g = new THREE.Group();
  g.name = name;

  const gold = makeEngravedGoldMat(0xd4962a, 0.22);
  const darkMetal = makeGunmetalMat(0x191f2a, 0.28);

  const step0 = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.25, radius * 1.42, height * 0.25, 6), darkMetal);
  step0.position.y = height * 0.125;
  g.add(step0);

  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.88, radius * 1.05, height * 0.62, 6), gold);
  shaft.position.y = height * 0.54;
  g.add(shaft);

  const crown = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.06, radius * 0.94, height * 0.16, 6), gold);
  crown.position.y = height * 0.92;
  g.add(crown);

  const emitter = new THREE.Mesh(
    new THREE.TorusGeometry(radius * 0.82, 0.022, 10, 6),
    makeCoreEmissiveMat(accentHex, 1.9),
  );
  emitter.rotation.x = Math.PI / 2;
  emitter.position.y = height + 0.015;
  g.add(emitter);

  return g;
}

/** Luminous planetary orb with metallic filigree cage & tilted orbital rings (Universe Finale). */
export function createPlanetaryOrb(
  radius: number,
  colorHex: number,
  ringHex: number,
  hasRing: boolean,
  name: string,
): THREE.Group {
  const g = new THREE.Group();
  g.name = name;

  const sphere = new THREE.Mesh(
    new THREE.SphereGeometry(radius, 24, 18),
    makeGemCrystalMat(colorHex, colorHex, 0.52, 1.75, 0.35),
  );
  g.add(sphere);

  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(radius * 0.55, 0),
    makeCoreEmissiveMat(colorHex, 1.95),
  );
  g.add(core);

  const cage = new THREE.Mesh(
    new THREE.TorusGeometry(radius * 1.08, radius * 0.055, 10, 32),
    makeMirrorChromeMat(0xe2e8f0, 0.16),
  );
  cage.rotation.x = Math.PI / 2.6;
  g.add(cage);

  if (hasRing) {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(radius * 1.62, radius * 0.04, 10, 48),
      makeCoreEmissiveMat(ringHex, 1.55),
    );
    ring.rotation.x = Math.PI / 2.2;
    ring.rotation.y = 0.35;
    g.add(ring);
  }

  return g;
}

// ---------------------------------------------------------------------------
// 5) 360° Procedural Cosmic Nebula Skybox + Multi-Color Parallax Star Dust
// ---------------------------------------------------------------------------

/**
 * Seamless 360° procedural cosmic nebula dome (blue-violet-gold clouds + deep star clusters).
 * Guarantees zero empty void from any camera yaw/pitch during 360° orbits.
 */
export function createNebulaSkybox360(
  colPrimary: number,
  colSecondary: number,
  colGold = 0xfbbf24,
): { mesh: THREE.Mesh; mat: THREE.ShaderMaterial } {
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.72 },
      uColA: { value: new THREE.Color(colPrimary) },
      uColB: { value: new THREE.Color(colSecondary) },
      uColGold: { value: new THREE.Color(colGold) },
    },
    vertexShader: `
      varying vec3 vDir;
      void main() {
        vDir = normalize(position);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 vDir;
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uColA;
      uniform vec3 uColB;
      uniform vec3 uColGold;

      float hash(vec3 p) {
        p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
        p *= 17.0;
        return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
      }

      float noise3(vec3 x) {
        vec3 i = floor(x);
        vec3 f = fract(x);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(mix(hash(i + vec3(0,0,0)), hash(i + vec3(1,0,0)), f.x),
              mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
          mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x),
              mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z
        );
      }

      float fbm(vec3 p) {
        float v = 0.0;
        float a = 0.52;
        for (int i = 0; i < 4; i++) {
          v += a * noise3(p);
          p = p * 2.08 + vec3(1.7, 9.2, 4.1);
          a *= 0.5;
        }
        return v;
      }

      void main() {
        vec3 d = normalize(vDir);
        float band = exp(-abs(d.y) * 2.8);
        float n1 = fbm(d * 2.6 + vec3(uTime * 0.012, 0.0, -uTime * 0.008));
        float n2 = fbm(d * 5.1 - vec3(0.0, uTime * 0.01, uTime * 0.015));
        float cloud = smoothstep(0.34, 0.82, n1 * 0.65 + n2 * 0.45) * (0.45 + 0.55 * band);
        float goldVein = pow(smoothstep(0.58, 0.88, n2), 2.5) * band;

        // Crisp circular pinpoint distant star clusters (zero boxy voxel artifacts)
        vec3 pStar = d * 68.0;
        vec3 starCell = floor(pStar);
        vec3 starFrac = fract(pStar) - 0.5;
        float starRnd = hash(starCell);
        float starDist = length(starFrac);
        float star = smoothstep(0.982, 0.999, starRnd) * exp(-starDist * starDist * 75.0)
                   * (0.65 + 0.35 * sin(uTime * 3.0 + starRnd * 60.0));

        vec3 col = mix(uColA, uColB, smoothstep(0.25, 0.78, n1)) * cloud * 0.72
                 + uColGold * goldVein * 0.42
                 + vec3(0.92, 0.96, 1.0) * star * 1.15;
        gl_FragColor = vec4(col, uOpacity);
      }
    `,
  });

  const mesh = new THREE.Mesh(new THREE.SphereGeometry(46, 48, 32), mat);
  mesh.name = "universe3d_nebula_skybox";
  mesh.renderOrder = -25;
  return { mesh, mat };
}

/**
 * Multi-color 3D star dust & sparks cloud rendered as soft circular glowing sprites
 * (zero square pixel artifacts) for rich 360° parallax depth.
 */
export function createMultiColorStarDust(
  count: number,
  paletteHexes: number[],
  minR = 2.0,
  maxR = 13.5,
  ySpread = 8.5,
): { points: THREE.Points; mat: THREE.ShaderMaterial } {
  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  const sizes = new Float32Array(count);
  const phases = new Float32Array(count);
  const cTmp = new THREE.Color();

  for (let i = 0; i < count; i++) {
    const a = seededRand(i * 11.3 + 1.7);
    const b = seededRand(i * 23.9 + 5.1);
    const c = seededRand(i * 41.7 + 9.3);
    const theta = a * Math.PI * 2;
    const r = minR + Math.pow(b, 0.82) * (maxR - minR);
    const y = (c - 0.5) * ySpread;

    positions[i * 3] = Math.cos(theta) * r;
    positions[i * 3 + 1] = y;
    positions[i * 3 + 2] = Math.sin(theta) * r;

    cTmp.setHex(paletteHexes[i % paletteHexes.length]);
    colors[i * 3] = cTmp.r;
    colors[i * 3 + 1] = cTmp.g;
    colors[i * 3 + 2] = cTmp.b;

    sizes[i] = 4.0 + seededRand(i * 71.1) * 11.0;
    phases[i] = seededRand(i * 97.7) * Math.PI * 2;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));
  geo.setAttribute("aSize", new THREE.BufferAttribute(sizes, 1));
  geo.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));

  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
    },
    vertexShader: `
      attribute vec3 aColor;
      attribute float aSize;
      attribute float aPhase;
      varying vec3 vColor;
      varying float vTwinkle;
      uniform float uTime;
      void main() {
        vColor = aColor;
        vTwinkle = 0.62 + 0.38 * sin(uTime * 2.8 + aPhase);
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        gl_PointSize = clamp(aSize * (12.0 / max(1.5, -mv.z)), 1.5, 22.0);
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      varying vec3 vColor;
      varying float vTwinkle;
      void main() {
        vec2 uv = gl_PointCoord * 2.0 - 1.0;
        float d = length(uv);
        if (d > 1.0) discard;
        float core = exp(-d * d * 7.0);
        float halo = pow(max(0.0, 1.0 - d), 2.5) * 0.45;
        gl_FragColor = vec4(vColor * (1.25 + core * 0.9), (core + halo) * vTwinkle * 0.85);
      }
    `,
  });

  const points = new THREE.Points(geo, mat);
  points.name = "universe3d_multicolor_stardust";
  return { points, mat };
}
