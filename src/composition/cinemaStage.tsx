import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import type {
  CinemaStageActor,
  CinemaStageCamera,
  CinemaStageEmotion,
  CinemaStageLighting,
  CinemaStageSlot,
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

interface ActorRig {
  id: string;
  label: string;
  slot: CinemaStageSlot;
  baseX: number;
  baseYaw: number;
  headY: number;
  pivot: THREE.Group;
  headNode: THREE.Object3D | null;
  mixer: THREE.AnimationMixer | null;
  idleAction: THREE.AnimationAction | null;
  talkAction: THREE.AnimationAction | null;
  morphs: MorphTargetBinding[];
  index: number;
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
  const wideZ = actorCount >= 3 ? 5.15 : actorCount === 2 ? 4.45 : 3.9;
  const widePos = new THREE.Vector3(0, 1.46, wideZ);
  const wideTarget = new THREE.Vector3(0, 1.04, 0);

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
    const drift = (turnProgress - 0.5) * 0.16;
    return {
      pos: new THREE.Vector3(widePos.x + drift, widePos.y, widePos.z - turnProgress * 0.18),
      target: wideTarget,
      fov: 35,
    };
  }

  const headY = actor.headY;
  if (effective === "closeup") {
    // Auto-zoom push-in during speaker's line (hero head + shoulders framing)
    const zoomPush = turnProgress * 0.22;
    const sideBias = actor.baseX * 0.14;
    return {
      pos: new THREE.Vector3(actor.baseX + sideBias, headY + 0.04, 2.42 - zoomPush),
      target: new THREE.Vector3(actor.baseX, headY - 0.14, 0.05),
      fov: 32,
    };
  }

  // over_shoulder: angled two-shot favoring active speaker
  const dir = actor.baseX >= 0 ? -1 : 1;
  return {
    pos: new THREE.Vector3(actor.baseX + dir * 1.48, headY + 0.12, 2.9 - turnProgress * 0.2),
    target: new THREE.Vector3(actor.baseX * 0.72, headY - 0.14, 0.0),
    fov: 33,
  };
}

function setupStudioLights(
  scene: THREE.Scene,
  lighting: CinemaStageLighting
): { spotLight: THREE.SpotLight; spotTarget: THREE.Object3D } {
  if (lighting === "dramatic") {
    scene.add(new THREE.HemisphereLight(0x60a5fa, 0x050812, 0.22));
    const key = new THREE.DirectionalLight(0xfff1dc, 1.9);
    key.position.set(3.2, 4.5, 4.2);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x4b7cff, 0.48);
    fill.position.set(-4.0, 2.0, 2.5);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0xff4fd8, 1.45);
    rim.position.set(0.0, 3.5, -4.5);
    scene.add(rim);
  } else if (lighting === "neon_studio") {
    scene.add(new THREE.HemisphereLight(0x38bdf8, 0x0b0518, 0.28));
    const key = new THREE.DirectionalLight(0xeef8ff, 1.45);
    key.position.set(2.8, 4.2, 4.8);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x30d5ff, 0.78);
    fill.position.set(-4.2, 2.4, 2.2);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0xd946ef, 1.35);
    rim.position.set(2.4, 3.0, -4.2);
    scene.add(rim);
  } else {
    // studio_3point (default broadcast 3-point rig: warm key, cool fill, crisp rim)
    scene.add(new THREE.HemisphereLight(0x93c5fd, 0x070b16, 0.32));
    const key = new THREE.DirectionalLight(0xfff6e8, 1.65);
    key.position.set(3.4, 4.4, 5.0);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x60a5fa, 0.68);
    fill.position.set(-4.2, 2.5, 3.4);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0x38bdf8, 1.2);
    rim.position.set(0.0, 3.4, -4.4);
    scene.add(rim);
  }

  const spotTarget = new THREE.Object3D();
  spotTarget.position.set(0, 1.1, 0);
  scene.add(spotTarget);
  const spotLight = new THREE.SpotLight(0xffffff, 2.2, 12, Math.PI / 5, 0.55, 1.2);
  spotLight.position.set(0, 3.9, 2.4);
  spotLight.target = spotTarget;
  scene.add(spotLight);
  return { spotLight, spotTarget };
}

