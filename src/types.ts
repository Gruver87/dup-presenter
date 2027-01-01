import type { ThemeId } from "./themes";

export interface PillItem {
  name: string;
  color: string;
}

export interface BulletData {
  title: string;
  desc: string;
  accent?: string;
}

export interface CodeLine {
  text: string;
  color?: string;
}

export interface ScreenFocus {
  x: number;
  y: number;
  zoom?: number;
}

export interface ScreenItem {
  src: string;
  caption: string;
  focus?: ScreenFocus;
}

export interface ArchNode {
  id: string;
  label: string;
  path?: string;
  layer?: number;
}

export interface ArchEdge {
  from: string;
  to: string;
  label?: string;
}

export interface KpiItem {
  value: string;
  label: string;
}

export interface LedgerLayerItem {
  id: string;
  name: string;
  tech: string;
  desc: string;
  guarantee: string;
  accent?: string;
}

export interface JourneyBlock {
  height: string;
  hash: string;
  tx_count: string;
  sealed?: boolean;
}

export interface JourneyStep {
  title: string;
  badge: string;
  detail: string;
  accent?: string;
}

export interface TxJourneyData {
  tx_label: string;
  amount_label: string;
  signature_label: string;
  merkle_leaves?: string[];
  blocks: JourneyBlock[];
  steps: JourneyStep[];
}

export interface MeshNodeItem {
  id: string;
  role: string;
  endpoint: string;
  status: string;
  height?: string;
}

export interface MeshNetworkData {
  protocol_label: string;
  chain_id: string;
  probe_label: string;
  nodes: MeshNodeItem[];
  recovery_steps: BulletData[];
}

export interface CosmosStationItem {
  id: string;
  side: "left" | "right";
  badge: string;
  title: string;
  detail: string;
  metric: string;
  color: string;
  role?: "shield" | "flow" | "verify";
}

export interface ProtocolCosmosData {
  core_title: string;
  core_subtitle: string;
  core_badges: string[];
  stations: CosmosStationItem[];
}

export interface VersusSide {
  label: string;
  badge?: string;
  points: string[];
  accent?: string;
}

export interface VersusSplitData {
  left: VersusSide;
  right: VersusSide;
  verdict?: string;
}

export interface ChartSeriesItem {
  label: string;
  value: number;
  display?: string;
  color?: string;
}

export interface ChartStoryData {
  kind: "bar" | "line" | "donut";
  /** "2d" (default SVG) or "3d" (Three.js extruded bars/ribbon/ring, W7-D). */
  render_mode?: "2d" | "3d";
  unit?: string;
  source_note?: string;
  series: ChartSeriesItem[];
}

export interface StatBurstData {
  headline: string;
  kicker?: string;
  caption: string;
  chips?: { label: string; color?: string }[];
}

/** Macroscopic motherboard FPV: idea-electron travels Presenter pipeline chips (Blender GLB + Three.js). */
export interface SiliconLayerPlate {
  /** public/-relative PNG from Blender layer passes. */
  file: string;
  /** When this layer starts wrapping onto the skeleton (0..1 of slide). */
  at?: number;
  label?: string;
}

export interface SiliconInsideData {
  stage_label: string;
  chip_focus: string;
  hud_title?: string;
  /** public/-relative GLB from Blender pack (default cinema/silicon_inside/motherboard.glb). */
  model?: string;
  /** Optional Blender EEVEE still under public/ as soft plate. */
  plate?: string;
  camera_mode?: "fly" | "macro" | "top" | "orbit";
  ticker_lines?: string[];
  /**
   * Runway-style progressive beauty wrap (free offline):
   * skeleton GLB stays under; PNG layers paint on point-by-point.
   */
  wrap_layers?: SiliconLayerPlate[];
  /** public/-relative point mask for laser strike reveal (default laser_burn_mask.jpg). */
  wrap_mask?: string;
  /** LLM/director cinema grade (from skeleton_cinema_director). */
  cinema_grade?: "teal_orange" | "neutral" | "warm_fab" | "neon_cyan" | "neon_purple";
  /** Dolly strength 0..1 (director remotion_directives). */
  dolly_strength?: number;
  /** Mask softness 0..1 for lithography reveal. */
  mask_softness?: number;
  /**
   * Stock neon look (iStock/Magnific style) via free baked overlays —
   * emissive traces + glass stack + data nodes. No Wan/fal required.
   */
  neon_mode?: "off" | "cyan" | "magenta" | "dual";
  /** Neon/glow overlay strength 0..1 (default 0.75 when neon_mode != off). */
  glow_strength?: number;
  /** Show translucent glass-pane stack overlay (Magnific layered glass). */
  glass_stack?: boolean;
}

