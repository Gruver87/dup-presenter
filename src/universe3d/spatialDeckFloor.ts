import * as THREE from "three";

/**
 * Preview / lab deck floors for spatial_3d.
 * Replaces neon radar rings + energy-terrain look with a calmer museum/engineering base.
 * `techno_circuit` — dense motherboard / cyan-trace plate.
 * `reactor_pit` — tiered cyan-ring pit + crimson crystalline rim (arena reference).
 */
export type SpatialDeckFloorStyle =
  | "obsidian_plinth"
  | "glass_deck"
  | "techno_circuit"
  | "reactor_pit"
  | "cinema_live";

/** Deterministic LCG for Remotion-stable greeble layout. */
function floorRng(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (Math.imul(1664525, s) + 1013904223) >>> 0;
    return s / 0x100000000;
  };
}

function muteLegacyFloorNoise(root: THREE.Object3D): void {
  root.traverse((obj) => {
    const n = (obj.name || "").toLowerCase();
    if (
      n.includes("reactor_platform") ||
      n.includes("mech_platform") ||
      n.includes("energy_terrain") ||
      n.includes("energyterrain") ||
      n.includes("deck_neon") ||
      n === "universe3d_chamber_horizon"
    ) {
      obj.visible = false;
    }
  });
}

/** A — black museum plinth, thin chrome inlays, soft mirror. */
function buildObsidianPlinth(accentHex: number): THREE.Group {
  const g = new THREE.Group();
  g.name = "spatial_deck_obsidian_plinth";

  const obsidian = new THREE.MeshPhysicalMaterial({
    color: 0x05070c,
    metalness: 0.92,
    roughness: 0.18,
    clearcoat: 0.85,
    clearcoatRoughness: 0.12,
    envMapIntensity: 1.55,
  });
  const chrome = new THREE.MeshPhysicalMaterial({
    color: 0xd8dee8,
    metalness: 1,
    roughness: 0.12,
    clearcoat: 0.7,
    envMapIntensity: 2.1,
  });
  const edge = new THREE.MeshStandardMaterial({
    color: accentHex,
    emissive: accentHex,
    emissiveIntensity: 0.55,
    metalness: 0.4,
    roughness: 0.35,
    transparent: true,
    opacity: 0.75,
  });

  const plinth = new THREE.Mesh(new THREE.CylinderGeometry(3.15, 3.35, 0.22, 64), obsidian);
  plinth.position.y = -1.52;
  g.add(plinth);

  const bevel = new THREE.Mesh(new THREE.CylinderGeometry(3.38, 3.42, 0.04, 64), chrome);
  bevel.position.y = -1.4;
  g.add(bevel);

  for (const [r, y] of [
    [2.05, -1.39],
    [2.72, -1.39],
  ] as const) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.012, 10, 96), chrome);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = y;
    g.add(ring);
  }

  const rim = new THREE.Mesh(new THREE.TorusGeometry(3.2, 0.01, 8, 96), edge);
  rim.rotation.x = Math.PI / 2;
  rim.position.y = -1.385;
  g.add(rim);

  // Soft mirror disc (receives env reflections under the hero)
  const mirror = new THREE.Mesh(
    new THREE.CircleGeometry(2.55, 64),
    new THREE.MeshPhysicalMaterial({
      color: 0x0a1018,
      metalness: 0.98,
      roughness: 0.06,
      clearcoat: 1,
      clearcoatRoughness: 0.04,
      envMapIntensity: 2.4,
      transparent: true,
      opacity: 0.92,
    }),
  );
  mirror.rotation.x = -Math.PI / 2;
  mirror.position.y = -1.385;
  g.add(mirror);

  return g;
}

/**
 * B — glass/metal dais matching approved still:
 * reflective blue-grey plate, cyan hex-star etch, thin neon rim; void stays black.
 */
