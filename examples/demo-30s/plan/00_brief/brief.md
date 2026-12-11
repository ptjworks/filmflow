# Brief

| Field | Value |
| --- | --- |
| Film ID | `demo-30s` |
| Title | *After the Glasshouse Rain* (《花房雨霁》) |
| Type | Poetic atmospheric micro-short (open-source workflow demonstration) |
| Target length | ~30 s master runtime (28.5 s picture across 3 shots + 1.5 s closing audio tail) |
| Aspect ratio | `16:9` (1920x1080 target master; cheap low-res drafts first) |
| Platform / use | Reference example for `filmflow`: shows every planning stage (stages 0–7) before CLI production |
| Audience | Solo creators and small teams learning an agent-planned, budget-gated AI video workflow |
| Story goal | Tell a complete three-beat wordless story (waiting -> revelation -> quiet release) across three shots with deliberate visual and audio hand-offs |
| Style references | Quiet natural-light cinema, 35mm cinema lens character and muted analog color science, cool post-rain slate blues warming into low golden sunrise amber |
| Taboos | At most one character (`C001`), one place (`S001`), two simple hero props (`P001`, `P002`); no crowds, no fast action, no complex hand/finger work, no readable on-screen text or signage, no logos, no real brands, places, or people, nothing violent or sensitive; no generated film grain |
| Budget | `CNY`, total cap `100`, per-run cap `30` (copied to `filmflow.yaml` at hand-off; 33 s generated per full pass: 11 s + 10 s + 12 s) |
| Video model limits | Clips `<= 15 s`, supports `first` and `first_last` modes, cheap draft resolution before final upgrade (worked example: Seedance on Volcengine Ark); all three shots use `first` mode |
| Deliverables | Full Stage 0–7 planning package under `plan/`, CLI-ready video prompts (`prompts/video/SH010.txt`–`SH030.txt` and `.zh-CN.txt` counterparts), and the hand-off files `filmflow.yaml` (free `fake` provider, caps 100 / 30) and `manifest.yaml`, so the CLI runs offline. No binary keyframe images in this repository; `tools/make_placeholders.py` writes stand-ins |

## Taboos and Safety Locks

- No readable text, plant tags, chalkboards, signage, clocks, logos, or watermarks anywhere in frame.
- No real brands, real-world landmarks, or recognizable real people.
- No dialogue or lip-sync (pure visual storytelling + ambient sound/SFX in Stage 10).
- No complex finger-object manipulation (character hands remain calm at her sides or below the bottom frame edge).
- No multi-action or multi-cut generations inside a single shot; no generated film grain.
