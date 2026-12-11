# Notice

This folder is derived from the original `create-storyboard` skill by Tate Zhou, used under the MIT License. The original copyright and permission notice are kept unchanged in `LICENSE` in this folder. The changes below were made for filmflow and are distributed under the same MIT License.

## Changes for filmflow

- **Stages and gates.** The workflow follows filmflow's stages 0–7: brief, script, bible, storyboard, image prompts, keyframes, animatic, video prompts. Each stage ends at a human gate, recorded in `plan/gates.md`. Added a keyframe review gate and an animatic gate (no video budget until the animatic passes). Video prompts are now written after the animatic, against the locked keyframes.
- **Hand-off to the CLI.** Added stage 8: the agent writes `manifest.yaml` and `prompts/video/<id>.txt` for the `filmflow` command line and stops at the dry-run estimate (`references/filmflow_handoff.md`).
- **Provider-neutral wording.** "Image model" and "image-to-video model" replace product names; Seedance (Volcengine Ark) remains the worked example for clip length and first/last-frame mode.
- **Removed old-project compatibility outputs.** The `SEG###` segment table, transition matrix, old prompt and usage files under earlier names, the old keyframe and 15-second board folders, and the separate transition-prompt file are gone from the docs, templates and scaffold script.
- **Simpler IDs and folders.** One shot ID (`SH010`, `SH020`, …) is both the film shot and the generation unit, replacing the separate clip ID. Planning files live in `plan/00_brief` … `plan/07_video_prompts`; approved frames in `keyframes/`. File names carry the image engine that made them.
- **Production boards made optional.** The deterministic-board rules are kept, but boards are a review extra; the clean keyframe is the deliverable that matters.
- **New `references/pitfalls.md`.** Production rules by stage, each with its reason.
- **English throughout.** Templates, prompt structures and the scaffold script's output were translated from Chinese; prompt files can be generated per language (`--prompt-langs`).
- **Generalised runtime notes.** Removed one machine's and one model's "known-good" setup; any coding agent with file access and a multimodal model works.
- **Renamed** `assets/img2_seedance_prompt_template.md` to `assets/prompt_templates.md`; **added** `references/filmflow_handoff.md`, `references/pitfalls.md` and this file.
