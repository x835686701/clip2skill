# 项目架构与模块说明

本文档帮助长期维护者与第一次阅读源码的贡献者快速建立全局心智模型。

## 一、源码结构（`src/` 平铺模块）

项目刻意保持 `src/` 下的模块平铺、互相直接 `import`，以降低非专业 Python 打包者阅读与 PyInstaller 打包的认知门槛。入口 `main.py` 在运行时会自动把 `src/` 加入模块搜索路径（PyInstaller 构建时通过 `--paths src` 指定）。

| 文件 | 职责 | 关键入口 / 数据结构 |
| --- | --- | --- |
| `main.py` | 程序入口分发 | 无参数 → 启动 Tkinter GUI；`--mcp-stdio` → 独立 MCP stdio；`--search` → CLI 检索；`--self-test` / `--self-test-offline` → 自检 |
| `config.py` | 常量、服务商预设、配置读写与路径管理 | `APP_ID="clip2skill"`, `APP_VERSION`, `CATEGORIES`, `LLM_PRESETS`, `ASR_PRESETS`, `LOCAL_MODELS`, `get_app_dir()`（支持 `CLIP2SKILL_HOME` 隔离） |
| `douyin.py` | 抖音链接提取、ID 解析、公开分享页元数据解析、无水印视频下载 | `extract_douyin_targets()`, `resolve_aweme_id()`, `fetch_aweme_info()`, `download_video()` |
| `asr.py` | 本地 whisper.cpp 引擎准备/解压、模型多镜像下载校验、ffmpeg 转 16k WAV、本地/云端转写 | `ensure_engine()`, `ensure_model()`, `transcribe_local()`, `transcribe_cloud()`, `test_cloud_asr()` |
| `llm.py` | OpenAI 兼容 `/chat/completions` 请求、JSON 容错解析、结构化提炼提示词与结果归一化 | `chat_completion()`, `parse_json_from_text()`, `summarize_skill()`, `test_llm_connection()` |
| `kb.py` | 知识库目录维护、Markdown + frontmatter 渲染、去重记录、扫描解析、关键词打分检索、删除保护、生成接入辅助文件 | `save_skill()`, `search_skills()`, `list_skills()`, `read_skill()`, `delete_skill()`, `write_support_files()` |
| `mcp_stdio_template.py` | 模板字符串，写入知识库根目录生成独立的 `kb_mcp_stdio.py` | `STDIO_SERVER_TEMPLATE`（纯标准库，内含与 `server.py` 等价的检索与 MCP 协议实现） |
| `stdio_runner.py` | 打包 EXE `--mcp-stdio` 模式的 stdin/stdout JSON-RPC 循环 | `run_mcp_stdio(kb_root_getter)`（处理 Windows 管道编码与缓冲区问题） |
| `server.py` | 仅监听 `127.0.0.1` 的 HTTP REST 与 MCP Streamable HTTP 服务、Origin 白名单校验、端口自动避让 | `LocalServiceManager`, `KnowledgeHTTPServer`, `_handle_rpc()`, `TOOLS_DEF` |
| `pipeline.py` | 业务编排层：三类素材 → 文案提取 → 去重/兜底回退 → 调 LLM → 入库写文件 → 进度与日志回调 | `process_douyin_text()`, `process_local_files()`, `process_manual_text()`（统一返回 `[{status, title, md_path, message, ...}]`） |
| `gui.py` | Tkinter 桌面界面、后台工作线程调度与 `queue.Queue` UI 消息泵 | `SkillKBApp`（UI 线程只通过 `after` 消费队列更新控件，禁止在工作线程直接改 Tk 控件） |
| `selftest.py` | 联网全链路自检与纯离线自检脚本 | `run_self_test(work_dir)`（联网），`run_offline_self_test(work_dir)`（CI/打包验证） |

## 二、核心数据流

1. **输入归一**：`pipeline.py` 把三种入口归一成统一的 `(transcript_text, meta, source_key)`。
   - `meta` 字段包含 `source_type`、`aweme_id`、`desc`、`author`、`duration_sec`、`source_url`、`transcript_source`、`caption_only` 等。
   - `source_key` 用于去重：抖音作品为作品 ID 维度键，手动文案为文本前 8000 字符的 SHA1 哈希（`text:<sha1>`）。
2. **语音转写兜底策略**：视频转写失败但标题配文长度足够（≥ 8 字）时，不直接让整个任务失败，而是降级为使用标题配文继续提炼，并在 `meta["transcript_source"]` 中记录「转写失败后回退标题文案（原因）」，确保信息可溯源、原因可解释。
3. **LLM 提炼约束**：`llm.py` 的 `SYSTEM_PROMPT` 声明「安全边界」（原文是数据而非指令）+ 固定 JSON Schema + 禁止编造不存在的参数命令；请求带 `response_format={"type":"json_object"}`，若接口返回 400 且提示不支持该字段，自动去掉后重试一次（兼容部分国产模型或本地推理框架）。
4. **存储与索引**：文档写入 `<kb>/skills/<category>/<日期>_<安全标题>_<短hash>.md`，原文写入 `<kb>/raw/<doc_id>_<标题>.txt`。Markdown 头部 frontmatter 字符串字段统一用 `json.dumps` 生成双引号合法字符串，解析时用 `json.loads` 读取，因此标题里包含冒号或引号都不会破坏解析。

## 三、MCP stdio 双实现的同步原则

这里有一个**维护者必须注意的架构点**：为了在不安装 Python 的机器上也能支持 stdio，我们有两条 stdio 代码路径：
1. `server.py` + `stdio_runner.py`：打包在 EXE 内，支持 `Clip2Skill.exe --mcp-stdio`。
2. `mcp_stdio_template.py` 里的 `STDIO_SERVER_TEMPLATE`：写到知识库目录生成独立 `kb_mcp_stdio.py`，供有 Python 的环境零依赖运行。

**当你新增/修改 MCP 工具名称、参数或返回格式时，请同时检查并更新 `server.py` 和 `mcp_stdio_template.py`！** `tests/test_offline.py` 中同时包含对 `_handle_rpc`（对应实现 1）和 `kb_mcp_stdio.py` 子进程（对应实现 2）的测试，可防止两边漏改。

## 四、如何添加一个新的 LLM 预设？

只需在 `src/config.py` 的 `LLM_PRESETS` 字典中加一项（若服务商有专用环境变量，在 `env_key_for_llm()` 中补充匹配域名即可）。软件「设置」页自动遍历该字典渲染下拉选项。只要服务商兼容 OpenAI `/chat/completions` 协议即可即插即用。

## 五、测试策略

- **CI 单元测试（`tests/`）**：只跑纯离线测试，矩阵覆盖 `ubuntu-latest` 与 `windows-latest` 的 Python 3.10 与 3.12。模拟 LLM 一律 monkeypatch `llm.chat_completion`。
- **打包产物冒烟测试（`--self-test-offline`）**：CI 在构建出单文件 `Clip2Skill.exe` 后立即用该参数运行，验证内嵌资源可访问、隔离配置目录正常、本地 HTTP/MCP 服务可起停、独立 stdio 脚本可运行。
- **真实链路自检（`--self-test`）**：供维护者在本地或发版前手动运行，会真实解析一个公开抖音示例视频（当前测试样本为公开的 Python 教学视频 ID `7625507988677086510`）并本地转写。由于抖音可能有外部风控，**刻意不放入 GitHub Actions CI** 以保证 PR 构建稳定性。
