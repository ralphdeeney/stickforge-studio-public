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