function buildGlassDeck(accentHex: number): THREE.Group {
  const g = new THREE.Group();
  g.name = "spatial_deck_glass";

  const lineHex = 0xe8f4ff;
  const rimHex = accentHex || 0x67e8f9;

  const glass = new THREE.MeshPhysicalMaterial({
    color: 0x1a2838,
    metalness: 0.72,
    roughness: 0.12,
    transmission: 0.18,
    thickness: 0.4,
    transparent: true,
    opacity: 0.94,
    clearcoat: 1,
    clearcoatRoughness: 0.06,
    envMapIntensity: 2.1,
  });
  const lineMat = new THREE.MeshStandardMaterial({
    color: lineHex,
    emissive: rimHex,
    emissiveIntensity: 1.85,
    metalness: 0.2,
    roughness: 0.25,
    toneMapped: false,
  });
  const rimMat = new THREE.MeshStandardMaterial({
    color: rimHex,
    emissive: rimHex,
    emissiveIntensity: 2.1,
    metalness: 0.15,
    roughness: 0.3,
    toneMapped: false,
  });
  const under = new THREE.MeshStandardMaterial({
    color: rimHex,
    emissive: rimHex,
    emissiveIntensity: 0.45,
    transparent: true,
    opacity: 0.22,
    roughness: 0.55,
  });

  const deckY = -1.48;
  const radius = 3.5;

  const deck = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius + 0.08, 0.09, 72), glass);
  deck.position.y = deckY;
  g.add(deck);

  // Soft under wash
  const wash = new THREE.Mesh(new THREE.CircleGeometry(radius - 0.15, 64), under);
  wash.rotation.x = -Math.PI / 2;
  wash.position.y = deckY - 0.06;
  g.add(wash);

  // Hex-star etch: 6 radials + hexagon + inner hex (as in approved still)
  const topY = deckY + 0.055;
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const spoke = new THREE.Mesh(new THREE.BoxGeometry(0.018, 0.012, radius * 1.55), lineMat);
    spoke.position.set(Math.cos(a) * radius * 0.42, topY, Math.sin(a) * radius * 0.42);
    spoke.rotation.y = -a;
    g.add(spoke);
  }
  for (const rr of [radius * 0.42, radius * 0.72]) {
    for (let i = 0; i < 6; i++) {
      const a0 = (i * Math.PI * 2) / 6;
      const a1 = ((i + 1) * Math.PI * 2) / 6;
      const x0 = Math.cos(a0) * rr;
      const z0 = Math.sin(a0) * rr;
      const x1 = Math.cos(a1) * rr;
      const z1 = Math.sin(a1) * rr;
      const len = Math.hypot(x1 - x0, z1 - z0);
      const midX = (x0 + x1) * 0.5;
      const midZ = (z0 + z1) * 0.5;
      const edge = new THREE.Mesh(new THREE.BoxGeometry(0.014, 0.01, len), lineMat);
      edge.position.set(midX, topY, midZ);
      edge.rotation.y = -Math.atan2(z1 - z0, x1 - x0) + Math.PI / 2;
      g.add(edge);
    }
  }

  // Thin cyan neon rim
  const rim = new THREE.Mesh(new THREE.TorusGeometry(radius - 0.02, 0.02, 10, 96), rimMat);
  rim.rotation.x = Math.PI / 2;
  rim.position.y = topY + 0.002;
  g.add(rim);

  return g;
}

/**
 * Reference techno floor: dense dark-metal greeble tiles, cyan circuit traces,
 * clear center plinth for the Tripo hero, optional cyan crystal pillars on rim.
 */
