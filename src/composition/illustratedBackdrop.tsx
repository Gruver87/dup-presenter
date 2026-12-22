import React from "react";
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from "remotion";
import { useDeck } from "./deckContext";

type WorldId =
  | "night_city"
  | "deep_tide"
  | "dune_dusk"
  | "pine_ridge"
  | "observatory"
  | "blueprint"
  | "paper_atelier"
  | "glass_atrium"
  | "morning_terrace"
  | "linen_gallery"
  | "gold_hall"
  | "ice_field"
  | "ember_room"
  | "matcha_court"
  | "porcelain_hall"
  | "sage_court"
  | "magenta_lane"
  | "ledger_hall"
  | "graphite_room"
  | "neural_loft";

const DARK_WORLDS: WorldId[] = [
  "night_city",
  "deep_tide",
  "dune_dusk",
  "pine_ridge",
  "observatory",
  "blueprint",
  "gold_hall",
  "ice_field",
  "ember_room",
  "matcha_court",
];

const LIGHT_WORLDS: WorldId[] = [
  "paper_atelier",
  "glass_atrium",
  "morning_terrace",
  "linen_gallery",
  "porcelain_hall",
  "sage_court",
];

const THEME_OFFSET: Record<string, number> = {
  neon_cyber: 0,
  cyber_magenta: 0,
  deep_ocean: 1,
  sunset_orange: 2,
  aurora_purple: 3,
  cosmic_radar: 4,
  quantum_ledger: 4,
  terminal_green: 5,
  mono_graphite: 5,
  neural_desk: 5,
  paper_warm: 0,
  minimal_light: 2,
  corporate_blue: 1,
  obsidian_gold: 6,
  glacier_signal: 7,
  ember_ink: 8,
  matcha_noir: 9,
  porcelain_ink: 4,
  sage_studio: 5,
};

const SIGNATURE_WORLD: Record<string, WorldId> = {
  neon_cyber: "night_city",
  cyber_magenta: "magenta_lane",
  deep_ocean: "deep_tide",
  sunset_orange: "dune_dusk",
  aurora_purple: "pine_ridge",
  cosmic_radar: "observatory",
  quantum_ledger: "ledger_hall",
  terminal_green: "blueprint",
  mono_graphite: "graphite_room",
  neural_desk: "neural_loft",
  paper_warm: "paper_atelier",
  corporate_blue: "glass_atrium",
  minimal_light: "morning_terrace",
  obsidian_gold: "gold_hall",
  glacier_signal: "ice_field",
  ember_ink: "ember_room",
  matcha_noir: "matcha_court",
  porcelain_ink: "porcelain_hall",
  sage_studio: "sage_court",
};

export function worldForSlide(themeId: string, slideIndex: number, light: boolean): WorldId {
  const signature = SIGNATURE_WORLD[themeId];
  if (signature) return signature;
  const worlds = light ? LIGHT_WORLDS : DARK_WORLDS;
  const start = THEME_OFFSET[themeId] ?? 0;
  return worlds[(start + Math.max(0, slideIndex)) % worlds.length];
}

const SceneSvg: React.FC<{ children: React.ReactNode; viewBox?: string }> = ({
  children,
  viewBox = "0 0 1920 1080",
}) => (
  <svg
    viewBox={viewBox}
    preserveAspectRatio="xMidYMid slice"
    width="100%"
    height="100%"
    style={{ position: "absolute", inset: 0 }}
  >
    {children}
  </svg>
);

const NightCity: React.FC<{ frame: number }> = ({ frame }) => {
  const drift = Math.sin(frame / 80) * 18;
  const buildings = [
    [40, 420, 150, 660],
    [210, 300, 120, 780],
    [350, 480, 170, 600],
    [540, 250, 140, 830],
    [700, 390, 190, 690],
    [910, 180, 130, 900],
    [1060, 340, 160, 740],
    [1240, 220, 120, 860],
    [1380, 410, 180, 670],
    [1580, 280, 150, 800],
    [1750, 460, 140, 620],
  ];
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="citySky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#070b1c" />
          <stop offset="55%" stopColor="#1a1440" />
          <stop offset="100%" stopColor="#3a1848" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#citySky)" />
      <circle cx={1480 + drift} cy="180" r="70" fill="#f8e7b0" opacity="0.9" />
      <circle cx={1504 + drift} cy="164" r="58" fill="#1a1440" opacity="0.35" />
      {buildings.map(([x, y, w, h], i) => (
        <g key={i} transform={`translate(${drift * (i % 2 === 0 ? 0.15 : -0.1)} 0)`}>
          <rect x={x} y={y} width={w} height={h} fill={i % 2 === 0 ? "#0c1024" : "#12182e"} />
          {Array.from({ length: 8 }, (_, row) =>
            Array.from({ length: 3 }, (_, col) => {
              const lit = (i + row + col + Math.floor(frame / 40)) % 4 !== 0;
              return (
                <rect
                  key={`${row}-${col}`}
                  x={x + 16 + col * 36}
                  y={y + 24 + row * 48}
                  width="16"
                  height="22"
                  fill={lit ? (i % 3 === 0 ? "#ffd27a" : "#7ee7ff") : "#1c2440"}
                  opacity={lit ? 0.85 : 0.5}
                />
              );
            }),
          )}
        </g>
      ))}
      <rect x="0" y="980" width="1920" height="100" fill="#080612" />
    </SceneSvg>
  );
};

const DeepTide: React.FC<{ frame: number }> = ({ frame }) => {
  const wave = Math.sin(frame / 36) * 16;
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="tideSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#021526" />
          <stop offset="100%" stopColor="#043c4a" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#tideSky)" />
      <polygon points={`0,${420 + wave} 420,360 860,470 1280,340 1920,430 1920,1080 0,1080`} fill="#06586a" opacity="0.85" />
      <polygon points={`0,${560 - wave} 380,500 900,620 1400,510 1920,590 1920,1080 0,1080`} fill="#0a7c86" opacity="0.7" />
      <polygon points={`0,${720 + wave * 0.5} 520,660 1100,760 1600,680 1920,740 1920,1080 0,1080`} fill="#12a3a0" opacity="0.45" />
      <ellipse cx="420" cy="240" rx="220" ry="28" fill="#9ff3ff" opacity="0.12" />
      <ellipse cx="1280" cy="180" rx="280" ry="22" fill="#9ff3ff" opacity="0.1" />
      {[180, 460, 820, 1190, 1540].map((x, i) => (
        <rect key={x} x={x} y={80 + ((frame + i * 20) % 40)} width="8" height="520" fill="#d7fbff" opacity="0.08" />
      ))}
    </SceneSvg>
  );
};

