# StickForge progress

## 1. Instabox and project initialization

Created the Git project at /data/projects/stickforge. Installed Python dependencies with `uv sync`, the pinned Three.js dependency with `npm ci`, and FFmpeg 7.1.5 from Debian. Verified the pinned Blender 4.5.17 LTS release checksum and installed it project-locally. [Setup report](SETUP_REPORT.md)

The StickStyle archive is awaiting a manual download from the author's site. [Kit audit](KIT_AUDIT.md)

## 2–3. Colab and benchmark

Installed official Colab CLI 0.8.0, verified command syntax and implemented the named-session adapter. Configured the hosted Colab MCP endpoint with a bearer token environment variable. Prepared the notebook and local GPU test package. Initial account checks reached the CLI and reported missing Google credentials. Completed Google OAuth through the headless browser-code flow. Read-only Colab sessions and usage both succeeded. The account reports zero available compute units and no active runtime. [GPU benchmark](GPU_BENCHMARK.md)

## 4. API speech

Deepgram accepted the supplied key for the read-only project API. The balance endpoint returned HTTP 403 for the supplied key. The account owner confirmed that the project has free credits and paid overage is disabled. The five-second test used a job-specific estimated limit of $0.003. Aura 2 and Nova 3 completed one request each, with estimated usage of $0.00233 combined. The resulting WAV is 4.838792 seconds long with 48 kHz mono PCM. All 10 words aligned. One word, “cube,” was flagged at 0.790 confidence. The test narration and timestamps are under jobs/a4056a72fffd.

## 5–8. Scene, rendering, and video

Implemented script and timeline validation, transcript-derived scene boundaries, Three.js camera validation, deterministic SVG character poses, Blender workshop geometry and reusable renderer code, checkpointed packaging, ASS word highlights, effects and MP4 validation. The first local pass checked Blender and FFmpeg using development fixture timings. The production CLI now requires live Deepgram speech for motion previews. Job a4056a72fffd produced and fully decoded outputs/a4056a72fffd/preview.mp4, a 4.875-second 360 × 640 preview with 117 real Blender Cycles CPU frames, real narration, captions and sound effects.

Current art scope is one reusable cast member and workshop geometry with alternate palettes. Broader procedural scenes, configurable cast, the StickStyle rules, live GPU utilization, GPU artifact retrieval, the 30-second production and optional publishing still require work and verification. Dashboard and publishing depend on the CLI production pipeline and applicable approvals.
