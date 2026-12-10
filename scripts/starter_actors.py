"""Deterministic procedural generator for DUP Presenter Cinema Stage starter 3D assets (.glb).

Generates 2 stylized 3D host actors and 1 studio stage directly as valid glTF 2.0 binary (.glb)
files using pure Python + NumPy (zero external 3D dependencies, zero third-party licenses,
byte-identical on every machine):

  - public/actors/nova-host.glb        (cyan/silver stylized host: skeleton skin, Head/Arm nodes,
                                        morph targets `jawOpen` + `eyeBlink`, animations `Idle` + `Talk`)
  - public/actors/atlas-cohost.glb     (amber/graphite stylized co-host: skeleton skin, Head/Arm nodes,
                                        morph targets `jawOpen` + `eyeBlink`, animations `Idle` + `Talk`)
  - public/stages/neon-studio-stage.glb (broadcast circular studio floor, glowing rim rings,
                                         curved backdrop wall, accent pillars, low talk-show desk)

All meshes use outward-facing CCW triangles, unit vertex normals, 4-byte aligned BIN chunks, and
exact accessor min/max bounds for clean loading in Three.js GLTFLoader + AnimationMixer.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT / "public"
ACTORS_DIR = PUBLIC_DIR / "actors"
STAGES_DIR = PUBLIC_DIR / "stages"


def _euler_xyz_to_quat(rx: float, ry: float, rz: float) -> list[float]:
    """Convert XYZ Euler angles (radians) to a unit [x, y, z, w] glTF quaternion."""
    cx, sx = math.cos(rx * 0.5), math.sin(rx * 0.5)
    cy, sy = math.cos(ry * 0.5), math.sin(ry * 0.5)
    cz, sz = math.cos(rz * 0.5), math.sin(rz * 0.5)
    qx = sx * cy * cz + cx * sy * sz
    qy = cx * sy * cz - sx * cy * sz
    qz = cx * cy * sz + sx * sy * cz
    qw = cx * cy * cz - sx * sy * sz
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    return [qx / n, qy / n, qz / n, qw / n]


def _make_sphere(
    radius: float,
    *,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    rings: int = 12,
    sectors: int = 20,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cx, cy, cz = center
    sx, sy, sz = scale
    verts: list[tuple[float, float, float]] = []
    norms: list[tuple[float, float, float]] = []
    for r in range(rings + 1):
        phi = math.pi * r / rings
        sp = math.sin(phi)
        cp = math.cos(phi)
        for s in range(sectors + 1):
            theta = 2.0 * math.pi * s / sectors
            st = math.sin(theta)
            ct = math.cos(theta)
            nx, ny, nz = sp * ct, cp, sp * st
            px = cx + radius * sx * nx
            py = cy + radius * sy * ny
            pz = cz + radius * sz * nz
            # Normal adjusted for non-uniform scale
            nnx, nny, nnz = nx / max(sx, 1e-5), ny / max(sy, 1e-5), nz / max(sz, 1e-5)
            nlen = math.sqrt(nnx * nnx + nny * nny + nnz * nnz) or 1.0
            verts.append((px, py, pz))
            norms.append((nnx / nlen, nny / nlen, nnz / nlen))
    idx: list[int] = []
    stride = sectors + 1
    for r in range(rings):
        for s in range(sectors):
            a = r * stride + s
            b = a + stride
            c = b + 1
            d = a + 1
            # CCW outward winding
            idx.extend([a, d, b, b, d, c])
    return (
        np.asarray(verts, dtype=np.float32),
        np.asarray(norms, dtype=np.float32),
        np.asarray(idx, dtype=np.uint16),
    )


def _make_cylinder(
    r_bottom: float,
    r_top: float,
    height: float,
    *,
    y_bottom: float = 0.0,
    center_xz: tuple[float, float] = (0.0, 0.0),
    sectors: int = 24,
    capped: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cx, cz = center_xz
    y0 = y_bottom
    y1 = y_bottom + height
    verts: list[tuple[float, float, float]] = []
    norms: list[tuple[float, float, float]] = []
    idx: list[int] = []
    slope_y = (r_bottom - r_top) / max(height, 1e-5)
    for s in range(sectors + 1):
        theta = 2.0 * math.pi * s / sectors
        ct, st = math.cos(theta), math.sin(theta)
        nlen = math.sqrt(1.0 + slope_y * slope_y)
        nx, ny, nz = ct / nlen, slope_y / nlen, st / nlen
        verts.append((cx + r_bottom * ct, y0, cz + r_bottom * st))
        norms.append((nx, ny, nz))
        verts.append((cx + r_top * ct, y1, cz + r_top * st))
        norms.append((nx, ny, nz))
    for s in range(sectors):
        a = s * 2
        b = a + 1
        c = a + 2
        d = a + 3
        idx.extend([a, b, c, c, b, d])
    if capped:
        # Top cap
        top_center = len(verts)
        verts.append((cx, y1, cz))
        norms.append((0.0, 1.0, 0.0))
        top_ring = len(verts)
        for s in range(sectors + 1):
            theta = 2.0 * math.pi * s / sectors
            verts.append((cx + r_top * math.cos(theta), y1, cz + r_top * math.sin(theta)))
            norms.append((0.0, 1.0, 0.0))
        for s in range(sectors):
            idx.extend([top_center, top_ring + s + 1, top_ring + s])
        # Bottom cap
        bot_center = len(verts)
        verts.append((cx, y0, cz))
        norms.append((0.0, -1.0, 0.0))
        bot_ring = len(verts)
        for s in range(sectors + 1):
            theta = 2.0 * math.pi * s / sectors
            verts.append((cx + r_bottom * math.cos(theta), y0, cz + r_bottom * math.sin(theta)))
            norms.append((0.0, -1.0, 0.0))
        for s in range(sectors):
            idx.extend([bot_center, bot_ring + s, bot_ring + s + 1])
    return (
        np.asarray(verts, dtype=np.float32),
        np.asarray(norms, dtype=np.float32),
        np.asarray(idx, dtype=np.uint16),
    )


def _make_box(
    sx: float,
    sy: float,
    sz: float,
    *,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cx, cy, cz = center
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    faces = [
        # +Z front
        ([(cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz), (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz)], (0.0, 0.0, 1.0)),
        # -Z back
        ([(cx + hx, cy - hy, cz - hz), (cx - hx, cy - hy, cz - hz), (cx - hx, cy + hy, cz - hz), (cx + hx, cy + hy, cz - hz)], (0.0, 0.0, -1.0)),
        # +X right
        ([(cx + hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz - hz), (cx + hx, cy + hy, cz - hz), (cx + hx, cy + hy, cz + hz)], (1.0, 0.0, 0.0)),
        # -X left
        ([(cx - hx, cy - hy, cz - hz), (cx - hx, cy - hy, cz + hz), (cx - hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz - hz)], (-1.0, 0.0, 0.0)),
        # +Y top
        ([(cx - hx, cy + hy, cz + hz), (cx + hx, cy + hy, cz + hz), (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz)], (0.0, 1.0, 0.0)),
        # -Y bottom
        ([(cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz + hz), (cx - hx, cy - hy, cz + hz)], (0.0, -1.0, 0.0)),
    ]
    verts: list[tuple[float, float, float]] = []
    norms: list[tuple[float, float, float]] = []
    idx: list[int] = []
    for quad, nrm in faces:
        base = len(verts)
        verts.extend(quad)
        norms.extend([nrm] * 4)
        idx.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    return (
        np.asarray(verts, dtype=np.float32),
        np.asarray(norms, dtype=np.float32),
        np.asarray(idx, dtype=np.uint16),
    )


def _make_flat_ring(
    r_inner: float,
    r_outer: float,
    *,
    y: float = 0.004,
    sectors: int = 48,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Horizontal hollow ring facing +Y (outward CCW when viewed from above)."""
    verts: list[tuple[float, float, float]] = []
    norms: list[tuple[float, float, float]] = []
    idx: list[int] = []
    for s in range(sectors + 1):
        theta = 2.0 * math.pi * s / sectors
        ct, st = math.cos(theta), math.sin(theta)
        verts.append((r_inner * ct, y, r_inner * st))
        norms.append((0.0, 1.0, 0.0))
        verts.append((r_outer * ct, y, r_outer * st))
        norms.append((0.0, 1.0, 0.0))
    for s in range(sectors):
        a = s * 2
        b = a + 1
        c = a + 2
        d = a + 3
        # Viewed from +Y: inner->outer->next_inner is CCW when theta increases clockwise in XZ (+X to +Z)
        idx.extend([a, c, b, b, c, d])
    return (
        np.asarray(verts, dtype=np.float32),
        np.asarray(norms, dtype=np.float32),
        np.asarray(idx, dtype=np.uint16),
    )


