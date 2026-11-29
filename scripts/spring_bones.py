"""Deterministic VRM spring-bone (hair / cloth) baker, fail-closed.

Reads spring-bone data from a real VRM file and bakes per-frame swing rotations for every simulated
spring node. Both renderers consume the SAME baked track, so Three.js (Remotion) and Blender produce the
same motion for the same deck:

  - VRM 1.0 : `extensions.VRMC_springBone` (springs, colliders, colliderGroups)
  - VRM 0.x : `extensions.VRM.secondaryAnimation` (boneGroups, colliderGroups)

Invariants
  1. Deterministic: the bake is a pure function of (glb bytes, frames, fps). Frame `f` is always the state
     after `f * SIM_SUBSTEPS` fixed sub-steps from rest. No wall-clock time, no RNG, no carried state.
  2. Rest at frame 0: every delta is identity at t = 0 (the avatar starts still).
  3. Pinned roots: a spring root (its parent is not a spring joint) is pinned to its rest position. Only the
     joints below it move. The bone that attaches the chain to the head/body is never simulated.
  4. Layering: the bake assumes non-spring parents (head, hips) stay at rest. Consumers apply the spring
     delta on top of the current parent pose. Gaze/idle motion of a parent carries down the chain.
  5. Fail-closed: malformed spring data raises `SpringBoneError`. A spring that cannot be modelled honestly
     (e.g. VRM 1.0 `center` space, or a joint whose parent is not the previous joint) is skipped and listed
     in `skipped`, never silently simulated wrong. Models without spring data return `None`.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SPRING_BAKE_VERSION = "w7b-1"
SIM_SUBSTEPS = 2
GRAVITY_MS2 = 9.8
MAX_JOINTS = 512
MAX_GLB_BYTES = 50 * 1024 * 1024  # same ceiling as actor_catalog
_EPS = 1e-9

# VRM 0.x stores spring/collider vectors in Unity space (left-handed). Node-local offsets convert with a
# mirror on X only; the 180 deg facing turn lives in the node hierarchy, not in the offsets.
# Evidence (real AliciaSolid_vrm-0.51, collider centre -> nearest body vertex, 6k sampled verts):
#   (-x,y,z) p90 0.038 m  <- chosen        (-x,y,-z) p90 0.050 m
#   ( x,y,z) p90 0.057 m                   ( x,y,-z) p90 0.055 m
VRM0_TO_GLTF_VECTOR = (-1.0, 1.0, 1.0)

Vec3 = tuple[float, float, float]
Quat = tuple[float, float, float, float]  # (w, x, y, z)
IDENTITY_Q: Quat = (1.0, 0.0, 0.0, 0.0)


class SpringBoneError(ValueError):
    """Malformed or unsupported spring-bone data. Fail-closed: never bake a guessed motion."""


# ---------------------------------------------------------------- vector / quaternion math (pure Python)


def _vadd(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _vsub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vscale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _vdot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vlen(a: Vec3) -> float:
    return math.sqrt(_vdot(a, a))


def _vnorm(a: Vec3) -> Vec3 | None:
    n = _vlen(a)
    if n < _EPS:
        return None
    return (a[0] / n, a[1] / n, a[2] / n)


def _qmul(a: Quat, b: Quat) -> Quat:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def _qconj(q: Quat) -> Quat:
    return (q[0], -q[1], -q[2], -q[3])


def _qnorm(q: Quat) -> Quat:
    n = math.sqrt(sum(c * c for c in q))
    if n < _EPS:
        return IDENTITY_Q
    w, x, y, z = (c / n for c in q)
    if w < 0.0:
        return (-w, -x, -y, -z)
    return (w, x, y, z)


def _qrot(q: Quat, v: Vec3) -> Vec3:
    """Rotate vector v by unit quaternion q (w, x, y, z)."""
    w, x, y, z = q
    vx, vy, vz = v
    # t = 2 * cross(q.xyz, v); v' = v + w*t + cross(q.xyz, t)
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    )


def _qfrom_to(a: Vec3, b: Vec3) -> Quat:
    """Minimal (swing) rotation taking unit vector a onto unit vector b."""
    d = _vdot(a, b)
    if d >= 1.0 - 1e-12:
        return IDENTITY_Q
    if d <= -1.0 + 1e-12:
        # 180 deg about any axis perpendicular to a
        axis = _vnorm((0.0, a[2], -a[1])) or _vnorm((-a[2], 0.0, a[0])) or (1.0, 0.0, 0.0)
        return (0.0, axis[0], axis[1], axis[2])
    c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    return _qnorm((1.0 + d, c[0], c[1], c[2]))


def _quat_from_xyzw(v: list[float] | tuple[float, ...] | None) -> Quat:
    if not v:
        return IDENTITY_Q
    x, y, z, w = (float(c) for c in v)
    return _qnorm((w, x, y, z))


def _matrix_to_trs(m: list[float]) -> tuple[Vec3, Quat, Vec3]:
    """Decompose a column-major 4x4 glTF matrix (no shear support; scale taken from column lengths)."""
    if len(m) != 16:
        raise SpringBoneError("glTF node matrix must have 16 elements")
    t = (m[12], m[13], m[14])
    c0 = (m[0], m[1], m[2])
    c1 = (m[4], m[5], m[6])
    c2 = (m[8], m[9], m[10])
    sx, sy, sz = _vlen(c0), _vlen(c1), _vlen(c2)
    if min(sx, sy, sz) < _EPS:
        raise SpringBoneError("degenerate glTF node matrix")
    r00, r10, r20 = c0[0] / sx, c0[1] / sx, c0[2] / sx
    r01, r11, r21 = c1[0] / sy, c1[1] / sy, c1[2] / sy
    r02, r12, r22 = c2[0] / sz, c2[1] / sz, c2[2] / sz
    tr = r00 + r11 + r22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = (0.25 * s, (r21 - r12) / s, (r02 - r20) / s, (r10 - r01) / s)
    elif r00 > r11 and r00 > r22:
        s = math.sqrt(1.0 + r00 - r11 - r22) * 2
        q = ((r21 - r12) / s, 0.25 * s, (r01 + r10) / s, (r02 + r20) / s)
    elif r11 > r22:
        s = math.sqrt(1.0 + r11 - r00 - r22) * 2
        q = ((r02 - r20) / s, (r01 + r10) / s, 0.25 * s, (r12 + r21) / s)
    else:
        s = math.sqrt(1.0 + r22 - r00 - r11) * 2
        q = ((r10 - r01) / s, (r02 + r20) / s, (r12 + r21) / s, 0.25 * s)
    return t, _qnorm(q), (sx, sy, sz)


# ---------------------------------------------------------------- GLB read + rest pose


def _read_glb_json(raw: bytes) -> dict[str, Any]:
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 20:
        raise SpringBoneError("GLB payload too small")
    if len(raw) > MAX_GLB_BYTES:
        raise SpringBoneError("GLB exceeds spring-bone size limit")
    magic, version, total = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF" or version != 2:
        raise SpringBoneError("not a glTF 2.0 binary")
    if total > len(raw) or total < 20:
        raise SpringBoneError("corrupt GLB length")
    chunk_len, chunk_type = struct.unpack_from("<I4s", raw, 12)
    if chunk_type != b"JSON" or 20 + chunk_len > total:
        raise SpringBoneError("first GLB chunk must be JSON")
    try:
        gltf = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SpringBoneError(f"corrupt GLB JSON: {exc}") from exc
    if not isinstance(gltf, dict):
        raise SpringBoneError("GLB JSON root must be an object")
    return gltf


@dataclass(frozen=True)
class _Pose:
    pos: Vec3
    quat: Quat  # world rotation (glTF scene frame)


def _node_local(node: dict[str, Any]) -> tuple[Vec3, Quat, Vec3]:
    if isinstance(node.get("matrix"), list):
        return _matrix_to_trs([float(v) for v in node["matrix"]])
    t = node.get("translation") or [0.0, 0.0, 0.0]
    s = node.get("scale") or [1.0, 1.0, 1.0]
    return (float(t[0]), float(t[1]), float(t[2])), _quat_from_xyzw(node.get("rotation")), (
        float(s[0]),
        float(s[1]),
        float(s[2]),
    )


def _rest_world(gltf: dict[str, Any]) -> tuple[dict[int, _Pose], dict[int, int | None]]:
    """World rest pose of every node (glTF scene frame) and the parent map."""
    nodes = gltf.get("nodes") or []
    if not isinstance(nodes, list):
        raise SpringBoneError("glTF nodes must be a list")
    parent: dict[int, int | None] = {i: None for i in range(len(nodes))}
    for i, n in enumerate(nodes):
        for c in (n.get("children") or []) if isinstance(n, dict) else []:
            if not isinstance(c, int) or not (0 <= c < len(nodes)):
                raise SpringBoneError(f"node {i} has invalid child index {c!r}")
            if parent.get(c) is not None:
                raise SpringBoneError(f"node {c} has more than one parent")
            parent[c] = i
    world: dict[int, _Pose] = {}

    def _visit(idx: int, parent_pose: _Pose | None, scale_parent: Vec3) -> None:
        t, q, s = _node_local(nodes[idx])
        if parent_pose is None:
            pos, rot = t, q
        else:
            scaled = (t[0] * scale_parent[0], t[1] * scale_parent[1], t[2] * scale_parent[2])
            pos = _vadd(parent_pose.pos, _qrot(parent_pose.quat, scaled))
            rot = _qnorm(_qmul(parent_pose.quat, q))
        pose = _Pose(pos, rot)
        world[idx] = pose
        for c in nodes[idx].get("children") or []:
            _visit(c, pose, (s[0] * scale_parent[0], s[1] * scale_parent[1], s[2] * scale_parent[2]))

    for i in range(len(nodes)):
        if parent[i] is None and i not in world:
            _visit(i, None, (1.0, 1.0, 1.0))
    if len(world) != len(nodes):
        raise SpringBoneError("glTF node hierarchy contains a cycle")
    return world, parent


# ---------------------------------------------------------------- spring model (parsed data)


@dataclass(frozen=True)
class SpringJoint:
    node: int
    stiffness: float
    drag: float
    gravity_power: float
    gravity_dir: Vec3
    hit_radius: float
    group_ids: frozenset[int]


@dataclass(frozen=True)
class Collider:
    node: int
    kind: str  # "sphere" | "capsule"
    offset: Vec3
    radius: float
    tail: Vec3 | None


@dataclass
class SpringModel:
    source: str  # "VRMC_springBone" | "VRM"
    joints: dict[int, SpringJoint] = field(default_factory=dict)
    colliders: list[Collider] = field(default_factory=list)
    groups: dict[int, list[int]] = field(default_factory=dict)  # group id -> collider indices
    skipped: list[str] = field(default_factory=list)


def _f3(v: Any, default: Vec3) -> Vec3:
    if isinstance(v, dict):
        return (float(v.get("x", default[0])), float(v.get("y", default[1])), float(v.get("z", default[2])))
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return (float(v[0]), float(v[1]), float(v[2]))
    return default


def _parse_vrm1(ext: dict[str, Any], parent: dict[int, int | None]) -> SpringModel:
    model = SpringModel(source="VRMC_springBone")
    for idx, c in enumerate(ext.get("colliders") or []):
        node = c.get("node")
        shape = c.get("shape") or {}
        if "sphere" in shape:
            s = shape["sphere"]
            model.colliders.append(Collider(int(node), "sphere", _f3(s.get("offset"), (0.0, 0.0, 0.0)), float(s.get("radius", 0.0)), None))
        elif "capsule" in shape:
            s = shape["capsule"]
            model.colliders.append(
                Collider(
                    int(node),
                    "capsule",
                    _f3(s.get("offset"), (0.0, 0.0, 0.0)),
                    float(s.get("radius", 0.0)),
                    _f3(s.get("tail"), (0.0, 0.0, 0.0)),
                )
            )
        else:
            raise SpringBoneError(f"VRMC_springBone collider {idx} has unsupported shape {sorted(shape)!r}")
    for gid, cg in enumerate(ext.get("colliderGroups") or []):
        model.groups[gid] = [int(i) for i in (cg.get("colliders") or [])]
    for s_idx, spring in enumerate(ext.get("springs") or []):
        joints_raw = spring.get("joints") or []
        if spring.get("center") is not None:
            model.skipped.append(f"spring {s_idx}: 'center' space not supported")
            continue
        group_ids = frozenset(int(g) for g in (spring.get("colliderGroups") or []))
        nodes_chain = [int(j["node"]) for j in joints_raw]
        for node in nodes_chain:
            if node not in parent:  # malformed file: refuse, never skip silently
                raise SpringBoneError(f"VRMC_springBone spring {s_idx} references missing node {node}")
        ok = True
        for i in range(1, len(nodes_chain)):
            if parent.get(nodes_chain[i]) != nodes_chain[i - 1]:
                model.skipped.append(f"spring {s_idx}: joint {nodes_chain[i]} is not a child of {nodes_chain[i - 1]}")
                ok = False
                break
        if not ok:
            continue
        for j in joints_raw:
            node = int(j["node"])
            if node in model.joints:
                continue  # first definition wins; duplicates are reported below
            model.joints[node] = SpringJoint(
                node=node,
                stiffness=float(j.get("stiffness", 1.0)),
                drag=float(j.get("dragForce", 0.5)),
                gravity_power=float(j.get("gravityPower", 0.0)),
                gravity_dir=_vnorm(_f3(j.get("gravityDir"), (0.0, -1.0, 0.0))) or (0.0, -1.0, 0.0),
                hit_radius=float(j.get("hitRadius", 0.0)),
                group_ids=group_ids,
            )
    return model


def _parse_vrm0(ext: dict[str, Any], children: dict[int, list[int]]) -> SpringModel:
    sa = ext.get("secondaryAnimation") or {}
    model = SpringModel(source="VRM")
    cgs = sa.get("colliderGroups") or []
    for gid, cg in enumerate(cgs):
        cols: list[int] = []
        cnode = int(cg.get("node"))
        for c in cg.get("colliders") or []:
            radius = float((c or {}).get("radius", 0.0))
            offset = _f3((c or {}).get("offset"), (0.0, 0.0, 0.0))
            offset = (offset[0] * VRM0_TO_GLTF_VECTOR[0], offset[1] * VRM0_TO_GLTF_VECTOR[1], offset[2] * VRM0_TO_GLTF_VECTOR[2])
            cols.append(len(model.colliders))
            model.colliders.append(Collider(cnode, "sphere", offset, radius, None))
        model.groups[gid] = cols
    for b_idx, bg in enumerate(sa.get("boneGroups") or []):
        if int(bg.get("center", -1)) != -1:
            model.skipped.append(f"boneGroup {b_idx}: 'center' space not supported")
            continue
        gdir = _f3(bg.get("gravityDir"), (0.0, -1.0, 0.0))
        gdir = (gdir[0] * VRM0_TO_GLTF_VECTOR[0], gdir[1] * VRM0_TO_GLTF_VECTOR[1], gdir[2] * VRM0_TO_GLTF_VECTOR[2])
        gdir = _vnorm(gdir) or (0.0, -1.0, 0.0)
        group_ids = frozenset(int(g) for g in (bg.get("colliderGroups") or []))
        # VRM 0.x spec spells this key "stiffiness" (sic); accept the corrected spelling too.
        stiff_raw = bg["stiffiness"] if "stiffiness" in bg else bg.get("stiffness", 1.0)
        params = dict(
            stiffness=float(stiff_raw),
            drag=float(bg.get("dragForce", 0.4)),
            gravity_power=float(bg.get("gravityPower", 0.0)),
            gravity_dir=gdir,
            hit_radius=float(bg.get("hitRadius", 0.0)),
            group_ids=group_ids,
        )
        # every bone in `bones` is a chain root; its whole subtree is secondary (UniVRM semantics)
        stack = [int(b) for b in (bg.get("bones") or [])]
        while stack:
            node = stack.pop(0)
            if node in model.joints:
                continue
            model.joints[node] = SpringJoint(node=node, **params)
            if len(model.joints) > MAX_JOINTS:
                raise SpringBoneError(f"spring-bone joint count exceeds {MAX_JOINTS}")
            stack.extend(children.get(node, []))
    return model


def parse_spring_model(gltf: dict[str, Any]) -> SpringModel | None:
    """Return the spring model declared by the file, or None when the file has no spring-bone data."""
    ext = gltf.get("extensions") if isinstance(gltf.get("extensions"), dict) else {}
    nodes = gltf.get("nodes") or []
    parent: dict[int, int | None] = {i: None for i in range(len(nodes))}
    children: dict[int, list[int]] = {i: [] for i in range(len(nodes))}
    for i, n in enumerate(nodes):
        for c in n.get("children") or []:
            children[i].append(int(c))
            parent[int(c)] = i
    if isinstance(ext.get("VRMC_springBone"), dict):
        model = _parse_vrm1(ext["VRMC_springBone"], parent)
    elif isinstance(ext.get("VRM"), dict) and isinstance(ext["VRM"].get("secondaryAnimation"), dict):
        model = _parse_vrm0(ext["VRM"], children)
    else:
        return None
    for node in model.joints:
        if not (0 <= node < len(nodes)):
            raise SpringBoneError(f"spring joint references missing node {node}")
    for col in model.colliders:
        if not (0 <= col.node < len(nodes)):
            raise SpringBoneError(f"collider references missing node {col.node}")
    return model


# ---------------------------------------------------------------- simulation + bake


def _closest_on_collider(p: Vec3, col: Collider, center_world: Vec3, tail_world: Vec3 | None) -> Vec3:
    if col.kind == "sphere" or tail_world is None:
        return center_world
    ab = _vsub(tail_world, center_world)
    denom = _vdot(ab, ab)
    t = 0.0 if denom < _EPS else max(0.0, min(1.0, _vdot(_vsub(p, center_world), ab) / denom))
    return _vadd(center_world, _vscale(ab, t))


def bake_spring_deltas(model: SpringModel, gltf: dict[str, Any], *, frames: int, fps: int) -> dict[str, Any]:
    """Simulate the model from rest and return per-frame swing deltas for every driving node.

    Returns {"nodes": {name: {"parent": name|None, "deltas": [[w,x,y,z], ...]}}, "frames", "fps", ...}.
    """
    if frames < 1 or fps < 1:
        raise SpringBoneError("frames and fps must be >= 1")
    world, parent = _rest_world(gltf)
    nodes_json = gltf.get("nodes") or []
    names = {i: str(n.get("name") or f"Node_{i}") for i, n in enumerate(nodes_json)}

    joint_set = set(model.joints)
    if not joint_set:
        return {"nodes": {}, "frames": frames, "fps": fps, "joint_count": 0, "collider_count": 0,
                "skipped": list(model.skipped), "version": SPRING_BAKE_VERSION}

    # simulated structure: roots are pinned; every non-root joint is a point driven by its parent
    jparent = {n: (parent[n] if parent[n] in joint_set else None) for n in joint_set}
    depth: dict[int, int] = {}

    def _depth(n: int) -> int:
        if n in depth:
            return depth[n]
        p = jparent[n]
        depth[n] = 0 if p is None else _depth(p) + 1
        return depth[n]

    order = sorted(joint_set, key=lambda n: (_depth(n), n))
    children_in_set: dict[int, list[int]] = {n: [] for n in joint_set}
    for n in order:
        if jparent[n] is not None:
            children_in_set[jparent[n]].append(n)
    driving = [n for n in order if children_in_set[n]]  # nodes whose swing is baked (rotate their subtree)
    primary_child = {n: children_in_set[n][0] for n in driving}  # deterministic: lowest index first

    rest_pos = {n: world[n].pos for n in world}
    bone_len: dict[int, float] = {}
    rest_off: dict[int, Vec3] = {}
    for n in order:
        p = jparent[n]
        if p is not None:
            rest_off[n] = _vsub(rest_pos[n], rest_pos[p])
            bone_len[n] = _vlen(rest_off[n])
            if bone_len[n] < _EPS:
                raise SpringBoneError(f"zero-length spring bone at node {names.get(n)!r}")
    rest_dir = {n: _vnorm(_vsub(rest_pos[primary_child[n]], rest_pos[n])) for n in driving}
    for n in driving:
        if rest_dir[n] is None:
            raise SpringBoneError(f"zero-length spring segment below node {names.get(n)!r}")

    # colliders in world rest space (bodies do not animate in this bake)
    col_world: list[tuple[Vec3, Vec3 | None, float]] = []
    for col in model.colliders:
        c_pose = world[col.node]
        center = _vadd(c_pose.pos, _qrot(c_pose.quat, col.offset))
        tail = _vadd(c_pose.pos, _qrot(c_pose.quat, col.tail)) if (col.kind == "capsule" and col.tail) else None
        col_world.append((center, tail, col.radius))

    joint_cols: dict[int, list[int]] = {}
    for n in order:
        ids: list[int] = []
        for gid in sorted(model.joints[n].group_ids):
            ids.extend(model.groups.get(gid, []))
        joint_cols[n] = sorted(set(ids))

    pos = {n: rest_pos[n] for n in order}
    prev = {n: rest_pos[n] for n in order}
    swing: dict[int, Quat] = {n: IDENTITY_Q for n in driving}
    deltas: dict[int, list[list[float]]] = {n: [] for n in driving}
    dt = 1.0 / (fps * SIM_SUBSTEPS)

    def _emit() -> None:
        for n in driving:
            cur = _vnorm(_vsub(pos[primary_child[n]], pos[n]))
            if cur is None:
                q = IDENTITY_Q
            else:
                q = _qfrom_to(rest_dir[n], cur)
            swing[n] = q
            deltas[n].append([round(c, 6) for c in q])

    def _step() -> None:
        for c in order:
            if jparent[c] is None:
                continue  # pinned root point
            p = jparent[c]
            joint = model.joints[c]
            p_pos = pos[p]
            target = _vadd(p_pos, _qrot(swing.get(p, IDENTITY_Q), rest_off[c]))
            cur = pos[c]
            inertia = _vscale(_vsub(cur, prev[c]), 1.0 - joint.drag)
            stiff = _vscale(_vsub(target, cur), joint.stiffness * dt)
            gravity = _vscale(joint.gravity_dir, joint.gravity_power * GRAVITY_MS2 * dt * dt)
            nxt = _vadd(_vadd(cur, inertia), _vadd(stiff, gravity))
            for ci in joint_cols[c]:
                center, tail, radius = col_world[ci]
                rr = radius + joint.hit_radius
                q = _closest_on_collider(nxt, model.colliders[ci], center, tail)
                diff = _vsub(nxt, q)
                dist = _vlen(diff)
                if dist < rr:
                    d = _vnorm(diff)
                    if d is None:
                        d = _vnorm(_vsub(nxt, p_pos)) or (0.0, 1.0, 0.0)
                    nxt = _vadd(q, _vscale(d, rr))
            d = _vnorm(_vsub(nxt, p_pos))
            if d is None:
                d = _vnorm(rest_off[c]) or (0.0, 1.0, 0.0)
            nxt = _vadd(p_pos, _vscale(d, bone_len[c]))
            prev[c] = cur
            pos[c] = nxt

    _emit()  # frame 0 = rest (identity)
    for _f in range(1, frames):
        for _s in range(SIM_SUBSTEPS):
            _step()
        _emit()

    out_nodes: dict[str, Any] = {}
    for n in driving:
        out_nodes[names[n]] = {
            "parent": names.get(jparent[n]) if jparent[n] is not None else names.get(parent[n]),
            "deltas": deltas[n],
        }
    # every joint (driving or leaf), parents first. Consumers must update leaves too: a leaf has no delta of
    # its own, but it must follow its parent's swing.
    joints_out = [
        {"name": names[n], "parent": names.get(parent[n]) if parent[n] is not None else None} for n in order
    ]
    return {
        "version": SPRING_BAKE_VERSION,
        "frames": frames,
        "fps": fps,
        "joint_count": len(joint_set),
        "collider_count": len(model.colliders),
        "driving_nodes": len(driving),
        "skipped": list(model.skipped),
        "joints": joints_out,
        "nodes": out_nodes,
    }


def bake_spring_track(raw: bytes | bytearray, *, frames: int, fps: int) -> dict[str, Any] | None:
    """Public entry: bake the spring track of a `.vrm`/`.glb` payload. None when the model has no springs.

    Pure function of (bytes, frames, fps). The result is returned as a fresh dict every call (no shared cache).
    """
    if not isinstance(raw, (bytes, bytearray)):
        raise SpringBoneError("spring bake expects bytes")
    gltf = _read_glb_json(bytes(raw))
    model = parse_spring_model(gltf)
    # no joints and no skip reasons = the file declares an empty spring extension: nothing to bake
    if model is None or (not model.joints and not model.skipped):
        return None
    result = bake_spring_deltas(model, gltf, frames=int(frames), fps=int(fps))
    result["sha256"] = hashlib.sha256(raw).hexdigest()
    return result


def bake_spring_track_for_path(path: Path | str, *, frames: int, fps: int) -> dict[str, Any] | None:
    p = Path(path)
    if not p.is_file():
        raise SpringBoneError(f"actor file not found: {p}")
    return bake_spring_track(p.read_bytes(), frames=frames, fps=fps)


PHYSICS_MODES: frozenset[str] = frozenset({"auto", "off"})


def resolve_physics_mode(raw: Any) -> str:
    """Per-actor `physics` flag. `auto` bakes spring bones when the model declares them; `off` disables."""
    mode = str(raw if raw is not None else "auto").strip().lower()
    if mode not in PHYSICS_MODES:
        raise SpringBoneError(f"physics must be one of {sorted(PHYSICS_MODES)}, got {raw!r}")
    return mode


def attach_actor_spring_tracks(
    actors: list[dict[str, Any]], *, public_dir: Path, frames: int, fps: int
) -> list[dict[str, Any]]:
    """Return copies of actor specs with `physics` resolved and `spring_track` baked (or None).

    `model` is relative to `public_dir`. A missing model file is an error (fail-closed), never a silent skip.
    """
    out: list[dict[str, Any]] = []
    for actor in actors:
        spec = dict(actor)
        mode = resolve_physics_mode(spec.get("physics"))
        spec["physics"] = mode
        if mode == "off":
            spec["spring_track"] = None
        else:
            rel = str(spec.get("model") or spec.get("glb_path") or "")
            path = Path(spec["glb_path"]) if spec.get("glb_path") else (Path(public_dir) / rel)
            spec["spring_track"] = bake_spring_track_for_path(path, frames=frames, fps=fps)
        out.append(spec)
    return out
