# Test report

## Automated development checks

Before the live-account test, `uv run python -m unittest discover -s tests -v` passed 11 checks. They covered configuration and secret permissions, schema and frame validation, character determinism, caption escaping and timing, safe packaging, SQLite state, file corruption detection, speech parsing, and actual local FFmpeg encoding, ffprobe inspection and decode. The speech HTTP cache and Colab interrupted-batch tests used mocks during development. Those tests establish behavior under controlled inputs.

## Live and local evidence

- Official Colab CLI 0.8.0 installed and command help verified. Initial read-only usage and session checks reported missing credentials. Following OAuth, both read-only calls succeeded and reported zero compute units and no active sessions. See GPU_BENCHMARK.md for cloud status.
- The Deepgram project query returned HTTP 200. The balance query returned HTTP 403. The account owner confirmed free credits with paid overage disabled. Real Aura and Nova requests generated a 48 kHz mono PCM WAV and 10 aligned words. Verified WAV length was 4.838792 seconds. Request usage estimate was $0.00233 based on the configured rates.
- Local fixture QA produced and decoded a 5.0-second H.264/AAC MP4 from 120 real Blender frames. This was an initial engineering check. The real speech preview is tracked under job a4056a72fffd.

- Live-audio preview fully decoded at 360 × 640, 24 FPS, 117 frames, 4.875 seconds, H.264 and AAC. SHA-256 is `4cba6e0157e4ff194411b9fd7a48d15b7302e77155936149b1dda6d886a2bc76`. Visual inspection confirmed the character, cube, environment and timed caption highlight.

- A new Codex app-server successfully listed the 10 Colab MCP tools after the helper configuration was corrected to a string. Hosted read-only account calls returned HTTP 403 because Google requires a quota project.
- A live Colab Tesla T4 produced and returned a verified Cycles CUDA frame. The worker sampled 16% peak GPU utilization and 745 MiB peak GPU memory. Blender EEVEE exited with code 1 on the first attempt.
- A 24-frame live Cycles CUDA run returned 24 distinct PNG digests, 1.98 seconds per frame on average, and 20% peak sampled GPU utilization. The T4 runtime was released after verification.
- EEVEE retests fixed the Blender engine enum and removed the use of Blender’s background-incompatible Python drawing API. The latest headless attempt did not record NVIDIA utilization, so its output was not accepted as a verified GPU render.

## Combined kit review

A real preview run for job `a4056a72fffd` rendered and validated the entry, middle and exit of both shots at 360 × 640. The six PNGs opened successfully, the shot report matched the render-input checksum, and the ledger retained all 10 words from the live Deepgram transcript. Reviewing the contact sheet showed that the cube clips the right edge on the final frame. Creative acceptance is pending. The existing local FFmpeg/FFprobe encode and decode test passed.

## Complete narrated GPU prototype

Job `a4056a72fffd` completed a real end-to-end run. The existing live Deepgram narration and all 10 timestamps were reused. Cycles CUDA rendered all 117 frames on free Tesla T4 runtimes. Instabox verified 10 batch archives and 117 PNG checksums against the bound package. After a planned 12-frame stop, a new runtime rendered the remaining frames. When the local CLI process later exited, finished archives were recovered over the official CLI before the runtime was released.

FFmpeg encoded and fully decoded the 4.875-second vertical MP4 at 360 × 640 and 24 FPS with H.264 video and AAC audio. The measured audio peak was -1.9 dBFS and the near-static interval detector reported none. Peak sampled GPU utilization was 41%. The final action and caption were inspected in an encoded frame. MP4 SHA-256 is `dfa58c76a0b6be0bae549ab40925cd9458df17c1d5ed1745f42e3ef2db459b89`.

`outputs/a4056a72fffd/stickforge.mp4` and `outputs/a4056a72fffd/stickforge.qa.json` contain the deliverable and QA data.

The complete Full HD rerender, job `7035545dc568`, exported to `outputs/7035545dc568/stickforge.mp4`. It contains 117 distinct verified CUDA frames at 1080 × 1920 and 24 FPS, real cached Deepgram speech, captions and effects. FFmpeg fully decoded its 4.875-second H.264/AAC output. Audio peak was -1.9 dBFS with no detected near-static intervals. The official CLI transferred verified batches during rendering and confirmed that no session was active after release. MP4 SHA-256 is `9a14d8bd5e020d363271ece12a18fc292a1b6c60f92d7bb31dfedcde353a676d`.

## Roman concrete production

All 11 unit tests passed again with `uv run python -m unittest discover -s tests -v`. The authorized Deepgram run generated 21.678 seconds of narration and cleanly aligned all 59 words at the original pace. A second transcription at the slower pace failed the pipeline's timestamp validation. The job retained the original validated timings and scaled them to the locally retimed 29.971-second narration. Estimated combined free-credit usage was $0.01674. Reviewed entry, middle, and exit stills for each of the five shots in the final production timeline.

Three free Tesla T4 runtimes rendered 720 distinct 1080 × 1920 Cycles CUDA frames at 12 samples. All 60 batches passed local checksum verification. Colab reported no active sessions after release. The 30.000-second H.264/AAC MP4 fully decoded at 24 FPS with an audio peak of -1.3 dBFS. Inspected a captioned frame from each of the five encoded shots. The motion check flagged three intervals of at most 0.292 seconds near shot boundaries. Every decoded frame in those intervals had a distinct frame hash.

Video and QA report are in `outputs/0da84d38ddfa/`. MP4 SHA-256 is `b3cf03d0951a9f497f12a528e6c01ca32332fe06bd0b5667ae3d95616200f10d`.

## Local script dashboard

All 11 existing unit tests passed after adding the storyboard picture input to FFmpeg assembly. Chromium verified desktop and mobile layouts, voice selection, the per-render credit control, and MP4 playback. The signed-in Codex CLI generated a 60-second script from a topic entered in the browser. Blender and FFmpeg rendered and fully decoded the 45-second ice and 60-second shadow storyboards at 360 × 640 and 24 FPS. The 60-second script was generated by Codex and rendered through the browser controls, then played and seeked in Chromium. The narrated timing path used cached Deepgram speech during verification. Dashboard checks made no fresh Deepgram requests.

## Arcas voice and natural pacing

Deepgram Arcas read the original Roman concrete script in 20.433 seconds at natural speed. All 59 words aligned without differences or low-confidence flags. Estimated speech usage was $0.01273. The revised cut reused the production frames, resampled each shot around the new narration timings, and regenerated captions and effects. The 20.458-second, 491-frame Full HD MP4 fully decoded. Its audio peak was -1.5 dBFS. Files are in `outputs/0da84d38ddfa-arcas/`. All 11 unit tests passed after the dashboard added its natural-speed default.

## Pacific Ocean short

The original six-scene animation exported and fully decoded at 540 × 960 and 24 FPS. The 50.542-second MP4 contains 1,213 frames, natural-speed Arcas narration, captions, and effects. Two recognized words were corrected against the script while retaining their original timing. Estimated speech usage was $0.03096 in approved Deepgram free credits. Sampled a captioned frame from every scene. The final motion check detected no near-static intervals. All 11 unit tests passed.
