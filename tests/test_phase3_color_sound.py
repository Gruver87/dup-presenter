"""Unit and integration tests for Phase 3: 2-Stage Color Pipeline (3D .cube LUT) & 4-Stem Sound Post."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import color_pipeline  # noqa: E402
import media_qa  # noqa: E402
import music_director  # noqa: E402
from broadcast_encode import _find_encoder_ffmpeg  # noqa: E402


def _encode_solid_mp4(bgr_color: tuple[int, int, int], out_path: Path, n_frames: int = 16) -> Path:
    """Create a short synthetic 640x360 MP4 with textured midtones/highlights around ``bgr_color``."""
    ffmpeg = _find_encoder_ffmpeg()
    w, h = 640, 360
    fr = np.full((h, w, 3), bgr_color, dtype=np.uint8)
    # Add a neutral white highlight box & dark shadow box so luma p5/p50/p95 are non-degenerate
    cv2.rectangle(fr, (40, 40), (160, 140), (20, 22, 24), -1)
    cv2.rectangle(fr, (460, 200), (600, 320), (225, 225, 225), -1)
    cmd = [
        str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", "16",
        "-i", "-",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        assert proc.stdin is not None
        for _ in range(n_frames):
            proc.stdin.write(fr.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        rc = proc.wait(timeout=30)
    if rc != 0:
        raise RuntimeError(f"ffmpeg encode failed ({rc}): {err}")
    return out_path


def _write_mono_wav(path: Path, samples: np.ndarray, sr: int = 48000) -> Path:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


class TestPhase3ColorPipeline(unittest.TestCase):
    """Verify 3D .cube LUT generation, Stage-1 shot matching, and real FFmpeg BT.709 grading."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp_dir = Path(cls._tmp.name)
        cls.luts_dir = cls.tmp_dir / "luts"
        cls.cache_dir = cls.tmp_dir / "color_cache"
        # Two mismatched shots: dark-warm vs bright-cool
        cls.mp4_dark_warm = _encode_solid_mp4((32, 42, 72), cls.tmp_dir / "dark_warm.mp4")
        cls.mp4_bright_cool = _encode_solid_mp4((155, 130, 95), cls.tmp_dir / "bright_cool.mp4")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_builtin_cube_luts_generate_with_valid_adobe_format(self) -> None:
        luts = color_pipeline.ensure_builtin_luts(self.luts_dir)
        self.assertEqual(set(luts.keys()), set(color_pipeline.BUILTIN_LUTS))
        for name, p in luts.items():
            self.assertTrue(p.is_file(), name)
            lines = p.read_text(encoding="utf-8").splitlines()
            self.assertTrue(any(l.startswith("LUT_3D_SIZE 17") for l in lines))
            # 17^3 = 4913 RGB entries + 4 header lines
            self.assertEqual(len(lines), 4 + 17 ** 3)

    def test_two_stage_color_grade_reduces_shot_luma_gap_and_tags_bt709(self) -> None:
        luts = color_pipeline.ensure_builtin_luts(self.luts_dir)
        lut_path = luts["dup_obsidian_cyan"]
        out_a = self.tmp_dir / "graded_a.mp4"
        out_b = self.tmp_dir / "graded_b.mp4"

        rep_a = color_pipeline.grade_video_file(
            self.mp4_dark_warm, out_a, lut=lut_path, auto_match=True, grain_strength=2,
            preset="ultrafast", use_cache=False, cache_dir=self.cache_dir,
        )
        rep_b = color_pipeline.grade_video_file(
            self.mp4_bright_cool, out_b, lut=lut_path, auto_match=True, grain_strength=2,
            preset="ultrafast", use_cache=False, cache_dir=self.cache_dir,
        )

        # Stage-1 shot match must shrink the median luma gap between dark and bright shots
        before_gap = abs(rep_b["before"]["luma_p50"] - rep_a["before"]["luma_p50"])
        after_gap = abs(rep_b["after"]["luma_p50"] - rep_a["after"]["luma_p50"])
        self.assertLess(after_gap, before_gap, f"Expected gap reduction: before={before_gap}, after={after_gap}")

        # Verify BT.709 color metadata on output via ffprobe
        streams = media_qa._probe_streams(out_a)["streams"]
        v0 = next(s for s in streams if s.get("codec_type") == "video")
        self.assertEqual(v0.get("pix_fmt"), "yuv420p")
        self.assertEqual(v0.get("color_primaries"), "bt709")
        self.assertEqual(v0.get("color_transfer"), "bt709")
        self.assertEqual(v0.get("color_space"), "bt709")

    def test_unknown_lut_fails_closed(self) -> None:
        with self.assertRaises(color_pipeline.ColorPipelineError):
            color_pipeline.resolve_lut_path("nonexistent_lut_xyz")


