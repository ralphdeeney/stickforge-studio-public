# StickStyle and Stickman Video Director audit

## Preserved inputs

| Input | Revision and integrity |
| --- | --- |
| [StickStyle](https://stickstyle.pages.dev/) | Original user-supplied archive at `original-kit/ricksclips-style-kit.zip`. SHA-256 `564ca85a7dc8847d761a3a0c41f33e796c6217de9bf60ae6bf9dd048dd2e79ae`. The source and stored copy matched. ZIP CRC, entry type, duplicate and path checks passed for all 165 entries, including 140 files. |
| [Stickman Video Director](https://github.com/kaomei/stickman-video-director/tree/10287822ba47579321068da1b93801face9160dd) | Reviewed repository commit `10287822ba47579321068da1b93801face9160dd`. |

The original ZIP is read-only. A separate read-only-file inspection copy is in `original-kit/inspection/ricksclips-style/`. Both are ignored by Git. The analysis inspected the kits' workflow, licenses, relevant source and dependencies statically. Neither setup script nor either upstream renderer was run.

## License and asset boundaries

StickStyle ships an MIT license for its software and docs. Its third-party notices identify Three.js and the upstream toon drawing base as MIT and identify the bundled fonts as separately licensed under the SIL Open Font License. Its README limits third-party study material such as frames and transcripts to study use and attributes the videos to their creators. A code reuse must preserve its copyright and license notice. The audit found one Lilita One font binary and the notice. Keep the font out of distribution until its full license is obtained.

Stickman Video Director also ships an MIT license and includes separately marked OFL fonts. Its style guides identify reference and sample media as review targets. Production review can use ideas from both projects with original art, characters, narration and stories. StickForge adds no upstream media or runtime dependencies through this integration.

## Compatibility

| Area | StickStyle | Stickman Video Director | StickForge decision |
| --- | --- | --- | --- |
| Story and camera | Action for every clause, motivated camera moves, layered 3D worlds and mid-shot stills | A compact shot ledger, purposeful visual beats, shot handoffs, native portrait composition and playback review | Extend current Three.js/Blender preview with evidence for entry, middle and exit, plus transcripts and cues. |
| Graphics | Canvas characters, Three.js export, Blender mesh builders and cards | Browser-driven video generation or code-rendered 2D style workflows | Keep original SVG cast and procedural Blender scenes. Candidate Blender props and effects can be reviewed and ported individually if a production needs them. |
| Speech and captions | ElevenLabs, FFmpeg, local Whisper, handwritten ASS captions | Multiple selectable provider integrations and semantic caption guidance | Keep real Deepgram word timing, the project ASS renderer and existing approval steps. Review clip timing and readability against the actual MP4. |
| Execution | Windows batch files, Playwright, Node, Python and Blender | Node/FFmpeg workflows and optional external generation tools | Keep Instabox and the verified Colab Cycles CUDA path. |
| Review | Optical-flow metrics and a preview contact sheet | Shot-by-shot action, composition, caption and audio review | Human-facing shot review remains pending until somebody inspects the output. Motion statistics can be reference diagnostics when their thresholds and masks fit the current video. |

## Risks and inconsistencies found

- The StickStyle shell bootstrap downloads npm and Git dependencies and uses shared, fixed temporary directories. Its Windows launchers install Playwright and expect Windows paths or browsers.
- Its browser tools serve files through a temporary Node HTTP server. Relevant handlers require explicit loopback binding and document-root containment before reuse. The local scaffold also accepts an unchecked path component. Use the existing StickForge entry points.
- The audio tools can send text and authorization to ElevenLabs and can load local Whisper models. StickForge uses its existing credential and cost controls for Deepgram. No kit bootstrap or provider code is used.
- The rulebook is numbered through 51 and includes rule 22b. Its study measures 19 videos. The thresholds are specific to that sample. Its QA hardcodes 30 FPS and a caption mask, and prints failures without exiting nonzero. StickForge previews use 24 FPS by default.
- The rulebook, Blender README and pipeline document describe different browser and Blender routes. They also disagree on delivery loudness, music level and movement tied to syllables. Use the current StickForge settings and documented choices.
- The Director repository has many style-specific workflows and external media/provider options. The audit focused on the shared Code Engine review contract and adjacent workflow docs. A component-level license and execution audit is required if a future job imports a specific module or asset.

## Applied integration

`studio.py preview` now writes `shot-review.json` alongside the contact sheet. It records shot intent, lead character and prop, camera and transitions, real word cues and SFX, and links each shot to the rendered entry, middle and exit frames. Review all three and play the narrated preview when available to check timing, framing, visible action and legibility. The existing approval flow applies.

Direction references reviewed include StickStyle `RULEBOOK.md` sections E–I and the [Director Code Engine production QA contract](https://github.com/kaomei/stickman-video-director/blob/10287822ba47579321068da1b93801face9160dd/skills/directing-stickman-videos/references/autopilot-production-qa.md).
