# StickForge progress

## 1. Instabox and project initialization

Created the Git project at /data/projects/stickforge. Installed Python dependencies with `uv sync`, the pinned Three.js dependency with `npm ci`, and FFmpeg 7.1.5 from Debian. Verified the pinned Blender 4.5.17 LTS release checksum and installed it project-locally. [Setup report](SETUP_REPORT.md)

Received, preserved and validated the StickStyle ZIP. Reviewed it with the pinned Stickman Video Director source. [Kit audit](KIT_AUDIT.md)

## 2–3. Colab and benchmark

Installed official Colab CLI 0.8.0, verified command syntax and completed Google OAuth through the headless browser-code flow. The CLI provisioned a standard T4 at zero compute-unit balance. Cycles CUDA one-frame and 24-frame GPU tests rendered, transferred and verified on Instabox. Both benchmark runtimes were released after validation. Configured hosted MCP using a command-string ADC helper and verified the ten-tool catalog through a fresh Codex app-server. Google requires a quota project for MCP account calls, and the user chose to keep MCP optional. [GPU benchmark](GPU_BENCHMARK.md)

## 4. API speech

Deepgram accepted the supplied key for the read-only project API. The balance endpoint returned HTTP 403 for the supplied key. The account owner confirmed that the project has free credits and paid overage is disabled. The five-second test used a job-specific estimated limit of $0.003. Aura 2 and Nova 3 completed one request each, with estimated usage of $0.00233 combined. The resulting WAV is 4.838792 seconds long with 48 kHz mono PCM. All 10 words aligned. One word, “cube,” was flagged at 0.790 confidence. The test narration and timestamps are under jobs/a4056a72fffd.

## 5–8. Scene, rendering, and video

Implemented script and timeline validation, transcript-derived scene boundaries, Three.js camera validation, deterministic SVG character poses, Blender workshop geometry and reusable renderer code, checkpointed packaging, ASS word highlights, effects and MP4 validation. The first local pass checked Blender and FFmpeg using development fixture timings. The production CLI now requires live Deepgram speech for motion previews. Job a4056a72fffd produced and fully decoded outputs/a4056a72fffd/preview.mp4, a 4.875-second 360 × 640 preview with 117 real Blender Cycles CPU frames, real narration, captions and sound effects.

Current art scope is one reusable cast member and workshop geometry with alternate palettes. Live GPU utilization and artifact retrieval are verified at benchmark size. The first compatible direction and shot-review features from both kits are integrated. Broader procedural scenes, configurable cast, a complete narrated GPU production and optional publishing still require work and verification. Dashboard and publishing depend on the CLI production pipeline and applicable approvals.
