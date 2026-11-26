# StickForge

StickForge builds vertical 2.5D shorts from reviewed scripts. The five-second workshop preview uses Blender geometry, Three.js camera paths, SVG character poses, timed captions and synthesized effects.

```sh
uv sync --locked
npm ci --ignore-scripts
uv run python studio.py doctor
```

Use `preview-video --job JOB_ID` for a CPU motion preview of a short job with live Deepgram narration. The preview renders at 360 × 640 by default and writes a validated MP4 and QA report without allocating a Colab runtime.

## Run a reviewed production

Prepare the speech and Colab account configuration in [SETUP_REPORT.md](SETUP_REPORT.md). Ask Codex to author a script using [the script schema](schemas/script.json), including sources for factual claims and visual instructions for every scene. [The workshop script](examples/smoke.json) is an original fiction example.

```sh
job=$(uv run python studio.py create --topic 'Milo and the floating cube' --duration 5)
uv run python studio.py research --job "$job" --file examples/smoke.json
uv run python studio.py script --job "$job" --file examples/smoke.json
uv run python studio.py voice --job "$job" --dry-run
uv run python studio.py approve --job "$job" --stage script
uv run python studio.py approve --job "$job" --stage voice
uv run python studio.py voice --job "$job"
uv run python studio.py storyboard --job "$job"
uv run python studio.py preview --job "$job"
uv run python studio.py preview-video --job "$job"
uv run python studio.py status --job "$job"
```

Review the script before approving it. Review the alignment report, character design sheet and contact sheet. The preview also writes `shot-review.json` with entry, middle and exit stills, visual intent, camera, real word timings and sound cues. Use `storyboard --production` for 1080 × 1920. The preview stills will remain at the configured preview resolution.

```sh
uv run python studio.py approve --job "$job" --stage character
uv run python studio.py approve --job "$job" --stage storyboard
uv run python studio.py approve --job "$job" --stage render
uv run python studio.py render --job "$job" --engine cycles --backend CUDA
uv run python studio.py export --job "$job"
uv run python studio.py validate --job "$job"
```

Choose a renderer after validating it with the GPU benchmark. Use `resume --job "$job"` to retry rendering from verified checkpoints with the previous renderer settings. Use `produce` to run the applicable stages with prior approvals. Optional music can be supplied at export if its usage rights are documented.

[Architecture](ARCHITECTURE.md) · [Progress](PROGRESS.md) · [Test report](TEST_REPORT.md) · [GPU benchmark](GPU_BENCHMARK.md) · [Kit audit](KIT_AUDIT.md)