def _make_curved_wall(
    radius: float,
    height: float,
    angle_start: float,
    angle_end: float,
    *,
    y_bottom: float = 0.0,
    segments: int = 24,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Inward-facing curved backdrop arc (visible from +Z looking toward -Z)."""
    verts: list[tuple[float, float, float]] = []
    norms: list[tuple[float, float, float]] = []
    idx: list[int] = []
    for i in range(segments + 1):
        u = i / segments
        ang = angle_start + (angle_end - angle_start) * u
        ct, st = math.cos(ang), math.sin(ang)
        x = radius * st
        z = -radius * ct
        # Normal points inward toward origin
        nx, nz = -st, ct
        verts.append((x, y_bottom, z))
        norms.append((nx, 0.0, nz))
        verts.append((x, y_bottom + height, z))
        norms.append((nx, 0.0, nz))
    for i in range(segments):
        a = i * 2
        b = a + 1
        c = a + 2
        d = a + 3
        idx.extend([a, c, b, b, c, d])
    return (
        np.asarray(verts, dtype=np.float32),
        np.asarray(norms, dtype=np.float32),
        np.asarray(idx, dtype=np.uint16),
    )


class _GlbBuilder:
    """Minimal, strict glTF 2.0 binary packer (4-byte aligned BIN + JSON chunks)."""

    def __init__(self) -> None:
        self._bin = bytearray()
        self.buffer_views: list[dict[str, Any]] = []
        self.accessors: list[dict[str, Any]] = []
        self.materials: list[dict[str, Any]] = []
        self.meshes: list[dict[str, Any]] = []
        self.nodes: list[dict[str, Any]] = []
        self.skins: list[dict[str, Any]] = []
        self.animations: list[dict[str, Any]] = []

    def _append_bytes(self, raw: bytes, target: int | None = None) -> int:
        pad = (4 - len(self._bin) % 4) % 4
        if pad:
            self._bin.extend(b"\x00" * pad)
        offset = len(self._bin)
        self._bin.extend(raw)
        bv: dict[str, Any] = {"buffer": 0, "byteOffset": offset, "byteLength": len(raw)}
        if target is not None:
            bv["target"] = target
        idx = len(self.buffer_views)
        self.buffer_views.append(bv)
        return idx

    def add_accessor(
        self,
        arr: np.ndarray,
        *,
        component_type: int,
        acc_type: str,
        target: int | None = None,
        with_minmax: bool = False,
    ) -> int:
        raw = np.ascontiguousarray(arr).tobytes()
        bv_idx = self._append_bytes(raw, target=target)
        acc: dict[str, Any] = {
            "bufferView": bv_idx,
            "componentType": component_type,
            "count": int(arr.shape[0]),
            "type": acc_type,
        }
        if with_minmax and arr.size > 0:
            if arr.ndim == 1:
                acc["min"] = [float(np.min(arr))]
                acc["max"] = [float(np.max(arr))]
            else:
                acc["min"] = [float(v) for v in np.min(arr, axis=0)]
                acc["max"] = [float(v) for v in np.max(arr, axis=0)]
        idx = len(self.accessors)
        self.accessors.append(acc)
        return idx

    def add_material(
        self,
        name: str,
        base_color: list[float],
        *,
        metallic: float = 0.2,
        roughness: float = 0.4,
        emissive: list[float] | None = None,
        double_sided: bool = False,
    ) -> int:
        mat: dict[str, Any] = {
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": base_color,
                "metallicFactor": metallic,
                "roughnessFactor": roughness,
            },
            "doubleSided": double_sided,
        }
        if emissive is not None:
            mat["emissiveFactor"] = emissive
        idx = len(self.materials)
        self.materials.append(mat)
        return idx

    def add_primitive(
        self,
        positions: np.ndarray,
        normals: np.ndarray,
        indices: np.ndarray,
        material: int,
        *,
        morph_deltas: list[np.ndarray] | None = None,
        joints: np.ndarray | None = None,
        weights: np.ndarray | None = None,
    ) -> dict[str, Any]:
        pos_acc = self.add_accessor(positions, component_type=5126, acc_type="VEC3", target=34962, with_minmax=True)
        nrm_acc = self.add_accessor(normals, component_type=5126, acc_type="VEC3", target=34962)
        idx_acc = self.add_accessor(indices, component_type=5123, acc_type="SCALAR", target=34963)
        attrs: dict[str, int] = {"POSITION": pos_acc, "NORMAL": nrm_acc}
        if joints is not None and weights is not None:
            attrs["JOINTS_0"] = self.add_accessor(joints, component_type=5123, acc_type="VEC4", target=34962)
            attrs["WEIGHTS_0"] = self.add_accessor(weights, component_type=5126, acc_type="VEC4", target=34962)
        prim: dict[str, Any] = {"attributes": attrs, "indices": idx_acc, "material": material}
        if morph_deltas:
            prim["targets"] = [
                {"POSITION": self.add_accessor(delta.astype(np.float32), component_type=5126, acc_type="VEC3", with_minmax=True)}
                for delta in morph_deltas
            ]
        return prim

    def add_mesh(self, name: str, primitives: list[dict[str, Any]], *, target_names: list[str] | None = None) -> int:
        mesh: dict[str, Any] = {"name": name, "primitives": primitives}
        if target_names:
            mesh["weights"] = [0.0] * len(target_names)
            mesh["extras"] = {"targetNames": list(target_names)}
        idx = len(self.meshes)
        self.meshes.append(mesh)
        return idx

    def add_node(self, node: dict[str, Any]) -> int:
        idx = len(self.nodes)
        self.nodes.append(node)
        return idx

    def add_animation(self, name: str, tracks: list[tuple[int, str, list[float], np.ndarray]]) -> int:
        samplers: list[dict[str, Any]] = []
        channels: list[dict[str, Any]] = []
        for node_idx, path_prop, times, values in tracks:
            in_acc = self.add_accessor(np.asarray(times, dtype=np.float32), component_type=5126, acc_type="SCALAR", with_minmax=True)
            acc_type = "VEC4" if path_prop == "rotation" else "VEC3"
            out_acc = self.add_accessor(np.asarray(values, dtype=np.float32), component_type=5126, acc_type=acc_type)
            s_idx = len(samplers)
            samplers.append({"input": in_acc, "interpolation": "LINEAR", "output": out_acc})
            channels.append({"sampler": s_idx, "target": {"node": node_idx, "path": path_prop}})
        idx = len(self.animations)
        self.animations.append({"name": name, "samplers": samplers, "channels": channels})
        return idx

    def pack(self, root_nodes: list[int]) -> bytes:
        bin_pad = (4 - len(self._bin) % 4) % 4
        if bin_pad:
            self._bin.extend(b"\x00" * bin_pad)
        gltf: dict[str, Any] = {
            "asset": {"version": "2.0", "generator": "DUP Presenter Starter 3D Generator"},
            "scene": 0,
            "scenes": [{"name": "Scene", "nodes": root_nodes}],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": self.materials,
            "accessors": self.accessors,
            "bufferViews": self.buffer_views,
            "buffers": [{"byteLength": len(self._bin)}],
        }
        if self.skins:
            gltf["skins"] = self.skins
        if self.animations:
            gltf["animations"] = self.animations
        json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
        json_pad = (4 - len(json_bytes) % 4) % 4
        if json_pad:
            json_bytes += b" " * json_pad
        chunks = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
        chunks += struct.pack("<I4s", len(self._bin), b"BIN\x00") + bytes(self._bin)
        return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def build_starter_actor_glb(
    *,
    name: str,
    body_rgba: list[float],
    accent_rgba: list[float],
    emissive_rgb: list[float],
    trim_rgba: list[float],
    head_scale: tuple[float, float, float] = (1.0, 0.92, 0.94),
    shoulder_width: float = 0.36,
) -> bytes:
    """Build a sleek stylized 3D host GLB with skeleton skin, jawOpen/eyeBlink morphs, and Idle/Talk clips."""
    b = _GlbBuilder()

    # Soft shell + restrained metal trim (less “toy chrome”, more broadcast host)
    m_body = b.add_material(f"{name}_body", body_rgba, metallic=0.12, roughness=0.58)
    m_trim = b.add_material(f"{name}_trim", trim_rgba, metallic=0.42, roughness=0.38)
    m_visor = b.add_material(f"{name}_visor", [0.04, 0.06, 0.1, 1.0], metallic=0.78, roughness=0.18)
    m_glow = b.add_material(f"{name}_glow", accent_rgba, metallic=0.08, roughness=0.35, emissive=emissive_rgb)

    # --- Base / Lower pedestal (feet rest cleanly at y = 0.0) ---
    base_p, base_n, base_i = _make_cylinder(0.24, 0.19, 0.14, y_bottom=0.0, sectors=24)
    stem_p, stem_n, stem_i = _make_cylinder(0.14, 0.18, 0.42, y_bottom=0.14, sectors=20)
    ring_p, ring_n, ring_i = _make_cylinder(0.255, 0.255, 0.03, y_bottom=0.03, sectors=28)
    base_mesh = b.add_mesh(
        "BaseMesh",
        [
            b.add_primitive(base_p, base_n, base_i, m_trim),
            b.add_primitive(stem_p, stem_n, stem_i, m_body),
            b.add_primitive(ring_p, ring_n, ring_i, m_glow),
        ],
    )

    # --- Skinned Torso (authored in bind-pose root space y=0.50..1.24 so M_joint*IBM_torso = I) ---
    torso_p, torso_n, torso_i = _make_cylinder(0.19, 0.29, 0.64, y_bottom=0.50, sectors=24)
    collar_p, collar_n, collar_i = _make_cylinder(0.24, 0.16, 0.12, y_bottom=1.14, sectors=24)
    core_p, core_n, core_i = _make_sphere(0.085, center=(0.0, 0.86, 0.245), scale=(1.1, 0.85, 0.35), rings=10, sectors=16)

    def _skin_attrs(n_verts: int, joint_idx: int) -> tuple[np.ndarray, np.ndarray]:
        j = np.zeros((n_verts, 4), dtype=np.uint16)
        j[:, 0] = joint_idx
        w = np.zeros((n_verts, 4), dtype=np.float32)
        w[:, 0] = 1.0
        return j, w

    tj, tw = _skin_attrs(torso_p.shape[0], 1)
    cj, cw = _skin_attrs(collar_p.shape[0], 1)
    gj, gw = _skin_attrs(core_p.shape[0], 1)
    torso_mesh = b.add_mesh(
        "TorsoMesh",
        [
            b.add_primitive(torso_p, torso_n, torso_i, m_body, joints=tj, weights=tw),
            b.add_primitive(collar_p, collar_n, collar_i, m_trim, joints=cj, weights=cw),
            b.add_primitive(core_p, core_n, core_i, m_glow, joints=gj, weights=gw),
        ],
    )

    # --- Head shell + visor + expressive morph targets (`jawOpen`, `eyeBlink`) ---
    hsx, hsy, hsz = head_scale
    head_p, head_n, head_i = _make_sphere(0.24, center=(0.0, 0.20, 0.0), scale=(hsx, hsy, hsz), rings=14, sectors=24)
    visor_p, visor_n, visor_i = _make_sphere(0.225, center=(0.0, 0.195, 0.068), scale=(hsx * 0.88, hsy * 0.62, hsz * 0.80), rings=12, sectors=20)
    ear_l_p, ear_l_n, ear_l_i = _make_cylinder(0.055, 0.055, 0.05, y_bottom=0.175, center_xz=(-0.235 * hsx, 0.0), sectors=16)
    ear_r_p, ear_r_n, ear_r_i = _make_cylinder(0.055, 0.055, 0.05, y_bottom=0.175, center_xz=(0.235 * hsx, 0.0), sectors=16)

    head_mesh = b.add_mesh(
        "HeadMesh",
        [
            b.add_primitive(head_p, head_n, head_i, m_body),
            b.add_primitive(visor_p, visor_n, visor_i, m_visor),
            b.add_primitive(ear_l_p, ear_l_n, ear_l_i, m_trim),
            b.add_primitive(ear_r_p, ear_r_n, ear_r_i, m_trim),
        ],
    )

    # Face mesh (eyes + brows + mouth) with 6 REAL ARKit-compatible morph targets:
    #   [0] jawOpen      (vertical jaw drop for AA / open speech)
    #   [1] mouthFunnel  (rounded pursed O/U shape)
    #   [2] mouthSmile   (wide raised corners for EE/I and happy emotion)
    #   [3] eyeBlink     (eyelid blink closure)
    #   [4] browInnerUp  (raised expressive brows + widened eyes for surprised / happy)
    #   [5] browDown     (furrowed angled brows for serious / focused emotion)
    eye_l_p, eye_l_n, eye_l_i = _make_sphere(0.036, center=(-0.078, 0.235, 0.242), scale=(1.15, 0.95, 0.35), rings=8, sectors=14)
    eye_r_p, eye_r_n, eye_r_i = _make_sphere(0.036, center=(0.078, 0.235, 0.242), scale=(1.15, 0.95, 0.35), rings=8, sectors=14)

    def _eye_morphs(pts: np.ndarray) -> list[np.ndarray]:
        z = np.zeros_like(pts)
        blink = np.zeros_like(pts)
        blink[:, 1] = -(pts[:, 1] - 0.235) * 0.88
        widen = np.zeros_like(pts)
        widen[:, 1] = (pts[:, 1] - 0.235) * 0.22 + 0.006
        squint = np.zeros_like(pts)
        squint[:, 1] = -(pts[:, 1] - 0.235) * 0.24
        return [z, z, z, blink, widen, squint]

    # Expressive glowing brow bars above each eye
    brow_l_p, brow_l_n, brow_l_i = _make_box(0.078, 0.014, 0.016, center=(-0.078, 0.292, 0.232))
    brow_r_p, brow_r_n, brow_r_i = _make_box(0.078, 0.014, 0.016, center=(0.078, 0.292, 0.232))

    def _brow_morphs(pts: np.ndarray, side: float) -> list[np.ndarray]:
        # side = -1.0 for left brow (inner edge is higher X), +1.0 for right brow (inner edge is lower X)
        z = np.zeros_like(pts)
        # Inner edge normalized in [0..1] (0 = outer temple, 1 = nose bridge)
        cx = side * 0.078
        inner = np.clip(0.5 - side * (pts[:, 0] - cx) / 0.078, 0.0, 1.0)
        up = np.zeros_like(pts)
        up[:, 1] = 0.018 + 0.022 * inner  # arched upward lift
        up[:, 2] = 0.005
        down = np.zeros_like(pts)
        down[:, 1] = -0.006 - 0.026 * inner  # strong V-furrow inward toward nose bridge
        down[:, 2] = 0.006
        return [z, z, z, z, up, down]

    # Mouth bar: closed = slim glowing line; supports jawOpen, mouthFunnel (O/U), mouthSmile (E/I/happy)
    mouth_p, mouth_n, mouth_i = _make_box(0.115, 0.016, 0.018, center=(0.0, 0.138, 0.238))
    above = mouth_p[:, 1] >= 0.138
    outer_x = np.abs(mouth_p[:, 0]) / 0.0575  # 1.0 at left/right corners

    mouth_jaw = np.zeros_like(mouth_p)
    mouth_jaw[above, 1] = 0.012
    mouth_jaw[~above, 1] = -0.054
    mouth_jaw[:, 0] = -np.sign(mouth_p[:, 0]) * 0.012
    mouth_jaw[:, 2] = 0.008

    mouth_funnel = np.zeros_like(mouth_p)
    # Narrow X into a balanced rounded O/U oval, modest Y height, protrude +Z
    mouth_funnel[:, 0] = -mouth_p[:, 0] * 0.36
    mouth_funnel[above, 1] = 0.012
    mouth_funnel[~above, 1] = -0.016
    mouth_funnel[:, 2] = 0.014

    mouth_smile = np.zeros_like(mouth_p)
    # Widen mouth horizontally and curve corners upward
    mouth_smile[:, 0] = np.sign(mouth_p[:, 0]) * 0.024 * outer_x
    mouth_smile[:, 1] = 0.020 * outer_x
    mouth_smile[:, 2] = 0.004

    mouth_z = np.zeros_like(mouth_p)

    face_mesh = b.add_mesh(
        "FaceMesh",
        [
            b.add_primitive(eye_l_p, eye_l_n, eye_l_i, m_glow, morph_deltas=_eye_morphs(eye_l_p)),
            b.add_primitive(eye_r_p, eye_r_n, eye_r_i, m_glow, morph_deltas=_eye_morphs(eye_r_p)),
            b.add_primitive(brow_l_p, brow_l_n, brow_l_i, m_glow, morph_deltas=_brow_morphs(brow_l_p, -1.0)),
            b.add_primitive(brow_r_p, brow_r_n, brow_r_i, m_glow, morph_deltas=_brow_morphs(brow_r_p, 1.0)),
            b.add_primitive(
                mouth_p,
                mouth_n,
                mouth_i,
                m_glow,
                morph_deltas=[mouth_jaw, mouth_funnel, mouth_smile, mouth_z, mouth_z, mouth_z],
            ),
        ],
        target_names=["jawOpen", "mouthFunnel", "mouthSmile", "eyeBlink", "browInnerUp", "browDown"],
    )

    # --- Articulated Arms (with rounded shoulder cap so arm connects cleanly to torso) ---
    sh_p, sh_n, sh_i = _make_sphere(0.088, center=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0), rings=10, sectors=16)
    arm_p, arm_n, arm_i = _make_cylinder(0.055, 0.075, 0.44, y_bottom=-0.42, sectors=16)
    hand_p, hand_n, hand_i = _make_sphere(0.068, center=(0.0, -0.44, 0.0), scale=(0.95, 1.05, 0.95), rings=8, sectors=14)
    arm_mesh = b.add_mesh(
        "ArmMesh",
        [
            b.add_primitive(sh_p, sh_n, sh_i, m_trim),
            b.add_primitive(arm_p, arm_n, arm_i, m_body),
            b.add_primitive(hand_p, hand_n, hand_i, m_trim),
        ],
    )

    # --- Scene Node Hierarchy ---
    # Nodes:
    # 0: Root
    # 1: Base
    # 2: RootJoint (skeleton root)
    # 3: TorsoJoint (at y=0.62) -> children: Head(4), ArmLeft(6), ArmRight(7)
    # 4: Head (local y=0.62 -> world y=1.24, with head_mesh!) -> child: Face(5)
    # 5: Face (morph mesh)
    # 6: ArmLeft (local [-shoulder_width, 0.44, 0])
    # 7: ArmRight (local [+shoulder_width, 0.44, 0])
    # 8: TorsoSkinnedMesh (sibling of skeleton under Root, referencing skin 0)
    root_idx = b.add_node({"name": f"{name}_Root", "children": [1, 2, 8]})
    b.add_node({"name": "Base", "mesh": base_mesh})
    root_joint_idx = b.add_node({"name": "RootJoint", "children": [3]})
    torso_joint_idx = b.add_node({"name": "TorsoJoint", "translation": [0.0, 0.62, 0.0], "children": [4, 6, 7]})
    head_idx = b.add_node({"name": "Head", "translation": [0.0, 0.64, 0.0], "mesh": head_mesh, "children": [5]})
    b.add_node({"name": "Face", "mesh": face_mesh})
    arm_l_idx = b.add_node({"name": "ArmLeft", "translation": [-shoulder_width, 0.44, 0.0], "mesh": arm_mesh})
    arm_r_idx = b.add_node({"name": "ArmRight", "translation": [shoulder_width, 0.44, 0.0], "mesh": arm_mesh})
    b.add_node({"name": "Torso", "mesh": torso_mesh, "skin": 0})

    # Inverse bind matrices (column-major 4x4) for RootJoint (identity) and TorsoJoint (translate 0, -0.62, 0)
    ibm_root = np.eye(4, dtype=np.float32)
    ibm_torso = np.eye(4, dtype=np.float32)
    ibm_torso[3, 1] = -0.62  # column-major translation is row 3 in C-order float32 array
    ibm_acc = b.add_accessor(np.stack([ibm_root, ibm_torso], axis=0), component_type=5126, acc_type="MAT4")
    b.skins.append(
        {
            "name": f"{name}_Skeleton",
            "inverseBindMatrices": ibm_acc,
            "skeleton": root_joint_idx,
            "joints": [root_joint_idx, torso_joint_idx],
        }
    )

    # --- Embedded glTF Animations: "Idle" (4.0s) & "Talk" (2.4s) ---
    idle_t = [0.0, 1.0, 2.0, 3.0, 4.0]
    b.add_animation(
        "Idle",
        [
            (
                torso_joint_idx,
                "translation",
                idle_t,
                np.asarray([[0.0, 0.62, 0.0], [0.0, 0.645, 0.0], [0.0, 0.62, 0.0], [0.0, 0.605, 0.0], [0.0, 0.62, 0.0]], dtype=np.float32),
            ),
            (
                head_idx,
                "rotation",
                idle_t,
                np.asarray(
                    [
                        _euler_xyz_to_quat(0.0, 0.0, 0.0),
                        _euler_xyz_to_quat(0.03, 0.06, 0.02),
                        _euler_xyz_to_quat(0.0, 0.0, 0.0),
                        _euler_xyz_to_quat(-0.02, -0.06, -0.02),
                        _euler_xyz_to_quat(0.0, 0.0, 0.0),
                    ],
                    dtype=np.float32,
                ),
            ),
            (
                arm_l_idx,
                "rotation",
                idle_t,
                np.asarray(
                    [
                        _euler_xyz_to_quat(0.04, 0.0, -0.06),
                        _euler_xyz_to_quat(0.10, 0.0, -0.10),
                        _euler_xyz_to_quat(0.04, 0.0, -0.06),
                        _euler_xyz_to_quat(-0.02, 0.0, -0.05),
                        _euler_xyz_to_quat(0.04, 0.0, -0.06),
                    ],
                    dtype=np.float32,
                ),
            ),
            (
                arm_r_idx,
                "rotation",
                idle_t,
                np.asarray(
                    [
                        _euler_xyz_to_quat(0.04, 0.0, 0.06),
                        _euler_xyz_to_quat(-0.02, 0.0, 0.05),
                        _euler_xyz_to_quat(0.04, 0.0, 0.06),
                        _euler_xyz_to_quat(0.10, 0.0, 0.10),
                        _euler_xyz_to_quat(0.04, 0.0, 0.06),
                    ],
                    dtype=np.float32,
                ),
            ),
        ],
    )

    talk_t = [0.0, 0.4, 0.8, 1.2, 1.6, 2.0, 2.4]
    b.add_animation(
        "Talk",
        [
            (
                torso_joint_idx,
                "translation",
                talk_t,
                np.asarray(
                    [
                        [0.0, 0.62, 0.0],
                        [0.0, 0.65, 0.02],
                        [0.0, 0.63, 0.01],
                        [0.0, 0.66, 0.025],
                        [0.0, 0.625, 0.0],
                        [0.0, 0.645, 0.015],
                        [0.0, 0.62, 0.0],
                    ],
                    dtype=np.float32,
                ),
            ),
            (
                head_idx,
                "rotation",
                talk_t,
                np.asarray(
                    [
                        _euler_xyz_to_quat(0.0, 0.0, 0.0),
                        _euler_xyz_to_quat(-0.08, 0.10, 0.04),
                        _euler_xyz_to_quat(0.06, -0.05, -0.03),
                        _euler_xyz_to_quat(-0.06, -0.10, 0.03),
                        _euler_xyz_to_quat(0.05, 0.06, -0.02),
                        _euler_xyz_to_quat(-0.04, 0.03, 0.02),
                        _euler_xyz_to_quat(0.0, 0.0, 0.0),
                    ],
                    dtype=np.float32,
                ),
            ),
            (
                arm_l_idx,
                "rotation",
                talk_t,
                np.asarray(
                    [
                        _euler_xyz_to_quat(-0.15, 0.0, -0.12),
                        _euler_xyz_to_quat(-0.55, 0.12, -0.22),
                        _euler_xyz_to_quat(-0.25, 0.05, -0.14),
                        _euler_xyz_to_quat(-0.62, -0.08, -0.26),
                        _euler_xyz_to_quat(-0.30, 0.0, -0.16),
                        _euler_xyz_to_quat(-0.42, 0.08, -0.18),
                        _euler_xyz_to_quat(-0.15, 0.0, -0.12),
                    ],
                    dtype=np.float32,
                ),
            ),
            (
                arm_r_idx,
                "rotation",
                talk_t,
                np.asarray(
                    [
                        _euler_xyz_to_quat(-0.15, 0.0, 0.12),
                        _euler_xyz_to_quat(-0.28, -0.06, 0.16),
                        _euler_xyz_to_quat(-0.58, -0.10, 0.24),
                        _euler_xyz_to_quat(-0.22, 0.04, 0.14),
                        _euler_xyz_to_quat(-0.52, -0.08, 0.22),
                        _euler_xyz_to_quat(-0.32, 0.0, 0.16),
                        _euler_xyz_to_quat(-0.15, 0.0, 0.12),
                    ],
                    dtype=np.float32,
                ),
            ),
        ],
    )

    return b.pack([root_idx])


def build_starter_stage_glb() -> bytes:
    """Build a sleek neon broadcast studio stage (.glb) with y=0 actor floor, backdrop & pillars."""
    b = _GlbBuilder()
    m_floor = b.add_material("stage_floor", [0.04, 0.055, 0.085, 1.0], metallic=0.22, roughness=0.52)
    m_wall = b.add_material("stage_wall", [0.035, 0.05, 0.08, 1.0], metallic=0.12, roughness=0.72, double_sided=True)
    m_cyan = b.add_material("stage_cyan", [0.22, 0.72, 0.92, 1.0], metallic=0.12, roughness=0.32, emissive=[0.08, 0.42, 0.58])
    m_mag = b.add_material("stage_magenta", [0.68, 0.32, 0.82, 1.0], metallic=0.12, roughness=0.32, emissive=[0.32, 0.12, 0.45])
    m_desk = b.add_material("stage_desk", [0.07, 0.09, 0.12, 1.0], metallic=0.28, roughness=0.42)

    # Studio circular floor deck top rests at y = 0.0 (thickness goes below to -0.18)
    floor_p, floor_n, floor_i = _make_cylinder(4.8, 4.8, 0.18, y_bottom=-0.18, sectors=40)
    ring_outer_p, ring_outer_n, ring_outer_i = _make_flat_ring(4.55, 4.78, y=0.005, sectors=48)
    ring_inner_p, ring_inner_n, ring_inner_i = _make_flat_ring(1.98, 2.08, y=0.004, sectors=48)

    # Curved studio backdrop wall behind actors
    wall_p, wall_n, wall_i = _make_curved_wall(4.3, 3.6, -math.pi * 0.42, math.pi * 0.42, y_bottom=-0.02, segments=28)

    # 5 vertical glowing light pillars along the curved wall
    prims: list[dict[str, Any]] = [
        b.add_primitive(floor_p, floor_n, floor_i, m_floor),
        b.add_primitive(ring_outer_p, ring_outer_n, ring_outer_i, m_cyan),
        b.add_primitive(ring_inner_p, ring_inner_n, ring_inner_i, m_mag),
        b.add_primitive(wall_p, wall_n, wall_i, m_wall),
    ]
    for idx_p, ang_deg in enumerate((-56.0, -28.0, 0.0, 28.0, 56.0)):
        ang = math.radians(ang_deg)
        px = 3.95 * math.sin(ang)
        pz = -3.95 * math.cos(ang)
        pil_p, pil_n, pil_i = _make_cylinder(0.055, 0.055, 3.3, y_bottom=0.0, center_xz=(px, pz), sectors=12)
        prims.append(b.add_primitive(pil_p, pil_n, pil_i, m_cyan if idx_p % 2 == 0 else m_mag))

    # Sleek low broadcast coffee/talk table in center foreground (y=0..0.42, doesn't block actor torsos)
    desk_top_p, desk_top_n, desk_top_i = _make_box(1.5, 0.07, 0.52, center=(0.0, 0.40, 0.72))
    desk_leg_p, desk_leg_n, desk_leg_i = _make_box(0.86, 0.36, 0.24, center=(0.0, 0.18, 0.72))
    desk_trim_p, desk_trim_n, desk_trim_i = _make_box(1.54, 0.02, 0.54, center=(0.0, 0.435, 0.72))
    prims.extend(
        [
            b.add_primitive(desk_top_p, desk_top_n, desk_top_i, m_desk),
            b.add_primitive(desk_leg_p, desk_leg_n, desk_leg_i, m_floor),
            b.add_primitive(desk_trim_p, desk_trim_n, desk_trim_i, m_cyan),
        ]
    )

    stage_mesh = b.add_mesh("NeonStudioStageMesh", prims)
    root_idx = b.add_node({"name": "NeonStudioStage", "mesh": stage_mesh})
    return b.pack([root_idx])


STARTER_SPECS: dict[str, dict[str, Any]] = {
    "nova-host": {
        "kind": "actor",
        "file": "actors/nova-host.glb",
        "label": "Nova (Studio Host)",
        "default_voice_en": "af_bella",
        "default_voice_ru": "svetlana",
        "builder": lambda: build_starter_actor_glb(
            name="nova_host",
            body_rgba=[0.62, 0.7, 0.78, 1.0],
            accent_rgba=[0.28, 0.78, 0.92, 1.0],
            emissive_rgb=[0.1, 0.48, 0.62],
            trim_rgba=[0.16, 0.2, 0.28, 1.0],
            head_scale=(0.98, 0.92, 0.92),
            shoulder_width=0.34,
        ),
    },
    "atlas-cohost": {
        "kind": "actor",
        "file": "actors/atlas-cohost.glb",
        "label": "Atlas (Tech Co-Host)",
        "default_voice_en": "am_michael",
        "default_voice_ru": "dmitry",
        "builder": lambda: build_starter_actor_glb(
            name="atlas_cohost",
            body_rgba=[0.16, 0.18, 0.24, 1.0],
            accent_rgba=[0.92, 0.68, 0.28, 1.0],
            emissive_rgb=[0.55, 0.36, 0.1],
            trim_rgba=[0.38, 0.42, 0.5, 1.0],
            head_scale=(1.06, 0.96, 0.98),
            shoulder_width=0.37,
        ),
    },
    "neon-studio-stage": {
        "kind": "stage",
        "file": "stages/neon-studio-stage.glb",
        "label": "Neon Broadcast Studio",
        "builder": build_starter_stage_glb,
    },
}


def generate_starter_glbs(*, overwrite: bool = False) -> dict[str, Path]:
    """Generate the 2 starter actors and 1 starter stage into public/actors/ and public/stages/."""
    ACTORS_DIR.mkdir(parents=True, exist_ok=True)
    STAGES_DIR.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for item_id, spec in STARTER_SPECS.items():
        dest = PUBLIC_DIR / spec["file"]
        if overwrite or not dest.is_file():
            raw = spec["builder"]()
            tmp = dest.with_suffix(".glb.tmp")
            tmp.write_bytes(raw)
            tmp.replace(dest)
        written[item_id] = dest
    return written


if __name__ == "__main__":
    paths = generate_starter_glbs(overwrite=True)
    for k, p in paths.items():
        print(f"[starter_actors] {k}: {p} ({p.stat().st_size} bytes)")