function buildTechnoCircuitFloor(accentHex: number): THREE.Group {
  const g = new THREE.Group();
  g.name = "spatial_deck_techno_circuit";
  const rand = floorRng(0x7ec70f10);
  const circuitHex = 0x38bdf8;
  const accent = accentHex || circuitHex;

  const metalDark = new THREE.MeshPhysicalMaterial({
    color: 0x070b12,
    metalness: 0.96,
    roughness: 0.28,
    clearcoat: 0.55,
    clearcoatRoughness: 0.2,
    envMapIntensity: 1.65,
  });
  const metalMid = new THREE.MeshPhysicalMaterial({
    color: 0x121826,
    metalness: 0.94,
    roughness: 0.22,
    clearcoat: 0.6,
    envMapIntensity: 1.85,
  });
  const chrome = new THREE.MeshPhysicalMaterial({
    color: 0xc9d2e0,
    metalness: 1,
    roughness: 0.14,
    clearcoat: 0.7,
    envMapIntensity: 2.15,
  });
  const circuitMat = new THREE.MeshStandardMaterial({
    color: circuitHex,
    emissive: circuitHex,
    emissiveIntensity: 2.4,
    metalness: 0.15,
    roughness: 0.35,
    toneMapped: false,
  });
  const crystalMat = new THREE.MeshPhysicalMaterial({
    color: 0x67e8f9,
    emissive: circuitHex,
    emissiveIntensity: 1.35,
    metalness: 0.05,
    roughness: 0.08,
    transmission: 0.55,
    thickness: 0.8,
    transparent: true,
    opacity: 0.92,
    clearcoat: 1,
    envMapIntensity: 1.4,
  });

  const deckY = -1.52;
  const radius = 4.35;
  const clearR = 1.15;

  // Deep base plate (absorbs gaps between greebles)
  const base = new THREE.Mesh(new THREE.CylinderGeometry(radius + 0.08, radius + 0.12, 0.14, 72), metalDark);
  base.position.y = deckY - 0.05;
  g.add(base);

  // Instanced greeble tiles — motherboard density, circular mask, clear center
  const tileGeo = new THREE.BoxGeometry(1, 1, 1);
  const maxTiles = 920;
  const tiles = new THREE.InstancedMesh(tileGeo, metalMid, maxTiles);
  tiles.name = "techno_greeble_tiles";
  tiles.instanceMatrix.setUsage(THREE.StaticDrawUsage);
  const dummy = new THREE.Object3D();
  let placed = 0;
  const cell = 0.22;
  const half = Math.floor(radius / cell);
  for (let ix = -half; ix <= half && placed < maxTiles; ix++) {
    for (let iz = -half; iz <= half && placed < maxTiles; iz++) {
      const x = (ix + (rand() - 0.5) * 0.15) * cell;
      const z = (iz + (rand() - 0.5) * 0.15) * cell;
      const r = Math.hypot(x, z);
      if (r < clearR + 0.08 || r > radius - 0.06) continue;
      if (rand() < 0.12) continue; // sparse gaps = circuit trenches
      const w = cell * (0.55 + rand() * 0.42);
      const d = cell * (0.55 + rand() * 0.42);
      const h = 0.035 + rand() * 0.11 + (rand() < 0.08 ? 0.14 : 0);
      dummy.position.set(x, deckY + h * 0.5, z);
      dummy.scale.set(w, h, d);
      dummy.rotation.set(0, rand() < 0.18 ? (rand() - 0.5) * 0.35 : 0, 0);
      dummy.updateMatrix();
      tiles.setMatrixAt(placed++, dummy.matrix);
    }
  }
  tiles.count = placed;
  tiles.instanceMatrix.needsUpdate = true;
  g.add(tiles);

  // Cyan circuit traces — radial + concentric grooves
  const traces = new THREE.Group();
  traces.name = "techno_circuit_traces";
  for (let i = 0; i < 18; i++) {
    const a = (i * Math.PI * 2) / 18 + 0.07;
    const len = radius - clearR - 0.25;
    const mid = clearR + 0.2 + len * 0.5;
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.018, 0.012, len * (0.55 + (i % 3) * 0.12)), circuitMat);
    bar.position.set(Math.cos(a) * mid, deckY + 0.02, Math.sin(a) * mid);
    bar.rotation.y = -a;
    traces.add(bar);
  }
  for (const rr of [1.55, 2.25, 2.95, 3.65]) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(rr, 0.011, 8, 96), circuitMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = deckY + 0.022;
    traces.add(ring);
  }
  // Short orthogonal stubs (PCB look)
  for (let i = 0; i < 40; i++) {
    const a = rand() * Math.PI * 2;
    const r = clearR + 0.35 + rand() * (radius - clearR - 0.5);
    const stub = new THREE.Mesh(
      new THREE.BoxGeometry(0.014, 0.01, 0.18 + rand() * 0.35),
      circuitMat,
    );
    stub.position.set(Math.cos(a) * r, deckY + 0.018, Math.sin(a) * r);
    stub.rotation.y = -a + (rand() < 0.5 ? Math.PI / 2 : 0);
    traces.add(stub);
  }
  g.add(traces);

  // Center hero plinth (tiered chrome — room for Tripo, not a lotus)
  const plinth = new THREE.Group();
  plinth.name = "techno_hero_plinth";
  const p0 = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.28, 0.1, 48), metalDark);
  p0.position.y = deckY + 0.06;
  const p1 = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 1.05, 0.08, 48), chrome);
  p1.position.y = deckY + 0.14;
  const p2 = new THREE.Mesh(new THREE.TorusGeometry(1.05, 0.018, 10, 64), circuitMat);
  p2.rotation.x = Math.PI / 2;
  p2.position.y = deckY + 0.19;
  const mirror = new THREE.Mesh(
    new THREE.CircleGeometry(0.88, 48),
    new THREE.MeshPhysicalMaterial({
      color: 0x0a121c,
      metalness: 0.98,
      roughness: 0.06,
      clearcoat: 1,
      envMapIntensity: 2.5,
    }),
  );
  mirror.rotation.x = -Math.PI / 2;
  mirror.position.y = deckY + 0.185;
  plinth.add(p0, p1, p2, mirror);
  g.add(plinth);

  // Outer chrome rim
  const outerRim = new THREE.Mesh(new THREE.TorusGeometry(radius - 0.02, 0.03, 10, 96), chrome);
  outerRim.rotation.x = Math.PI / 2;
  outerRim.position.y = deckY + 0.08;
  g.add(outerRim);
  const outerGlow = new THREE.Mesh(new THREE.TorusGeometry(radius - 0.02, 0.012, 8, 96), circuitMat);
  outerGlow.rotation.x = Math.PI / 2;
  outerGlow.position.y = deckY + 0.1;
  g.add(outerGlow);

  // Cyan crystal pillars on mechanical pedestals (reference rim language)
  for (let i = 0; i < 7; i++) {
    const a = (i * Math.PI * 2) / 7 + 0.2;
    const r = 2.55 + (i % 2) * 0.35;
    const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.28, 0.12, 20), chrome);
    ped.position.set(Math.cos(a) * r, deckY + 0.12, Math.sin(a) * r);
    g.add(ped);
    const h = 0.85 + (i % 3) * 0.28;
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.14, h, 6), crystalMat);
    shaft.position.set(Math.cos(a) * r, deckY + 0.18 + h * 0.5, Math.sin(a) * r);
    g.add(shaft);
    const tip = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.28, 6), crystalMat);
    tip.position.set(Math.cos(a) * r, deckY + 0.18 + h + 0.12, Math.sin(a) * r);
    g.add(tip);
    const lamp = new THREE.PointLight(accent, 0.55, 2.8);
    lamp.position.set(Math.cos(a) * r, deckY + 0.5 + h * 0.4, Math.sin(a) * r);
    g.add(lamp);
  }

  return g;
}