const DuneDusk: React.FC<{ frame: number }> = ({ frame }) => {
  const sunY = 250 + Math.sin(frame / 90) * 8;
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="duneSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#2a1230" />
          <stop offset="48%" stopColor="#c45a32" />
          <stop offset="100%" stopColor="#f0b15a" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#duneSky)" />
      <circle cx="1380" cy={sunY} r="120" fill="#ffe1a3" />
      <path d="M0 620 C 280 520, 520 700, 820 600 C 1120 500, 1400 680, 1920 560 L 1920 1080 L 0 1080 Z" fill="#8a3d28" />
      <path d="M0 760 C 360 680, 700 840, 1080 740 C 1400 660, 1640 800, 1920 720 L 1920 1080 L 0 1080 Z" fill="#5c281c" />
      <path d="M0 900 C 400 840, 860 960, 1280 880 C 1560 830, 1760 920, 1920 880 L 1920 1080 L 0 1080 Z" fill="#3a1814" />
    </SceneSvg>
  );
};

const PineRidge: React.FC<{ frame: number }> = ({ frame }) => {
  const mist = 0.18 + Math.sin(frame / 50) * 0.04;
  const pines = [80, 220, 360, 540, 700, 880, 1040, 1220, 1400, 1580, 1740];
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="pineSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#101826" />
          <stop offset="100%" stopColor="#243044" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#pineSky)" />
      <path d="M0 520 L 260 300 L 480 500 L 760 240 L 1040 490 L 1320 280 L 1600 470 L 1920 340 L 1920 1080 L 0 1080 Z" fill="#1a2838" />
      <path d="M0 680 L 300 500 L 620 700 L 980 460 L 1340 690 L 1680 540 L 1920 640 L 1920 1080 L 0 1080 Z" fill="#14202c" />
      {pines.map((x, i) => {
        const h = 180 + (i % 4) * 36;
        const base = 860 + (i % 3) * 20;
        return (
          <polygon
            key={x}
            points={`${x},${base - h} ${x - 46},${base} ${x + 46},${base}`}
            fill={i % 2 === 0 ? "#0c1612" : "#122018"}
          />
        );
      })}
      <rect x="0" y="640" width="1920" height="180" fill="#d7e4ef" opacity={mist} />
    </SceneSvg>
  );
};

const Observatory: React.FC<{ frame: number }> = ({ frame }) => {
  const spin = frame * 0.15;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#050816" />
      {Array.from({ length: 40 }, (_, i) => (
        <circle
          key={i}
          cx={(i * 173) % 1920}
          cy={(i * 97) % 700}
          r={i % 5 === 0 ? 2.4 : 1.3}
          fill="#f8fafc"
          opacity={0.35 + (i % 4) * 0.12}
        />
      ))}
      <g transform={`rotate(${spin} 960 620)`}>
        <ellipse cx="960" cy="620" rx="420" ry="150" fill="none" stroke="#7dd3fc" strokeWidth="2" opacity="0.45" />
        <ellipse cx="960" cy="620" rx="280" ry="96" fill="none" stroke="#fbbf24" strokeWidth="1.5" opacity="0.4" />
      </g>
      <circle cx="960" cy="620" r="78" fill="#0f2744" stroke="#e2e8f0" strokeWidth="3" />
      <path d="M960 542 A 78 78 0 0 1 1028 650" fill="none" stroke="#7dd3fc" strokeWidth="8" />
      <rect x="900" y="690" width="120" height="180" fill="#0b1220" />
      <polygon points="860,870 1060,870 1120,980 800,980" fill="#111827" />
    </SceneSvg>
  );
};

const Blueprint: React.FC<{ frame: number }> = ({ frame }) => {
  const shift = (frame * 0.4) % 48;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#07140f" />
      <g stroke="#34d399" strokeWidth="1.2" opacity="0.28" transform={`translate(${-shift} 0)`}>
        {Array.from({ length: 18 }, (_, i) => (
          <line key={`v-${i}`} x1={i * 120} y1="0" x2={i * 120} y2="1080" />
        ))}
        {Array.from({ length: 12 }, (_, i) => (
          <line key={`h-${i}`} x1="0" y1={i * 100} x2="2100" y2={i * 100} />
        ))}
      </g>
      <rect x="220" y="180" width="640" height="420" fill="none" stroke="#6ee7b7" strokeWidth="3" />
      <rect x="280" y="240" width="220" height="160" fill="none" stroke="#6ee7b7" strokeWidth="2" />
      <circle cx="1180" cy="460" r="180" fill="none" stroke="#a7f3d0" strokeWidth="3" />
      <line x1="1180" y1="280" x2="1180" y2="640" stroke="#a7f3d0" strokeWidth="2" />
      <line x1="1000" y1="460" x2="1360" y2="460" stroke="#a7f3d0" strokeWidth="2" />
      <path d="M240 820 H 1680" stroke="#34d399" strokeWidth="2" opacity="0.5" />
    </SceneSvg>
  );
};

const PaperAtelier: React.FC<{ frame: number }> = ({ frame }) => {
  const lift = Math.sin(frame / 40) * 6;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#f3eadb" />
      <rect x="0" y="0" width="1920" height="280" fill="#e7d7c1" />
      <rect x="1180" y="70" width="520" height="340" fill="#f8f1e6" stroke="#c4b09a" strokeWidth="8" />
      <rect x="1240" y="120" width="180" height="240" fill="#d7e6f2" />
      <rect x="1460" y="120" width="180" height="240" fill="#f3d7b0" />
      <rect x="0" y="760" width="1920" height="320" fill="#d9c4a8" />
      <g transform={`translate(0 ${lift})`}>
        <rect x="180" y="430" width="420" height="280" rx="8" fill="#fffaf3" stroke="#cbb79f" />
        <rect x="250" y="500" width="520" height="300" rx="8" fill="#fff7ec" stroke="#cbb79f" />
        <rect x="340" y="560" width="360" height="240" rx="8" fill="#fffdf8" stroke="#b08968" />
      </g>
      <rect x="980" y="640" width="28" height="220" fill="#7c4a2d" />
      <polygon points="994,600 970,660 1018,660" fill="#1f2937" />
    </SceneSvg>
  );
};

