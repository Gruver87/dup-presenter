import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { VRMLoaderPlugin } from "@pixiv/three-vrm";
import type {
  CinemaStageActor,
  CinemaStageCamera,
  CinemaStageEmotion,
  CinemaStageGaze,
  CinemaStageLighting,
  CinemaStageSlot,
  CinemaStageSpringTrack,
  CinemaStageTurn,
  CinemaStageVisemeFrames,
  ResolvedSlide,
} from "../types";
import { FONT_MONO, FONT_SANS } from "../fonts";

const SLOT_X: Record<CinemaStageSlot, number> = {
  left: -1.08,
  center: 0.0,
  right: 1.08,
};

const SLOT_YAW: Record<CinemaStageSlot, number> = {
  left: 0.24,
  center: 0.0,
  right: -0.24,
};

interface MorphTargetBinding {
  mesh: THREE.Mesh;
  jawOpen: number[];
  mouthFunnel: number[];
  mouthSmile: number[];
  mouthClose: number[];
  eyeBlink: number[];
  browUp: number[];
  browDown: number[];
  fallbackMouth: number[];
}

interface EmotionPose {
  smile: number;
  browUp: number;
  browDown: number;
  jawBoost: number;
  headPitch: number;
}

const EMOTION_POSES: Record<CinemaStageEmotion, EmotionPose> = {
  neutral: { smile: 0.0, browUp: 0.0, browDown: 0.0, jawBoost: 1.0, headPitch: 0.0 },
  happy: { smile: 0.65, browUp: 0.30, browDown: 0.0, jawBoost: 1.06, headPitch: -0.04 },
  serious: { smile: 0.0, browUp: 0.0, browDown: 0.88, jawBoost: 0.94, headPitch: 0.06 },
  surprised: { smile: 0.08, browUp: 0.94, browDown: 0.0, jawBoost: 1.22, headPitch: -0.09 },
};

function blendEmotionPose(a: EmotionPose, b: EmotionPose, t: number): EmotionPose {
  const k = smoothstep(t);
  return {
    smile: a.smile + (b.smile - a.smile) * k,
    browUp: a.browUp + (b.browUp - a.browUp) * k,
    browDown: a.browDown + (b.browDown - a.browDown) * k,
    jawBoost: a.jawBoost + (b.jawBoost - a.jawBoost) * k,
    headPitch: a.headPitch + (b.headPitch - a.headPitch) * k,
  };
}

interface HumanoidRigNodes {
  headNode: THREE.Object3D | null;
  spineNode: THREE.Object3D | null;
  chestNode: THREE.Object3D | null;
  leftArmNode: THREE.Object3D | null;
  rightArmNode: THREE.Object3D | null;
  leftLowerArmNode: THREE.Object3D | null;
  rightLowerArmNode: THREE.Object3D | null;
  leftEyeNode: THREE.Object3D | null;
  rightEyeNode: THREE.Object3D | null;
  baseHead: THREE.Euler | null;
  baseSpine: THREE.Euler | null;
  baseChest: THREE.Euler | null;
  baseLeftArm: THREE.Euler | null;
  baseRightArm: THREE.Euler | null;
  baseLeftLowerArm: THREE.Euler | null;
  baseRightLowerArm: THREE.Euler | null;
  baseLeftEye: THREE.Euler | null;
  baseRightEye: THREE.Euler | null;
  /** Auto-detected T-pose relaxation: Z-rotation delta (rad) to lower each upper arm to a natural stance. */
  leftArmDropZ: number;
  rightArmDropZ: number;
}

interface ActorRig {
  id: string;
  label: string;
  slot: CinemaStageSlot;
  baseX: number;
  baseYaw: number;
  headY: number;
  pivot: THREE.Group;
  humanoid: HumanoidRigNodes;
  mixer: THREE.AnimationMixer | null;
  idleAction: THREE.AnimationAction | null;
  talkAction: THREE.AnimationAction | null;
  morphs: MorphTargetBinding[];
  index: number;
  spring: SpringRig | null;
}

/** One spring joint bound to a Three bone. Parent-first order, same as the baked track. */
interface SpringEntry {
  name: string;
  parent: string | null;
  bone: THREE.Object3D;
  /** Rest rotation of the joint in the actor root frame (glTF scene frame). */
  wNode: THREE.Quaternion;
  /** Rest rotation of the joint's parent in the actor root frame (identity under the root). */
  wParent: THREE.Quaternion;
}

interface SpringRig {
  entries: SpringEntry[];
  track: CinemaStageSpringTrack;
}

/**
 * Bind a baked spring track to the actor's bones (W7-B). Fail-closed: a joint that is missing or ambiguous
 * by name throws instead of being silently left at rest.
 *
 * Rest rotations are captured here, before any mixer update, in the actor root frame. Each frame:
 *   N_n = delta_n * W_n,  local_n = N_parent^-1 * N_n  (absolute local, relative to the parent's rest frame).
 */
function buildSpringRig(root: THREE.Object3D, track: CinemaStageSpringTrack, actorId: string): SpringRig {
  const restLocal = new Map<THREE.Object3D, THREE.Quaternion>();
  const byName = new Map<string, THREE.Object3D[]>();
  root.traverse((o) => {
    restLocal.set(o, o.quaternion.clone());
    // GLTFLoader sanitizes node names (spaces, dots); bind through the same sanitizer
    const key = THREE.PropertyBinding.sanitizeNodeName(o.name || "");
    if (key) byName.set(key, [...(byName.get(key) ?? []), o]);
  });
  const restInRoot = (o: THREE.Object3D): THREE.Quaternion => {
    const chain: THREE.Object3D[] = [];
    let c: THREE.Object3D | null = o;
    while (c && c !== root) {
      chain.push(c);
      c = c.parent;
    }
    const q = new THREE.Quaternion();
    for (let i = chain.length - 1; i >= 0; i--) {
      const local = restLocal.get(chain[i]);
      if (!local) throw new Error(`cinema_stage spring: missing rest pose for bone under actor ${actorId}`);
      q.multiply(local);
    }
    return q;
  };

  const entries: SpringEntry[] = [];
  for (const j of track.joints) {
    const candidates = byName.get(THREE.PropertyBinding.sanitizeNodeName(j.name)) ?? [];
    if (candidates.length !== 1) {
      throw new Error(
        `cinema_stage spring: actor ${actorId} joint "${j.name}" matches ${candidates.length} bones (need exactly 1)`
      );
    }
    const bone = candidates[0];
    entries.push({
      name: j.name,
      parent: j.parent,
      bone,
      wNode: restInRoot(bone),
      wParent: bone.parent && bone.parent !== root ? restInRoot(bone.parent) : new THREE.Quaternion(),
    });
  }
  const bound = new Set(entries.map((e) => e.name));
  const unbound = Object.keys(track.nodes).filter((n) => !bound.has(n));
  if (unbound.length > 0) {
    throw new Error(`cinema_stage spring: actor ${actorId} has unbound driving nodes: ${unbound.slice(0, 5).join(", ")}`);
  }
  return { entries, track };
}

