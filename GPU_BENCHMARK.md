# Blender GPU benchmark

Live status as of 2026-11-26. The official Colab CLI installed successfully, but its read-only `usage` and `sessions` calls reported missing Google Application Default Credentials. No GPU runtime was provisioned. EEVEE headless graphics, Cycles CUDA and OptiX, actual accelerator utilization, hardware limits, remote transfer speeds and runtime termination are pending live verification.

The pinned Blender 4.5.17 LTS did produce 120 local Cycles CPU frames at 360 × 640 using two render threads and two samples. This was the visual smoke test. The first-frame benchmark input is available under `jobs/e790b92f27d7/render.zip`.

After authorization and the configured limit review, use the following separate runs. Try EEVEE first. If it fails, test Cycles CUDA, then optionally compare OptiX. For the verified route, repeat at 24 frames within the approved limit.

```sh
uv run python studio.py gpu-test --engine eevee --frames 1 --authorize
uv run python studio.py gpu-test --engine cycles --backend CUDA --frames 1 --authorize
```

The worker records `nvidia-smi` hardware and driver details, selected graphics or compute backend, interval GPU utilization and memory samples, output digests and sizes, and batch elapsed time. Local session logs and downloaded frames support visual and performance review. Select the production renderer after inspecting those artifacts.
