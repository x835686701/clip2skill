# Changelog

本项目的所有显著变更都会记录在此文件中。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [Unreleased]

（暂无）

## [0.1.0] - 2027-01-01

首次以开源项目形式发布（品牌名：**技炼 Clip2Skill**）。

### Added
- 桌面 GUI（Tkinter，单文件 Windows EXE）：「一键生成」「知识库管理」「AI 调用接入」「设置」四个标签页。
- 抖音分享文案/链接解析：纯 HTTP 请求移动端分享页 `_ROUTER_DATA`，无需登录 Cookie 或浏览器驱动即可获取作品元数据与无水印 MP4 播放地址。
- 三档语音转文字方案：
  - 本地离线转写（内置精简 whisper.cpp `b5907` 引擎，模型自动从多镜像下载并支持大小/SHA256 校验，免额外 API Key）。
  - 云端 OpenAI 兼容 `/audio/transcriptions` 接口（预设硅基流动 SenseVoiceSmall、OpenAI Whisper、Groq）。
  - 仅用视频标题/配文提炼（不下载或跳过转写）。
- 本地音视频文件导入（mp4/mp3/wav/m4a 等）与直接粘贴现成文案/字幕提炼。
- 大模型技能提炼（OpenAI 兼容 `/chat/completions`，预设 DeepSeek、火山方舟、通义千问、OpenAI 及自定义接口）：
  - 固定 JSON Schema 结构化输出 + 代码围栏/杂音容错解析 + 不支持 `json_object` 时自动降级重试。
  - 提示词防注入边界隔离（原文声明为参考资料而非指令）。
  - 自动广告/低价值过滤（`is_worthy` 判断）、8 大类自动分类。
- Markdown Skill Card 入库：YAML frontmatter 元数据、核心规则、执行步骤、模板代码、避坑清单、验收清单及原片溯源链接；原始转写全文单独保存在 `raw/`。
- 知识库管理：关键词加权检索（中英文分词/停用词/二元切词）、来源去重（`.kb_dedup.json`）、分类过滤、手动放入自有 Markdown 文件自动识别、删除与本地目录打开。
- AI 调用接入：
  - MCP Streamable HTTP 服务（仅绑定 `127.0.0.1`，工具 `search_skills` / `get_skill` / `list_categories`）。
  - 独立纯标准库 MCP stdio 脚本 `kb_mcp_stdio.py`（无需软件在后台运行）。
  - 打包 EXE 原生支持 `--mcp-stdio`（无需本机安装 Python）与 `--search` 命令行搜索，以及通用 AI 规则提示词文件。
  - 本地 HTTP REST 接口 `/api/health`、`/api/search`、`/api/doc`。

### Security
- 本地 HTTP/MCP 服务仅监听 `127.0.0.1`，并严格校验 `Origin` 的 hostname 防止 DNS rebinding 与伪造 `localhost` 前缀域名访问。
- 读取/删除知识库文档时限制路径必须在知识库目录与 `.md` 后缀内；解压内置引擎 zip 时校验目标路径防目录穿越。
- API Key 仅存储于本机用户配置目录或读取环境变量，不写入知识库文档与去重文件。
- 构建期从 whisper.cpp 官方 GitHub Release 拉取固定版本引擎并强校验 SHA256，精简 zip 可复现构建且不将第三方二进制提交进 Git。
- 内置引擎时同步内嵌并释放 whisper.cpp 的 MIT License 文本，发布包附带 `THIRD_PARTY_NOTICES.md`。

### Fixed
- 修复在非中文区域设置（如英文版 Windows，stdout 为 cp1252）下，`kb_mcp_stdio.py --search` 与 CLI `--search` 输出中文内容时抛出 `UnicodeEncodeError` 的问题（统一改为 UTF-8 字节写入）。
