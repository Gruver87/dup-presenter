#!/usr/bin/env python3
"""Build DUP Fail-Closed Nexus GLBs — product emblem (own principle).

Principle
---------
Outer iris = fail-closed seal (fully opaque when uncertain — no leaks).
Inner cyan reactor = evidence core (visible only when the seal opens).
Braided torus = hash-chain / proof braid linking product crystals.
Eight satellite crystals = living repos on the governance gimbal.

Exports (public/models3d/, gitignored):
  dup-github-constellation-closed.glb
  dup-github-constellation-open.glb

Offline procedural mesh only — no network.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "public" / "models3d"

CHROME = (210, 218, 230, 255)
CHROME_DARK = (120, 132, 148, 255)
OBSIDIAN = (12, 16, 28, 255)
CYAN = (56, 220, 255, 255)
CYAN_HOT = (200, 248, 255, 255)
CYAN_GLOW = (56, 220, 255, 90)
GOLD = (234, 179, 8, 240)
VIOLET = (167, 139, 250, 230)
BRAID = (34, 211, 238, 220)

CRYSTALS: tuple[tuple[str, str, tuple[int, int, int, int]], ...] = (
    ("protocol", "icosa", (34, 211, 238, 255)),
    ("presenter", "octa", (167, 139, 250, 255)),
    ("proofpack", "box", (52, 211, 153, 255)),
    ("roomba", "pyramid", (251, 113, 133, 255)),
    ("blackbox", "dodeca", (96, 165, 250, 255)),
    ("engine", "icosa", (250, 204, 21, 255)),
    ("radar", "octa", (248, 113, 113, 255)),
    ("faultline", "box", (45, 212, 191, 255)),
)

PETAL_COUNT = 14
IRIS_RADIUS = 1.08
RING_RADIUS = 2.05


def log(msg: str) -> None:
    print(f"[dup-nexus] {msg}", flush=True)


def fail(msg: str) -> None:
    raise SystemExit(f"[dup-nexus] FAIL: {msg}")


def paint(mesh: trimesh.Trimesh, rgba: tuple[int, int, int, int]) -> trimesh.Trimesh:
    out = mesh.copy()
    out.visual = trimesh.visual.ColorVisuals(
        mesh=out, face_colors=np.tile(np.asarray(rgba, dtype=np.uint8), (len(out.faces), 1))
    )
    return out


def shade_facets(mesh: trimesh.Trimesh, rgba: tuple[int, int, int, int], mix: float = 0.45) -> trimesh.Trimesh:
    out = mesh.copy()
    base = np.asarray(rgba, dtype=np.float64)
    normals = np.nan_to_num(out.face_normals, nan=0.0)
    light = np.array([0.42, 0.78, 0.46], dtype=np.float64)
    light /= np.linalg.norm(light)
    lambert = np.clip(normals @ light, 0.18, 1.0)
    # Soft specular lobe toward camera-ish (+Z)
    view = np.array([0.15, 0.25, 0.96], dtype=np.float64)
    view /= np.linalg.norm(view)
    spec = np.clip(normals @ view, 0.0, 1.0) ** 12
    colors = np.zeros((len(out.faces), 4), dtype=np.uint8)
    for i, (L, S) in enumerate(zip(lambert, spec)):
        rgb = base[:3] * ((1.0 - mix) + mix * float(L)) + 55.0 * float(S)
        colors[i, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        colors[i, 3] = int(base[3])
    out.visual = trimesh.visual.ColorVisuals(mesh=out, face_colors=colors)
    return out


def _segment(a: np.ndarray, b: np.ndarray, radius: float, sections: int = 10) -> trimesh.Trimesh:
    direction = np.asarray(b, dtype=float) - np.asarray(a, dtype=float)
    length = float(np.linalg.norm(direction))
    if length < 1e-8:
        s = trimesh.creation.icosphere(subdivisions=1, radius=radius)
        s.apply_translation(a)
        return s
    cyl = trimesh.creation.cylinder(radius=radius, height=length, sections=sections)
    cyl.apply_translation([0, 0, length / 2.0])
    z = direction / length
    x = np.cross(z, np.array([0.0, 1.0, 0.0]))
    if np.linalg.norm(x) < 1e-6:
        x = np.cross(z, np.array([1.0, 0.0, 0.0]))
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    rot = np.eye(4)
    rot[:3, 0] = x
    rot[:3, 1] = y
    rot[:3, 2] = z
    cyl.apply_transform(rot)
    cyl.apply_translation(a)
    return cyl


def iris_petal(index: int, open_amount: float) -> trimesh.Trimesh:
    """Chrome crescent blade (director-cut cage) — thicker metal plates with gaps to the core."""
    # Blade local: long thin plate, then wrap onto sphere longitude
    span = (2.0 * math.pi) / PETAL_COUNT
    mid = span * index + span * 0.5
    # Higher-res plate → spherical map
    nu, nv = 7, 22
    xs = np.linspace(-0.42, 0.42, nu)  # narrower → visible gaps between chrome crescents
    zs = np.linspace(-1.12, 1.12, nv)  # along blade length (Y-ish on sphere via latitude)
    verts = []
    for z in zs:
        for x in xs:
            # latitude from blade length; longitude from mid + width
            lat = z * 0.95  # roughly -1..1 → radians-ish
            lat = max(-1.15, min(1.15, lat))
            lon = mid + x * span * 0.92
            # sphere point
            r_lat = math.cos(lat * 0.85)
            px = IRIS_RADIUS * r_lat * math.cos(lon)
            py = IRIS_RADIUS * math.sin(lat * 0.85)
            pz = IRIS_RADIUS * r_lat * math.sin(lon)
            verts.append([px, py, pz])
    # Second shell for thickness
    verts_outer = []
    for v in verts:
        n = np.asarray(v, dtype=float)
        n = n / (np.linalg.norm(n) + 1e-9)
        verts_outer.append((np.asarray(v) + n * 0.085).tolist())  # thicker chrome shell
    all_v = np.asarray(verts + verts_outer, dtype=float)
    faces = []
    # Grid faces on inner and outer, then sides
    def vid(layer: int, iz: int, ix: int) -> int:
        return layer * (nu * nv) + iz * nu + ix

    for iz in range(nv - 1):
        for ix in range(nu - 1):
            for layer in (0, 1):
                a = vid(layer, iz, ix)
                b = vid(layer, iz, ix + 1)
                c = vid(layer, iz + 1, ix + 1)
                d = vid(layer, iz + 1, ix)
                if layer == 0:
                    faces.extend([[a, b, c], [a, c, d]])
                else:
                    faces.extend([[a, c, b], [a, d, c]])
            # walls
            a0, b0 = vid(0, iz, ix), vid(0, iz, ix + 1)
            a1, b1 = vid(1, iz, ix), vid(1, iz, ix + 1)
            faces.extend([[a0, a1, b1], [a0, b1, b0]])
    blade = trimesh.Trimesh(vertices=all_v, faces=np.asarray(faces, dtype=np.int64), process=True)
    if open_amount > 0:
        # Iris open: rotate each blade around its hinge (radial axis) + push out
        hinge_axis = np.array([-math.sin(mid), 0.0, math.cos(mid)], dtype=float)
        hinge_pt = np.array(
            [IRIS_RADIUS * 0.35 * math.cos(mid), 0.0, IRIS_RADIUS * 0.35 * math.sin(mid)],
            dtype=float,
        )
        # Camera-iris: blades swing in the tangential plane
        swing = trimesh.transformations.rotation_matrix(open_amount * 0.72, hinge_axis, point=hinge_pt)
        blade.apply_transform(swing)
        out = np.array(
            [
                open_amount * 0.42 * math.cos(mid),
                open_amount * 0.18,
                open_amount * 0.42 * math.sin(mid),
            ]
        )
        blade.apply_translation(out)
    blade.fix_normals()
    # Mostly bright chrome with sparse dark blades — matches polished crescent cage refs
    rgba = CHROME if index % 3 != 2 else CHROME_DARK
    if index % 5 == 0:
        rgba = OBSIDIAN
    return shade_facets(blade, rgba, mix=0.62)


def _flare_spike(axis: str, length: float = 1.35, radius: float = 0.012) -> trimesh.Trimesh:
    """Thin emissive spike for star-like core flare (director-cut ref)."""
    cyl = trimesh.creation.cylinder(radius=radius, height=length, sections=10)
    if axis == "x":
        cyl.apply_transform(trimesh.transformations.rotation_matrix(math.radians(90), [0, 1, 0]))
    elif axis == "y":
        pass
    else:
        cyl.apply_transform(trimesh.transformations.rotation_matrix(math.radians(90), [1, 0, 0]))
    return paint(cyl, CYAN_HOT)


def reactor_core(open_mode: bool) -> list[trimesh.Trimesh]:
    parts: list[trimesh.Trimesh] = []
    if open_mode:
        # Soft glow shells (read as emissive under cinema lighting)
        for r, a in ((0.62, 45), (0.48, 70), (0.34, 110), (0.22, 160)):
            shell = paint(
                trimesh.creation.icosphere(subdivisions=3, radius=r),
                (CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], a),
            )
            parts.append(shell)
        hot = paint(trimesh.creation.icosphere(subdivisions=3, radius=0.14), (255, 255, 255, 255))
        parts.append(hot)
        crystal = shade_facets(trimesh.creation.icosahedron(), CYAN, mix=0.35)
        crystal.apply_scale(0.48 / max(crystal.extents))
        parts.append(crystal)
        # Gold inner gear + bold violet neon ring (ref: chrome cage · purple orbit · cyan star)
        gear = shade_facets(
            trimesh.creation.torus(major_radius=0.38, minor_radius=0.038, major_sections=56, minor_sections=14),
            GOLD,
            mix=0.55,
        )
        parts.append(gear)
        neon = shade_facets(
            trimesh.creation.torus(major_radius=0.58, minor_radius=0.028, major_sections=64, minor_sections=12),
            VIOLET,
            mix=0.35,
        )
        neon.apply_transform(trimesh.transformations.rotation_matrix(math.radians(78), [1, 0.15, 0]))
        parts.append(neon)
        neon2 = shade_facets(
            trimesh.creation.torus(major_radius=0.72, minor_radius=0.016, major_sections=72, minor_sections=10),
            CYAN,
            mix=0.3,
        )
        neon2.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-40), [0.2, 1, 0]))
        parts.append(neon2)
        for ax in ("x", "y", "z"):
            parts.append(_flare_spike(ax, length=1.55 if ax != "y" else 1.25, radius=0.01))
    else:
        # Sealed: only a dim hint — no leak through iris
        dim = paint(trimesh.creation.icosphere(subdivisions=2, radius=0.15), (30, 55, 70, 90))
        parts.append(dim)
    return parts


def braid_ring() -> list[trimesh.Trimesh]:
    """Thick three-strand evidence braid (hash-chain)."""
    merged: list[trimesh.Trimesh] = []
    major = 0.78
    colors = (BRAID, CYAN, VIOLET)
    for strand in range(3):
        phase = (2.0 * math.pi * strand) / 3.0
        steps = 64
        path = []
        for i in range(steps):
            t = (2.0 * math.pi * i) / steps
            wobble = 0.09 * math.sin(3.0 * t + phase)
            r = major + wobble
            path.append(
                [
                    r * math.cos(t),
                    0.09 * math.cos(3.0 * t + phase),
                    r * math.sin(t),
                ]
            )
        path_arr = np.asarray(path, dtype=float)
        segs = [
            _segment(path_arr[i], path_arr[(i + 1) % steps], radius=0.028, sections=8) for i in range(steps)
        ]
        merged.append(paint(trimesh.util.concatenate(segs), colors[strand]))
    return merged


def gimbal_rings(open_mode: bool) -> list[trimesh.Trimesh]:
    parts: list[trimesh.Trimesh] = []
    # Equatorial gold — always
    parts.append(
        shade_facets(
            trimesh.creation.torus(major_radius=1.32, minor_radius=0.028, major_sections=72, minor_sections=14),
            GOLD,
            mix=0.6,
        )
    )
    if open_mode:
        # Extra policy planes only when open (avoids closed "diagonal rod" artifact)
        g2 = shade_facets(
            trimesh.creation.torus(major_radius=1.48, minor_radius=0.018, major_sections=72, minor_sections=12),
            VIOLET,
            mix=0.5,
        )
        g2.apply_transform(trimesh.transformations.rotation_matrix(math.radians(48), [1, 0.1, 0]))
        parts.append(g2)
        g3 = shade_facets(
            trimesh.creation.torus(major_radius=1.62, minor_radius=0.014, major_sections=80, minor_sections=10),
            CHROME,
            mix=0.55,
        )
        g3.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-32), [0.15, 1, 0.05]))
        parts.append(g3)
    else:
        # Closed: one thin chrome hoop, nearly coplanar — clean seal silhouette
        g2 = shade_facets(
            trimesh.creation.torus(major_radius=1.45, minor_radius=0.014, major_sections=72, minor_sections=10),
            CHROME,
            mix=0.5,
        )
        g2.apply_transform(trimesh.transformations.rotation_matrix(math.radians(12), [1, 0, 0]))
        parts.append(g2)
    return parts


def octahedron() -> trimesh.Trimesh:
    verts = np.array(
        [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]],
        dtype=float,
    )
    faces = np.array(
        [
            [0, 2, 4],
            [2, 1, 4],
            [1, 3, 4],
            [3, 0, 4],
            [2, 0, 5],
            [1, 2, 5],
            [3, 1, 5],
            [0, 3, 5],
        ],
        dtype=np.int64,
    )
    return trimesh.Trimesh(vertices=verts, faces=faces, process=True)


def crystal_for(kind: str) -> trimesh.Trimesh:
    if kind == "icosa":
        m = trimesh.creation.icosahedron()
    elif kind == "octa":
        m = octahedron()
    elif kind == "pyramid":
        m = trimesh.creation.cone(radius=0.5, height=0.9, sections=4)
    elif kind == "dodeca":
        m = trimesh.creation.icosphere(subdivisions=1, radius=0.55)
    else:
        m = trimesh.creation.box(extents=[0.6, 0.75, 0.45])
    m.apply_translation(-m.centroid)
    longest = float(np.max(m.extents)) or 1.0
    m.apply_scale(0.42 / longest)
    return m


def wire_cage(center: np.ndarray, size: float = 0.55) -> trimesh.Trimesh:
    """Chrome wireframe cube cage around a crystal."""
    h = size * 0.5
    corners = np.array(
        [[x, y, z] for x in (-h, h) for y in (-h, h) for z in (-h, h)],
        dtype=float,
    )
    edges = [
        (0, 1),
        (0, 2),
        (0, 4),
        (1, 3),
        (1, 5),
        (2, 3),
        (2, 6),
        (3, 7),
        (4, 5),
        (4, 6),
        (5, 7),
        (6, 7),
    ]
    parts = [_segment(corners[a] + center, corners[b] + center, radius=0.011, sections=6) for a, b in edges]
    return paint(trimesh.util.concatenate(parts), CHROME)


def satellite(index: int, eid: str, kind: str, rgba: tuple[int, int, int, int]) -> list[trimesh.Trimesh]:
    angle = (2.0 * math.pi * index) / len(CRYSTALS)
    y = 0.22 * math.sin(angle * 2.0)
    pos = np.array([RING_RADIUS * math.cos(angle), y, RING_RADIUS * math.sin(angle)], dtype=float)
    body = shade_facets(crystal_for(kind), rgba, mix=0.55)
    body.apply_translation(pos)
    cage = wire_cage(pos, size=0.62)
    disk = shade_facets(trimesh.creation.cylinder(radius=0.08, height=0.022, sections=24), GOLD, mix=0.45)
    disk.apply_translation(pos + np.array([0.0, 0.38, 0.0]))
    # Soft beam (not a hard spike through the seal)
    beam = paint(_segment(np.array([0.0, 0.0, 0.0]), pos * 0.92, radius=0.014, sections=8), (*CYAN[:3], 160))
    return [body, cage, disk, beam]


def starfield_ring() -> trimesh.Trimesh:
    blobs = []
    rng = np.random.default_rng(87)
    for _ in range(64):
        a = float(rng.uniform(0, 2 * math.pi))
        elev = float(rng.uniform(-0.75, 0.75))
        r = float(rng.uniform(2.6, 3.4))
        s = trimesh.creation.icosphere(subdivisions=0, radius=float(rng.uniform(0.012, 0.03)))
        s.apply_translation([r * math.cos(a), elev, r * math.sin(a)])
        blobs.append(paint(s, (220, 230, 255, 150)))
    return trimesh.util.concatenate(blobs)


def build_scene(open_mode: bool) -> trimesh.Scene:
    scene = trimesh.Scene()
    open_amt = 1.0 if open_mode else 0.0

    for i in range(PETAL_COUNT):
        scene.add_geometry(iris_petal(i, open_amt), node_name=f"iris_{i}", geom_name=f"iris_mesh_{i}")

    for j, part in enumerate(reactor_core(open_mode)):
        scene.add_geometry(part, node_name=f"reactor_{j}", geom_name=f"reactor_mesh_{j}")

    for j, part in enumerate(gimbal_rings(open_mode)):
        scene.add_geometry(part, node_name=f"gimbal_{j}", geom_name=f"gimbal_mesh_{j}")

    if open_mode:
        for j, part in enumerate(braid_ring()):
            scene.add_geometry(part, node_name=f"braid_{j}", geom_name=f"braid_mesh_{j}")
        for i, (eid, kind, rgba) in enumerate(CRYSTALS):
            for k, part in enumerate(satellite(i, eid, kind, rgba)):
                scene.add_geometry(part, node_name=f"sat_{eid}_{k}", geom_name=f"sat_mesh_{eid}_{k}")
        scene.add_geometry(starfield_ring(), node_name="stars", geom_name="stars_mesh")
    # Closed: iris + dim core + clean gimbals only — fail-closed means no crystal leaks

    return scene


def export_glb(scene: trimesh.Scene, path: Path) -> None:
    """Export as a multi-node Scene (do NOT merge) so cyber_crystal can classify roles."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = scene.export(file_type="glb")
    if not isinstance(data, (bytes, bytearray)):
        fail(f"unexpected export type {type(data)}")
    if len(data) < 2048:
        fail(f"exported GLB too small ({len(data)} bytes)")
    if data[:4] != b"glTF":
        fail("exported bytes missing glTF magic")
    path.write_bytes(data)
    log(f"wrote {path.relative_to(ROOT)} ({len(data) / 1e6:.2f} MB, nodes={len(scene.graph.nodes)})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--closed-only", action="store_true")
    parser.add_argument("--open-only", action="store_true")
    args = parser.parse_args()
    do_closed = not args.open_only
    do_open = not args.closed_only

    if do_closed:
        log("building CLOSED Fail-Closed Nexus (product)…")
        export_glb(build_scene(False), OUT_DIR / "dup-github-constellation-closed.glb")
    if do_open:
        log("building OPEN Fail-Closed Nexus (product)…")
        export_glb(build_scene(True), OUT_DIR / "dup-github-constellation-open.glb")
    log("OK — iris seal · evidence reactor · hash braid · repo crystals")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