const GlassAtrium: React.FC<{ frame: number }> = ({ frame }) => {
  const glow = 0.25 + Math.sin(frame / 45) * 0.05;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#e8eef5" />
      <rect x="0" y="0" width="1920" height="520" fill="#f7fbff" />
      {[180, 520, 860, 1200, 1540].map((x) => (
        <g key={x}>
          <path d={`M${x} 860 V 280 Q ${x + 110} 140 ${x + 220} 280 V 860`} fill="none" stroke="#94a3b8" strokeWidth="10" />
          <path d={`M${x + 24} 860 V 300 Q ${x + 110} 180 ${x + 196} 300 V 860`} fill="#dbeafe" opacity={glow} />
        </g>
      ))}
      <rect x="0" y="860" width="1920" height="220" fill="#d6dee8" />
      <ellipse cx="960" cy="860" rx="700" ry="36" fill="#ffffff" opacity="0.55" />
    </SceneSvg>
  );
};

const MorningTerrace: React.FC<{ frame: number }> = ({ frame }) => {
  const cloud = (frame * 0.35) % 220;
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="mornSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#fde7c7" />
          <stop offset="100%" stopColor="#f7f1e6" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#mornSky)" />
      <circle cx="360" cy="210" r="86" fill="#f6c453" />
      <ellipse cx={700 + cloud} cy="180" rx="160" ry="42" fill="#fffaf2" />
      <ellipse cx={1280 - cloud * 0.4} cy="240" rx="210" ry="50" fill="#fffaf2" />
      <rect x="0" y="700" width="1920" height="380" fill="#e7d3b0" />
      <rect x="120" y="640" width="1680" height="28" fill="#c4a484" />
      <rect x="180" y="668" width="24" height="180" fill="#a98462" />
      <rect x="1700" y="668" width="24" height="180" fill="#a98462" />
      <rect x="760" y="560" width="220" height="140" rx="12" fill="#fffaf3" stroke="#c4a484" />
    </SceneSvg>
  );
};

const GoldHall: React.FC<{ frame: number }> = ({ frame }) => {
  const gleam = 0.22 + Math.sin(frame / 42) * 0.06;
  const columns = [
    { x: 90, top: 250, w: 46, h: 560 },
    { x: 310, top: 196, w: 38, h: 614 },
    { x: 560, top: 156, w: 30, h: 654 },
    { x: 1330, top: 156, w: 30, h: 654 },
    { x: 1572, top: 196, w: 38, h: 614 },
    { x: 1784, top: 250, w: 46, h: 560 },
  ];
  return (
    <SceneSvg>
      <defs>
        <radialGradient id="goldVault" cx="50%" cy="18%" r="72%">
          <stop offset="0%" stopColor="#3a2c18" />
          <stop offset="46%" stopColor="#14100c" />
          <stop offset="100%" stopColor="#070604" />
        </radialGradient>
        <linearGradient id="goldFloor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#2a2116" />
          <stop offset="100%" stopColor="#0b0907" />
        </linearGradient>
        <linearGradient id="goldColumn" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#1a140e" />
          <stop offset="45%" stopColor="#4a3a24" />
          <stop offset="100%" stopColor="#16110c" />
        </linearGradient>
        <filter id="goldSoft" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="16" />
        </filter>
      </defs>
      <rect width="1920" height="1080" fill="url(#goldVault)" />
      <path d="M0 250 Q 960 40 1920 250" fill="none" stroke="#e4c27a" strokeWidth="2" opacity="0.28" />
      <path d="M80 280 Q 960 92 1840 280" fill="none" stroke="#f6ead0" strokeWidth="1" opacity="0.16" />
      <ellipse cx="960" cy="168" rx="86" ry="28" fill="#e4c27a" opacity={gleam} filter="url(#goldSoft)" />
      <circle cx="960" cy="154" r="10" fill="#f6ead0" opacity="0.85" />
      {columns.map((col) => (
        <g key={col.x}>
          <rect x={col.x - 10} y={col.top - 18} width={col.w + 20} height="16" fill="#e4c27a" opacity="0.72" />
          <rect x={col.x} y={col.top} width={col.w} height={col.h} fill="url(#goldColumn)" />
          <rect x={col.x + col.w * 0.42} y={col.top} width="2" height={col.h} fill="#f6ead0" opacity="0.22" />
          <rect x={col.x - 14} y={col.top + col.h} width={col.w + 28} height="18" fill="#c9843a" opacity="0.45" />
        </g>
      ))}
      <rect x="0" y="790" width="1920" height="290" fill="url(#goldFloor)" />
      <polygon points="420,790 1500,790 1760,1080 160,1080" fill="#e4c27a" opacity={gleam * 0.35} />
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <line
          key={`inlay-${i}`}
          x1={180 + i * 310}
          y1="812"
          x2={80 + i * 360}
          y2="1080"
          stroke="#e4c27a"
          strokeWidth="1.2"
          opacity="0.18"
        />
      ))}
      <ellipse cx="960" cy="860" rx="420" ry="34" fill="#f6ead0" opacity={gleam * 0.45} />
      {Array.from({ length: 16 }, (_, i) => (
        <circle
          key={`dust-${i}`}
          cx={220 + ((i * 113) % 1480)}
          cy={210 + ((i * 67) % 520) + Math.sin(frame / 28 + i) * 10}
          r={1.3}
          fill="#f6ead0"
          opacity={0.22}
        />
      ))}
    </SceneSvg>
  );
};

