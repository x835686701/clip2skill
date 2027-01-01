# AI 调用接入指南（MCP / HTTP / CLI）

Clip2Skill 提供三种层次的开放接口，几乎兼容所有主流 AI 编程助手、桌面客户端和自建 Agent。

## 一、MCP（Model Context Protocol）

提供 3 个只读工具：

| 工具名 | 参数 | 返回内容 | 说明 |
| --- | --- | --- | --- |
| `search_skills` | `query` (必填，string)<br>`limit` (可选，int，默认 5，最大 20)<br>`category` (可选，string) | 匹配到的技能完整 Markdown 正文（多条拼接） | 关键词加权检索 |
| `get_skill` | `identifier` (必填，string) | 指定文档完整 Markdown 正文 | 支持文档 ID、标题或标题子串 |
| `list_categories` | 无 | JSON 字符串：知识库根目录、文档总数、各分类数量 | 帮助 AI 了解知识库覆盖面 |

### 1A. MCP Streamable HTTP 模式（推荐在桌面软件常开时使用）

- 端点：`POST http://127.0.0.1:8765/mcp`（端口若被占用会自动递增，请以软件「AI 调用接入」页显示的实际地址为准）
- 支持无状态 JSON-RPC POST、批量请求（JSON array）与通知（通知返回 HTTP 202）。不支持 SSE GET 长连接（返回 405）。

**Claude Code**
```bash
claude mcp add --transport http clip2skill http://127.0.0.1:8765/mcp
```
（若你的 Claude Code 版本使用子命令参数形式，也可运行 `claude mcp --help` 查看对应语法。）

**Cursor / Windsurf / Cherry Studio 等（`mcp.json` 或客户端 MCP 配置）**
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
> 部分客户端不识别 `"type": "http"`，只写 `"url": "http://127.0.0.1:8765/mcp"` 或改用 `"type": "streamableHttp"` 即可。

### 1B. MCP stdio 模式（推荐在不想常驻打开 GUI 时使用）

stdio 模式由 AI 客户端在需要时自行拉起后台检索进程，客户端退出进程随之结束。

**方式 1：直接通过打包的 `Clip2Skill.exe`（用户机器无需安装 Python）**

适用于已下载 exe 的普通用户。注意把 `command` 换成你本机 `Clip2Skill.exe` 的真实路径：
```json
{
  "mcpServers": {
    "clip2skill": {
      "command": "D:\\Tools\\Clip2Skill\\Clip2Skill.exe",
      "args": ["--mcp-stdio", "--kb-root", "D:\\AI-Knowledge"]
    }
  }
}
```
省略 `--kb-root` 时会读取 `%APPDATA%\DouyinSkillKB\config.json` 中的 `kb_root`：
```json
{
  "mcpServers": {
    "clip2skill": {
      "command": "D:\\Tools\\Clip2Skill\\Clip2Skill.exe",
      "args": ["--mcp-stdio"]
    }
  }
}
```

**方式 2：通过自动生成的 `kb_mcp_stdio.py`（机器装有 Python 3）**

软件每次启动或写入技能文档时，会在知识库根目录生成一个**只依赖 Python 标准库**的 `kb_mcp_stdio.py`，内部已写死了当前知识库路径，配置简洁：
```json
{
  "mcpServers": {
    "clip2skill": {
      "command": "python",
      "args": ["D:\\AI-Knowledge\\kb_mcp_stdio.py"]
    }
  }
}
```
（Windows 上如果 `python` 命令被 Microsoft Store 别名劫持，可把 `"python"` 改为 `"py"` 并确认 `"args": ["-3", "D:\\AI-Knowledge\\kb_mcp_stdio.py"]`，或填 Python 解释器完整路径。）

**Claude Code 命令行添加 stdio**
```bash
# Windows CMD / PowerShell（exe 模式示例）
claude mcp add clip2skill -- "D:\Tools\Clip2Skill\Clip2Skill.exe" --mcp-stdio --kb-root "D:\AI-Knowledge"

# 脚本模式示例
claude mcp add clip2skill -- python "D:\AI-Knowledge\kb_mcp_stdio.py"
```

## 二、HTTP REST 接口（仅监听 127.0.0.1）

当桌面软件运行且本地服务已开启时，以下接口可直接通过 HTTP GET 请求：

- 健康检查：
  ```
  GET http://127.0.0.1:8765/api/health
  ```
  返回示例：`{"ok": true, "service": "clip2skill", "version": "0.1.0", "kb_root": "...", "count": 12, ...}`

- 搜索技能：
  ```
  GET http://127.0.0.1:8765/api/search?q=Godot%20转盘&limit=3&category=游戏开发&full=1
  ```
  参数：`q`（查询词）、`limit`（1~30，非数字自动回退 5）、`category`（可选分类过滤）、`full`（`1` 时返回的 `results` 中附带完整 `content` 字段，免去二次请求；不传 `full` 时只返回摘要和元信息）。

- 按 ID / 标题 / 相对路径读取全文：
  ```
  GET http://127.0.0.1:8765/api/doc?id=sk_20270101_a1b2c3
  ```

**安全限制**：仅监听 `127.0.0.1`；请求若携带 `Origin` 头，其 hostname 必须是 `localhost`、`127.0.0.1` 或 `::1`，否则返回 403。

## 三、命令行（CLI）与通用规则提示词

### 命令行搜索

`kb_mcp_stdio.py` 和打包的 `Clip2Skill.exe` 都支持 `--search`：
```bash
# 使用生成的 Python 脚本（跨平台，支持 --limit 与 --full）
python kb_mcp_stdio.py --search "ffmpeg 转码" --limit 3
python kb_mcp_stdio.py --search "ffmpeg 转码" --full

# 使用打包 EXE（Windows，不传 --kb-root 则读取配置文件里的知识库路径）
Clip2Skill.exe --search "ffmpeg 转码" --kb-root D:\AI-Knowledge
```

### 给任何 AI 注入「先查知识库」习惯

对于不支持 MCP 也不方便配置 HTTP 工具的 AI（比如普通网页版聊天 AI 开了终端/代码执行权限、或者你的自研脚本 Agent）：
1. 把知识库根目录下的 `给AI的规则提示词.txt` 全文复制到它的「自定义指令 / System Prompt / 项目的 `AGENTS.md` / `.cursorrules`」中。
2. 默认模板核心意思是：**「接到非琐碎任务前，先执行本地检索命令查知识库；有匹配结果优先遵循其中的步骤与参数，没有再用自身通用能力；文档与当前用户明确要求冲突时，以当前用户要求为准。」**
3. 这条「冲突时以用户当前要求为准」的声明也很重要，能避免旧笔记干扰你当下的新决策。
