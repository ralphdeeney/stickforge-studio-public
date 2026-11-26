# StickForge development

Build a reusable CLI-first studio for original 2.5D vertical animation. Keep creative direction and fact-checking in Codex. Keep speech, timing, assets, rendering and assembly reproducible from structured artifacts.

Use the current Instabox, Python, SQLite, Deepgram Aura and Nova, SVG characters, Three.js camera planning, pinned Blender and FFmpeg. Use the official Colab CLI for deterministic remote work and hosted MCP for optional diagnostics. Keep a manually initiated notebook available where required by Colab account terms.

Use bounded resources. Default to one production command at a time and two local media threads. Use local CPU for low-resolution previews. Require account eligibility and approved time and compute-unit limits for GPU work. Require an approved speech budget for fresh requests. Require approval before publication. Keep other services untouched. Avoid additional servers, Docker, n8n, ElevenLabs, Kokoro, local Whisper, Google Drive dependencies, Redis and Postgres.

Keep secret files permissioned to 600. Keep credentials, original archives, local toolchains and generated media out of Git. Preserve any original kit archive verbatim. Audit its licensing, source, assets and dependencies before running or reusing anything from it.

Run `uv run python -m unittest discover -s tests -v` and document actual results in TEST_REPORT.md. Use checkout-safe, idempotent operations and persist validated frames before checkpointing. See PROGRESS.md for work remaining and SETUP_REPORT.md for reproduction and account setup.

The production pipeline is verified when a reviewed script flows through live Deepgram speech and word timing, GPU scene rendering on an authorized Colab runtime, artifact transfer and a decoded vertical MP4. Track local and mocked evidence separately from live evidence.

## Directing and preview review

Use the compatible practices in KIT_AUDIT.md. Describe a visible action and a motivated camera move for every narrated shot. Compose for portrait. Maintain readable character and prop silhouettes, foreground and background depth, clear transitions, and sound cues tied to visible events. Keep cast designs, motion and sets original.

Generate the shot review and contact sheet through `studio.py preview`. Inspect the entry, middle and exit stills for each shot. Use the actual narrated MP4 to check action timing, transitions, caption legibility and the audio mix when a motion preview is available. Record what was inspected before deciding creative acceptance.