const IceField: React.FC<{ frame: number; portrait: boolean }> = ({ frame, portrait }) => {
  const drift = Math.sin(frame / 50) * 16;
  const pulse = 0.28 + Math.sin(frame / 36) * 0.08;
  if (portrait) {
    return (
      <SceneSvg viewBox="0 0 1080 1920">
        <defs>
          <linearGradient id="iceSkyP" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#031018" />
            <stop offset="42%" stopColor="#0a3040" />
            <stop offset="100%" stopColor="#123848" />
          </linearGradient>
          <linearGradient id="iceAuroraP" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#5eead4" stopOpacity="0" />
            <stop offset="50%" stopColor="#7ee7ff" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#93c5fd" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="icePeakP" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#d7f6ff" />
            <stop offset="40%" stopColor="#3d7f90" />
            <stop offset="100%" stopColor="#123646" />
          </linearGradient>
        </defs>
        <rect width="1080" height="1920" fill="url(#iceSkyP)" />
        <path
          d={`M-40 ${420 + drift} C 220 ${280 + drift}, 420 ${520 + drift}, 700 ${360 + drift} S 1120 ${300 + drift}, 1160 ${470 + drift}`}
          fill="none"
          stroke="url(#iceAuroraP)"
          strokeWidth="46"
          opacity="0.7"
        />
        <circle cx="760" cy="250" r="54" fill="#e8f7ff" opacity="0.82" />
        <circle cx="778" cy="238" r="40" fill="#0a3040" opacity="0.28" />
        <polygon points={`80,1180 250,760 430,1120 620,700 860,1160 1040,820 1080,1240 1080,1920 0,1920 0,1280`} fill="url(#icePeakP)" />
        <polygon points="0,1460 220,1320 480,1540 760,1360 1080,1500 1080,1920 0,1920" fill="#1b4d5c" opacity="0.88" />
        <polygon points="180,1920 420,1580 700,1920" fill="#d7f6ff" opacity="0.16" />
        <ellipse cx="540" cy="1680" rx="360" ry="46" fill="#7ee7ff" opacity={pulse} />
        {[180, 320, 470, 640, 820].map((x, i) => (
          <line
            key={x}
            x1={x}
            y1={980 + i * 18}
            x2={x + 40}
            y2={1480}
            stroke="#e8f7ff"
            strokeWidth="2"
            opacity="0.16"
          />
        ))}
      </SceneSvg>
    );
  }
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="iceSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#031018" />
          <stop offset="55%" stopColor="#0a3040" />
          <stop offset="100%" stopColor="#123848" />
        </linearGradient>
        <linearGradient id="iceAurora" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#5eead4" stopOpacity="0" />
          <stop offset="50%" stopColor="#7ee7ff" stopOpacity="0.5" />
          <stop offset="100%" stopColor="#93c5fd" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="icePeak" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#d7f6ff" />
          <stop offset="38%" stopColor="#3d7f90" />
          <stop offset="100%" stopColor="#123646" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#iceSky)" />
      <path
        d={`M-20 ${260 + drift} C 360 ${120 + drift}, 720 ${340 + drift}, 1100 ${180 + drift} S 1680 ${140 + drift}, 1960 ${280 + drift}`}
        fill="none"
        stroke="url(#iceAurora)"
        strokeWidth="54"
        opacity="0.65"
      />
      <circle cx={1480 + drift * 0.3} cy="168" r="48" fill="#e8f7ff" opacity="0.8" />
      <polygon points="0,760 220,470 430,730 680,390 980,740 1280,430 1580,760 1920,500 1920,1080 0,1080" fill="url(#icePeak)" />
      <polygon points="0,900 340,780 760,940 1180,800 1620,930 1920,840 1920,1080 0,1080" fill="#1b4d5c" opacity="0.9" />
      <ellipse cx="960" cy="980" rx="520" ry="36" fill="#7ee7ff" opacity={pulse} />
    </SceneSvg>
  );
};

const EmberRoom: React.FC<{ frame: number }> = ({ frame }) => {
  const pulse = 0.32 + Math.sin(frame / 28) * 0.08;
  return (
    <SceneSvg>
      <defs>
        <radialGradient id="emberHearth" cx="50%" cy="78%" r="58%">
          <stop offset="0%" stopColor="#6a2418" />
          <stop offset="42%" stopColor="#241012" />
          <stop offset="100%" stopColor="#0c0608" />
        </radialGradient>
        <linearGradient id="emberWall" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#1a0c0e" />
          <stop offset="100%" stopColor="#10080a" />
        </linearGradient>
        <filter id="emberSoft" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="22" />
        </filter>
      </defs>
      <rect width="1920" height="1080" fill="url(#emberHearth)" />
      <rect x="0" y="0" width="1920" height="640" fill="url(#emberWall)" opacity="0.55" />
      {[160, 430, 1490, 1760].map((x) => (
        <g key={x}>
          <rect x={x} y="120" width="210" height="430" fill="#160b0d" stroke="#3a1c1c" strokeWidth="8" />
          <rect x={x + 22} y="146" width="166" height="180" fill="#2a1214" />
          <path d={`M${x + 36} 360 C ${x + 80} 330, ${x + 130} 390, ${x + 176} 348`} fill="none" stroke="#ff6b4a" strokeWidth="2" opacity="0.35" />
        </g>
      ))}
      <rect x="700" y="250" width="520" height="390" rx="6" fill="#14090b" stroke="#ff6b4a" strokeWidth="2" opacity="0.9" />
      <rect x="736" y="286" width="448" height="250" fill="#1c1012" />
      <path d="M770 470 C 860 400, 980 520, 1140 430" fill="none" stroke="#f4d6a0" strokeWidth="3" opacity="0.45" />
      <path d="M780 500 C 900 470, 1020 530, 1130 486" fill="none" stroke="#e7b7ad" strokeWidth="2" opacity="0.28" />
      <rect x="0" y="760" width="1920" height="320" fill="#14090b" />
      <ellipse cx="960" cy="800" rx="340" ry="48" fill="#ff6b4a" opacity={pulse} filter="url(#emberSoft)" />
      <ellipse cx="960" cy="792" rx="180" ry="18" fill="#f4d6a0" opacity={pulse * 0.7} />
      <rect x="620" y="690" width="680" height="28" fill="#2a1416" />
      <rect x="700" y="718" width="18" height="150" fill="#3a1c1c" />
      <rect x="1202" y="718" width="18" height="150" fill="#3a1c1c" />
      {Array.from({ length: 14 }, (_, i) => (
        <circle
          key={`ember-${i}`}
          cx={860 + ((i * 47) % 220)}
          cy={760 - ((frame * 1.4 + i * 28) % 260)}
          r={1.6 + (i % 3)}
          fill={i % 2 === 0 ? "#ff6b4a" : "#f4d6a0"}
          opacity={0.45}
        />
      ))}
    </SceneSvg>
  );
};