/** Pose every spring joint for track frame `frame` (0 = rest). Deterministic: no state carried between frames. */
function applySpringFrame(rig: SpringRig, frame: number): void {
  const idx = Math.min(Math.max(0, Math.floor(frame)), Math.max(0, rig.track.frames - 1));
  const world = new Map<string, THREE.Quaternion>();
  for (const e of rig.entries) {
    let delta = new THREE.Quaternion();
    const d = rig.track.nodes[e.name];
    if (d) {
      const q = d.deltas[idx];
      // baked order is [w, x, y, z]; THREE.Quaternion takes (x, y, z, w)
      delta = new THREE.Quaternion(q[1], q[2], q[3], q[0]);
    }
    const n = new THREE.Quaternion().multiplyQuaternions(delta, e.wNode);
    const parentWorld = (e.parent !== null ? world.get(e.parent) : undefined) ?? e.wParent;
    world.set(e.name, n);
    e.bone.quaternion.copy(parentWorld.clone().invert().multiply(n));
  }
}

interface CinemaStageRuntime {
  renderer: THREE.WebGLRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  pmrem: THREE.PMREMGenerator;
  envTex: THREE.Texture;
  spotLight: THREE.SpotLight;
  spotTarget: THREE.Object3D;
  actors: ActorRig[];
  turns: CinemaStageTurn[];
  lipEnvelope: number[];
  visemeFrames: CinemaStageVisemeFrames | null;
  dispose: () => void;
}

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v));
}

function smoothstep(t: number): number {
  const x = clamp01(t);
  return x * x * (3 - 2 * x);
}

function defaultSlotFor(idx: number, count: number): CinemaStageSlot {
  if (count === 1) return "center";
  if (count === 2) return idx === 0 ? "left" : "right";
  return idx === 0 ? "left" : idx === 1 ? "center" : "right";
}

function resolveTurnWindow(turns: CinemaStageTurn[], tSec: number): {
  active: CinemaStageTurn | null;
  activeIndex: number;
  prev: CinemaStageTurn | null;
  turnProgress: number;
  sinceStart: number;
} {
  if (!turns.length) {
    return { active: null, activeIndex: -1, prev: null, turnProgress: 0, sinceStart: 0 };
  }
  for (let i = 0; i < turns.length; i++) {
    const tr = turns[i];
    const s = tr.start_sec ?? 0;
    const e = tr.end_sec ?? s + 2.5;
    if (tSec >= s && tSec <= e + 0.06) {
      const dur = Math.max(0.25, e - s);
      return {
        active: tr,
        activeIndex: i,
        prev: i > 0 ? turns[i - 1] : null,
        turnProgress: clamp01((tSec - s) / dur),
        sinceStart: Math.max(0, tSec - s),
      };
    }
  }
  // During inter-turn gap or trailing tail, keep the most recent turn softly framed.
  for (let i = turns.length - 1; i >= 0; i--) {
    const tr = turns[i];
    if (tSec > (tr.end_sec ?? 0)) {
      return { active: null, activeIndex: -1, prev: tr, turnProgress: 1, sinceStart: 1 };
    }
  }
  return { active: null, activeIndex: -1, prev: turns[0], turnProgress: 0, sinceStart: 0 };
}

function cameraPoseForMode(
  mode: CinemaStageCamera,
  actor: ActorRig | null,
  turnIndex: number,
  turnProgress: number,
  actorCount: number
): { pos: THREE.Vector3; target: THREE.Vector3; fov: number } {
  // Tighter broadcast framing — less “toy doll on a table”, more mid-shot studio
  const wideZ = actorCount >= 3 ? 4.85 : actorCount === 2 ? 4.15 : 3.55;
  const widePos = new THREE.Vector3(0, 1.38, wideZ);
  const wideTarget = new THREE.Vector3(0, 1.12, 0);

  let effective: CinemaStageCamera = mode;
  if (mode === "auto") {
    if (!actor) {
      effective = "wide";
    } else if (turnIndex === 0 && turnProgress < 0.34) {
      effective = "wide";
    } else if (actorCount >= 2 && turnIndex % 3 === 2) {
      effective = "over_shoulder";
    } else {
      effective = "closeup";
    }
  }

  if (effective === "wide" || !actor) {
    // Gentle cinematic drift even on wide shot
    const drift = (turnProgress - 0.5) * 0.12;
    return {
      pos: new THREE.Vector3(widePos.x + drift, widePos.y, widePos.z - turnProgress * 0.14),
      target: wideTarget,
      fov: 32,
    };
  }

  const headY = actor.headY;
  if (effective === "closeup") {
    // Auto-zoom push-in during speaker's line (hero head + shoulders framing)
    const zoomPush = turnProgress * 0.18;
    const sideBias = actor.baseX * 0.1;
    return {
      pos: new THREE.Vector3(actor.baseX + sideBias, headY + 0.02, 2.18 - zoomPush),
      target: new THREE.Vector3(actor.baseX, headY - 0.08, 0.04),
      fov: 28,
    };
  }

  // over_shoulder: angled two-shot favoring active speaker
  const dir = actor.baseX >= 0 ? -1 : 1;
  return {
    pos: new THREE.Vector3(actor.baseX + dir * 1.28, headY + 0.08, 2.55 - turnProgress * 0.16),
    target: new THREE.Vector3(actor.baseX * 0.68, headY - 0.06, 0.0),
    fov: 30,
  };
}

