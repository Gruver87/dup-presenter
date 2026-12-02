import * as THREE from "three";

/**
 * Cinema shell for spatial_3d chapters:
 * Keeps the approved 360° engineering skeleton intact and wraps it with a
 * photorealistic "skin" projected from the chapter's main-film stills
 * (`gallery_frames` / cinema JPEGs already on disk under public/cinema/).
 *
 * This is not neural-mesh reconstruction — it is honest surface cladding:
 * curved cinema walls, floating framed screens, and projected emissive maps
 * on platforms / glass plates so the orbit never reads as naked primitives.
 */
export function dressChapterWithCinemaShell(
  chapterRoot: THREE.Group,
  texA: THREE.Texture | null,
  texB: THREE.Texture | null,
  accentHex: number,
  cardTexture: THREE.Texture | null = null,
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = "cinema_shell_cladding";

  const textures = [texA, texB].filter(Boolean) as THREE.Texture[];
  if (textures.length === 0) {
    return { group, update: () => undefined };
  }
  textures.forEach((tx) => {
    tx.colorSpace = THREE.SRGBColorSpace;
    tx.wrapS = THREE.ClampToEdgeWrapping;
    tx.wrapT = THREE.ClampToEdgeWrapping;
  });

  const chrome = new THREE.MeshPhysicalMaterial({
    color: 0x1a2333,
    metalness: 0.9,
    roughness: 0.22,
    clearcoat: 0.55,
    envMapIntensity: 1.4,
  });
  const trimGlow = new THREE.MeshStandardMaterial({
    color: accentHex,
    emissive: accentHex,
    emissiveIntensity: 1.35,
    roughness: 0.25,
    metalness: 0.35,
  });

  // -------------------------------------------------------------------------
  // 1) Mid-radius curved cinema walls (the "skin" around the skeleton)
  //    Closer + denser + more opaque than the distant chamber gallery.
  // -------------------------------------------------------------------------
  const wallGroup = new THREE.Group();
  wallGroup.name = "cinema_shell_walls";
  const wallCount = 8;
  const wallR = 7.4;
  const wallArc = 0.52;
  for (let i = 0; i < wallCount; i++) {
    const ang = (i * Math.PI * 2) / wallCount + Math.PI / 8;
    const geo = new THREE.CylinderGeometry(wallR, wallR, 3.6, 28, 1, true, ang - wallArc * 0.5, wallArc);
    const uv = geo.attributes.uv;
    for (let k = 0; k < uv.count; k++) uv.setX(k, 1.0 - uv.getX(k));
    uv.needsUpdate = true;

    const mat = new THREE.MeshPhysicalMaterial({
      map: textures[i % textures.length],
      color: 0xffffff,
      transparent: true,
      opacity: 0.96,
      roughness: 0.1,
      metalness: 0.04,
      clearcoat: 0.85,
      clearcoatRoughness: 0.08,
      side: THREE.DoubleSide,
      depthWrite: false,
      emissiveMap: textures[i % textures.length],
      emissive: new THREE.Color(0xffffff),
      emissiveIntensity: 0.85,
    });
    const panel = new THREE.Mesh(geo, mat);
    panel.position.y = 0.15 + (i % 2 === 0 ? 0.25 : -0.2);
    wallGroup.add(panel);

    // Thin metallic top/bottom rails so panels read as mounted cinema modules
    for (const yOff of [1.78, -1.78]) {
      const rail = new THREE.Mesh(new THREE.TorusGeometry(wallR - 0.02, 0.02, 8, 28, wallArc), trimGlow);
      rail.rotation.x = Math.PI / 2;
      rail.rotation.z = -(ang - wallArc * 0.5) + Math.PI / 2;
      rail.position.y = panel.position.y + yOff;
      wallGroup.add(rail);
    }
  }
  group.add(wallGroup);

  // -------------------------------------------------------------------------
  // 2) Four floating framed cinema screens — pushed OUT so chrome hero owns frame
  // -------------------------------------------------------------------------
  const screens: THREE.Group[] = [];
  for (let i = 0; i < 4; i++) {
    const ang = (i * Math.PI * 2) / 4 + Math.PI / 4;
    const g = new THREE.Group();
    g.position.set(Math.cos(ang) * 7.2, 0.85 + (i % 2) * 0.45, Math.sin(ang) * 7.2);
    g.lookAt(0, 0.4, 0);

    const frame = new THREE.Mesh(new THREE.BoxGeometry(2.55, 1.48, 0.08), chrome);
    g.add(frame);

    const screenMat = new THREE.MeshPhysicalMaterial({
      map: textures[i % textures.length],
      emissiveMap: textures[i % textures.length],
      emissive: new THREE.Color(0xffffff),
      emissiveIntensity: 1.15,
      roughness: 0.08,
      metalness: 0.03,
      clearcoat: 1,
      clearcoatRoughness: 0.05,
      transparent: true,
      opacity: 1,
    });
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(2.35, 1.32), screenMat);
    screen.position.z = 0.055;
    g.add(screen);

    const edge = new THREE.Mesh(new THREE.BoxGeometry(2.45, 0.04, 0.02), trimGlow);
    edge.position.set(0, 0.72, 0.06);
    g.add(edge);

    group.add(g);
    screens.push(g);
  }

  // -------------------------------------------------------------------------
  // 3) Project cinema stills onto existing platform / smoked-glass surfaces
  //    (keeps skeleton geometry; only upgrades the "skin" material slots)
  // -------------------------------------------------------------------------
  const projected: THREE.MeshPhysicalMaterial[] = [];
  chapterRoot.traverse((obj) => {
    if (!(obj instanceof THREE.Mesh)) return;
    const n = (obj.name || "").toLowerCase();
    const isPlatform =
      n.includes("reactor_platform") ||
      n.includes("smoked_glass") ||
      n.includes("depth_core") ||
      n.includes("mech_platform") ||
      n.endsWith("_surface") ||
      n.includes("base_drum");
    if (!isPlatform) return;
    if (!(obj.material instanceof THREE.MeshPhysicalMaterial) && !(obj.material instanceof THREE.MeshStandardMaterial)) {
      return;
    }

    const skin = textures[projected.length % textures.length];
    const mat = new THREE.MeshPhysicalMaterial({
      map: skin,
      color: 0xb8c4d4,
      metalness: 0.35,
      roughness: 0.22,
      clearcoat: 0.75,
      clearcoatRoughness: 0.1,
      transparent: true,
      opacity: 0.88,
      emissiveMap: skin,
      emissive: new THREE.Color(0xffffff),
      emissiveIntensity: 0.18,
      envMapIntensity: 1.35,
    });
    obj.material = mat;
    projected.push(mat);
  });

  // -------------------------------------------------------------------------
  // 4) Soft rim wash — keep off the chrome core (accent from side, not center)
  // -------------------------------------------------------------------------
  const wash = new THREE.PointLight(accentHex, 0.45, 14);
  wash.position.set(2.8, 2.0, 1.5);
  group.add(wash);

  // -------------------------------------------------------------------------
  // 5) Dress product emblems with main-film volumetric cinema skins
  // -------------------------------------------------------------------------
  const emblemDress = dressEmblemsWithMainFilmLook(chapterRoot, textures, accentHex, cardTexture);
  group.add(emblemDress.group);

  return {
    group,
    update: (t) => {
      wallGroup.rotation.y = t * 0.028;
      screens.forEach((s, i) => {
        s.position.y = 0.55 + (i % 2) * 0.35 + Math.sin(t * 1.1 + i) * 0.08;
        s.rotation.y += 0.0008;
      });
      wash.intensity = 1.0 + 0.25 * Math.sin(t * 2.2);
      emblemDress.update(t);
    },
  };
}

