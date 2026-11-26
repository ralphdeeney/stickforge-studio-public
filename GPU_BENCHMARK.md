# Blender GPU benchmark

Google OAuth and the official Colab CLI 0.8.0 successfully provisioned a standard Tesla T4 while the account balance showed 0.00 compute units. On Instabox, earlier attempts lost the managed kernel connection between invocations. The successful workflow uploaded the verified package first and performed setup and rendering in one official CLI execution, then downloaded and checked the artifacts before releasing the named runtime.

## One-frame test

| Metric | Result |
| --- | --- |
| Job | `23a49973ac22` |
| Blender | 4.5.17 LTS |
| GPU and driver | Tesla T4, 15,360 MiB, 580.82.07 |
| Renderer | Cycles CUDA, 4 samples |
| Resolution | 180 × 320 |
| Batch elapsed | 3.29 s |
| Peak sampled GPU utilization | 16% |
| Peak sampled GPU memory | 745 MiB |
| Frame size | 75,403 bytes |

Instabox downloaded and verified the actual frame at `jobs/23a49973ac22/frames/frame-000001.png`. The image shows the SVG character, floating cube and lit 3D workshop. The GPU usage samples and input and output checksums are in the job's `batch-000001.json`. The EEVEE attempt returned Blender exit code 1. A captured traceback identified the engine enum. Blender 4.5.17 expects `BLENDER_EEVEE_NEXT`, which the scene script now uses. Cycles CUDA rendered successfully on the same T4. The EEVEE retest also exposed that the Python GPU drawing API is unavailable in background mode. The worker now uses Blender diagnostics and external NVIDIA telemetry there. The corrected headless test did not observe GPU utilization, so EEVEE did not pass verification. Cycles CUDA is the verified choice.

The earlier local 360 × 640 test used Cycles CPU. Its MP4 and the later live Deepgram preview are separate evidence. OptiX, production-resolution throughput and a complete narrated GPU production remain to be measured. The paid compute configuration remains at zero and the free benchmark allocated only explicitly requested T4s.


## 24-frame Cycles follow-up

Job `84b134a05a1b` produced 24 distinct, validated 180 × 320 PNGs. Blender reported the active CUDA device as Tesla T4. Batch elapsed time was 47.61 s, averaging 1.98 s/frame including launch overhead. Peak sampled GPU utilization was 20% and peak sampled GPU memory was 745 MiB. Mean PNG size was 77,076 bytes. The downloaded frame hashes, render settings and GPU samples are in the job's `batch-000001.json`. The CLI released the runtime after verification.
