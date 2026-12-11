# filmflow

[English](README.md)

filmflow 是一套借助编程 agent 制作 AI 短片（30 秒到 10 分钟）的工作流程。agent skill 负责策划，从简报一直做到关键帧和动态分镜；命令行负责把镜头提交给图生视频 API、记预算账本、跑质检、生成审片页和粗剪；每一步都要由人批准后才进入下一步，所以在影片以动态分镜的形式成立之前，不会在视频上花一分钱。

状态：早期版本（`0.2.0.dev0`），命令和文件格式还可能变化。

## 三个部分

- **Skill**：`skills/create-storyboard/` 是 agent 在 0–7 阶段遵循的说明：简报、剧本、设定集、设计好镜头交接的分镜、图片提示词、关键帧审核、动态分镜、视频提示词。最后它为命令行写出镜头表（`manifest.yaml`）和每个镜头一个提示词文件。之后由 `skills/filmflow-production/` 带着 agent 用命令行完成 8–13 阶段。
- **命令行**（`filmflow`）：负责 8、9、11 阶段：预检、费用预估、草稿、报价与升级、质检警告、审片页、粗剪。自带火山方舟 Seedance 适配器，以及一个免费、离线的 `fake` 服务商。它还带有处理声音、颜色和画面帧的本地[后期工具](#后期工具)。
- **关卡**：由人锁定每个策划阶段、审核关键帧、批准动态分镜、决定每条生成结果、批准每份报价。检查只给警告，决定由人来做。

各阶段的说明见 [docs/workflow.zh-CN.md](docs/workflow.zh-CN.md)。

## 环境要求

- Python 3.10 或更高版本
- `PATH` 中有 ffmpeg 和 ffprobe
- 可选，部分后期工具需要：SciPy 和 OpenCV（`[post]` 附加包）
- macOS、Linux 或 WSL（命令行使用 POSIX 文件锁，暂不支持原生 Windows）
- 策划阶段：一个能读写文件、能运行命令的编程 agent，以及一个用来出参考设定图和关键帧的图片模型
- 付费草稿阶段：一个受支持的图生视频服务商账号（目前是火山方舟 Seedance）

## 安装

filmflow 还没有发布到 PyPI，请从 GitHub 安装到一个虚拟环境里：

```bash
python3 --version          # 必须是 3.10 或更高版本
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install "filmflow[post] @ git+https://github.com/ptjworks/filmflow"
filmflow --version
```

macOS 自带的 `python3` 是 3.9。请按名字指定更新的解释器，例如 `python3.12 -m venv .venv`（Homebrew），或者用 uv。

`[post]` 是可选的。它会装上 SciPy 和 OpenCV，部分[后期工具](#后期工具)需要它们；如果只做草稿、升级和粗剪，可以不装（`pip install "filmflow @ git+https://github.com/ptjworks/filmflow"`）。

要运行示例或者参与开发 filmflow，请克隆仓库，以可编辑模式安装：

```bash
git clone https://github.com/ptjworks/filmflow
cd filmflow
python3 --version          # 3.10 或更高，同上
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e ".[post]"
```

服务商的 API 密钥从你在 `filmflow.yaml` 里指定的环境变量读取（例如 `ARK_API_KEY`），而且只有需要联系服务商的命令才会读取。请在 shell 里 export 这个变量；filmflow 不读取 `.env` 文件，也从不保存密钥。

## 让 agent 使用 skill

共有两个 skill：`create-storyboard` 负责策划（0–7 阶段和交接），`filmflow-production` 借助命令行负责生产和后期（8–13 阶段）。两者都是 `skills/` 下的纯 Markdown 文件夹。每个 skill 都会检查 `filmflow` 命令行是否已安装，安装之前会先问你。

- **Claude Code，以插件方式**：本仓库同时也是一个插件市场（marketplace）。在 Claude Code 里输入：

  ```text
  /plugin marketplace add ptjworks/filmflow
  /plugin install filmflow@filmflow
  ```

  或者在 shell 里运行 `claude plugin install filmflow --marketplace ptjworks/filmflow`。之后两个 skill 分别以 `/filmflow:create-storyboard` 和 `/filmflow:filmflow-production` 出现。插件只包含 skill，命令行请按上面的方法另行安装。
- **Claude Code，不用插件**：把 skill 文件夹软链接到 skills 文件夹。对所有项目生效（在仓库根目录运行）：

  ```bash
  mkdir -p ~/.claude/skills
  ln -s "$PWD/skills/create-storyboard" ~/.claude/skills/create-storyboard
  ln -s "$PWD/skills/filmflow-production" ~/.claude/skills/filmflow-production
  ```

  只对某个影片文件夹生效（`<repo>` 是你克隆的仓库的绝对路径）：

  ```bash
  mkdir -p my-film/.claude/skills
  ln -s "<repo>/skills/create-storyboard" my-film/.claude/skills/
  ln -s "<repo>/skills/filmflow-production" my-film/.claude/skills/
  ```

  然后在 `my-film` 里启动 Claude Code；如果它已经在运行，请重启，因为 skill 在会话开始时加载。如果你已经有另一个同名的 `create-storyboard` skill，请改用插件，插件里的名字带命名空间。
- **Codex、Gemini CLI 等其他 agent**：让 agent 去读某个 skill，例如"阅读 `skills/create-storyboard/SKILL.md` 并按它来策划这部片子"，或者把文件夹复制到你的 agent 加载 skill 的位置。每个 skill 的 `agents/openai.yaml` 里是供支持它的 agent 读取的显示信息。

然后把剧本或创意交给 agent。缺少画幅和时长时它会先问你，之后逐阶段推进，并在每道关卡等你批准。如果想先看看文件结构，也可以单独运行脚手架脚本建出策划文件夹：

```bash
python3 skills/create-storyboard/scripts/create_storyboard_package.py my-film --root . --duration 30s --aspect 16:9
```

## 花钱规则

不经你明确同意，什么都不会花钱。

- `filmflow run` 默认是试运行，只打印每个请求和预估费用；加上完整拼写的 `--live` 才会提交。
- 升级到最终分辨率需要一份书面报价，并运行 `filmflow promote --quote <id> --live --yes`。
- `filmflow init` 一开始只配置免费的 `fake` 服务商，预算上限为 `0`。`budget.total`、`budget.per_run_max` 和付费服务商都要你自己设置。
- 付费服务商的价格必须写在 `filmflow.yaml` 里，因为 filmflow 没有内置价格表。请从服务商的价格页面抄写，并在每个项目开始前核对。
- 每次付费提交前，都会用它的预估费用对照这两个上限检查。实际结算的费用可能高于预估；filmflow 记录实际费用，一旦超出上限，本次运行就不再提交新的任务。
- 被服务商内容审核拒绝的图片，会原样重新提交，最多 `rules.filter_resubmits` 次（默认 5 次）。filmflow 绝不为了通过审核去改动图片。
- 付费提交请只在一台机器上进行。用文件同步工具保持一致的多份项目副本，可能在看到彼此的费用之前各自花钱。

## 后期工具

除了草稿和升级，命令行还带有用于动态分镜、声音和精修的本地工具。它们只读取你指定的文件，在每个输出旁边写一份 JSON 报告，从不联系服务商，也从不花钱。

- `filmflow audio`：把配音短句对到画面或口型上（`align`、`lipsync`），逐样本核对成片里的对白（`verify`），在对白下混入音乐和音效（`mix`），测量或调整一段人声（`measure`、`pitch`）。
- `filmflow colour`：匹配镜头之间的颜色，应用配方或 LUT，在同一内容的两个版本之间拟合 LUT。
- `filmflow frames`：重复帧、固定机位镜头的晃动、把一条 take 对齐到另一条、剪切点的接缝、放大后的细节"呼吸"和文字变乱，以及逐帧质检报告。
- `filmflow still`：从模型编辑过的关键帧里只取回修好的那一块，抹掉小杂点。
- `filmflow animatic` 和 `filmflow boards`：在花钱做视频之前，从 manifest 生成动态分镜和每个镜头的分镜板。

[docs/post.zh-CN.md](docs/post.zh-CN.md) 按问题组织。filmflow 不带放大工具；[docs/upscaling.zh-CN.md](docs/upscaling.zh-CN.md) 说明如何接入一个。

## 文档

| 文档 | 内容 |
|---|---|
| [docs/workflow.zh-CN.md](docs/workflow.zh-CN.md)（[English](docs/workflow.md)） | 14 个阶段、各自的关卡、钱花在哪里、谁来做什么 |
| [docs/cli.md](docs/cli.md)（英文） | 所有命令和选项、`filmflow.yaml`、`manifest.yaml`、服务商、质检项 |
| [docs/post.zh-CN.md](docs/post.zh-CN.md)（[English](docs/post.md)） | 按问题整理的后期：对口型、混音、调色、卡顿、晃动、接缝、放大瑕疵、关键帧修补 |
| [docs/upscaling.zh-CN.md](docs/upscaling.zh-CN.md)（[English](docs/upscaling.md)） | 把你选用的放大工具接入项目 |
| [skills/create-storyboard/SKILL.md](skills/create-storyboard/SKILL.md)（英文） | 策划 skill |
| [skills/filmflow-production/SKILL.md](skills/filmflow-production/SKILL.md)（英文） | 生产 skill：花钱规则、草稿循环、后期工具 |
| [skills/create-storyboard/references/pitfalls.md](skills/create-storyboard/references/pitfalls.md)（英文） | 按阶段整理的制作规则，每条附原因 |
| [docs/design.md](docs/design.md)（英文） | 面向贡献者的设计说明 |
| [examples/demo-30s/](examples/demo-30s/) | 一个虚构的三镜头示例 |

## 示例

[`examples/demo-30s/`](examples/demo-30s/) 是一部虚构的 30 秒三镜头短片《花房雨霁》（*After the Glasshouse Rain*）的完整策划包：简报、剧本、设定集、分镜、图片提示词、审核清单、动态分镜时间表和视频提示词，每个阶段的文件都齐全。

### 运行示例

示例里还有一个使用免费 `fake` 服务商的 `filmflow.yaml`，所以不需要 API 密钥就能离线跑完制作步骤。请在副本上操作，因为 filmflow 会把状态写进项目文件夹。`plan/gates.md` 里的 5–8 号关卡是有意留着未过的：用免费的 fake 服务商和占位关键帧，可以直接运行制作步骤，看看命令行怎么工作；真正的影片要先通过这些关卡。因为 fake 服务商免费，示例用 `--next 3` 一次跑完三个镜头；用付费服务商时，请按[生产 skill](skills/filmflow-production/SKILL.md) 一次只跑一条 take。

```bash
# 在仓库根目录，并已激活虚拟环境
cp -R examples/demo-30s <新文件夹>      # 任何还不存在的文件夹
cd <新文件夹>
python tools/make_placeholders.py      # 生成占位关键帧，不需要图像模型
filmflow preflight                     # 检查输入，打印预估费用
filmflow run --next 3                  # 试运行：打印每个请求和预估费用，不发送任何请求
filmflow run --next 3 --live           # fake 服务商：免费，生成三条 take
filmflow status                        # 镜头、状态、take 数、最新 take id、费用、草稿到期时间
filmflow sheet <take-id>               # 联系表：每条 take 都要看
filmflow qa <take-id>                  # 只给警告的检查：每条 take 都要读
filmflow review                        # 静态 HTML 审片页，打印路径
filmflow decide <take-id> select       # 每个镜头一次，在看过联系表和质检之后
filmflow assemble                      # 按 manifest 顺序拼出粗剪 MP4，打印路径
filmflow ledger
```

预期结果：

- 关键帧是本地占位图：写入 `keyframes/` 的带标签渐变色图。它们不进仓库，脚本也从不覆盖已有的图。
- 试运行会打印每个完整请求，最后一行是 "Dry run: no requests sent. Use --live to submit."，并且不会创建 `.filmflow/` 文件夹。
- fake take 是在占位关键帧上缓慢推近的画面（`first_last` 镜头是交叉淡化），分辨率是草稿分辨率（这部 16:9 的片子是 854×480）。画面里几乎没有动作可以评判。
- 实际运行时每条 take 打印一行，例如 `T-SH010_v01_t01_<machine>_<hash>: succeeded`。每条 take 费用为 0.0000 CNY，草稿 14 天后到期。take id 可以从 `filmflow status` 复制。
- `review` 写出 `.filmflow/review/<id>/index.html`。`assemble` 写出 `.filmflow/cuts/<id>.mp4`，可用 `--out FILE` 指定路径。
- 粗剪长 28.5 秒，即各镜头 `edit_seconds` 之和，1920×1080、24 fps，带 BT.709 色彩标记和一条静音立体声音轨。策划里的 30 秒包含 1.5 秒的声音尾巴，属于后期工作。
- 在示例上适合试的后期工具：`filmflow frames qa <粗剪> --out cut_qa`（它会标记 2 个镜头交界，并写出 2 张图片条）、`filmflow boards --out boards` 和 `filmflow animatic --out animatic.mp4 --labels`。`frames dupes` 是给有运动的镜头用的；超过一半的帧重复时，它会警告素材是静止的。
- `qa`、`review`、`sheet`、`assemble` 和 `probe` 需要 ffmpeg 和 ffprobe。如果想自己指定本机的 machine id，可以设置 `FILMFLOW_MACHINE`。

如果没有安装这个包，用 `PYTHONPATH=<仓库>/src python -m filmflow …` 代替 `filmflow …`。

## 测试

```bash
pip install -e ".[dev]"
pytest
```

测试离线运行，几秒钟就能跑完，从不联系服务商，也从不读取 API 密钥。

## 许可证

MIT，见 [LICENSE](LICENSE)。`skills/create-storyboard/` 中的策划 skill 派生自 Tate Zhou 的 `create-storyboard` skill，同样采用 MIT 许可证；它自己的许可证和改动清单见 [skills/create-storyboard/LICENSE](skills/create-storyboard/LICENSE) 和 [skills/create-storyboard/NOTICE.md](skills/create-storyboard/NOTICE.md)。