const MatchaCourt: React.FC<{ frame: number }> = ({ frame }) => {
  const sway = Math.sin(frame / 48) * 5;
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="matchaSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#0c1c14" />
          <stop offset="100%" stopColor="#07110c" />
        </linearGradient>
        <radialGradient id="matchaMoon" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#eef5d8" stopOpacity="0.7" />
          <stop offset="100%" stopColor="#eef5d8" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="matchaPath" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#24382a" />
          <stop offset="100%" stopColor="#101c14" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#matchaSky)" />
      <circle cx="1500" cy="190" r="120" fill="url(#matchaMoon)" />
      <circle cx="1500" cy="190" r="46" fill="#eef5d8" opacity="0.55" />
      <rect x="1180" y="430" width="280" height="210" fill="#102016" />
      <polygon points="1148,430 1320,300 1492,430" fill="#1a3324" />
      <rect x="1288" y="520" width="64" height="120" fill="#0b1610" />
      <rect x="1204" y="470" width="54" height="42" fill="#c5dc96" opacity="0.18" />
      <rect x="1382" y="470" width="54" height="42" fill="#c5dc96" opacity="0.18" />
      <polygon points="760,700 1160,700 1480,1080 440,1080" fill="url(#matchaPath)" />
      {[180, 390, 620, 980, 1540, 1740].map((x, i) => (
        <g key={x} transform={`translate(${sway * (i % 2 === 0 ? 1 : -1)} 0)`}>
          <rect x={x} y={250 + (i % 3) * 16} width="14" height={520 - (i % 3) * 16} fill="#163024" />
          <path
            d={`M${x + 6} ${250 + (i % 3) * 16} C ${x - 70} ${210 + (i % 3) * 16}, ${x - 20} ${180 + (i % 3) * 16}, ${x + 8} ${236 + (i % 3) * 16}`}
            fill="#c5dc96"
            opacity="0.28"
          />
          <path
            d={`M${x + 8} ${286 + (i % 3) * 16} C ${x + 78} ${246 + (i % 3) * 16}, ${x + 36} ${220 + (i % 3) * 16}, ${x + 10} ${274 + (i % 3) * 16}`}
            fill="#8fbf9f"
            opacity="0.22"
          />
        </g>
      ))}
      <ellipse cx="960" cy="860" rx="280" ry="28" fill="#c5dc96" opacity="0.08" />
      <rect x="0" y="980" width="1920" height="100" fill="#0a1610" />
    </SceneSvg>
  );
};

const PorcelainHall: React.FC<{ frame: number }> = ({ frame }) => {
  const lift = Math.sin(frame / 44) * 3;
  const frames = [
    { x: 180, fill: "#dbe7f6", ink: "#1d4ed8" },
    { x: 700, fill: "#f3e6d4", ink: "#b45309" },
    { x: 1220, fill: "#f6dbe2", ink: "#9f1239" },
  ];
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="porcelainWall" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#fffdf9" />
          <stop offset="100%" stopColor="#f3eee6" />
        </linearGradient>
        <linearGradient id="porcelainFloor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#e7e0d6" />
          <stop offset="100%" stopColor="#d9d0c4" />
        </linearGradient>
        <linearGradient id="porcelainSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#e7eef8" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#porcelainWall)" />
      <rect x="620" y="0" width="680" height="150" fill="url(#porcelainSky)" />
      <rect x="700" y="28" width="520" height="8" fill="#ffffff" opacity="0.8" />
      <rect x="0" y="690" width="1920" height="18" fill="#e4ddd2" />
      <rect x="0" y="708" width="1920" height="372" fill="url(#porcelainFloor)" />
      {frames.map((item) => (
        <g key={item.x} transform={`translate(0 ${lift})`}>
          <rect x={item.x + 16} y="246" width="300" height="400" fill="#d5cdc2" opacity="0.35" />
          <rect x={item.x} y="228" width="300" height="400" fill="#fffdf9" stroke="#cfc6ba" strokeWidth="10" />
          <rect x={item.x + 28} y="256" width="244" height="344" fill={item.fill} />
          <path
            d={`M${item.x + 52} 520 C ${item.x + 110} 430, ${item.x + 180} 560, ${item.x + 248} 470`}
            fill="none"
            stroke={item.ink}
            strokeWidth="3"
            opacity="0.55"
          />
        </g>
      ))}
      <rect x="860" y="760" width="200" height="6" fill="#1d4ed8" opacity="0.55" />
      <ellipse cx="960" cy="860" rx="520" ry="28" fill="#ffffff" opacity="0.35" />
    </SceneSvg>
  );
};

const SageCourt: React.FC<{ frame: number }> = ({ frame }) => {
  const cloud = (frame * 0.22) % 220;
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="sageSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#e7f0ea" />
          <stop offset="100%" stopColor="#f7faf4" />
        </linearGradient>
        <linearGradient id="sageFloor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#e4ecdc" />
          <stop offset="100%" stopColor="#d5e0cc" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#sageSky)" />
      <ellipse cx={480 + cloud} cy="150" rx="190" ry="42" fill="#ffffff" opacity="0.82" />
      <ellipse cx={1320 - cloud * 0.45} cy="200" rx="240" ry="48" fill="#ffffff" opacity="0.7" />
      <rect x="120" y="210" width="520" height="430" fill="#fbfdf8" stroke="#c5d2bc" strokeWidth="10" />
      <rect x="150" y="240" width="220" height="370" fill="#d7e7f2" opacity="0.7" />
      <rect x="390" y="240" width="220" height="370" fill="#e7f0d8" opacity="0.8" />
      <rect x="0" y="700" width="1920" height="380" fill="url(#sageFloor)" />
      {[0, 1, 2, 3, 4, 5, 6].map((i) => (
        <line key={i} x1="0" y1={740 + i * 46} x2="1920" y2={740 + i * 46} stroke="#c5d2bc" strokeWidth="1" opacity="0.45" />
      ))}
      <rect x="860" y="500" width="430" height="220" rx="18" fill="#f7faf4" stroke="#b7c7b0" strokeWidth="3" />
      <rect x="900" y="430" width="140" height="84" rx="36" fill="#3f6b4a" opacity="0.28" />
      <rect x="1080" y="404" width="160" height="108" rx="42" fill="#1f4d45" opacity="0.22" />
      <rect x="700" y="640" width="240" height="130" rx="12" fill="#fbfdf8" stroke="#c5d2bc" />
      <circle cx="820" cy="590" r="32" fill="#8a5a32" opacity="0.28" />
      <ellipse cx="820" cy="652" rx="62" ry="14" fill="#3f6b4a" opacity="0.18" />
    </SceneSvg>
  );
};