/** Force-graph desk slide (Brain 3D aesthetic): hub + glowing beams + cluster labels + ticker. */
export interface BrainGraphNode {
  id: string;
  label: string;
  short?: string;
  color: string;
  /** Normalized 0..1 stage coords. */
  x: number;
  y: number;
  /** Parallax depth 0..1. */
  z?: number;
  role?: "hub" | "cluster" | "leaf";
}

export interface BrainGraphEdge {
  from: string;
  to: string;
  color?: string;
}

export interface BrainGraphData {
  hub_label: string;
  hub_sub?: string;
  desk_title?: string;
  company_count_label?: string;
  focus_id?: string;
  nodes: BrainGraphNode[];
  edges: BrainGraphEdge[];
  ticker_lines: string[];
  /** Optional VFX art-direction (e.g. DeepSeek). */
  particle_count?: number;
  hub_color?: string;
  beam_palette?: string[];
  camera_orbit_deg_per_sec?: number;
  camera_radius?: number;
  aurora_intensity?: number;
  bloom_hint?: number;
}

export interface BRollCinematicData {
  image?: string;
  badge?: string;
  caption?: string;
  callouts?: string[];
}

export interface CaptionWord {
  w: string;
  start: number;
  end: number;
}

export interface CaptionCue {
  start_sec: number;
  end_sec: number;
  text: string;
  speaker?: string;
  words?: CaptionWord[];
}

export type CinemaGrade = "none" | "cinema_warm" | "cinema_cold" | "noir" | "vivid";
export type CinemaCutStyle = "hard" | "dissolve" | "beat_sync";

export interface CinemaShot {
  src: string;
  kind?: "video" | "image";
  duration_sec?: number;
  start_sec?: number;
  end_sec?: number;
  playback_rate?: number;
  zoom?: number;
  pan_x?: number;
  pan_y?: number;
  audio_volume?: number;
  audio_lead_sec?: number;
  audio_lag_sec?: number;
  clip_duration_sec?: number;
}

export interface CinemaClipData {
  src?: string;
  shots?: CinemaShot[];
  badge?: string;
  caption?: string;
  loop?: boolean;
  zoom?: number;
  start_sec?: number;
  end_sec?: number;
  playback_rate?: number;
  audio_volume?: number;
  cut_style?: CinemaCutStyle;
  crossfade_frames?: number;
  letterbox?: boolean;
  grade?: CinemaGrade;
  clip_duration_sec?: number;
}

export interface SlideSfxCue {
  src: string;
  at_sec: number;
  volume?: number;
  duration_sec?: number;
}

export interface StockMedia {
  video_file: string;
  credit: string;
  credit_url: string;
  provider: "pexels" | "pixabay";
  query: string;
}

export type RadarArenaMode = "core_army" | "live_candles" | "trap_gauntlet" | "integer_vault";

export interface RadarArenaData {
  mode: RadarArenaMode;
  badge?: string;
  headline?: string;
  subline?: string;
  footer_note?: string;
}

export type RadarHeartScene =
  | "core_birth"
  | "emblem_ingest"
  | "emblem_mtf_score"
  | "emblem_runners"
  | "emblem_stop_cut"
  | "emblem_traps"
  | "emblem_integer"
  | "emblem_recovery"
  | "constellation_radar"
  | "presenter_core";

