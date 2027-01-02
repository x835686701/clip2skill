<div align="center">

# 技炼 Clip2Skill

**把刷到的短视频干货，炼成你的 AI 随时能调用的技能知识库。**

抖音分享链接 / 本地音视频 / 文案 → 免费本地语音转写 → 大模型结构化提炼 → Markdown 技能库 → MCP / HTTP / CLI 供任意 AI 调用

[![CI](https://github.com/x835686701/clip2skill/actions/workflows/ci.yml/badge.svg)](https://github.com/x835686701/clip2skill/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/x835686701/clip2skill)](https://github.com/x835686701/clip2skill/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.10%20|%203.12-blue.svg)
![Platform](https://img.shields.io/badge/Windows-10%20|%2011-0078D6.svg)

**简体中文** | [English](README_EN.md)

[下载即用 EXE](https://github.com/x835686701/clip2skill/releases) · [快速上手](#快速上手) · [接入 AI 工具](#让-ai-调用知识库) · [详细使用手册](docs/usage.md) · [贡献指南](CONTRIBUTING.md)

</div>

![技炼 Clip2Skill 主界面](docs/assets/screenshot-main.png)

## 为什么做这个项目？

刷抖音经常收藏一堆编程教程、AI 提示词、工作流技巧、游戏开发干货，收藏夹越吃越灰——复制文案、下载视频、手动转文字、再整理成笔记，每次都很麻烦。而就算手动整理成了 Markdown，你的 AI 助手（Cursor、Claude Code 等）也不知道去哪读。

**技炼 Clip2Skill** 就是连接这两端的本地工具：

> 你只需把抖音里「复制链接」得到的文字粘进来，剩下的解析、下载、离线转写、AI 提炼、分类归档和去重全部自动完成。生成的 Markdown 技能文档可以通过 **MCP（HTTP / stdio）**、**HTTP REST** 或 **本地命令行** 供任意 AI 在干活前主动检索调用。

### 它不做什么（边界说明）

- **不做抖音收藏夹自动同步**：抖音没有开放的收藏列表接口，非官方 Cookie 抓取极易封号且有合规风险，因此采用「手动复制粘贴分享文案」的极简方式，稳定可靠。
- **不依赖商业付费软件**：本地转写使用开源 `whisper.cpp`（免费、离线运行），除大模型接口本身外没有隐藏付费点。

## 核心特性

- **⚡ 一键闭环处理**：粘贴整段抖音「分享文案」（自动识别短链 `v.douyin.com` 和长链 `iesdouyin.com`）即可批量提炼；支持一次最多 50 条。
- **🔌 无需 Cookie 的公开解析**：直接请求抖音公开移动端分享页解析内嵌 `_ROUTER_DATA` 获取作品信息与无水印 MP4 地址，不需要登录、不需要浏览器自动化。若链接临时被风控或作品已删除，也支持导入**本地视频/音频文件**或直接粘贴**已有文案**兜底。
- **🎙️ 本地离线语音转写（默认免费）**：内置精简 `whisper.cpp`（官方 `b5907` 版本，SHA256 强校验），支持 `ggml-small`（约 465MB，中文推荐）、`small-q5_1`（约 181MB，均衡）、`base`（约 141MB，轻量）三档模型。也支持切换到**云端 OpenAI 兼容转写接口**（硅基流动 SenseVoice、OpenAI Whisper、Groq）或**仅用标题文案提炼**。
- **🧠 结构化 Skill Card 而非流水账总结**：提炼成固定结构的「适用场景 / 核心规则原理 / 执行步骤 / 代码与提示词模板 / 避坑指南 / 验收检查清单」，自动分 8 大类、过滤纯带货广告与低价值内容；原始转写全文单独留存于 `raw/` 目录供随时溯源。
- **🔍 即插即用检索与去重**：自动按来源去重，内置中文分词 + 标签/标题加权评分检索；你也可以直接把任何手写的 `.md` 文件丢进 `skills/` 文件夹，软件与 MCP 服务立刻就能检索到。
- **🤖 全兼容 AI 调用方式**：
  1. **MCP Streamable HTTP**（软件开着时调用）：`http://127.0.0.1:8765/mcp`；
  2. **MCP stdio**（软件不开也能用）：既可用纯标准库零依赖脚本 `kb_mcp_stdio.py`，也可直接把 **`Clip2Skill.exe --mcp-stdio`** 配进客户端（**客户机连 Python 都不用装**）；
  3. **HTTP REST / 本地命令行 + 规则提示词**：给不支持 MCP 的任意 AI 一条搜索命令或 HTTP URL 即可。

## 费用说明

| 环节 | 是否收费 | 说明 |
| --- | --- | --- |
| 软件本体 / 源码 / 界面 | **免费开源（MIT）** | 无需激活、无广告、无会员限制 |
| 抖音链接解析与视频下载 | **免费** | 纯公开分享页解析，无需 Cookie |
| 本地离线语音转写（默认） | **完全免费、可离线** | 模型首次下载约 141~465MB，之后断网也能转写 |
| 大模型技能提炼（必需） | **按量计费（服务商收取）** | 需任一 OpenAI 兼容 API Key（DeepSeek、火山方舟、通义千问、OpenAI 等）。一条几分钟视频提炼通常消耗几千 tokens，使用 DeepSeek 单条成本通常约几厘到几分人民币，充值 10 元日常可用很久 |

## 快速上手

### 方式 A：直接下载打包好的 EXE（推荐给普通用户）

1. 前往 [Releases](https://github.com/x835686701/clip2skill/releases) 下载最新 `Clip2Skill-windows-x64-x.y.z.zip`，解压。
2. 双击 `Clip2Skill.exe` 启动（无需安装 Python 或其它运行环境）。
   - 因社区构建未购买商业代码签名证书，若 Windows SmartScreen 弹出蓝色提示，点 **「更多信息」→「仍要运行」** 即可；也可在下载页核对 `SHA256SUMS.txt`，或按[本地构建](#本地开发与自行打包)自行编译。
3. 首次使用本地离线转写且本机没有 `ffmpeg` 时，需安装 [ffmpeg](https://ffmpeg.org/download.html) 并加入 `PATH`（也可在「设置」中切换为「云端转写」免本地 ffmpeg 转换）。
4. 打开软件 **「设置」** 标签页，选择大模型服务商预设，填入你的 API Key（也可配置环境变量如 `DEEPSEEK_API_KEY` 免落盘保存），点击 **「测试 LLM 连接」** → **「保存全部设置」**。
5. 回到 **「一键生成」**，粘贴抖音分享文案（或导入本地文件 / 粘贴文字），点击 **「一键提取并生成技能文档」**。

默认知识库保存位置：
- 有 D 盘的 Windows 电脑默认在 `D:\AI-Knowledge`，无 D 盘默认在 `文档\AI-Knowledge`（均可在「设置」修改）。
- 模型与软件配置存放在 `%APPDATA%\DouyinSkillKB\`（保留早期内部目录名以兼容旧版缓存）。

> **模型下载加速说明**：程序内置多个 ModelScope（魔搭）镜像源自动下载模型，国内速度远快于直连 Hugging Face。如果你在国外或希望完全手动放置模型，可只下载官方 `ggml-small.bin`（[官方仓库地址](https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin)）放到 `%APPDATA%\DouyinSkillKB\asr\models\ggml-small.bin`，软件检测到有效文件即直接使用、不再联网重下。

### 方式 B：从源码运行

```bash
git clone https://github.com/x835686701/clip2skill.git
cd clip2skill
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python src/main.py
```

## 让 AI 调用知识库

软件 **「AI 调用接入」** 标签页会自动根据你的知识库目录和端口生成可直接一键复制的配置：

### 1. MCP · Streamable HTTP（软件保持打开）

```json
{
  "mcpServers": {
    "clip2skill": {
      "type": "http",
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

Claude Code 一行接入：
```bash
claude mcp add --transport http clip2skill http://127.0.0.1:8765/mcp
```

### 2. MCP · stdio（软件关了也能查，无需启动 GUI）

打包版用户（用 `Clip2Skill.exe` 自带检索，不依赖本机 Python）：
```json
{
  "mcpServers": {
    "clip2skill": {
      "command": "C:/Tools/Clip2Skill/Clip2Skill.exe",
      "args": ["--mcp-stdio", "--kb-root", "D:/AI-Knowledge"]
    }
  }
}
```

或任意装有 Python 3 的环境（调用知识库目录自动生成的 `kb_mcp_stdio.py`）：
```json
{
  "mcpServers": {
    "clip2skill": {
      "command": "python",
      "args": ["D:/AI-Knowledge/kb_mcp_stdio.py"]
    }
  }
}
```

支持的 MCP 工具：`search_skills(query, limit, category)`、`get_skill(identifier)`、`list_categories()`。更多客户端示例与 REST 接口参数见 [docs/mcp-integration.md](docs/mcp-integration.md)。

### 3. 通用方式：命令行 + 自定义规则（任何 AI 都适用）

```bash
# 命令行搜索（EXE 模式或 Python 脚本模式均可）
Clip2Skill.exe --search "Python 项目" --kb-root D:\AI-Knowledge
python D:\AI-Knowledge\kb_mcp_stdio.py --search "Python 项目"
```

把知识库目录下的 `给AI的规则提示词.txt` 内容放进任意 AI 的「自定义指令 / 项目 AGENTS.md」里，AI 接到非琐碎任务时就会先查你的知识库。也可以直接请求 `GET http://127.0.0.1:8765/api/search?q=关键词&limit=3&full=1`。

## 知识库目录长什么样？

```text
D:\AI-Knowledge\
├── skills\                          # 技能文档主目录（Markdown，可直接用任何编辑器/Git 管理）
│   ├── 编程开发\
│   │   └── 20270101_Python 创建第一个项目_a1b2c3.md
│   ├── AI工具与提示词\
│   └── 游戏开发\
├── raw\                             # 原始转写/文案全文（溯源用，AI 默认只查提炼后的 skills/）
├── kb_mcp_stdio.py                  # 自动生成的独立检索脚本（纯 Python 标准库）
├── AI接入说明.md                     # 自动生成的接入说明
├── 给AI的规则提示词.txt               # 给不支持 MCP 的 AI 用的自定义规则
└── .kb_dedup.json                   # 来源去重索引（隐藏记录，不存 Key）
```

生成的单篇技能文档使用 UTF-8 Markdown，顶部是 YAML frontmatter（`id`、`title`、`category`、`tags`、`value_score`、`summary`、`source_url` 等），正文为固定小节 + 原片溯源链接。因此知识库**不依赖任何私有数据库格式**，完全可以放进 Git 仓库、Obsidian 或 Logseq 里共同使用。

## 架构概览

```mermaid
flowchart LR
    A[抖音分享文案/链接<br/>本地音视频<br/>手动文案] --> B[douyin.py 分享页解析<br/>与无水印 MP4 下载]
    A --> D
    B --> C[asr.py 语音转写<br/>本地 whisper.cpp / 云端接口]
    C --> D[pipeline.py 流水线<br/>去重 / 取消 / 兜底回退]
    D --> E[llm.py OpenAI 兼容提炼<br/>JSON Schema + 防注入隔离]
    E --> F[(Markdown 技能库<br/>skills/ + raw/)]
    F --> G[kb.py 关键词加权检索]
    G --> H[MCP HTTP / stdio]
    G --> I[HTTP REST / CLI / 规则提示词]
    H --> J[Cursor / Claude Code / Cherry Studio ...]
    I --> J
```

模块职责与贡献者开发指南详见 [docs/architecture.md](docs/architecture.md)；桌面界面的配色、字号、圆角与控件规范统一遵循 [docs/design-tokens.md](docs/design-tokens.md)。

## 本地开发与自行打包

```bash
pip install -r requirements-dev.txt

# 运行离线单元测试（不请求抖音或大模型）
python -m pytest

# 打包 EXE（自动从 whisper.cpp 官方 b5907 Release 下载引擎并校验 SHA256 后精简内置）
python scripts/build.py

# 国内直连 GitHub 下载慢时，可手动下载官方 zip 后离线指定本地包构建：
python scripts/build.py --local-zip "D:\Downloads\whisper-bin-x64.zip"
```

打包脚本无需第三方中文字体（直接复用仓库内的 `src/assets/icon.ico`），在官方 Python 3.12（带 Tcl/Tk）环境下可直接复现构建。你也可以推送一个与 `APP_VERSION` 匹配的 tag（如 `v0.2.0`），由 GitHub Actions 自动跑测试、构建、离线自检并发布 Release。

## Roadmap（长期维护方向）

- [x] 抖音公开分享链接解析 + 本地离线转写 + MCP 双通道（HTTP/stdio）
- [ ] SQLite FTS5 全文检索选项与更细粒度的标签筛选
- [ ] 提炼提示词模板自定义与「同一主题合并更新已有技能卡片」能力
- [ ] 抽象通用内容提取器接口，逐步支持 B 站公开视频、小红书公开笔记文案与 YouTube 字幕（欢迎社区贡献！）
- [ ] macOS / Linux 的一键打包流水线与原生本地引擎获取脚本
- [ ] 多语言界面切换（English UI）

## 常见问题（FAQ）

- **链接解析返回 403 / 作品不存在？**
  抖音对公开网页有频率风控，遇到批量失败时请稍候片刻、减少单次粘贴条数，或将视频手动保存到本地后使用「导入本地音视频文件」。图文笔记类作品不支持视频下载，可用「直接粘贴文案」模式。
- **转写速度慢或错字多（如「Python」识别成「拍森」）？**
  本地 CPU 推理转写耗时通常约为音频时长的 1/4～1/2；默认 `ggml-small` 在专有名词上有少量同音误识属正常现象，大模型提炼时会结合上下文修正大部分术语。追求更快可换 `small-q5_1` / `base` 模型，追求极速省算力可换「云端转写」。
- **知识库或原始文案会被上传到别处吗？**
  除你主动配置调用的「大模型 API / 云端转写 API」（文本或音频会发送给你填写的服务商接口）外，本软件不上传任何知识库文件；本地检索服务只监听 `127.0.0.1`。
- **macOS / Linux 能用吗？**
  目前官方预构建与 CI 打包面向 Windows。核心代码已做跨平台兼容处理（配置目录、文件打开方式、`whisper-cli` 无扩展名查找均适配 POSIX），非 Windows 平台用户可自行编译 `whisper-cli` 放入配置目录的 `asr/engine/` 下并从源码运行。

## 合规与免责声明

本项目仅供个人学习与技术交流使用：
1. 请尊重原视频创作者的著作权，生成的提炼文档建议注明来源链接，勿将他人原创内容未经授权进行商业化搬运或批量分发。
2. 请勿高频批量抓取抖音页面或用于任何违反平台用户协议的用途。本工具不提供 Cookie 绕过、登录绕过或验证码破解功能。
3. 使用云端大模型或云端转写时，发送给第三方 API 的内容受对应服务商隐私政策约束，请注意甄别敏感信息。

## 许可证与致谢

- 本项目采用 [MIT License](LICENSE) 开源。
- 内置/运行时拉取的 `whisper.cpp` 与 Whisper 模型权重均为 MIT 许可证，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 感谢所有提交 Issue 与 Pull Request 的社区贡献者！如果觉得项目有用，欢迎点一个 ⭐ Star。