const LinenGallery: React.FC<{ frame: number }> = ({ frame }) => {
  const sway = Math.sin(frame / 55) * 4;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#f6f1ea" />
      <rect x="0" y="820" width="1920" height="260" fill="#e5d8c8" />
      {[160, 620, 1080, 1500].map((x, i) => (
        <g key={x} transform={`translate(0 ${sway * (i % 2 === 0 ? 1 : -1)})`}>
          <rect x={x} y="180" width="280" height="360" fill="#fffdf9" stroke="#8d735c" strokeWidth="14" />
          <rect x={x + 28} y="208" width="224" height="304" fill={["#d9c2a3", "#c9d7c2", "#e4cfc4", "#d5d0c6"][i]} />
        </g>
      ))}
    </SceneSvg>
  );
};

const MagentaLane: React.FC<{ frame: number }> = ({ frame }) => {
  const drift = Math.sin(frame / 46) * 14;
  return (
    <SceneSvg>
      <defs>
        <linearGradient id="magentaSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#1a0620" />
          <stop offset="100%" stopColor="#3a0d38" />
        </linearGradient>
      </defs>
      <rect width="1920" height="1080" fill="url(#magentaSky)" />
      <circle cx={420 + drift} cy="180" r="70" fill="#f472b6" opacity="0.35" />
      {[80, 360, 680, 1040, 1380, 1680].map((x, i) => (
        <g key={x}>
          <rect x={x} y={280 + (i % 3) * 30} width="180" height={800} fill={i % 2 === 0 ? "#24081f" : "#2e0c28"} />
          <rect x={x + 28} y={340 + (i % 3) * 30} width="36" height="18" fill="#f472b6" opacity="0.55" />
          <rect x={x + 92} y={410 + (i % 3) * 30} width="36" height="18" fill="#67e8f9" opacity="0.4" />
        </g>
      ))}
      <rect x="0" y="900" width="1920" height="180" fill="#160414" />
    </SceneSvg>
  );
};

const LedgerHall: React.FC<{ frame: number }> = ({ frame }) => {
  const pulse = 0.25 + Math.sin(frame / 34) * 0.08;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#050816" />
      <ellipse cx="960" cy="540" rx="520" ry="280" fill="#0b1c3a" />
      {[180, 320, 460].map((r) => (
        <ellipse key={r} cx="960" cy="560" rx={r + 220} ry={r} fill="none" stroke="#38bdf8" strokeWidth="2" opacity="0.22" />
      ))}
      <circle cx="960" cy="540" r="70" fill="#7dd3fc" opacity={pulse} />
      {[240, 520, 1400, 1680].map((x) => (
        <rect key={x} x={x} y="180" width="8" height="720" fill="#1d4ed8" opacity="0.28" />
      ))}
      <rect x="0" y="900" width="1920" height="180" fill="#04060f" />
    </SceneSvg>
  );
};

const GraphiteRoom: React.FC<{ frame: number }> = ({ frame }) => {
  const shift = (frame * 0.3) % 40;
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#121417" />
      <g stroke="#9ca3af" strokeWidth="1" opacity="0.16" transform={`translate(${-shift} 0)`}>
        {Array.from({ length: 16 }, (_, i) => (
          <line key={i} x1={i * 140} y1="0" x2={i * 140} y2="1080" />
        ))}
      </g>
      <rect x="220" y="180" width="640" height="420" fill="#1c1f24" stroke="#6b7280" strokeWidth="2" />
      <rect x="1040" y="260" width="520" height="340" fill="#191c20" stroke="#9ca3af" strokeWidth="2" />
      <rect x="0" y="860" width="1920" height="220" fill="#0c0e10" />
    </SceneSvg>
  );
};

const NeuralLoft: React.FC<{ frame: number }> = ({ frame }) => {
  const glow = 0.3 + Math.sin(frame / 30) * 0.08;
  const nodes = [
    [280, 260],
    [620, 180],
    [980, 300],
    [1360, 200],
    [1640, 340],
    [460, 620],
    [900, 700],
    [1320, 640],
  ];
  return (
    <SceneSvg>
      <rect width="1920" height="1080" fill="#071018" />
      {nodes.map(([x, y], i) =>
        nodes.slice(i + 1, i + 3).map(([x2, y2]) => (
          <line key={`${x}-${x2}`} x1={x} y1={y} x2={x2} y2={y2} stroke="#67e8f9" strokeWidth="1.5" opacity="0.28" />
        )),
      )}
      {nodes.map(([x, y]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="16" fill="#22d3ee" opacity={glow} />
      ))}
      <rect x="0" y="900" width="1920" height="180" fill="#050b10" />
    </SceneSvg>
  );
};

const PORTRAIT_SKY: Record<WorldId, string> = {
  night_city: "#0b1024",
  deep_tide: "#041820",
  dune_dusk: "#2a160e",
  pine_ridge: "#10140f",
  observatory: "#070b18",
  blueprint: "#07140f",
  paper_atelier: "#f3eadb",
  glass_atrium: "#e8eef5",
  morning_terrace: "#f7f1e6",
  linen_gallery: "#f6f1ea",
  gold_hall: "#090806",
  ice_field: "#041018",
  ember_room: "#10080a",
  matcha_court: "#07110c",
  porcelain_hall: "#f7f4ef",
  sage_court: "#f3f6f1",
  magenta_lane: "#1a0620",
  ledger_hall: "#050816",
  graphite_room: "#121417",
  neural_loft: "#071018",
};