export interface RadarHeartData {
  scene: RadarHeartScene;
  emblem_label?: string;
  headline?: string;
  chips?: string[];
  repo_url?: string;
  repo_caption?: string;
  disclaimer?: string;
  /** Optional relative path under public/ for a looping futuristic video world behind the transparent 3D WebGL stage. */
  bg_video?: string;
  /** Optional CSS hex/rgba tint layered gently over bg_video for color harmony with the 3D artifact. */
  bg_tint?: string;
  /** Optional opacity (0.1..1.0) for bg_video layer (defaults to 0.72). */
  bg_opacity?: number;
  /** Optional short poetic world subtitle rendered in the top-right telemetry visor. */
  world_title?: string;
}

/** `model_3d` slide data. `model` is a .glb path relative to public/ (validated in build_deck.py). */
/** Premium GLB material look for raw / Sculta meshes (`raw` = leave authored materials). */
export type MaterialPreset = "cyber_crystal" | "liquid_chrome" | "neon_glass" | "raw";

export interface Model3DData {
  model: string;
  scale?: number;
  rotate_deg_per_sec?: number;
  headline?: string;
  caption?: string;
  /** Optional look: `cinema_nexus` = cosmic nebula plate + metallic 3-point + cyan rim. */
  look?: "studio" | "cinema_nexus";
  /**
   * Premium offline materials + RoomEnvironment (+ Bloom for cyber_crystal / neon_glass).
   * Default `raw` keeps authored / grey materials (backward compatible).
   */
  material_preset?: MaterialPreset;
}

export type CinemaStageSlot = "left" | "center" | "right";
export type CinemaStageLighting = "studio_3point" | "dramatic" | "neon_studio";
export type CinemaStageCamera = "auto" | "wide" | "closeup" | "over_shoulder";
export type CinemaStageEmotion = "neutral" | "happy" | "serious" | "surprised";
export type CinemaStageGaze = "auto" | "camera" | "speaker" | "audience";

export interface CinemaStageActor {
  id: string;
  label?: string;
  model: string;
  slot?: CinemaStageSlot;
  scale?: number;
  /** Facing correction in degrees around the vertical axis (e.g. -90 for Tripo GLBs that face sideways). */
  yaw_deg?: number;
  voice?: string;
  tier?: string;
  vrm_version?: string | null;
  humanoid_bones?: Record<string, string>;
  capabilities?: string[];
  animations?: string[];
  morph_targets?: string[];
  /** Hair / cloth spring-bone physics: "auto" (default, bake when the model declares springs) or "off". */
  physics?: "auto" | "off";
  /** Deterministic pre-baked spring track (`scripts/spring_bones.py`); null when the model has no springs. */
  spring_track?: CinemaStageSpringTrack | null;
}

/** Per-frame swing deltas in glTF scene frame, quaternions as [w, x, y, z]. Frame 0 is rest (identity). */
export interface CinemaStageSpringTrack {
  version: string;
  frames: number;
  fps: number;
  joints: { name: string; parent: string | null }[];
  nodes: Record<string, { parent: string | null; deltas: number[][] }>;
  skipped?: string[];
  sha256?: string;
}

export interface CinemaStageTurn {
  actor: string;
  label?: string;
  voice?: string;
  text: string;
  camera?: CinemaStageCamera;
  emotion?: CinemaStageEmotion;
  gaze?: CinemaStageGaze;
  start_sec?: number;
  end_sec?: number;
}

/** Deterministic 30 fps per-frame viseme weight tracks [0..1] (Wave 5B, ARKit/VRM/OVR compatible). */
export interface CinemaStageVisemeFrames {
  aa?: number[];
  ee?: number[];
  oh?: number[];
  ou?: number[];
  pp?: number[];
}

/** Static 3D object on the stage: fitted to `height` metres, bottom at `y`, placed at (x, z). */
export interface CinemaStageProp {
  id: string;
  label?: string;
  model: string;
  x: number;
  y: number;
  z: number;
  height: number;
  yaw_deg: number;
}