function collectMorphBindings(root: THREE.Object3D): {
  morphs: MorphTargetBinding[];
  headNode: THREE.Object3D | null;
} {
  const morphs: MorphTargetBinding[] = [];
  let headNode: THREE.Object3D | null = null;
  root.traverse((obj) => {
    if (!headNode && /(^|[:_.\-\s])head($|[:_.\-\s])/i.test(obj.name || "")) {
      headNode = obj;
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
  return { morphs, headNode };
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
    const isSpeaking = rig.id === activeActorId;
    if (isSpeaking) activeActorRig = rig;
    if (prev && rig.id === prev.actor) prevActorRig = rig;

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

    // 3. Procedural studio liveliness (keeps BOTH rigged/morph and static Tripo/Fal actors alive)
    const breathe = Math.sin(tSec * 2.1 + rig.index * 1.7) * 0.015;
    const speakLift = isSpeaking ? lip * 0.032 : 0;
    rig.pivot.position.set(rig.baseX, breathe + speakLift, isSpeaking ? 0.08 : 0.0);
    const speakYaw = isSpeaking ? Math.sin(tSec * 3.2) * 0.06 : 0;
    const listenTurn = !isSpeaking && activeActorRig ? Math.sign(activeActorRig.baseX - rig.baseX) * 0.12 : 0;
    rig.pivot.rotation.y = rig.baseYaw + speakYaw + listenTurn;
    rig.pivot.rotation.z = isSpeaking ? Math.sin(tSec * 4.5) * 0.025 * (0.4 + lip) : 0;
    if (rig.headNode) {
      if (!rig.mixer) {
        rig.headNode.rotation.x = (isSpeaking ? -0.05 - lip * 0.12 : 0.02) + (isSpeaking ? blendedEmo.headPitch : 0);
      } else if (isSpeaking && Math.abs(blendedEmo.headPitch) > 0.001) {
        rig.headNode.rotation.x += blendedEmo.headPitch;
      }
    }
  }

  // 4. Studio spotlight follows the active speaker smoothly
  const spotX = activeActorRig ? activeActorRig.baseX : 0;
  rt.spotTarget.position.set(spotX, activeActorRig ? activeActorRig.headY - 0.15 : 1.0, 0);
  rt.spotLight.position.set(spotX * 0.65, 3.9, 2.5);
  rt.spotLight.intensity = activeActorRig ? 2.6 : 1.6;

  // 5. Cinematic camera with smooth deterministic cut/glide transitions
  const curMode: CinemaStageCamera = (active?.camera as CinemaStageCamera) || "wide";
  const curPose = cameraPoseForMode(curMode, activeActorRig, Math.max(0, activeIndex), turnProgress, rt.actors.length);

  if (prev && active && sinceStart < 0.44) {
    const prevMode: CinemaStageCamera = (prev.camera as CinemaStageCamera) || "wide";
    const prevPose = cameraPoseForMode(prevMode, prevActorRig, Math.max(0, activeIndex - 1), 1.0, rt.actors.length);
    const alpha = smoothstep(sinceStart / 0.44);
    rt.camera.position.lerpVectors(prevPose.pos, curPose.pos, alpha);
    const look = new THREE.Vector3().lerpVectors(prevPose.target, curPose.target, alpha);
    rt.camera.fov = prevPose.fov + (curPose.fov - prevPose.fov) * alpha;
    rt.camera.updateProjectionMatrix();
    rt.camera.lookAt(look);
  } else {
    rt.camera.position.copy(curPose.pos);
    rt.camera.fov = curPose.fov;
    rt.camera.updateProjectionMatrix();
    rt.camera.lookAt(curPose.target);
  }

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
    actors: (cfg?.actors ?? []).map((a) => ({ id: a.id, model: a.model, slot: a.slot, scale: a.scale })),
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
    renderer.setPixelRatio(1);
    renderer.setSize(width, height, false);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.96;
    renderer.outputColorSpace = THREE.SRGBColorSpace;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x050812);
    scene.fog = new THREE.FogExp2(0x050812, 0.038);

    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;
    scene.environmentIntensity = 0.26;

    const { spotLight, spotTarget } = setupStudioLights(scene, cfg.lighting ?? "studio_3point");
    const camera = new THREE.PerspectiveCamera(35, width / height, 0.1, 100);
    camera.position.set(0, 1.46, 4.45);
    camera.lookAt(0, 1.04, 0);

    const loader = new GLTFLoader();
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

        const slot: CinemaStageSlot = spec.slot ?? defaultSlotFor(i, actorsSpec.length);
        const pivot = new THREE.Group();
        pivot.position.set(SLOT_X[slot], 0, 0);
        pivot.rotation.y = SLOT_YAW[slot];
        pivot.add(root);
        scene.add(pivot);

        const { morphs, headNode } = collectMorphBindings(root);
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
          headNode,
          mixer,
          idleAction,
          talkAction,
          morphs,
          index: i,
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