const PortraitWorld: React.FC<{ world: WorldId; frame: number }> = ({ world, frame }) => {
  if (world === "ice_field") return <IceField frame={frame} portrait />;
  const sky = PORTRAIT_SKY[world];
  const drift = Math.sin(frame / 48) * 12;
  return (
    <SceneSvg viewBox="0 0 1080 1920">
      <rect width="1080" height="1920" fill={sky} />
      <rect x="0" y="0" width="1080" height="520" fill={sky} />
      {world === "gold_hall" && (
        <g>
          <path d="M40 420 Q 540 180 1040 420" fill="none" stroke="#e4c27a" strokeWidth="3" opacity="0.35" />
          {[90, 280, 470, 660, 850].map((x) => (
            <g key={x}>
              <rect x={x - 16} y="340" width="60" height="14" fill="#e4c27a" opacity="0.7" />
              <rect x={x} y="360" width="28" height="980" fill="#3a2e1e" />
            </g>
          ))}
          <ellipse cx="540" cy="1380" rx="320" ry="36" fill="#e4c27a" opacity="0.38" />
        </g>
      )}
      {world === "ember_room" && (
        <g>
          <rect x="180" y="520" width="720" height="420" fill="#1c1012" stroke="#ff6b4a" strokeWidth="3" />
          <ellipse cx="540" cy="1280" rx="260" ry="40" fill="#ff6b4a" opacity={0.35 + Math.sin(frame / 28) * 0.08} />
        </g>
      )}
      {world === "matcha_court" && (
        <g>
          <circle cx="780" cy="280" r="70" fill="#eef5d8" opacity="0.55" />
          <rect x="620" y="980" width="280" height="220" fill="#163024" />
          <polygon points="590,980 760,820 930,980" fill="#21402c" />
          {[140, 320, 520, 740, 920].map((x) => (
            <g key={x}>
              <rect x={x} y="640" width="18" height="820" fill="#21402c" />
              <ellipse cx={x + 8} cy="630" rx="54" ry="22" fill="#c5dc96" opacity="0.35" />
            </g>
          ))}
        </g>
      )}
      {world === "porcelain_hall" && (
        <g>
          {[70, 400, 730].map((x, i) => (
            <g key={x}>
              <rect x={x} y="520" width="280" height="460" fill="#fffdf9" stroke="#cfc6ba" strokeWidth="10" />
              <rect x={x + 28} y="552" width="224" height="390" fill={["#dbe7f6", "#f3e6d4", "#f6dbe2"][i]} />
            </g>
          ))}
          <rect x="0" y="1460" width="1080" height="460" fill="#e4ddd2" />
        </g>
      )}
      {world === "sage_court" && (
        <g>
          <ellipse cx={280 + drift} cy="260" rx="160" ry="40" fill="#ffffff" opacity="0.8" />
          <rect x="90" y="520" width="520" height="460" fill="#fbfdf8" stroke="#b7c7b0" strokeWidth="10" />
          <rect x="124" y="556" width="210" height="388" fill="#d7e7f2" opacity="0.75" />
          <rect x="356" y="556" width="210" height="388" fill="#e7f0d8" opacity="0.85" />
          <rect x="0" y="1380" width="1080" height="540" fill="#dfe8d8" />
        </g>
      )}
      {world === "night_city" && (
        <g>
          <circle cx="820" cy="260" r="54" fill="#f8fafc" opacity="0.35" />
          {[40, 220, 400, 600, 800].map((x, i) => (
            <g key={x}>
              <rect x={x} y={720 + (i % 2) * 80} width="150" height="1200" fill="#10162c" />
              {[0, 1, 2, 3, 4].map((row) => (
                <rect key={row} x={x + 28} y={780 + (i % 2) * 80 + row * 90} width="28" height="36" fill="#7dd3fc" opacity="0.35" />
              ))}
            </g>
          ))}
          <rect x="0" y="1680" width="1080" height="240" fill="#070b16" />
        </g>
      )}
      {world === "deep_tide" && (
        <g>
          <circle cx="780" cy="280" r="48" fill="#dbeafe" opacity="0.28" />
          <path d={`M0 ${860 + drift} C 280 760, 620 980, 1080 820 L 1080 1920 L 0 1920 Z`} fill="#0b3a48" />
          <path d={`M0 ${1120 + drift} C 300 1020, 680 1240, 1080 1080 L 1080 1920 L 0 1920 Z`} fill="#082f3c" opacity="0.85" />
          <ellipse cx="540" cy="1560" rx="420" ry="28" fill="#67e8f9" opacity="0.18" />
        </g>
      )}
      {world === "dune_dusk" && (
        <g>
          <circle cx="760" cy="320" r="70" fill="#f6c453" opacity="0.8" />
          <path d="M0 1040 C 260 900, 620 1160, 1080 980 L 1080 1920 L 0 1920 Z" fill="#8a4a2a" />
          <path d="M0 1280 C 300 1120, 700 1400, 1080 1220 L 1080 1920 L 0 1920 Z" fill="#6b3a22" />
          <ellipse cx="280" cy="1500" rx="180" ry="26" fill="#f6c453" opacity="0.16" />
        </g>
      )}
      {world === "pine_ridge" && (
        <g>
          <circle cx="200" cy="300" r="46" fill="#fde68a" opacity="0.35" />
          {[40, 220, 420, 640, 860].map((x, i) => (
            <polygon key={x} points={`${x},1360 ${x + 80},${860 + (i % 2) * 70} ${x + 160},1360`} fill="#1c3324" />
          ))}
          <rect x="0" y="1340" width="1080" height="580" fill="#142418" />
        </g>
      )}
      {world === "observatory" && (
        <g>
          <circle cx="540" cy="360" r="70" fill="#dbeafe" opacity="0.4" />
          <rect x="250" y="980" width="580" height="420" fill="#0f172a" stroke="#93c5fd" strokeWidth="6" />
          <path d="M220 980 Q 540 620 860 980" fill="none" stroke="#93c5fd" strokeWidth="10" />
          <rect x="500" y="860" width="80" height="140" fill="#1e293b" />
          <rect x="0" y="1480" width="1080" height="440" fill="#070b18" />
        </g>
      )}
      {world === "blueprint" && (
        <g stroke="#34d399" strokeWidth="2" opacity="0.45">
          {Array.from({ length: 10 }, (_, i) => (
            <line key={`v-${i}`} x1={i * 120} y1="0" x2={i * 120} y2="1920" />
          ))}
          {Array.from({ length: 16 }, (_, i) => (
            <line key={`h-${i}`} x1="0" y1={i * 120} x2="1080" y2={i * 120} />
          ))}
          <rect x="140" y="560" width="800" height="620" fill="none" strokeWidth="4" />
          <rect x="220" y="680" width="280" height="180" fill="none" />
          <circle cx="740" cy="860" r="90" fill="none" />
        </g>
      )}
      {world === "paper_atelier" && (
        <g>
          <rect x="90" y="420" width="420" height="520" fill="#fffaf3" stroke="#cbb79f" strokeWidth="8" />
          <rect x="560" y="520" width="380" height="280" fill="#f6efe4" stroke="#cbb79f" strokeWidth="8" />
          <rect x="160" y="1080" width="760" height="28" fill="#c4a484" />
          <rect x="0" y="1460" width="1080" height="460" fill="#d9c4a8" />
        </g>
      )}
      {world === "glass_atrium" && (
        <g>
          {[60, 300, 540, 780].map((x) => (
            <path key={x} d={`M${x} 1560 V 480 Q ${x + 90} 280 ${x + 180} 480 V 1560`} fill="none" stroke="#94a3b8" strokeWidth="10" />
          ))}
          <rect x="0" y="1540" width="1080" height="380" fill="#dbe4ee" />
        </g>
      )}
      {world === "morning_terrace" && (
        <g>
          <circle cx="240" cy="280" r="70" fill="#f6c453" />
          <rect x="80" y="860" width="520" height="28" fill="#c4a484" />
          <rect x="120" y="888" width="18" height="220" fill="#a88462" />
          <rect x="520" y="888" width="18" height="220" fill="#a88462" />
          <rect x="0" y="1320" width="1080" height="600" fill="#e7d3b0" />
        </g>
      )}
      {world === "linen_gallery" && (
        <g>
          {[70, 390, 710].map((x) => (
            <g key={x}>
              <rect x={x} y="420" width="280" height="420" fill="#fffdf9" stroke="#8d735c" strokeWidth="12" />
              <rect x={x + 36} y="470" width="208" height="280" fill="#efe4d4" />
            </g>
          ))}
          <rect x="0" y="1500" width="1080" height="420" fill="#e7dccb" />
        </g>
      )}
      {world === "magenta_lane" && (
        <g>
          <circle cx="780" cy="280" r="64" fill="#f472b6" opacity="0.4" />
          {[70, 310, 550, 790].map((x, i) => (
            <g key={x}>
              <rect x={x} y={620 + (i % 2) * 70} width="190" height={1300} fill="#4a1544" />
              <rect x={x + 28} y={700 + (i % 2) * 70} width="42" height="22" fill="#f472b6" opacity="0.7" />
              <rect x={x + 108} y={780 + (i % 2) * 70} width="42" height="22" fill="#67e8f9" opacity="0.55" />
            </g>
          ))}
        </g>
      )}
      {world === "ledger_hall" && (
        <g>
          {[160, 420, 680].map((x) => (
            <rect key={x} x={x} y="520" width="220" height="760" fill="#0b1224" stroke="#38bdf8" strokeWidth="3" opacity="0.8" />
          ))}
          <circle cx="540" cy="860" r="80" fill="#7dd3fc" opacity="0.4" />
          <ellipse cx="540" cy="900" rx="360" ry="180" fill="none" stroke="#38bdf8" strokeWidth="3" opacity="0.4" />
          <rect x="0" y="1500" width="1080" height="420" fill="#040814" />
        </g>
      )}
      {world === "graphite_room" && (
        <g>
          <rect x="90" y="420" width="900" height="620" fill="#1c1f24" stroke="#6b7280" strokeWidth="3" />
          <rect x="140" y="480" width="360" height="240" fill="#111827" />
          <rect x="540" y="480" width="390" height="240" fill="#171b22" />
          <rect x="180" y="1120" width="720" height="36" fill="#374151" />
          <rect x="0" y="1480" width="1080" height="440" fill="#0b0d10" />
        </g>
      )}
      {world === "neural_loft" && (
        <g>
          {[
            [220, 480],
            [540, 360],
            [860, 520],
            [340, 820],
            [760, 900],
            [540, 1180],
          ].map(([x, y]) => (
            <circle key={`${x}-${y}`} cx={x} cy={y} r="16" fill="#22d3ee" />
          ))}
          <line x1="220" y1="480" x2="540" y2="360" stroke="#67e8f9" strokeWidth="2" opacity="0.45" />
          <line x1="540" y1="360" x2="860" y2="520" stroke="#67e8f9" strokeWidth="2" opacity="0.45" />
          <line x1="220" y1="480" x2="340" y2="820" stroke="#67e8f9" strokeWidth="2" opacity="0.45" />
          <line x1="860" y1="520" x2="760" y2="900" stroke="#67e8f9" strokeWidth="2" opacity="0.45" />
          <line x1="340" y1="820" x2="540" y2="1180" stroke="#67e8f9" strokeWidth="2" opacity="0.45" />
          <line x1="760" y1="900" x2="540" y2="1180" stroke="#67e8f9" strokeWidth="2" opacity="0.45" />
          <rect x="0" y="1560" width="1080" height="360" fill="#041018" />
        </g>
      )}
      <rect x="0" y="1680" width="1080" height="240" fill="#000000" opacity="0.18" />
    </SceneSvg>
  );
};