/** `cinema_stage` slide data: 1..3 3D actors on a Three.js studio stage with multi-voice dialogue & lip-sync. */
export interface CinemaStageData {
  stage?: string | null;
  stage_file?: string | null;
  lighting?: CinemaStageLighting;
  actors: CinemaStageActor[];
  props?: CinemaStageProp[];
  turns: CinemaStageTurn[];
  resolved_turns?: CinemaStageTurn[];
  /** Deterministic per-frame [0..1] mouth openness envelope computed from WAV at fps. */
  lip_envelope?: number[];
  /** Deterministic per-frame [0..1] acoustic-phonetic viseme tracks (aa/ee/oh/ou/pp). */
  viseme_frames?: CinemaStageVisemeFrames;
  headline?: string;
  caption?: string;
}

export interface BentoCardItem {
  title: string;
  value?: string;
  subtitle?: string;
  badge?: string;
  accent?: string;
  span?: 1 | 2;
}

export interface BentoGridData {
  columns?: 2 | 3;
  cards: BentoCardItem[];
  footnote?: string;
}

export interface DeviceCalloutItem {
  label: string;
  value?: string;
  accent?: string;
}

export interface DeviceShowcaseData {
  kind: "laptop" | "phone" | "browser";
  media_src: string;
  url_bar?: string;
  caption?: string;
  tilt_deg?: number;
  callouts?: DeviceCalloutItem[];
}

export interface AnimatedChartSeries {
  name: string;
  values: number[];
  color?: string;
}

export interface AnimatedChartData {
  kind: "area" | "grouped_bar";
  /** "2d" (default SVG) or "3d" (Three.js, W7-D). */
  render_mode?: "2d" | "3d";
  x_labels: string[];
  series: AnimatedChartSeries[];
  unit?: string;
  highlight_index?: number;
  highlight_label?: string;
  source_note?: string;
}

export interface LowerThirdData {
  name: string;
  role?: string;
  badge?: string;
  accent?: string;
  start_sec?: number;
  duration_sec?: number;
}

export interface BeforeAfterData {
  before_label: string;
  after_label: string;
  before_image?: string;
  after_image?: string;
  before_points?: string[];
  after_points?: string[];
  verdict?: string;
}

export interface UniverseInside3DData {
  scene:
    | "u0_genesis_universe"
    | "u1_protocol_l1"
    | "u2_presenter_studio"
    | "u3_market_radar"
    | "u4_trust_plane"
    | "u5_dup_lab"
    | "u6_policy_gate"
    | "u7_experimental_lab"
    | "u8_evidence_graph"
    | "u9_convergence"
    | "u10_constellation_15"
    | "u11_presenter_finale";
  badge?: string;
  overlay_mode?: "cinema_dominant" | "spatial_3d";
  shots: CinemaShot[];
  gallery_frames?: string[];
  /** Lab preview / spatial deck: replace neon floor. */
  deck_floor?: "obsidian_plinth" | "glass_deck" | "techno_circuit" | "reactor_pit" | "cinema_live";
  /**
   * Premium materials for Tripo/Sculta emblem GLBs in spatial_3d.
   * Default `raw` keeps existing polishEmblemMaterials path.
   */
  material_preset?: MaterialPreset;
  /** Video plate for `cinema_live` (e.g. cinema/radar3d/radar_3d_06_integer_core.mp4). */
  deck_floor_video?: string;
  /** Loop length for floor video; default 10s. */
  deck_floor_clip_sec?: number;
}

