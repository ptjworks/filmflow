# filmflow

[中文](README.zh-CN.md)

filmflow is a workflow for making short AI films (30 seconds to 10 minutes) with a coding agent. An agent skill plans the film from brief to keyframes and animatic; a command line sends the shots to an image-to-video API, keeps a budget ledger, runs quality checks and builds review pages and a rough cut; and a person approves every step before the next one starts, so no money is spent on video before the film works as an animatic.

Status: early (`0.2.0.dev0`). Commands and file formats may still change.

## Three parts

- **The skills**: `skills/create-storyboard/` is what an agent follows for stages 0–7: brief, script, bible, storyboard with designed shot hand-offs, image prompts, keyframe review, animatic, video prompts. It ends by writing the shot list (`manifest.yaml`) and one prompt file per shot for the CLI. `skills/filmflow-production/` then guides the agent through stages 8–13 with the CLI.
- **The CLI** (`filmflow`): stages 8, 9 and 11: preflight checks, cost estimates, drafts, quotes and upgrades, QA warnings, review pages, a rough cut. Ships with an adapter for Seedance on Volcengine Ark and a free offline `fake` provider. It also has local [post-production tools](#post-production-tools) for sound, colour and frames.
- **The gates**: a person locks each planning stage, reviews keyframes, approves the animatic, decides on every take, and approves every quote. Checks warn; people decide.

The stages are explained in [docs/workflow.md](docs/workflow.md).

## Requirements

- Python 3.10 or newer
- ffmpeg and ffprobe on `PATH`
- Optional, for some post-production tools: SciPy and OpenCV (the `[post]` extra)
- macOS, Linux or WSL (the CLI uses POSIX file locks; native Windows is not supported yet)
- For planning: a coding agent that can read and write files and run commands, and an image model for reference sheets and keyframes
- For paid drafts: an account with a supported image-to-video provider (currently Volcengine Ark, Seedance)

## Install

filmflow is not on PyPI yet. Install it from GitHub into a virtual environment:

```bash
python3 --version          # must be 3.10 or newer
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install "filmflow[post] @ git+https://github.com/ptjworks/filmflow"
filmflow --version
```

Stock macOS has Python 3.9 as `python3`. Use a newer interpreter by name, for example `python3.12 -m venv .venv` (Homebrew), or uv.

`[post]` is optional. It adds SciPy and OpenCV, which some [post-production tools](#post-production-tools) need; leave it out (`pip install "filmflow @ git+https://github.com/ptjworks/filmflow"`) if you only need drafts, upgrades and the rough cut.

To run the example or work on filmflow itself, clone the repository and install it in editable mode:

```bash
git clone https://github.com/ptjworks/filmflow
cd filmflow
python3 --version          # 3.10 or newer, as above
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e ".[post]"
```

The provider's API key is read from the environment variable you name in `filmflow.yaml` (for example `ARK_API_KEY`), and only by commands that contact the provider. Export it in your shell; filmflow does not read `.env` files and never stores keys.

## Use the skills with an agent

There are two skills: `create-storyboard` plans the film (stages 0–7 and the hand-off), and `filmflow-production` runs production and post with the CLI (stages 8–13). Both are plain Markdown folders under `skills/`. Each one checks that the `filmflow` CLI is installed and asks you before installing it.

- **Claude Code, as a plugin**: this repository is also a plugin marketplace. In Claude Code:

  ```text
  /plugin marketplace add ptjworks/filmflow
  /plugin install filmflow@filmflow
  ```

  or from a shell: `claude plugin install filmflow --marketplace ptjworks/filmflow`. The skills then appear as `/filmflow:create-storyboard` and `/filmflow:filmflow-production`. The plugin contains only the skills; install the CLI as above.
- **Claude Code, without the plugin**: symlink the skill folders into a skills folder. For every project, from the repository root:

  ```bash
  mkdir -p ~/.claude/skills
  ln -s "$PWD/skills/create-storyboard" ~/.claude/skills/create-storyboard
  ln -s "$PWD/skills/filmflow-production" ~/.claude/skills/filmflow-production
  ```

  For one film folder only (`<repo>` is the absolute path of your clone):

  ```bash
  mkdir -p my-film/.claude/skills
  ln -s "<repo>/skills/create-storyboard" my-film/.claude/skills/
  ln -s "<repo>/skills/filmflow-production" my-film/.claude/skills/
  ```

  Then start Claude Code in `my-film`, or restart it if it is already running: skills load at session start. If you already have another skill named `create-storyboard`, use the plugin instead, whose names are namespaced.
- **Codex, Gemini CLI and other agents**: point the agent at a skill, for example "Read `skills/create-storyboard/SKILL.md` and follow it to plan this film", or copy the folders wherever your agent loads skills from. Each skill's `agents/openai.yaml` holds display metadata for agents that read it.

Then give the agent a script or an idea. It asks for the aspect ratio and length if they are missing, works stage by stage, and waits for your approval at every gate. The scaffold script creates the planning folders on its own if you want to look first:

```bash
python3 skills/create-storyboard/scripts/create_storyboard_package.py my-film --root . --duration 30s --aspect 16:9
```

## The money rule

Nothing is paid for unless you say so.

- `filmflow run` is a dry run that prints each request and its estimated cost; it submits only with `--live`, spelled in full.
- Upgrades to final resolution need a written quote and `filmflow promote --quote <id> --live --yes`.
- `filmflow init` starts with the free `fake` provider and budget caps of `0`. You set `budget.total` and `budget.per_run_max` and add a paid provider yourself.
- A paid provider needs its prices in `filmflow.yaml`, because filmflow has no built-in price table. Take them from the provider's price page and check them before each project.
- Each paid submission's estimate is checked against both caps right before it is sent. A settled charge can come out higher than its estimate; filmflow records the actual charge, and once a cap is overrun it stops submitting for the rest of that run.
- An image rejected by a provider's content filter is resubmitted unchanged, up to `rules.filter_resubmits` times (default 5). filmflow never alters an image to get past a filter.
- Run paid submissions from one machine. Copies of a project kept in step by a file-sync tool can each spend before they see the other's costs.

## Post-production tools

Besides drafts and upgrades, the CLI has local tools for the animatic, sound and finishing. They read only the files you name, write a JSON report next to each output, and never contact a provider or spend anything.

- `filmflow audio`: place voice-over phrases on the picture or the lips (`align`, `lipsync`), check the rendered dialogue sample by sample (`verify`), mix score and effects under dialogue (`mix`), measure or reshape a voice (`measure`, `pitch`).
- `filmflow colour`: match colour between shots, apply a recipe or a LUT, fit a LUT between two versions of the same frames.
- `filmflow frames`: repeated frames, shake in a locked-off shot, aligning one take to another, a seam at a cut, detail breathing and garbled lettering after upscaling, and a per-frame QA report.
- `filmflow still`: copy back one fixed area from a model edit of a keyframe, paint out small marks.
- `filmflow animatic` and `filmflow boards`: an animatic and per-shot boards from the manifest, before any paid video.

[docs/post.md](docs/post.md) is organised by problem. filmflow has no upscaler; [docs/upscaling.md](docs/upscaling.md) explains how to fit one in.

## Documentation

| Document | What it covers |
|---|---|
| [docs/workflow.md](docs/workflow.md) ([中文](docs/workflow.zh-CN.md)) | the 14 stages, their gates, where money is spent, who does what |
| [docs/cli.md](docs/cli.md) | every command and option, `filmflow.yaml`, `manifest.yaml`, providers, QA checks |
| [docs/post.md](docs/post.md) ([中文](docs/post.zh-CN.md)) | post-production by problem: sync, mix, colour, stutter, shake, seams, upscaling artefacts, keyframe fixes |
| [docs/upscaling.md](docs/upscaling.md) ([中文](docs/upscaling.zh-CN.md)) | fitting an upscaler of your choice into a project |
| [skills/create-storyboard/SKILL.md](skills/create-storyboard/SKILL.md) | the planning skill |
| [skills/filmflow-production/SKILL.md](skills/filmflow-production/SKILL.md) | the production skill: spending rule, draft loop, post tools |
| [skills/create-storyboard/references/pitfalls.md](skills/create-storyboard/references/pitfalls.md) | production rules by stage, each with its reason |
| [docs/design.md](docs/design.md) | design notes for contributors |
| [examples/demo-30s/](examples/demo-30s/) | an invented three-shot example |

## Example

[`examples/demo-30s/`](examples/demo-30s/) is a complete planning package for an invented 30-second, three-shot film, *After the Glasshouse Rain*: brief, script, bible, storyboard, image prompts, review checklists, animatic timing and video prompts, with every stage's files in place.

### Run the example

The example also has a `filmflow.yaml` that uses the free `fake` provider, so you can run the production steps offline without an API key. Work on a copy, because filmflow writes its state into the project folder. Gates 5–8 in `plan/gates.md` are left open on purpose: with the free fake provider and placeholder keyframes you may run the production steps to see the CLI work; a real film passes those gates first. Because the fake provider is free, the example runs all three shots at once with `--next 3`; with a paid provider, follow the [production skill](skills/filmflow-production/SKILL.md) and run one take at a time.

```bash
# from the repository root, with the virtual environment active
cp -R examples/demo-30s <new-folder>   # any folder that does not exist yet
cd <new-folder>
python tools/make_placeholders.py      # stand-in keyframes, no image model needed
filmflow preflight                     # checks inputs, prints the estimate
filmflow run --next 3                  # dry run: prints each request and the estimate, sends nothing
filmflow run --next 3 --live           # fake provider: free, produces three takes
filmflow status                        # shot, status, takes, latest take id, cost, draft expiry
filmflow sheet <take-id>               # contact sheet: look at it, for each take
filmflow qa <take-id>                  # warning-only checks: read them, for each take
filmflow review                        # static HTML review page; path printed
filmflow decide <take-id> select       # once per shot, after its sheet and QA
filmflow assemble                      # rough cut MP4 in manifest order; path printed
filmflow ledger
```

What to expect:

- The keyframes are local placeholders: labelled colour gradients written to `keyframes/`. They are not committed, and the script never overwrites existing ones.
- The dry run prints each full request and ends with "Dry run: no requests sent. Use --live to submit." It creates no `.filmflow/` folder.
- Fake takes are slow push-ins over the placeholder keyframes (cross-fades for `first_last` shots), at the draft resolution (854×480 for this 16:9 film). There is little motion to judge.
- The live run prints one line per take, such as `T-SH010_v01_t01_<machine>_<hash>: succeeded`. Each take costs 0.0000 CNY, and its draft expires 14 days later. Copy take ids from `filmflow status`.
- `review` writes `.filmflow/review/<id>/index.html`. `assemble` writes `.filmflow/cuts/<id>.mp4`; use `--out FILE` to choose the path.
- The cut is 28.5 s long, the sum of the shots' `edit_seconds`, at 1920×1080, 24 fps, with BT.709 colour tags and a silent stereo track. The plan's 30 s includes a 1.5 s sound tail that is post-production work.
- Post tools that make sense on the example: `filmflow frames qa <cut> --out cut_qa` (it flags the 2 shot boundaries and writes 2 strips), `filmflow boards --out boards` and `filmflow animatic --out animatic.mp4 --labels`. `frames dupes` is meant for moving shots; it warns about static footage when more than half the frames repeat.
- `qa`, `review`, `sheet`, `assemble` and `probe` need ffmpeg and ffprobe. Set `FILMFLOW_MACHINE` if you want to name this machine's id yourself.

If you did not install the package, run `PYTHONPATH=<repository>/src python -m filmflow …` instead of `filmflow …`.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The tests run offline in seconds, never contact a provider and never read API keys.

## Licence

MIT; see [LICENSE](LICENSE). The planning skill in `skills/create-storyboard/` is derived from the `create-storyboard` skill by Tate Zhou, also under the MIT License; its own licence and a list of changes are in [skills/create-storyboard/LICENSE](skills/create-storyboard/LICENSE) and [skills/create-storyboard/NOTICE.md](skills/create-storyboard/NOTICE.md).
