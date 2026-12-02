#!/usr/bin/env node
/**
 * Unified Remotion 4 runner for DUP Presenter (single bundle + single browser session + inputProps).
 *
 * Usage:
 *   node scripts/remotion_runner.mjs --job <path-to-job.json>
 *
 * Job schema:
 *   {
 *     "mode": "stills" | "render",
 *     "compositionId": "DupPresenter",
 *     "propsFile": "/abs/path/to/deck_resolved.json", // wrapped as { deck } unless rawProps=true
 *     "rawProps": false,
 *     "stills": [{ "frame": 30, "output": "/abs/path/s1.png" }],   // mode="stills"
 *     "output": "/abs/path/out.mp4",                              // mode="render"
 *     "crf": 20,
 *     "scale": 1.0,
 *     "broadcastProfile": true,
 *     "hardwareAcceleration": "disable",
 *     "thumb": { "frame": 45, "output": "/abs/path/thumb.png" }   // optional, mode="render"
 *   }
 */

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderMedia, renderStill, selectComposition } from "@remotion/renderer";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, "..");

function parseArgs(argv) {
  let jobPath = "";
  for (let i = 2; i < argv.length; i += 1) {
    if (argv[i] === "--job" && i + 1 < argv.length) {
      jobPath = argv[i + 1];
      i += 1;
    }
  }
  if (!jobPath) {
    throw new Error("Missing required --job <path.json>");
  }
  return path.resolve(jobPath);
}

function buildInputProps(job) {
  if (!job.propsFile) {
    return {};
  }
  const absProps = path.resolve(job.propsFile);
  const parsed = JSON.parse(fs.readFileSync(absProps, "utf8"));
  return job.rawProps ? parsed : { deck: parsed };
}

function resolveGlRenderer(job) {
  const envGl = (process.env.DUP_REMOTION_GL || "").trim();
  if (envGl) {
    return envGl;
  }
  return job.gl || "angle";
}

const BUNDLE_DIR_PREFIX = "remotion-webpack-bundle-";

/**
 * Remove the per-run bundle directory. `bundle()` copies the whole `public/` tree into it
 * (several GB with narration, music and 3D assets), and Remotion does not delete it.
 * Only a `remotion-webpack-bundle-*` directory directly inside the OS temp dir is removed.
 */