/**
 * Wraps every `emblem_*` sculpture with a translucent spherical cinema volume
 * skinned from the chapter's main-film stills (+ optional product card),
 * so heroes read as the same photoreal masses as in the HD neural film —
 * not naked primitives.
 */
export function dressEmblemsWithMainFilmLook(
  chapterRoot: THREE.Group,
  filmTextures: THREE.Texture[],
  accentHex: number,
  cardTexture: THREE.Texture | null,
): { group: THREE.Group; update: (t: number) => void } {
  const group = new THREE.Group();
  group.name = "emblem_cinema_volume_skins";
  if (filmTextures.length === 0 && !cardTexture) {
    return { group, update: () => undefined };
  }

  const skins = [...filmTextures];
  if (cardTexture) {
    cardTexture.colorSpace = THREE.SRGBColorSpace;
    skins.unshift(cardTexture);
  }
  skins.forEach((tx) => {
    tx.colorSpace = THREE.SRGBColorSpace;
    tx.wrapS = THREE.ClampToEdgeWrapping;
    tx.wrapT = THREE.ClampToEdgeWrapping;
  });

  // Only dress direct chapter children that are hero emblems / cores —
  // never nested volume-orb internals (avoids stacked white wash).
  const heroRoots: THREE.Object3D[] = [];
  chapterRoot.children.forEach((obj) => {
    const n = (obj.name || "").toLowerCase();
    const isHero =
      n.startsWith("emblem_") ||
      n.endsWith("_core") ||
      n.includes("heart_crystal") ||
      n.includes("core_crystal") ||
      n.includes("gyro_outer") ||
      n.includes("optics_lens") ||
      n.includes("holo_shield") ||
      n.includes("lotus_core") ||
      n.includes("emerald_sphere");
    if (isHero) heroRoots.push(obj);
  });
  // Also catch constellation orbit emblems one level deeper
  chapterRoot.traverse((obj) => {
    if (!(obj instanceof THREE.Group)) return;
    const n = (obj.name || "").toLowerCase();
    if (n.startsWith("emblem_") && !heroRoots.includes(obj)) heroRoots.push(obj);
  });

  // REAL chrome heroes: NO soft film shells / NO emissiveMap cladding on metal.
  // Only a cyan/accent point light so faceted straps stay hard-surface readable.
  void skins;
  heroRoots.forEach((obj) => {
    if (obj.getObjectByName(`${obj.name}_cinema_rim`)) return;
    const rim = new THREE.PointLight(accentHex, 1.15, 5.2);
    rim.position.set(0.45, 0.65, 1.05);
    rim.name = `${obj.name}_cinema_rim`;
    obj.add(rim);
    const cool = new THREE.PointLight(0x67e8f9, 0.85, 4.5);
    cool.position.set(-0.55, -0.25, 0.85);
    cool.name = `${obj.name}_cinema_cool`;
    obj.add(cool);
  });

  return {
    group,
    update: () => undefined,
  };
}

