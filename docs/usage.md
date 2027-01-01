# 详细使用手册

本文档介绍「技炼 Clip2Skill」桌面软件的完整用法、配置项说明与常见问题排查。

## 一、界面功能一览

软件启动后有 4 个标签页：

### 1. 一键生成
提供三种素材输入来源：
- **抖音分享链接 / 复制文案**：直接粘贴抖音 App 点「分享 → 复制链接」生成的整段文字，无需手动裁剪链接，程序会自动提取其中的 `v.douyin.com` 或 `iesdouyin.com` 链接。支持同时粘贴多条，单次上限 50 条。
- **本地视频或音频文件**：点击选择电脑上的 `.mp4`、`.mov`、`.mp3`、`.wav`、`.m4a` 等文件。适合链接被风控、图文作品或你已有录屏素材的场景。
- **直接粘贴文案 / 字幕**：如果已经有文字稿，直接粘贴文字即可跳过下载与转写，最快完成总结。

通用选项：
- **处理前自动去重**：对已经生成过技能文档的同一作品 ID 或同一文案内容自动跳过；也可手动选择强制重新生成。
- **过滤广告与低价值内容**：开启后大模型会对纯带货口播、无实质方法论的段子返回 `is_worthy=false` 并不入库（仍会记录原因）。
- **分类倾向**：默认自动分类，也可指定某类优先归入。
- **取消按钮**：任务运行中可随时停止；当前子进程（如 whisper 或 ffmpeg）会被终止。

### 2. 知识库管理
- 左侧按分类筛选，支持输入关键词检索（标题、标签、摘要和正文加权打分）。
- 右侧预览完整 Markdown，双击或点击按钮可用系统默认编辑器打开原文件。
- 支持删除技能文档（只会删除 `skills/` 内对应 `.md`，并同步清理去重记录，同时**保留 `raw/` 原始转写备查**——若希望彻底清理可手动删除 `raw/` 内同名前缀 txt）。
- **手写笔记入库**：直接把你自己的 `.md` 文件复制进 `skills/` 下任意分类文件夹（哪怕没有 YAML frontmatter 也没关系，程序会自动用文件名作标题、正文前 120 字作摘要），点击刷新即可被检索和 MCP 调用。

### 3. AI 调用接入
展示实时服务状态、MCP HTTP 地址、三种接入配置块（MCP HTTP、MCP stdio、通用提示词规则）及一键复制按钮。软件启动时自动尝试按配置端口（默认 8765）启动服务；若端口被占用会自动往后尝试最多 10 个端口，接入页展示的地址会同步更新。

### 4. 设置
- **知识库目录**：修改后自动重新生成 `kb_mcp_stdio.py` 与说明文件。建议目录路径中不要包含需要管理员权限的系统保护目录。
- **大模型设置（LLM）**：
  - 服务商预设：DeepSeek、火山方舟（豆包）、通义千问、OpenAI、自定义 OpenAI 兼容接口。
  - Base URL：若误粘贴了完整的 `.../chat/completions` 地址，程序会自动识别并去掉后缀。
  - 模型 ID：火山方舟除模型名外也支持填推理接入点 ID（如 `ep-2025xxxxxx`）。
  - API Key：优先使用此处填写并保存的 Key；留空时按服务商自动尝试环境变量：
    - DeepSeek：`DEEPSEEK_API_KEY`
    - 火山方舟：`ARK_API_KEY`
    - 通义千问：`DASHSCOPE_API_KEY`
    - OpenAI：`OPENAI_API_KEY`
