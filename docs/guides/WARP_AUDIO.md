# Transcript `warp_audio`

Retime narration audio to match transcript / caption windows with **ffmpeg `atempo`** (and chained atempo when outside a single filter’s range).

## What it is

- Deterministic speed change of an existing WAV/media stem.  
- Used when word timings and audio length disagree after edit.

## What it is not

- Not pitch-preserving magic unless you explicitly combine filters that claim that.  
- Not a substitute for regenerating TTS when the script changed materially.  
- Not a Media QA bypass — still run `run_media_qa` on the final MP4.

## Related

- Karaoke / caption pipeline in root README  
- [TROUBLESHOOTING.md](../TROUBLESHOOTING.md)