function setupStudioLights(
  scene: THREE.Scene,
  lighting: CinemaStageLighting
): { spotLight: THREE.SpotLight; spotTarget: THREE.Object3D } {
  if (lighting === "dramatic") {
    scene.add(new THREE.HemisphereLight(0x7aa2c8, 0x06080f, 0.18));
    const key = new THREE.DirectionalLight(0xfff0df, 2.15);
    key.position.set(3.0, 4.8, 3.8);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x5b7bb8, 0.42);
    fill.position.set(-3.6, 2.2, 2.8);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0xc084fc, 1.15);
    rim.position.set(0.2, 3.8, -4.2);
    scene.add(rim);
  } else if (lighting === "neon_studio") {
    scene.add(new THREE.HemisphereLight(0x4b9ec9, 0x080612, 0.22));
    const key = new THREE.DirectionalLight(0xf4f8ff, 1.7);
    key.position.set(2.6, 4.4, 4.4);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x2bb8d9, 0.62);
    fill.position.set(-3.8, 2.6, 2.4);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0xc026d3, 1.05);
    rim.position.set(2.2, 3.2, -3.8);
    scene.add(rim);
  } else {
    // studio_3point — softer hemisphere, warmer key, cooler fill (broadcast, not toy neon)
    scene.add(new THREE.HemisphereLight(0xb8c9dc, 0x0a0c14, 0.26));
    const key = new THREE.DirectionalLight(0xfff4e6, 1.95);
    key.position.set(3.2, 4.6, 4.6);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x8aa4c8, 0.55);
    fill.position.set(-3.8, 2.6, 3.2);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0x7dd3fc, 0.95);
    rim.position.set(0.15, 3.6, -4.0);
    scene.add(rim);
  }

  const spotTarget = new THREE.Object3D();
  spotTarget.position.set(0, 1.25, 0);
  scene.add(spotTarget);
  const spotLight = new THREE.SpotLight(0xfff8f0, 2.55, 14, Math.PI / 5.5, 0.42, 1.15);
  spotLight.position.set(0.15, 4.05, 2.55);
  spotLight.target = spotTarget;
  scene.add(spotLight);
  return { spotLight, spotTarget };
}