- **语音转文字（ASR）模式**：
  - `local`（默认）：本地离线 whisper.cpp。内置 `whisper-cli.exe` 及依赖 DLL 已打包在 EXE 内，首次使用自动解压到 `%APPDATA%\DouyinSkillKB\asr\engine\`。
    - 可选模型：`ggml-small.bin`（默认，中文准确）、`ggml-small-q5_1.bin`（体积小一半，速度更快）、`ggml-base.bin`（最轻量，适合配置一般的电脑）。
    - 模型下载：内置多个 ModelScope 镜像源轮询，下载完成后校验文件大小和官方 SHA256；下载中断或镜像失效会自动尝试下一个。
    - 手动放置模型：将下载好的 `ggml-*.bin` 直接放到 `%APPDATA%\DouyinSkillKB\asr\models\` 下同名位置即可。
  - `cloud`：调用云端 OpenAI 兼容转写接口 `/audio/transcriptions`。预置硅基流动 `FunAudioLLM/SenseVoiceSmall`、OpenAI `whisper-1`、Groq `whisper-large-v3-turbo`。若未单独填 ASR Key，可勾选「复用大模型 Key」（注意服务商需相同且支持该接口）。
  - `caption`：仅用标题/配文。完全不下载视频、不转写，几秒内基于视频标题与文案直接总结（适合讲标题干货清单型内容或快速预览）。

## 二、运行数据与目录位置

| 路径 | 内容 |
| --- | --- |
| `%APPDATA%\DouyinSkillKB\config.json` | 界面保存的配置（含 API Key，请勿分享或提交到 Git） |
| `%APPDATA%\DouyinSkillKB\asr\engine\` | 解压后的本地转写引擎及 `LICENSE-whisper.cpp.txt` |
| `%APPDATA%\DouyinSkillKB\asr\models\` | 下载或手动放置的 `ggml-*.bin` 模型文件 |
| `%APPDATA%\DouyinSkillKB\gui_callback_error.log` | 若 GUI 出现异常回调错误时自动记录的日志 |
| `<知识库目录>\skills\` | 提炼后的技能文档（供 AI 检索） |
| `<知识库目录>\raw\` | 原始转写/文案全文 |

开发者或测试人员可通过设置环境变量 `CLIP2SKILL_HOME` 将上述配置与缓存目录重定向到指定路径，实现完全隔离运行。

## 三、常见问题排查（Troubleshooting）

**Q1：提示「未找到 ffmpeg」？**
- Windows 推荐从 [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) 下载 `ffmpeg-release-essentials.zip`，解压后将 `bin` 目录加入系统或用户 `PATH`；或者放到 `C:\ffmpeg\bin\ffmpeg.exe`（程序内置识别此路径）；还可以解压到 `%APPDATA%\DouyinSkillKB\ffmpeg\` 下。添加 PATH 后需**重启软件**生效。
- 或者直接在设置里切换到「云端转写」或「仅用标题/配文」。

**Q2：本地离线转写报「转写引擎解压后未找到 whisper-cli.exe，请检查杀毒软件是否拦截」？**
- 部分杀毒软件会误报或隔离解压出的未加壳命令行工具。检查 Windows 安全中心「病毒和威胁防护 → 保护历史记录」，将误拦文件还原，并将 `%APPDATA%\DouyinSkillKB\asr\` 加入排除项后重启软件。

**Q3：提示「大模型接口返回 HTTP 401 / 403」？**
- API Key 填写错误或已过期失效；请到大模型控制台核对并重新生成。注意检查是否把多余空格一起粘贴了（软件已做首尾去空格，但中间不能有空格）。

**Q4：提示「大模型接口返回 HTTP 404」？**
- 模型名称不对或 Base URL 路径不对。例如火山方舟模型名填错，或者尚未开通对应模型权限。

**Q5：链接解析突然失败，但昨天可以用？**
- 抖音页面结构或风控策略偶尔会调整。这是纯客户端公开解析路线常见的不确定性，请关注 Issues 与版本更新。应急方案是用抖音 App 把视频保存到本地相册，再通过微信/数据线传到电脑用「本地视频文件」导入，功能完全不受影响。

**Q6：如何在 Linux / macOS 从源码运行？**
- 安装 Python 3.10+、Tk 支持（Linux 如 `python3-tk`）和 `ffmpeg`。
- 本地离线转写需要你自己编译或下载对应平台的 `whisper-cli` 二进制，放到 `asr_root()/engine/` 目录下（目录路径见上方表格），程序会自动识别无 `.exe` 后缀的 `whisper-cli`。
- 内置打包脚本默认拉取的是 Windows 预编译引擎包，因此非 Windows 平台暂时只推荐源码运行（欢迎社区贡献非 Windows 引擎构建脚本！）。