export interface ResolvedSlide {
  id: string;
  template_id?: string;
  camera_variant?: "center_push" | "left_orbit" | "right_orbit" | "low_drift";
  num: string;
  tag: string;
  type:
    | "hero_3d"
    | "code_split"
    | "screen_split"
    | "ui_recording"
    | "arch_flow"
    | "outro_3d"
    | "timeline"
    | "terminal"
    | "kpi"
    | "quote"
    | "ledger_layers"
    | "tx_journey"
    | "mesh_network"
    | "protocol_cosmos"
    | "versus_split"
    | "chart_story"
    | "stat_burst"
    | "broll_cinematic"
    | "cinema_clip"
    | "radar_arena"
    | "radar_heart_3d"
    | "model_3d"
    | "bento_grid"
    | "device_showcase"
    | "animated_chart"
    | "cinema_stage"
    | "before_after"
    | "universe_inside_3d"
    | "brain_graph_3d"
    | "silicon_inside_3d";
  // quote: title = the quote text (<= 220 chars), subtitle = attribution (optional)
  // ui_recording: MP4 from scripts/record_ui.py under public/ui_recordings/ (played muted inside the 3D frame)
  recording?: { src: string; caption?: string; focus?: ScreenFocus; duration_sec?: number };
  duration_sec: number;
  start_sec?: number;
  voice_delay_sec?: number;
  speech_windows?: [number, number][];
  voice_file: string;
  background_query?: string;
  media?: StockMedia;
  title: string;
  subtitle?: string;
  url?: string;
  tagline?: string;
  pills?: PillItem[];
  badges?: PillItem[];
  cube_faces?: string[];
  bullets?: BulletData[];
  code?: {
    filename: string;
    lines: CodeLine[];
  };
  screens?: ScreenItem[];
  arch?: {
    nodes: ArchNode[];
    edges: ArchEdge[];
  };
  kpis?: KpiItem[];
  layers?: LedgerLayerItem[];
  journey?: TxJourneyData;
  mesh?: MeshNetworkData;
  cosmos?: ProtocolCosmosData;
  versus?: VersusSplitData;
  chart?: ChartStoryData;
  stat_burst?: StatBurstData;
  broll?: BRollCinematicData;
  cinema?: CinemaClipData;
  arena?: RadarArenaData;
  heart3d?: RadarHeartData;
  model3d?: Model3DData;
  bento?: BentoGridData;
  device?: DeviceShowcaseData;
  animated_chart?: AnimatedChartData;
  cinema_stage?: CinemaStageData;
  before_after?: BeforeAfterData;
  universe3d?: UniverseInside3DData;
  brain?: BrainGraphData;
  silicon?: SiliconInsideData;
  /** Optional J-cut lead / L-cut lag audio overlap in seconds (0..1.5). */
  audio_lead_sec?: number;
  audio_lag_sec?: number;
  /** Optional broadcast speaker lower-third chyron overlay. */
  lower_third?: LowerThirdData;
  /** Audio-reactive overlay driven by the slide's narration (default "off"). */
  audio_viz?: "off" | "bars";
  /** Optional per-slide transition style override when leaving this slide. */
  transition?: "fade" | "slide" | "wipe" | "none" | "whip-pan" | "light-leak" | "zoom-blur" | "flash-cut" | "glitch-cut";
  sfx?: SlideSfxCue[];
  captions?: CaptionCue[];
}

export interface ResolvedDeck {
  slug: string;
  lang?: "ru" | "en";
  theme?: ThemeId;
  aspect?: "16:9" | "9:16" | "1:1";
  burn_captions?: boolean;
  // box = boxed cue; karaoke = word-by-word glow; bold = large no-box; minimal = clean broadcast strip; highlight = viral active-word pill.
  caption_style?: "box" | "karaoke" | "bold" | "minimal" | "highlight";
  /** Cinema clip video engine: "offthread" (default) or "media" (@remotion/media, fallback disabled). */
  media_engine?: "offthread" | "media";
  brand: string;
  fps: number;
  width: number;
  height: number;
  total_seconds: number;
  total_frames?: number;
  /** Optional on-screen CC BY / CC BY-SA attribution lines rendered on the closing 4 seconds. */
  credits_lines?: string[];
  transition_style?: "fade" | "slide" | "wipe" | "none" | "whip-pan" | "light-leak" | "zoom-blur" | "flash-cut" | "glitch-cut";
  transition_frames?: number;
  ambient_file: string;
  music_file?: string;
  music_volume?: number;
  music_duck_ratio?: number;
  sfx_enabled?: boolean;
  sfx_volume?: number;
  sfx_transition_file?: string;
  sfx_pop_file?: string;
  /** Local photo or Cycles still used as the slide world when the file is on disk. */
  world_plate?: string;
  world_plate_kind?: "cycles_still" | "photo";
  bg_code_streams?: string[][];
  voice: {
    engine: string;
    lang?: string;
    mode?: "single" | "podcast";
    speaker: string;
    speaker_b?: string;
    rate: string;
    ambient_volume: number;
  };
  slides: ResolvedSlide[];
}