/**
 * Strengthens the distant 360° chamber gallery so cinema stills read as a
 * continuous photorealistic surround instead of faint wallpaper.
 */
export function reinforceChamberCinemaGallery(
  chamberGroup: THREE.Group,
  texA: THREE.Texture | null,
  texB: THREE.Texture | null,
  accentHex: number,
): void {
  const textures = [texA, texB].filter(Boolean) as THREE.Texture[];
  if (textures.length === 0) return;
  textures.forEach((tx) => {
    tx.colorSpace = THREE.SRGBColorSpace;
  });

  // Add a second, closer ring of cinema panels if not already reinforced
  if (chamberGroup.getObjectByName("cinema_shell_inner_gallery")) return;

  const gallery = new THREE.Group();
  gallery.name = "cinema_shell_inner_gallery";
  const count = 8;
  const radius = 9.2;
  const arc = 0.48;
  for (let i = 0; i < count; i++) {
    const ang = (i * Math.PI * 2) / count;
    const geo = new THREE.CylinderGeometry(radius, radius, 3.3, 24, 1, true, ang - arc * 0.5, arc);
    const uv = geo.attributes.uv;
    for (let k = 0; k < uv.count; k++) uv.setX(k, 1.0 - uv.getX(k));
    uv.needsUpdate = true;
    const panel = new THREE.Mesh(
      geo,
      new THREE.MeshPhysicalMaterial({
        map: textures[i % textures.length],
        transparent: true,
        opacity: 0.92,
        roughness: 0.1,
        metalness: 0.04,
        clearcoat: 0.8,
        side: THREE.DoubleSide,
        depthWrite: false,
        emissiveMap: textures[i % textures.length],
        emissive: new THREE.Color(0xffffff),
        emissiveIntensity: 0.75,
      }),
    );
    panel.position.y = 0.2;
    gallery.add(panel);
  }

  const rail = new THREE.Mesh(
    new THREE.TorusGeometry(radius, 0.025, 10, 96),
    new THREE.MeshStandardMaterial({
      color: accentHex,
      emissive: accentHex,
      emissiveIntensity: 1.2,
      transparent: true,
      opacity: 0.7,
    }),
  );
  rail.rotation.x = Math.PI / 2;
  rail.position.y = 1.85;
  gallery.add(rail);
  chamberGroup.add(gallery);
}