function removeBundleDir(serveUrl) {
  let resolved;
  let tmpRoot;
  try {
    resolved = fs.realpathSync(path.resolve(serveUrl));
    tmpRoot = fs.realpathSync(os.tmpdir());
  } catch (err) {
    console.error(`[remotion] WARNING: bundle dir not removed (${String(err)}): ${serveUrl}`);
    return;
  }
  const rel = path.relative(tmpRoot, resolved);
  if (!rel || rel.includes(path.sep) || rel.startsWith("..") || !rel.startsWith(BUNDLE_DIR_PREFIX)) {
    console.error(`[remotion] WARNING: bundle dir outside ${tmpRoot}, not removed: ${resolved}`);
    return;
  }
  try {
    fs.rmSync(resolved, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  } catch (err) {
    console.error(`[remotion] WARNING: failed to remove bundle dir ${resolved}: ${String(err)}`);
  }
}

function makeBroadcastFfmpegOverride(h264Level = "4.1") {
  const level = String(h264Level || "4.1");
  return ({ type, args }) => {
    if (type !== "stitcher") {
      return args;
    }
    // Inject H.264 High@level when libx264 encodes (not -c:v copy). 4.1 = 1080p; 5.1 = UHD.
    const cvIdx = args.indexOf("-c:v");
    const encoder = cvIdx >= 0 && cvIdx + 1 < args.length ? args[cvIdx + 1] : "";
    if (encoder !== "libx264") {
      return args;
    }
    const out = [...args];
    const outFile = out.pop();
    if (!out.includes("-profile:v")) {
      out.push("-profile:v", "high");
    }
    const levelIdx = out.indexOf("-level:v");
    if (levelIdx >= 0 && levelIdx + 1 < out.length) {
      out[levelIdx + 1] = level;
    } else {
      out.push("-level:v", level);
    }
    if (!out.includes("-movflags")) {
      out.push("-movflags", "+faststart");
    }
    out.push(outFile);
    return out;
  };
}

async function main() {
  const jobPath = parseArgs(process.argv);
  const job = JSON.parse(fs.readFileSync(jobPath, "utf8"));
  const mode = job.mode;
  if (mode !== "stills" && mode !== "render") {
    throw new Error(`Unsupported runner mode: ${String(mode)}`);
  }

  const compositionId = job.compositionId || "DupPresenter";
  const inputProps = buildInputProps(job);
  const gl = resolveGlRenderer(job);
  const chromiumOptions = { gl };

  const t0 = Date.now();
  const serveUrl = await bundle({
    entryPoint: path.join(ROOT, "src", "index.ts"),
    rspack: true,
    // Shared webpack/rspack cache under node_modules/.cache races when two renders bundle at once
    // ("State lock mismatch ... race condition", 0xC0000409). The render farm sets DUP_REMOTION_CACHE=0
    // for every job, trading bundle time for correctness under concurrency.
    enableCaching: process.env.DUP_REMOTION_CACHE !== "0",
  });
  console.log(`[remotion] bundled in ${((Date.now() - t0) / 1000).toFixed(2)}s (rspack, gl=${gl})`);

  let browser = null;
  try {
    browser = await openBrowser("chrome-headless-shell", {
      chromiumOptions,
    });

    const composition = await selectComposition({
      serveUrl,
      id: compositionId,
      inputProps,
      puppeteerInstance: browser,
      chromiumOptions,
    });

    if (mode === "stills") {
      const stills = Array.isArray(job.stills) ? job.stills : [];
      if (stills.length === 0) {
        throw new Error("mode='stills' requires a non-empty stills array");
      }
      const stillScale = typeof job.scale === "number" && job.scale > 0 ? job.scale : 1;
      for (const item of stills) {
        const outPath = path.resolve(item.output);
        fs.mkdirSync(path.dirname(outPath), { recursive: true });
        const frame = Math.max(0, Math.min(composition.durationInFrames - 1, Math.round(Number(item.frame) || 0)));
        await renderStill({
          composition,
          serveUrl,
          output: outPath,
          frame,
          inputProps,
          puppeteerInstance: browser,
          chromiumOptions,
          imageFormat: "png",
          scale: stillScale,
          overwrite: true,
          licenseKey: "free-license",
        });
        console.log(`[remotion:still] frame=${frame} scale=${stillScale} -> ${path.basename(outPath)}`);
      }
      return;
    }

    const outMp4 = path.resolve(job.output);
    fs.mkdirSync(path.dirname(outMp4), { recursive: true });
    const broadcastProfile = job.broadcastProfile !== false;
    const hwaccel = job.hardwareAcceleration || "disable";
    const scale = typeof job.scale === "number" && job.scale > 0 ? job.scale : 1;
    const crf = typeof job.crf === "number" ? job.crf : 16;
    const imageFormat = job.imageFormat === "jpeg" ? "jpeg" : "png";
    const x264Preset = typeof job.x264Preset === "string" && job.x264Preset ? job.x264Preset : "slow";
    const envConc = Number.parseInt((process.env.DUP_REMOTION_CONCURRENCY || "").trim(), 10);
    const concurrency = Number.isFinite(envConc) && envConc > 0
      ? envConc
      : (typeof job.concurrency === "number" && job.concurrency > 0 ? Math.floor(job.concurrency) : undefined);

    let lastPct = -10;
    const renderOpts = {
      composition,
      serveUrl,
      codec: "h264",
      outputLocation: outMp4,
      inputProps,
      puppeteerInstance: browser,
      chromiumOptions,
      imageFormat,
      audioCodec: "aac",
      audioBitrate: "320K",
      scale,
      overwrite: true,
      hardwareAcceleration: hwaccel,
      timeoutInMilliseconds: 120000,
      licenseKey: "free-license",
      ...(concurrency ? { concurrency } : {}),
      onProgress: ({ progress }) => {
        const pct = Math.floor(progress * 100);
        if (pct >= lastPct + 10 || pct === 100) {
          lastPct = pct;
          console.log(`[remotion:render] ${pct}%`);
        }
      },
    };

    if (broadcastProfile) {
      renderOpts.pixelFormat = "yuv420p";
      renderOpts.colorSpace = "bt709";
      renderOpts.crf = crf;
      renderOpts.x264Preset = x264Preset;
      renderOpts.gopSize = 60;
      renderOpts.encodingMaxRate = "14M";
      renderOpts.encodingBufferSize = "28M";
      const h264Level = (typeof job.h264Level === "string" && job.h264Level) ? job.h264Level : "4.1";
      renderOpts.ffmpegOverride = makeBroadcastFfmpegOverride(h264Level);
    } else {
      renderOpts.crf = crf;
      // Intermediate (high quality): near-lossless full-chroma stream for the single final encode.
      // Only applied when the job says so, so the standard master chain is unchanged.
      if (job.intermediate === true) {
        renderOpts.x264Preset = x264Preset;
        if (typeof job.pixelFormat === "string" && job.pixelFormat) {
          renderOpts.pixelFormat = job.pixelFormat;
        }
      }
    }

    const tRender = Date.now();
    await renderMedia(renderOpts);
    console.log(`[remotion:render] done in ${((Date.now() - tRender) / 1000).toFixed(1)}s -> ${outMp4}`);

    if (job.thumb && job.thumb.output) {
      const thumbPath = path.resolve(job.thumb.output);
      fs.mkdirSync(path.dirname(thumbPath), { recursive: true });
      const thumbFrame = Math.max(
        0,
        Math.min(composition.durationInFrames - 1, Math.round(Number(job.thumb.frame) || 0)),
      );
      await renderStill({
        composition,
        serveUrl,
        output: thumbPath,
        frame: thumbFrame,
        inputProps,
        puppeteerInstance: browser,
        chromiumOptions,
        imageFormat: "png",
        overwrite: true,
        licenseKey: "free-license",
      });
      console.log(`[remotion:thumb] frame=${thumbFrame} -> ${path.basename(thumbPath)}`);
    }
  } finally {
    try {
      if (browser) {
        await browser.close({ silent: true });
      }
    } finally {
      removeBundleDir(serveUrl);
    }
  }
}

main().catch((err) => {
  console.error(`[remotion_runner] FATAL: ${err && err.stack ? err.stack : String(err)}`);
  process.exit(1);
});

