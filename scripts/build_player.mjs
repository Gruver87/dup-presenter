// Bundles the console live-preview entry (src/consolePlayer/entry.tsx) into scripts/console_static/.
// Output: player.js (IIFE) + player.css (fonts/styles). Fonts are inlined as data URLs, so no extra files.
// Run: npm run build:player. Generated files are not committed (see .gitignore).
import { build } from "esbuild";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const outDir = resolve(root, "scripts", "console_static");
mkdirSync(outDir, { recursive: true });

await build({
  absWorkingDir: root,
  entryPoints: ["src/consolePlayer/entry.tsx"],
  bundle: true,
  format: "iife",
  target: "es2020",
  jsx: "automatic",
  minify: true,
  sourcemap: false,
  legalComments: "none",
  define: { "process.env.NODE_ENV": '"production"' },
  loader: { ".woff2": "dataurl", ".woff": "dataurl", ".ttf": "dataurl" },
  outfile: resolve(outDir, "player.js"),
  logLevel: "warning",
});

console.log(`[build:player] wrote ${resolve(outDir, "player.js")} and player.css`);