/**
 * Mount deck floor into the spatial scene and mute legacy neon floor noise.
 */
export function applySpatialDeckFloor(
  sceneRoot: THREE.Object3D,
  chapterRoot: THREE.Object3D,
  chamberGroup: THREE.Object3D,
  style: SpatialDeckFloorStyle,
  accentHex: number,
): THREE.Group {
  muteLegacyFloorNoise(chapterRoot);
  muteLegacyFloorNoise(chamberGroup);

  // Black void for glass_deck (B): no stars, no horizon rings, no nebula dome
  const forceBlackVoid = style === "glass_deck";
  chamberGroup.traverse((obj) => {
    if (obj instanceof THREE.Points) {
      obj.visible = false;
      return;
    }
    const n = (obj.name || "").toLowerCase();
    if (
      n === "universe3d_chamber_horizon" ||
      n.includes("nebula") ||
      n.includes("skybox") ||
      n.includes("star") ||
      n.includes("dust")
    ) {
      obj.visible = false;
      return;
    }
    if (forceBlackVoid && obj instanceof THREE.Mesh && obj.renderOrder === -20) {
      obj.visible = false;
    }
    if (
      forceBlackVoid &&
      obj instanceof THREE.Mesh &&
      obj.material instanceof THREE.ShaderMaterial &&
      obj.geometry instanceof THREE.SphereGeometry
    ) {
      obj.visible = false;
    }
  });

  // Deck owns floor language — hide chapter green spires / scanner / particle clutter
  if (
    style === "techno_circuit" ||
    style === "reactor_pit" ||
    style === "cinema_live" ||
    style === "glass_deck"
  ) {
    chapterRoot.traverse((obj) => {
      if (forceBlackVoid && obj instanceof THREE.Points) {
        obj.visible = false;
        return;
      }
      const n = (obj.name || "").toLowerCase();
      if (
        n.includes("tower") ||
        n.includes("spire") ||
        n.includes("scanner_ray") ||
        n.includes("central_golden_beam") ||
        n.includes("cross_laser") ||
        n.includes("zenith") ||
        (forceBlackVoid &&
          (n.includes("holo") ||
            n.includes("dust") ||
            n.includes("star") ||
            n.includes("plasma") ||
            n.includes("beam") ||
            n.includes("arc_") ||
            n.includes("_arc")))
      ) {
        obj.visible = false;
      }
    });
  }

  // `cinema_live` = CSS3D video disc in UniverseInside3D (no procedural mesh)
  if (style === "cinema_live") {
    const placeholder = new THREE.Group();
    placeholder.name = "spatial_deck_cinema_live_placeholder";
    sceneRoot.add(placeholder);
    return placeholder;
  }

  const floor =
    style === "obsidian_plinth"
      ? buildObsidianPlinth(accentHex)
      : style === "glass_deck"
        ? buildGlassDeck(accentHex)
        : style === "techno_circuit"
          ? buildTechnoCircuitFloor(accentHex)
          : buildReactorPitFloor(accentHex);
  sceneRoot.add(floor);
  return floor;
}