function clampRange(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function computeArmDropZ(
  root: THREE.Object3D,
  upperArm: THREE.Object3D | null,
  lowerArm: THREE.Object3D | null
): number {
  if (!upperArm || !lowerArm) return 0;
  root.updateMatrixWorld(true);
  const pUp = new THREE.Vector3();
  const pLow = new THREE.Vector3();
  upperArm.getWorldPosition(pUp);
  lowerArm.getWorldPosition(pLow);
  const dx = Math.abs(pLow.x - pUp.x);
  const dy = pLow.y - pUp.y;
  // Already lowered (A-pose / resting arms): do not over-rotate
  if (dy < -dx * 0.75) return 0;
  // Probe +0.25 vs -0.25 rad around local Z to prove which sign lowers the elbow in world -Y
  const savedZ = upperArm.rotation.z;
  const pPlus = new THREE.Vector3();
  const pMinus = new THREE.Vector3();
  upperArm.rotation.z = savedZ + 0.25;
  root.updateMatrixWorld(true);
  lowerArm.getWorldPosition(pPlus);
  upperArm.rotation.z = savedZ - 0.25;
  root.updateMatrixWorld(true);
  lowerArm.getWorldPosition(pMinus);
  upperArm.rotation.z = savedZ;
  root.updateMatrixWorld(true);
  const sign = pPlus.y < pMinus.y ? 1 : -1;
  return sign * 1.08; // ~62 deg natural broadcast stance
}

function collectActorBindings(
  root: THREE.Object3D,
  humanoidBones?: Record<string, string>
): {
  morphs: MorphTargetBinding[];
  humanoid: HumanoidRigNodes;
} {
  const morphs: MorphTargetBinding[] = [];
  const byName = new Map<string, THREE.Object3D>();
  let headNode: THREE.Object3D | null = null;
  let spineNode: THREE.Object3D | null = null;
  let chestNode: THREE.Object3D | null = null;
  let leftArmNode: THREE.Object3D | null = null;
  let rightArmNode: THREE.Object3D | null = null;
  let leftLowerArmNode: THREE.Object3D | null = null;
  let rightLowerArmNode: THREE.Object3D | null = null;
  let leftEyeNode: THREE.Object3D | null = null;
  let rightEyeNode: THREE.Object3D | null = null;

  root.traverse((obj) => {
    const nm = obj.name || "";
    if (nm && !byName.has(nm)) byName.set(nm, obj);
    if (!headNode && /(^|[:_.\-\s])head($|[:_.\-\s])/i.test(nm)) {
      headNode = obj;
    }
    if (!spineNode && /(^|[:_.\-\s])spine($|[:_.\-\s])/i.test(nm)) {
      spineNode = obj;
    }
    if (!chestNode && /(^|[:_.\-\s])chest($|[:_.\-\s])/i.test(nm)) {
      chestNode = obj;
    }
    if (!leftArmNode && /(arm.?left|left.?upper.?arm|left.?arm|l.?upper.?arm|upperarm.?l)/i.test(nm)) {
      leftArmNode = obj;
    }
    if (!rightArmNode && /(arm.?right|right.?upper.?arm|right.?arm|r.?upper.?arm|upperarm.?r)/i.test(nm)) {
      rightArmNode = obj;
    }
    if (!leftLowerArmNode && /(left.?fore.?arm|left.?lower.?arm|l.?lower.?arm|lowerarm.?l)/i.test(nm)) {
      leftLowerArmNode = obj;
    }
    if (!rightLowerArmNode && /(right.?fore.?arm|right.?lower.?arm|r.?lower.?arm|lowerarm.?r)/i.test(nm)) {
      rightLowerArmNode = obj;
    }
    if (!leftEyeNode && /(eye.?left|left.?eye|l.?faceeye|eye.?l($|[:_.\-\s]))/i.test(nm)) {
      leftEyeNode = obj;
    }
    if (!rightEyeNode && /(eye.?right|right.?eye|r.?faceeye|eye.?r($|[:_.\-\s]))/i.test(nm)) {
      rightEyeNode = obj;
    }
    const mesh = obj as THREE.Mesh;
    if (mesh.isMesh && mesh.morphTargetDictionary && mesh.morphTargetInfluences) {
      const dict = mesh.morphTargetDictionary;
      const binding: MorphTargetBinding = {
        mesh,
        jawOpen: [],
        mouthFunnel: [],
        mouthSmile: [],
        mouthClose: [],
        eyeBlink: [],
        browUp: [],
        browDown: [],
        fallbackMouth: [],
      };
      for (const [k, idx] of Object.entries(dict)) {
        if (/^(jawopen|mouthopen|viseme_aa|vrc\.v_aa|aa)$/i.test(k) || /(jaw.?open|viseme.?aa)/i.test(k)) {
          binding.jawOpen.push(idx);
        } else if (/(mouth.?funnel|mouth.?pucker|viseme_?[ou]|vrc\.v_o[hu]|^(oh|ou)$)/i.test(k)) {
          binding.mouthFunnel.push(idx);
        } else if (/(mouth.?smile|mouth.?stretch|viseme_?[ei]|vrc\.v_[ei]|^(ee|ih|smile|happy)$)/i.test(k)) {
          binding.mouthSmile.push(idx);
        } else if (/(mouth.?close|mouth.?press|viseme_?pp|viseme_?sil)/i.test(k)) {
          binding.mouthClose.push(idx);
        } else if (/(eye.?blink|blink|eyelid|eyeclose)/i.test(k)) {
          binding.eyeBlink.push(idx);
        } else if (/(brow.*up|eyebrow.*up)/i.test(k)) {
          binding.browUp.push(idx);
        } else if (/(brow.*down|eyebrow.*down|frown)/i.test(k)) {
          binding.browDown.push(idx);
        } else if (/(jaw|mouth|viseme|lip|talk|speech)/i.test(k)) {
          binding.fallbackMouth.push(idx);
        }
      }
      const total =
        binding.jawOpen.length +
        binding.mouthFunnel.length +
        binding.mouthSmile.length +
        binding.mouthClose.length +
        binding.eyeBlink.length +
        binding.browUp.length +
        binding.browDown.length +
        binding.fallbackMouth.length;
      if (total > 0) {
        morphs.push(binding);
      }
    }
  });

  // Prefer explicit VRM / catalog humanoid_bones mapping when present
  if (humanoidBones) {
    if (humanoidBones.head && byName.has(humanoidBones.head)) headNode = byName.get(humanoidBones.head)!;
    if (humanoidBones.spine && byName.has(humanoidBones.spine)) spineNode = byName.get(humanoidBones.spine)!;
    if (humanoidBones.chest && byName.has(humanoidBones.chest)) chestNode = byName.get(humanoidBones.chest)!;
    if (humanoidBones.leftUpperArm && byName.has(humanoidBones.leftUpperArm)) leftArmNode = byName.get(humanoidBones.leftUpperArm)!;
    if (humanoidBones.rightUpperArm && byName.has(humanoidBones.rightUpperArm)) rightArmNode = byName.get(humanoidBones.rightUpperArm)!;
    if (humanoidBones.leftLowerArm && byName.has(humanoidBones.leftLowerArm)) leftLowerArmNode = byName.get(humanoidBones.leftLowerArm)!;
    if (humanoidBones.rightLowerArm && byName.has(humanoidBones.rightLowerArm)) rightLowerArmNode = byName.get(humanoidBones.rightLowerArm)!;
    if (humanoidBones.leftEye && byName.has(humanoidBones.leftEye)) leftEyeNode = byName.get(humanoidBones.leftEye)!;
    if (humanoidBones.rightEye && byName.has(humanoidBones.rightEye)) rightEyeNode = byName.get(humanoidBones.rightEye)!;
  }

  const leftArmDropZ = computeArmDropZ(root, leftArmNode, leftLowerArmNode);
  const rightArmDropZ = computeArmDropZ(root, rightArmNode, rightLowerArmNode);

  return {
    morphs,
    humanoid: {
      headNode,
      spineNode,
      chestNode,
      leftArmNode,
      rightArmNode,
      leftLowerArmNode,
      rightLowerArmNode,
      leftEyeNode,
      rightEyeNode,
      baseHead: headNode ? headNode.rotation.clone() : null,
      baseSpine: spineNode ? spineNode.rotation.clone() : null,
      baseChest: chestNode ? chestNode.rotation.clone() : null,
      baseLeftArm: leftArmNode ? leftArmNode.rotation.clone() : null,
      baseRightArm: rightArmNode ? rightArmNode.rotation.clone() : null,
      baseLeftLowerArm: leftLowerArmNode ? leftLowerArmNode.rotation.clone() : null,
      baseRightLowerArm: rightLowerArmNode ? rightLowerArmNode.rotation.clone() : null,
      baseLeftEye: leftEyeNode ? leftEyeNode.rotation.clone() : null,
      baseRightEye: rightEyeNode ? rightEyeNode.rotation.clone() : null,
      leftArmDropZ,
      rightArmDropZ,
    },
  };
}

function setIndices(inf: number[], indices: number[], val: number): void {
  const v = clamp01(val);
  for (const idx of indices) {
    if (idx < inf.length) {
      inf[idx] = v;
    }
  }
}

function sampleTrack(arr: number[] | undefined, frame: number): number {
  if (!arr || arr.length === 0) return 0;
  return clamp01(arr[Math.min(frame, arr.length - 1)] ?? 0);
}

function loadGlbAsync(loader: GLTFLoader, relPath: string): Promise<THREE.Group & { _animations?: THREE.AnimationClip[] }> {
  return new Promise((resolve, reject) => {
    loader.load(
      staticFile(relPath),
      (gltf) => {
        const scene = gltf.scene as THREE.Group & { _animations?: THREE.AnimationClip[] };
        scene._animations = gltf.animations || [];
        resolve(scene);
      },
      undefined,
      (err) => reject(err instanceof Error ? err : new Error(`Failed to load GLB ${relPath}`))
    );
  });
}

function drawCinemaStage(rt: CinemaStageRuntime, frame: number, fps: number): void {
  const tSec = frame / Math.max(1, fps);
  const { active, activeIndex, prev, turnProgress, sinceStart } = resolveTurnWindow(rt.turns, tSec);
  const activeActorId = active?.actor ?? null;
  const curEmoKey: CinemaStageEmotion = (active?.emotion as CinemaStageEmotion) || "neutral";
  const prevEmoKey: CinemaStageEmotion = (prev?.emotion as CinemaStageEmotion) || "neutral";
  const blendedEmo =
    prev && active && sinceStart < 0.35
      ? blendEmotionPose(EMOTION_POSES[prevEmoKey] ?? EMOTION_POSES.neutral, EMOTION_POSES[curEmoKey] ?? EMOTION_POSES.neutral, sinceStart / 0.35)
      : EMOTION_POSES[curEmoKey] ?? EMOTION_POSES.neutral;

  // Deterministic lip openness from precomputed Python envelope (fallback gentle sinusoid if envelope absent)
  const rawLip =
    rt.lipEnvelope.length > 0
      ? rt.lipEnvelope[Math.min(frame, rt.lipEnvelope.length - 1)] ?? 0
      : activeActorId
        ? 0.35 + 0.35 * Math.abs(Math.sin(tSec * 14.0))
        : 0;
  const lip = activeActorId ? clamp01(rawLip) : 0;

  // Deterministic ARKit/VRM visemes from Python viseme_engine (aa / ee / oh / ou / pp)
  const vf = rt.visemeFrames;
  const hasVisemes = Boolean(
    vf &&
      ((vf.aa && vf.aa.length > 0) ||
        (vf.ee && vf.ee.length > 0) ||
        (vf.oh && vf.oh.length > 0) ||
        (vf.ou && vf.ou.length > 0) ||
        (vf.pp && vf.pp.length > 0))
  );
  const vAA = hasVisemes && activeActorId ? sampleTrack(vf?.aa, frame) : lip;
  const vEE = hasVisemes && activeActorId ? sampleTrack(vf?.ee, frame) : 0;
  const vOH = hasVisemes && activeActorId ? sampleTrack(vf?.oh, frame) : 0;
  const vOU = hasVisemes && activeActorId ? sampleTrack(vf?.ou, frame) : 0;
  const vPP = hasVisemes && activeActorId ? sampleTrack(vf?.pp, frame) : 0;

  let activeActorRig: ActorRig | null = null;
  let prevActorRig: ActorRig | null = null;
  for (const rig of rt.actors) {
    if (rig.id === activeActorId) activeActorRig = rig;
    if (prev && rig.id === prev.actor) prevActorRig = rig;
  }

  // Compute deterministic camera pose first so eye-gaze can lock cleanly onto the lens
  const curMode: CinemaStageCamera = (active?.camera as CinemaStageCamera) || "wide";
  const curPose = cameraPoseForMode(curMode, activeActorRig, Math.max(0, activeIndex), turnProgress, rt.actors.length);
  const camPos = new THREE.Vector3().copy(curPose.pos);
  const camTarget = new THREE.Vector3().copy(curPose.target);
  let camFov = curPose.fov;
  if (prev && active && sinceStart < 0.44) {
    const prevMode: CinemaStageCamera = (prev.camera as CinemaStageCamera) || "wide";
    const prevPose = cameraPoseForMode(prevMode, prevActorRig, Math.max(0, activeIndex - 1), 1.0, rt.actors.length);
    const alpha = smoothstep(sinceStart / 0.44);
    camPos.lerpVectors(prevPose.pos, curPose.pos, alpha);
    camTarget.lerpVectors(prevPose.target, curPose.target, alpha);
    camFov = prevPose.fov + (curPose.fov - prevPose.fov) * alpha;
  }

  const turnGaze: CinemaStageGaze = (active?.gaze as CinemaStageGaze) || "auto";
  const gazeTransition = prev && active && sinceStart < 0.45 ? smoothstep(sinceStart / 0.45) : 1.0;

  for (const rig of rt.actors) {
    const isSpeaking = rig.id === activeActorId;

    // 1. Deterministic AnimationMixer evaluation via setTime (never update(delta))
    if (rig.mixer) {
      if (rig.talkAction && rig.idleAction) {
        rig.talkAction.setEffectiveWeight(isSpeaking ? 1.0 : 0.0);
        rig.idleAction.setEffectiveWeight(isSpeaking ? 0.0 : 1.0);
      } else if (rig.talkAction) {
        rig.talkAction.setEffectiveWeight(1.0);
      } else if (rig.idleAction) {
        rig.idleAction.setEffectiveWeight(1.0);
      }
      rig.mixer.setTime(tSec + rig.index * 0.73);
    }
    // 1b. Spring-bone hair / cloth (W7-B): applied after the mixer so the baked track wins on spring joints
    if (rig.spring) applySpringFrame(rig.spring, frame);

    // 2. ARKit/VRM Morph targets: visemes (jawOpen/mouthFunnel/mouthSmile/mouthClose) + expressive brows + eyeBlink
    const blinkCycle = (tSec + rig.index * 1.45) % 4.3;
    const blinkAmt = blinkCycle < 0.16 ? Math.sin((blinkCycle / 0.16) * Math.PI) : 0;

    let jawVal = 0;
    let funnelVal = 0;
    let smileVal = 0;
    let closeVal = 0;
    let browUpVal = 0;
    let browDownVal = 0;

    if (isSpeaking) {
      if (hasVisemes) {
        const bilabialDamp = 1.0 - vPP * 0.85;
        funnelVal = clamp01((vOH * 0.85 + vOU * 1.0) * bilabialDamp);
        jawVal = clamp01((vAA * 0.96 + vEE * 0.44 + vOH * 0.34 + vOU * 0.16) * bilabialDamp * blendedEmo.jawBoost);
        smileVal = clamp01(blendedEmo.smile * (1.0 - funnelVal * 0.65) + vEE * 0.68 * (1.0 - funnelVal * 0.7));
        closeVal = clamp01(vPP * 0.95);
      } else {
        jawVal = clamp01(lip * 0.96 * blendedEmo.jawBoost);
        smileVal = clamp01(blendedEmo.smile);
      }
      // Subtle expressive brow pulse with speech energy on top of base emotion
      const accentBrow = blendedEmo.browDown > 0.2 ? 0 : lip * 0.12;
      browUpVal = clamp01(blendedEmo.browUp + accentBrow);
      browDownVal = clamp01(blendedEmo.browDown);
    } else {
      // Listening actor shows subtle empathetic reaction (never freezes blankly)
      smileVal = curEmoKey === "happy" ? 0.28 : 0.06;
      browUpVal = curEmoKey === "surprised" ? 0.35 : 0.0;
      browDownVal = curEmoKey === "serious" ? 0.25 : 0.0;
    }

    for (const mb of rig.morphs) {
      const inf = mb.mesh.morphTargetInfluences;
      if (!inf) continue;
      setIndices(inf, mb.jawOpen, jawVal);
      setIndices(inf, mb.mouthFunnel, funnelVal);
      setIndices(inf, mb.mouthSmile, smileVal);
      setIndices(inf, mb.mouthClose, closeVal);
      setIndices(inf, mb.eyeBlink, blinkAmt);
      setIndices(inf, mb.browUp, browUpVal);
      setIndices(inf, mb.browDown, browDownVal);
      if (mb.jawOpen.length === 0 && mb.fallbackMouth.length > 0) {
        setIndices(inf, mb.fallbackMouth, isSpeaking ? clamp01(Math.max(jawVal, funnelVal * 0.8)) : 0);
      }
    }

    // 3. Procedural studio liveliness + Humanoid eye-gaze, speech nods & arm gestures (Wave 6B)
    const breathe = Math.sin(tSec * 2.1 + rig.index * 1.7) * 0.015;
    const speakLift = isSpeaking ? lip * 0.032 : 0;
    const pivotZ = isSpeaking ? 0.08 : 0.0;
    rig.pivot.position.set(rig.baseX, breathe + speakLift, pivotZ);
    const speakYaw = isSpeaking ? Math.sin(tSec * 3.2) * 0.045 : 0;
    const listenTurn = !isSpeaking && activeActorRig ? Math.sign(activeActorRig.baseX - rig.baseX) * 0.14 * gazeTransition : 0;
    const effPivotYaw = rig.baseYaw + speakYaw + listenTurn;
    rig.pivot.rotation.y = effPivotYaw;
    rig.pivot.rotation.z = isSpeaking ? Math.sin(tSec * 4.5) * 0.022 * (0.4 + lip) : 0;

    // Eye-gaze target selection (deterministic per frame)
    const otherRig = rt.actors.find((a) => a.id !== rig.id) ?? null;
    let targetX = camPos.x;
    let targetY = camPos.y;
    let targetZ = camPos.z;
    if (isSpeaking) {
      if (turnGaze === "speaker" && otherRig) {
        targetX = otherRig.baseX;
        targetY = otherRig.headY;
        targetZ = 0.12;
      } else if (turnGaze === "audience") {
        targetX = 0;
        targetY = rig.headY;
        targetZ = 4.5;
      } else if (turnGaze === "auto" && otherRig && curMode !== "closeup") {
        // Natural host cadence on wide/over-shoulder: glance briefly toward co-host mid-phrase
        const glanceWave = smoothstep((Math.sin(tSec * 0.9 + rig.index) - 0.55) / 0.35);
        targetX = camPos.x + (otherRig.baseX - camPos.x) * glanceWave * 0.72;
        targetY = camPos.y + (otherRig.headY - camPos.y) * glanceWave * 0.72;
        targetZ = camPos.z + (0.12 - camPos.z) * glanceWave * 0.72;
      }
    } else if (activeActorRig) {
      // Listening actor looks attentively toward the active speaker
      const lookWeight = 0.85 * gazeTransition;
      targetX = camPos.x + (activeActorRig.baseX - camPos.x) * lookWeight;
      targetY = camPos.y + (activeActorRig.headY - camPos.y) * lookWeight;
      targetZ = camPos.z + (0.15 - camPos.z) * lookWeight;
    }

    const dx = targetX - rig.baseX;
    const dy = targetY - rig.headY;
    const dz = Math.max(0.35, targetZ - pivotZ);
    const worldYaw = Math.atan2(dx, dz);
    const desiredHeadYaw = clampRange(worldYaw - effPivotYaw, -0.44, 0.44);
    const desiredHeadPitch = clampRange(-Math.atan2(dy, Math.hypot(dx, dz)), -0.22, 0.22);

    const speechNod = isSpeaking ? -lip * 0.11 * Math.sin(tSec * 5.2 + rig.index) : Math.sin(tSec * 1.4 + rig.index) * 0.025;
    const speechTilt = isSpeaking ? Math.sin(tSec * 2.8 + rig.index) * 0.055 * (0.35 + lip) : 0;
    const emoPitch = isSpeaking ? blendedEmo.headPitch : 0;
    const headPitchDelta = clampRange(desiredHeadPitch * 0.65 + speechNod + emoPitch, -0.28, 0.28);
    const headYawDelta = desiredHeadYaw * 0.78;

    const h = rig.humanoid;
    if (h.headNode) {
      if (rig.mixer) {
        h.headNode.rotation.y += headYawDelta;
        h.headNode.rotation.x += headPitchDelta;
        h.headNode.rotation.z += speechTilt;
      } else if (h.baseHead) {
        h.headNode.rotation.set(
          h.baseHead.x + headPitchDelta,
          h.baseHead.y + headYawDelta,
          h.baseHead.z + speechTilt
        );
      }
    }
    // Fine eye-bone tracking for VRM / Ready Player Me models with dedicated EyeLeft/EyeRight bones
    const eyeYaw = clampRange(desiredHeadYaw * 0.35, -0.20, 0.20);
    const eyePitch = clampRange(desiredHeadPitch * 0.35, -0.14, 0.14);
    if (h.leftEyeNode && h.baseLeftEye) {
      h.leftEyeNode.rotation.set(h.baseLeftEye.x + eyePitch, h.baseLeftEye.y + eyeYaw, h.baseLeftEye.z);
    }
    if (h.rightEyeNode && h.baseRightEye) {
      h.rightEyeNode.rotation.set(h.baseRightEye.x + eyePitch, h.baseRightEye.y + eyeYaw, h.baseRightEye.z);
    }

    // Living torso breathing, weight sway & expressive speech-modulated arm/elbow gestures (Wave 9)
    const torsoBreath = Math.sin(tSec * 2.1 + rig.index * 1.1) * 0.024;
    const sway = Math.sin(tSec * 1.15 + rig.index * 1.7) * (isSpeaking ? 0.035 : 0.018);
    const speakLean = isSpeaking ? 0.045 + lip * 0.04 : 0.0;
    if (h.spineNode && !rig.mixer && h.baseSpine) {
      h.spineNode.rotation.set(
        h.baseSpine.x + speakLean * 0.5 + torsoBreath * 0.6,
        h.baseSpine.y + sway * 0.8,
        h.baseSpine.z + sway * 0.5
      );
    }
    if (h.chestNode && !rig.mixer && h.baseChest) {
      h.chestNode.rotation.set(
        h.baseChest.x + speakLean * 0.5 + torsoBreath,
        h.baseChest.y + Math.sin(tSec * 1.7 + rig.index) * (isSpeaking ? 0.04 : 0.012),
        h.baseChest.z - sway * 0.3
      );
    }

    const gestureAmp = isSpeaking ? 0.22 + lip * 0.34 : 0.035;
    const leftWave = Math.sin(tSec * 2.8 + rig.index * 1.3);
    const rightWave = Math.sin(tSec * 2.8 + Math.PI * 0.78 + rig.index * 1.3);
    const leftArmLift = leftWave * gestureAmp;
    const rightArmLift = rightWave * gestureAmp;
    const leftDropSign = h.leftArmDropZ !== 0 ? Math.sign(h.leftArmDropZ) : 1;
    const rightDropSign = h.rightArmDropZ !== 0 ? Math.sign(h.rightArmDropZ) : -1;

    if (h.leftArmNode) {
      if (rig.mixer) {
        h.leftArmNode.rotation.x -= Math.abs(leftArmLift) * 0.65;
        h.leftArmNode.rotation.z += leftArmLift * 0.35;
      } else if (h.baseLeftArm) {
        // Auto-relax T-pose downward via leftArmDropZ, then layer expressive presenter gestures
        const liftOut = isSpeaking ? -leftDropSign * (0.14 + Math.max(0, leftWave) * (0.18 + lip * 0.24)) : 0;
        const forwardReach = isSpeaking ? 0.14 + Math.abs(leftArmLift) * 0.75 : 0.04 + torsoBreath;
        h.leftArmNode.rotation.set(
          h.baseLeftArm.x - forwardReach,
          h.baseLeftArm.y,
          h.baseLeftArm.z + h.leftArmDropZ + liftOut + leftArmLift * 0.18
        );
      }
    }
    if (h.rightArmNode) {
      if (rig.mixer) {
        h.rightArmNode.rotation.x -= Math.abs(rightArmLift) * 0.65;
        h.rightArmNode.rotation.z -= rightArmLift * 0.35;
      } else if (h.baseRightArm) {
        const liftOut = isSpeaking ? -rightDropSign * (0.14 + Math.max(0, rightWave) * (0.18 + lip * 0.24)) : 0;
        const forwardReach = isSpeaking ? 0.14 + Math.abs(rightArmLift) * 0.75 : 0.04 + torsoBreath;
        h.rightArmNode.rotation.set(
          h.baseRightArm.x - forwardReach,
          h.baseRightArm.y,
          h.baseRightArm.z + h.rightArmDropZ + liftOut - rightArmLift * 0.18
        );
      }
    }
    if (h.leftLowerArmNode && !rig.mixer && h.baseLeftLowerArm) {
      const elbowBend = isSpeaking ? 0.34 + Math.max(0, leftWave) * (0.36 + lip * 0.32) : 0.14 + torsoBreath * 0.8;
      h.leftLowerArmNode.rotation.set(
        h.baseLeftLowerArm.x - elbowBend * 0.75,
        h.baseLeftLowerArm.y + leftDropSign * elbowBend * 0.45,
        h.baseLeftLowerArm.z
      );
    }
    if (h.rightLowerArmNode && !rig.mixer && h.baseRightLowerArm) {
      const elbowBend = isSpeaking ? 0.34 + Math.max(0, rightWave) * (0.36 + lip * 0.32) : 0.14 + torsoBreath * 0.8;
      h.rightLowerArmNode.rotation.set(
        h.baseRightLowerArm.x - elbowBend * 0.75,
        h.baseRightLowerArm.y + rightDropSign * elbowBend * 0.45,
        h.baseRightLowerArm.z
      );
    }
  }

  // 4. Studio spotlight follows the active speaker smoothly
  const spotX = activeActorRig ? activeActorRig.baseX : 0;
  rt.spotTarget.position.set(spotX, activeActorRig ? activeActorRig.headY - 0.15 : 1.0, 0);
  rt.spotLight.position.set(spotX * 0.65, 3.9, 2.5);
  rt.spotLight.intensity = activeActorRig ? 2.6 : 1.6;

  // 5. Apply precomputed cinematic camera pose
  rt.camera.position.copy(camPos);
  rt.camera.fov = camFov;
  rt.camera.updateProjectionMatrix();
  rt.camera.lookAt(camTarget);

  rt.renderer.render(rt.scene, rt.camera);
}

/**
 * `cinema_stage` slide: 1..3 3D actors on a local Three.js broadcast studio stage with
 * deterministic AnimationMixer (`setTime`), morph lip-sync, 3-point lighting, and camera cuts.
 */
export const CinemaStageSlide: React.FC<{ slide: ResolvedSlide }> = ({ slide }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const cfg = slide.cinema_stage;
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const runtimeRef = useRef<CinemaStageRuntime | null>(null);
  const [loadError, setLoadError] = useState<Error | null>(null);

  const timing = useRef({ frame, fps });
  timing.current = { frame, fps };

  const stageKey = JSON.stringify({
    id: slide.id,
    stageFile: cfg?.stage_file ?? null,
    lighting: cfg?.lighting ?? "studio_3point",
    actors: (cfg?.actors ?? []).map((a) => ({ id: a.id, model: a.model, slot: a.slot, scale: a.scale, yaw: a.yaw_deg ?? 0 })),
    props: cfg?.props ?? [],
    width,
    height,
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !cfg || !cfg.actors?.length) return;
    const handle = delayRender(`cinema-stage-${slide.id}`);
    let disposed = false;

    const renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true,
    });
    const dpr = Math.min(typeof window !== "undefined" ? window.devicePixelRatio || 1 : 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(width, height, false);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.outputColorSpace = THREE.SRGBColorSpace;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x070a12);
    scene.fog = new THREE.FogExp2(0x070a12, 0.028);

    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.03).texture;
    scene.environment = envTex;
    scene.environmentIntensity = 0.34;

    const { spotLight, spotTarget } = setupStudioLights(scene, cfg.lighting ?? "studio_3point");
    const camera = new THREE.PerspectiveCamera(32, width / height, 0.1, 100);
    camera.position.set(0, 1.38, 4.15);
    camera.lookAt(0, 1.12, 0);

    const loader = new GLTFLoader();
    // VRM 0.x / 1.0: expressionManager + lookAt when present; starter GLB morph path unchanged.
    loader.register((parser) => new VRMLoaderPlugin(parser));
    const actorsSpec: CinemaStageActor[] = cfg.actors;
    const turns = cfg.resolved_turns && cfg.resolved_turns.length ? cfg.resolved_turns : cfg.turns || [];
    const lipEnvelope = cfg.lip_envelope || [];
    const visemeFrames = cfg.viseme_frames || null;

    const loadAll = async () => {
      if (cfg.stage_file) {
        const stageScene = await loadGlbAsync(loader, cfg.stage_file);
        if (disposed) return;
        scene.add(stageScene);
      } else {
        const floor = new THREE.Mesh(
          new THREE.CylinderGeometry(4.6, 4.6, 0.1, 40),
          new THREE.MeshStandardMaterial({ color: 0x0b1020, metalness: 0.6, roughness: 0.35 })
        );
        floor.position.y = -0.05;
        scene.add(floor);
      }

      for (const prop of cfg.props ?? []) {
        const propRoot = await loadGlbAsync(loader, prop.model);
        if (disposed) return;
        const pBox = new THREE.Box3().setFromObject(propRoot);
        const pSize = pBox.getSize(new THREE.Vector3());
        const pCenter = pBox.getCenter(new THREE.Vector3());
        const pFit = (prop.height ?? 1) / Math.max(pSize.y, 0.01);
        propRoot.scale.setScalar(pFit);
        propRoot.position.set(-pCenter.x * pFit, -pBox.min.y * pFit, -pCenter.z * pFit);
        const propPivot = new THREE.Group();
        propPivot.position.set(prop.x ?? 0, prop.y ?? 0, prop.z ?? 0);
        propPivot.rotation.y = THREE.MathUtils.degToRad(prop.yaw_deg ?? 0);
        propPivot.add(propRoot);
        scene.add(propPivot);
      }

      const actorRigs: ActorRig[] = [];
      for (let i = 0; i < actorsSpec.length; i++) {
        const spec = actorsSpec[i];
        const root = await loadGlbAsync(loader, spec.model);
        if (disposed) return;

        // Normalize actor: stand feet on y=0 and fit height cleanly to ~1.72 * scale
        const box = new THREE.Box3().setFromObject(root);
        const size = box.getSize(new THREE.Vector3());
        const center = box.getCenter(new THREE.Vector3());
        const rawH = Math.max(size.y, 0.01);
        const targetH = 1.72 * (spec.scale ?? 1.0);
        const fit = targetH / rawH;
        root.scale.setScalar(fit);
        root.position.set(-center.x * fit, -box.min.y * fit, -center.z * fit);

        // VRM 0.x models face -Z by spec; rotate 180 deg so they face the studio camera (+Z)
        if (spec.vrm_version === "0.x") {
          root.rotation.y = Math.PI;
        }
        // Per-actor facing correction from the deck (Tripo GLBs often face sideways → yaw_deg -90).
        root.rotation.y += THREE.MathUtils.degToRad(spec.yaw_deg ?? 0);

        const slot: CinemaStageSlot = spec.slot ?? defaultSlotFor(i, actorsSpec.length);
        const pivot = new THREE.Group();
        pivot.position.set(SLOT_X[slot], 0, 0);
        pivot.rotation.y = SLOT_YAW[slot];
        pivot.add(root);
        scene.add(pivot);

        const { morphs, humanoid } = collectActorBindings(root, spec.humanoid_bones);
        const clips = root._animations ?? [];
        let mixer: THREE.AnimationMixer | null = null;
        let idleAction: THREE.AnimationAction | null = null;
        let talkAction: THREE.AnimationAction | null = null;
        if (clips.length > 0) {
          mixer = new THREE.AnimationMixer(root);
          const idleClip = clips.find((c) => /idle/i.test(c.name)) ?? clips[0];
          const talkClip = clips.find((c) => /talk|speak|gesture/i.test(c.name)) ?? clips[clips.length > 1 ? 1 : 0];
          idleAction = mixer.clipAction(idleClip);
          idleAction.play();
          if (talkClip !== idleClip) {
            talkAction = mixer.clipAction(talkClip);
            talkAction.play();
          }
        }

        actorRigs.push({
          id: spec.id,
          label: spec.label || spec.id,
          slot,
          baseX: SLOT_X[slot],
          baseYaw: SLOT_YAW[slot],
          headY: targetH * 0.84,
          pivot,
          humanoid,
          mixer,
          idleAction,
          talkAction,
          morphs,
          index: i,
          spring: spec.spring_track ? buildSpringRig(root, spec.spring_track, spec.id) : null,
        });
      }

      if (disposed) return;
      const runtime: CinemaStageRuntime = {
        renderer,
        scene,
        camera,
        pmrem,
        envTex,
        spotLight,
        spotTarget,
        actors: actorRigs,
        turns,
        lipEnvelope,
        visemeFrames,
        dispose: () => {
          envTex.dispose();
          pmrem.dispose();
          renderer.dispose();
        },
      };
      runtimeRef.current = runtime;
      drawCinemaStage(runtime, timing.current.frame, timing.current.fps);
      continueRender(handle);
    };

    loadAll().catch((err) => {
      if (disposed) return;
      envTex.dispose();
      pmrem.dispose();
      renderer.dispose();
      setLoadError(err instanceof Error ? err : new Error(`cinema_stage load failed for ${slide.id}: ${String(err)}`));
      continueRender(handle);
    });

    return () => {
      disposed = true;
      runtimeRef.current?.dispose();
      runtimeRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stageKey]);

  useLayoutEffect(() => {
    const rt = runtimeRef.current;
    if (!rt) return;
    drawCinemaStage(rt, frame, fps);
  });

  if (loadError) throw loadError;

  const turns = cfg?.resolved_turns && cfg.resolved_turns.length ? cfg.resolved_turns : cfg?.turns || [];
  const { active } = resolveTurnWindow(turns, frame / Math.max(1, fps));
  const activeActorMeta = cfg?.actors?.find((a) => a.id === active?.actor);
  const speakerLabel = active?.label || activeActorMeta?.label || active?.actor || "";

  return (
    <AbsoluteFill style={{ background: "#060913" }}>
      <canvas ref={canvasRef} width={width} height={height} style={{ position: "absolute", inset: 0, width, height }} />
      {cfg?.headline ? (
        <div
          style={{
            position: "absolute",
            top: Math.round(height * 0.045),
            left: Math.round(width * 0.05),
            right: Math.round(width * 0.05),
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            pointerEvents: "none",
          }}
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 6, alignItems: "flex-start" }}>
            <div
              style={{
                padding: "10px 20px",
                borderRadius: 999,
                background: "rgba(6, 11, 24, 0.72)",
                border: "1px solid rgba(56, 189, 248, 0.35)",
                color: "#f1f5f9",
                fontFamily: FONT_SANS,
                fontWeight: 700,
                fontSize: Math.round(height * 0.028),
                letterSpacing: "0.02em",
              }}
            >
              {cfg.headline}
            </div>
            {cfg.caption ? (
              <div
                style={{
                  padding: "5px 14px",
                  borderRadius: 999,
                  background: "rgba(6, 11, 24, 0.58)",
                  border: "1px solid rgba(148, 163, 184, 0.25)",
                  color: "rgba(226, 232, 240, 0.88)",
                  fontFamily: FONT_MONO,
                  fontSize: Math.round(height * 0.017),
                }}
              >
                {cfg.caption}
              </div>
            ) : null}
          </div>
          {speakerLabel ? (
            <div
              style={{
                padding: "9px 18px",
                borderRadius: 999,
                background: "rgba(14, 165, 233, 0.22)",
                border: "1px solid rgba(56, 189, 248, 0.6)",
                color: "#e0f2fe",
                fontFamily: FONT_MONO,
                fontWeight: 700,
                fontSize: Math.round(height * 0.022),
              }}
            >
              ● {speakerLabel}
            </div>
          ) : null}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