class TestPhase3FourStemSoundAndMixQC(unittest.TestCase):
    """Verify 1–4 kHz spectral carve, 4-stem cinema mix, and click/hiss/jump QC."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp_dir = Path(cls._tmp.name)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_spectral_carve_attenuates_2khz_presence_while_preserving_120hz_bass(self) -> None:
        sr = 48000
        dur = 4.0
        t = np.arange(int(sr * dur), dtype=np.float64) / float(sr)
        # Synthetic music: strong 120 Hz bass + strong 2000 Hz vocal-clashing mid + 7500 Hz air
        sig = (
            0.35 * np.sin(2.0 * np.pi * 120.0 * t)
            + 0.35 * np.sin(2.0 * np.pi * 2000.0 * t)
            + 0.20 * np.sin(2.0 * np.pi * 7500.0 * t)
        ).astype(np.float32)
        stereo = np.column_stack([sig, sig])

        carved = music_director.spectral_carve_music(
            stereo,
            speech_windows=[(1.0, 3.0)],
            sr=sr,
            carve_db=-9.0,
        )

        # Measure FFT band energy inside the speech window [1.3s..2.7s]
        s0, s1 = int(1.3 * sr), int(2.7 * sr)
        freqs = np.fft.rfftfreq(s1 - s0, d=1.0 / sr)
        orig_fft = np.abs(np.fft.rfft(stereo[s0:s1, 0]))
        carv_fft = np.abs(np.fft.rfft(carved[s0:s1, 0]))

        def _band_ratio(f_lo: float, f_hi: float) -> float:
            m = (freqs >= f_lo) & (freqs <= f_hi)
            return float(np.sum(carv_fft[m]) / (np.sum(orig_fft[m]) + 1e-12))

        bass_ratio = _band_ratio(90.0, 160.0)
        mid_ratio = _band_ratio(1800.0, 2200.0)
        air_ratio = _band_ratio(7000.0, 8000.0)

        # Bass (<1 kHz) and Air (>4 kHz) stay ~100%; 2 kHz presence drops sharply (~0.35 for -9 dB)
        self.assertGreater(bass_ratio, 0.92, f"Bass was over-attenuated: {bass_ratio}")
        self.assertGreater(air_ratio, 0.92, f"Air was over-attenuated: {air_ratio}")
        self.assertLess(mid_ratio, 0.48, f"2 kHz presence was not carved enough: {mid_ratio}")

    def test_four_stem_cinema_mix_writes_clean_peak_guarded_wav(self) -> None:
        sr = 48000
        dur = 4.0
        t = np.arange(int(sr * dur), dtype=np.float64) / float(sr)
        voice = (0.35 * np.sin(2.0 * np.pi * 240.0 * t) * ((t >= 0.5) & (t <= 3.2))).astype(np.float32)
        music = (0.30 * np.sin(2.0 * np.pi * 110.0 * t) + 0.25 * np.sin(2.0 * np.pi * 2200.0 * t)).astype(np.float32)
        ambience = (0.12 * np.sin(2.0 * np.pi * 75.0 * t)).astype(np.float32)
        foley_hit = (0.50 * np.sin(2.0 * np.pi * 320.0 * np.arange(sr // 4) / sr) * np.exp(-np.arange(sr // 4) / (0.04 * sr))).astype(np.float32)

        dest = self.tmp_dir / "four_stem_master.wav"
        res = music_director.mix_four_stem_cinema(
            duration_sec=dur,
            voice=voice,
            music=music,
            ambience=ambience,
            foley_cues=[{"samples": foley_hit, "at_sec": 1.5, "gain_db": -4.0}],
            speech_windows=[(0.5, 3.2)],
            sr=sr,
            dest_wav=dest,
        )
        self.assertTrue(dest.is_file())
        self.assertLessEqual(res["peak"], music_director.PEAK_CEILING + 1e-4)
        self.assertEqual(res["foley_placed"], 1)
        self.assertGreater(res["stem_rms_db"]["ambience"], -60.0)
        self.assertGreater(res["stem_rms_db"]["foley"], -60.0)

        qc = media_qa.measure_audio_mix_defects(dest)
        self.assertTrue(qc["ok"], qc)
        self.assertEqual(qc["click_count"], 0)
        self.assertEqual(qc["hiss_window_count"], 0)

    def test_audio_mix_defect_qc_catches_clicks_hiss_and_voice_jumps(self) -> None:
        sr = 48000
        dur = 4.0
        t = np.arange(int(sr * dur), dtype=np.float64) / float(sr)

        # 1. Click defect: clean low sine + sudden 1-sample full-scale click impulse
        clicky = (0.12 * np.sin(2.0 * np.pi * 300.0 * t)).astype(np.float32)
        clicky[int(1.5 * sr)] = 0.95
        clicky[int(1.5 * sr) + 1] = -0.95
        p_click = _write_mono_wav(self.tmp_dir / "clicky.wav", clicky, sr)
        qc_click = media_qa.measure_audio_mix_defects(p_click)
        self.assertFalse(qc_click["ok"])
        self.assertGreaterEqual(qc_click["click_count"], 1)

        # 2. Hiss defect: high-passed (>8 kHz) noise floor during quiet span
        rng = np.random.default_rng(123)
        raw_n = rng.standard_normal(t.size)
        from scipy.signal import butter, sosfiltfilt
        sos_hi = butter(4, 8000.0, btype="highpass", fs=sr, output="sos")
        hiss = (sosfiltfilt(sos_hi, raw_n) * 0.04).astype(np.float32)
        p_hiss = _write_mono_wav(self.tmp_dir / "hissy.wav", hiss, sr)
        qc_hiss = media_qa.measure_audio_mix_defects(p_hiss)
        self.assertFalse(qc_hiss["ok"])
        self.assertGreaterEqual(qc_hiss["hiss_window_count"], 1)

        # 3. Voice jump defect: quiet narrator (-26 dBFS) jumps abruptly to loud narrator (-6 dBFS)
        jumpy = np.zeros_like(t, dtype=np.float32)
        jumpy[: 2 * sr] = (0.06 * np.sin(2.0 * np.pi * 220.0 * t[: 2 * sr])).astype(np.float32)
        jumpy[2 * sr :] = (0.55 * np.sin(2.0 * np.pi * 220.0 * t[2 * sr :])).astype(np.float32)
        p_jump = _write_mono_wav(self.tmp_dir / "jumpy.wav", jumpy, sr)
        qc_jump = media_qa.measure_audio_mix_defects(p_jump)
        self.assertFalse(qc_jump["ok"])
        self.assertGreater(qc_jump["max_voice_jump_db"], 9.0)


if __name__ == "__main__":
    unittest.main()
