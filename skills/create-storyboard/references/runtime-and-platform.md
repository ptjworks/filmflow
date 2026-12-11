# Runtime and Platform

## Agent runtime

The bundled scaffold script is deterministic and needs no AI model once Python is available.

Real planning is different. The agent must understand the script, design continuity, write the bibles, split scenes into shot cards, design hand-offs and edit boundaries, write prompts, and review reference sheets, keyframes and takes.

Recommended setup:

- A coding agent with local file read/write and command execution: Claude Code, Codex, Gemini CLI or similar. The skill is plain Markdown plus one Python script, so any agent that loads skills from a folder can use it.
- A multimodal model whenever images or video must be reviewed. Keyframe review (stage 5) is not optional, so plan on one.
- The strongest reasoning model and effort setting you have for long films, multi-scene continuity or dense hand-off and edit matrices. Normal effort is enough for short, single-scene work.
- Enough context to hold the brief, bibles, shot cards, matrices and the images under review at the same time.

## Installing the skill

Copy or symlink the `create-storyboard` folder into the folder your agent loads skills from, then ask the agent to use it. `agents/openai.yaml` carries display metadata for agents that read it; others ignore it.

## Platform notes

The scaffold script uses only the Python standard library (3.10+) and runs on macOS, Linux, WSL2 and Windows.

macOS / Linux / WSL2:

```bash
python3 scripts/create_storyboard_package.py demo-film \
  --root outputs \
  --title "Demo Film" \
  --duration "30s" \
  --aspect "16:9"
```

Windows PowerShell:

```powershell
py scripts/create_storyboard_package.py demo-film --root outputs --title "Demo Film" --duration "30s" --aspect "16:9"
```

Image generation, video generation, voice tools and editors are outside the deterministic path. Check them on the machine you will produce on, and record which image engine made each file (see `SKILL.md`, "Images and file names").