export const IllustratedBackdrop: React.FC<{ slideIndex: number }> = ({ slideIndex }) => {
  const { DECK, IS_LIGHT, IS_PORTRAIT, THEME } = useDeck();
  const frame = useCurrentFrame();
  const world = worldForSlide(THEME.id, slideIndex, IS_LIGHT);
  if (DECK.world_plate) {
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <Img
          src={staticFile(DECK.world_plate)}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      </AbsoluteFill>
    );
  }
  if (IS_PORTRAIT) {
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <PortraitWorld world={world} frame={frame} />
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {world === "night_city" && <NightCity frame={frame} />}
      {world === "deep_tide" && <DeepTide frame={frame} />}
      {world === "dune_dusk" && <DuneDusk frame={frame} />}
      {world === "pine_ridge" && <PineRidge frame={frame} />}
      {world === "observatory" && <Observatory frame={frame} />}
      {world === "blueprint" && <Blueprint frame={frame} />}
      {world === "paper_atelier" && <PaperAtelier frame={frame} />}
      {world === "glass_atrium" && <GlassAtrium frame={frame} />}
      {world === "morning_terrace" && <MorningTerrace frame={frame} />}
      {world === "linen_gallery" && <LinenGallery frame={frame} />}
      {world === "gold_hall" && <GoldHall frame={frame} />}
      {world === "ice_field" && <IceField frame={frame} portrait={false} />}
      {world === "ember_room" && <EmberRoom frame={frame} />}
      {world === "matcha_court" && <MatchaCourt frame={frame} />}
      {world === "porcelain_hall" && <PorcelainHall frame={frame} />}
      {world === "sage_court" && <SageCourt frame={frame} />}
      {world === "magenta_lane" && <MagentaLane frame={frame} />}
      {world === "ledger_hall" && <LedgerHall frame={frame} />}
      {world === "graphite_room" && <GraphiteRoom frame={frame} />}
      {world === "neural_loft" && <NeuralLoft frame={frame} />}
    </AbsoluteFill>
  );
};