/**
 * Arena reference: recessed concentric cyan-tech rings stepping into a pit,
 * Tripo hero stands in the clear core; outer rim = crimson crystalline energy field.
 */
function buildReactorPitFloor(_accentHex: number): THREE.Group {
  const g = new THREE.Group();
  g.name = "spatial_deck_reactor_pit";
  const rand = floorRng(0xc7a51c0);
  const cyan = 0x2ee6d6;
  const cyanHot = 0x7cf7ff;
  const crimson = 0xff1e42;
  const crimsonDeep = 0x8b0a1e;

  const metal = new THREE.MeshPhysicalMaterial({
    color: 0x0a1018,
    metalness: 0.96,
    roughness: 0.26,
    clearcoat: 0.5,
    envMapIntensity: 1.7,
  });
  const metalBand = new THREE.MeshPhysicalMaterial({
    color: 0x151c28,
    metalness: 0.94,
    roughness: 0.2,
    clearcoat: 0.55,
    envMapIntensity: 1.9,
  });
  const cyanGlow = new THREE.MeshStandardMaterial({
    color: cyan,
    emissive: cyan,
    emissiveIntensity: 2.6,
    metalness: 0.1,
    roughness: 0.3,
    toneMapped: false,
  });
  const cyanSoft = new THREE.MeshStandardMaterial({
    color: cyanHot,
    emissive: cyan,
    emissiveIntensity: 1.4,
    metalness: 0.2,
    roughness: 0.35,
    toneMapped: false,
  });
  const redCrystal = new THREE.MeshPhysicalMaterial({
    color: 0x4a0510,
    emissive: crimson,
    emissiveIntensity: 1.55,
    metalness: 0.15,
    roughness: 0.22,
    transmission: 0.25,
    thickness: 0.6,
    transparent: true,
    opacity: 0.94,
    clearcoat: 0.8,
  });
  const redSpark = new THREE.MeshStandardMaterial({
    color: crimson,
    emissive: crimson,
    emissiveIntensity: 2.8,
    toneMapped: false,
  });

  const topY = -1.28;
  // Tier radii / depths — outer high → center low (pit)
  const tiers: { rOuter: number; rInner: number; y: number; h: number }[] = [
    { rOuter: 4.55, rInner: 3.55, y: topY, h: 0.22 },
    { rOuter: 3.55, rInner: 2.65, y: topY - 0.28, h: 0.26 },
    { rOuter: 2.65, rInner: 1.85, y: topY - 0.58, h: 0.28 },
    { rOuter: 1.85, rInner: 1.15, y: topY - 0.92, h: 0.3 },
  ];

  for (const [ti, t] of tiers.entries()) {
    // Solid ring body (cylinder shell approx via torus + thin walls)
    const ring = new THREE.Mesh(
      new THREE.CylinderGeometry(t.rOuter, t.rOuter, t.h, 64, 1, true),
      ti % 2 === 0 ? metal : metalBand,
    );
    ring.position.y = t.y;
    g.add(ring);
    const innerWall = new THREE.Mesh(
      new THREE.CylinderGeometry(t.rInner, t.rInner, t.h + 0.04, 64, 1, true),
      metal,
    );
    innerWall.position.y = t.y;
    g.add(innerWall);
    // Top deck annulus
    const deckShape = new THREE.Shape();
    deckShape.absarc(0, 0, t.rOuter - 0.02, 0, Math.PI * 2, false);
    const hole = new THREE.Path();
    hole.absarc(0, 0, t.rInner + 0.02, 0, Math.PI * 2, true);
    deckShape.holes.push(hole);
    const deckGeo = new THREE.ExtrudeGeometry(deckShape, { depth: 0.045, bevelEnabled: false });
    deckGeo.rotateX(-Math.PI / 2);
    const deck = new THREE.Mesh(deckGeo, metalBand);
    deck.position.y = t.y + t.h * 0.5;
    g.add(deck);

    // Cyan emissive circuit strips on each tier
    const glowRing = new THREE.Mesh(
      new THREE.TorusGeometry((t.rOuter + t.rInner) * 0.5, 0.035 + ti * 0.006, 10, 96),
      cyanGlow,
    );
    glowRing.rotation.x = Math.PI / 2;
    glowRing.position.y = t.y + t.h * 0.5 + 0.03;
    g.add(glowRing);
    const fine = new THREE.Mesh(
      new THREE.TorusGeometry(t.rInner + 0.12, 0.012, 8, 80),
      cyanSoft,
    );
    fine.rotation.x = Math.PI / 2;
    fine.position.y = t.y + t.h * 0.5 + 0.04;
    g.add(fine);

    // Radial PCB ticks on annulus
    const midR = (t.rOuter + t.rInner) * 0.5;
    const tickN = 16 + ti * 4;
    for (let i = 0; i < tickN; i++) {
      if (rand() < 0.25) continue;
      const a = (i * Math.PI * 2) / tickN;
      const tick = new THREE.Mesh(
        new THREE.BoxGeometry(0.014, 0.012, (t.rOuter - t.rInner) * 0.55),
        cyanSoft,
      );
      tick.position.set(Math.cos(a) * midR, t.y + t.h * 0.5 + 0.035, Math.sin(a) * midR);
      tick.rotation.y = -a;
      g.add(tick);
    }
  }

  // Pit floor + clear hero pad
  const pitFloor = new THREE.Mesh(new THREE.CylinderGeometry(1.12, 1.18, 0.1, 48), metal);
  pitFloor.position.y = topY - 1.22;
  g.add(pitFloor);
  const heroPad = new THREE.Mesh(
    new THREE.CylinderGeometry(0.72, 0.78, 0.06, 48),
    new THREE.MeshPhysicalMaterial({
      color: 0x0c1820,
      metalness: 0.98,
      roughness: 0.08,
      clearcoat: 1,
      envMapIntensity: 2.4,
      emissive: cyan,
      emissiveIntensity: 0.25,
    }),
  );
  heroPad.position.y = topY - 1.14;
  g.add(heroPad);
  const coreRing = new THREE.Mesh(new THREE.TorusGeometry(0.78, 0.028, 10, 64), cyanGlow);
  coreRing.rotation.x = Math.PI / 2;
  coreRing.position.y = topY - 1.1;
  g.add(coreRing);

  // Soft vertical shaft light (reference beam) — thin, does not replace Tripo
  const shaft = new THREE.Mesh(
    new THREE.CylinderGeometry(0.04, 0.07, 3.2, 12),
    new THREE.MeshBasicMaterial({
      color: cyanHot,
      transparent: true,
      opacity: 0.22,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  );
  shaft.position.y = topY - 0.2;
  g.add(shaft);
  const coreLamp = new THREE.PointLight(cyan, 1.35, 6.5);
  coreLamp.position.set(0, topY - 0.6, 0);
  g.add(coreLamp);

  // Crimson crystalline outer field
  const rimR = 4.7;
  for (let i = 0; i < 48; i++) {
    const a = (i * Math.PI * 2) / 48 + rand() * 0.08;
    const r = rimR + rand() * 1.35;
    const h = 0.45 + rand() * 1.55;
    const shard = new THREE.Mesh(
      new THREE.ConeGeometry(0.08 + rand() * 0.14, h, 5),
      rand() < 0.25 ? redSpark : redCrystal,
    );
    shard.position.set(Math.cos(a) * r, topY + h * 0.35 + rand() * 0.2, Math.sin(a) * r);
    shard.rotation.z = (rand() - 0.5) * 0.55;
    shard.rotation.x = (rand() - 0.5) * 0.4;
    g.add(shard);
  }
  // Low red energy ridges between shards
  for (let i = 0; i < 24; i++) {
    const a = (i * Math.PI * 2) / 24;
    const ridge = new THREE.Mesh(
      new THREE.BoxGeometry(0.06, 0.08 + rand() * 0.2, 0.9 + rand() * 0.8),
      redSpark,
    );
    const r = rimR + 0.15;
    ridge.position.set(Math.cos(a) * r, topY + 0.08, Math.sin(a) * r);
    ridge.rotation.y = -a + Math.PI / 2;
    g.add(ridge);
  }
  const rimGlow = new THREE.Mesh(new THREE.TorusGeometry(rimR - 0.05, 0.04, 8, 96), redSpark);
  rimGlow.rotation.x = Math.PI / 2;
  rimGlow.position.y = topY + 0.02;
  g.add(rimGlow);
  const rimLamp = new THREE.PointLight(crimsonDeep, 0.85, 9);
  rimLamp.position.set(0, topY + 0.8, 0);
  g.add(rimLamp);

  void _accentHex;
  return g;
}
