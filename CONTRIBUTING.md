# Contributing to Clip2Skill（技炼）· 贡献指南

欢迎提交 Issue、改进建议或 Pull Request！本项目希望长期维护，因此格外重视**代码可读性、可离线测试性、合规边界与向后兼容的接口**。

## 一、社区行为准则

请保持友善、尊重与就事论事的技术讨论。禁止骚扰、歧视、人身攻击或泄露他人隐私。详细约定见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。

## 二、本地开发环境搭建

- 要求 **Python 3.10 ~ 3.12**（推荐 3.12；Windows GUI 依赖 Tcl/Tk，请使用 python.org 官方 Python 安装包并勾选 Tcl/Tk，慎用第三方裁剪运行时）。
- 本地离线转写功能额外依赖 `ffmpeg`（加入 PATH 即可；仅调试提炼/检索/MCP 逻辑时不需要 ffmpeg）。

```bash
# 1. Fork 并克隆仓库
git clone https://github.com/<你的用户名>/clip2skill.git
cd clip2skill

# 2. 创建虚拟环境并安装开发依赖
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements-dev.txt

# 3. 运行离线单元测试（不需要网络访问抖音或任何 Key）
python -m pytest

# 4. 直接以源码方式启动桌面软件
python src/main.py

# 5. 打包为独立 EXE（Windows）
python scripts/build.py
# 国内网络拉 GitHub Release 较慢时，可先手动下载官方 whisper-bin-x64.zip（b5907），然后：
python scripts/build.py --local-zip "你的路径/whisper-bin-x64.zip"
```

> **关于 GUI 打包的解释器**：如果你的 `python` 来自某些第三方沙箱运行时（缺 Tcl/Tk），PyInstaller 会提示 `tkinter installation is broken`，打出的包无法显示窗口。请使用标准 python.org Python 3.12（或 GitHub Actions 的 `actions/setup-python` 环境）。

## 三、分支与提交规范

- 主分支：`main`（保持可发布状态，所有改动通过 PR 合并）。
- 分支命名：
  - `feat/<简短描述>`：新功能
  - `fix/<简短描述>`：Bug 修复
  - `docs/<简短描述>`：文档修改
  - `chore/<简短描述>`：构建、CI、重构等
- 提交信息建议使用轻量 Conventional Commits，中英文均可：
  - `feat: 支持自定义提炼提示词模板`
  - `fix: 修复 limit 参数非整数导致请求异常`
  - `docs: 补充 Cursor stdio 配置示例`

## 四、测试要求（非常重要）

- 所有 **CI 测试必须是纯离线的**（抖音风控和外部接口波动不应让贡献者的 PR 变红）。
- 涉及大模型返回时，请用 monkeypatch 替换 `llm.chat_completion` 返回预设 JSON 字符串（可参考 `tests/test_offline.py` 的 `fake_llm` fixture）。
- 涉及文件或配置写入时，必须使用 pytest 的 `tmp_path` 或设置环境变量 `CLIP2SKILL_HOME` 指向临时目录，**严禁污染开发者真实知识库与配置**。
- 真实链路的联网自检保留为手动工具：
  ```bash
  Clip2Skill.exe --self-test D:\your\kb\path   # 或在 src 目录下 python -c "import selftest; selftest.run_self_test()"
  Clip2Skill.exe --self-test D:\tmp\kb-selftest   # 打包后的完整联网自检（链接解析→下载→本地转写→入库→MCP）
  Clip2Skill.exe --self-test-offline D:\tmp\kb-offline  # 打包后的离线自检
  ```

## 五、代码风格与架构约定

- 源码位于 `src/` 平铺结构，各模块职责单一（详见 [docs/architecture.md](docs/architecture.md)）。目前不强制引入第三方 linter，但请：
  - 保持文件 UTF-8 编码与 LF 换行（仓库 `.gitattributes` 已配置）；
  - 新增网络请求必须显式设置 `timeout`；
  - 子进程调用 Windows 下使用 `CREATE_NO_WINDOW`（通过 `getattr` 获取以兼容非 Windows 平台）；
  - 不硬编码任何个人绝对路径、个人用户名、API Key 或内部接口。

## 六、提交 Pull Request 前检查清单

1. `python -m pytest` 全部通过。
2. 如果修改了用户可见行为，同步更新 `README.md` 和 `docs/` 下对应文档，并在 `CHANGELOG.md` 的 `[Unreleased]` 小节追加说明。
3. 如果修改了 MCP 工具定义、HTTP 接口字段或配置键名，请在 PR 描述中明确标注兼容性影响。
4. 确认 `git status` 未包含虚拟环境、`dist/`、`build/`、下载的模型/视频样本或 `src/assets/whisper-engine-win-x64.zip` 等生成文件（见 `.gitignore`）。

## 七、维护者发版流程（Release）

仓库使用 GitHub Actions 全自动构建与发布：

1. 更新版本号并同步所有模块常量：
   ```bash
   python scripts/bump_version.py 0.2.0
   ```
2. 在 `CHANGELOG.md` 中把 `[Unreleased]` 的内容整理成新的 `## [0.2.0] - YYYY-MM-DD` 小节（`release.yml` 会按版本号自动提取该小节作为 Release Notes）。
3. 确认 PR 合并到 `main` 且 CI 全绿后，打 tag 推送：
   ```bash
   git tag v0.2.0
   git push origin v0.2.0
   ```
4. GitHub Actions（`Release` 工作流）会自动：
   - 校验 tag 版本与 `src/config.py` 的 `APP_VERSION` 一致；
   - 跑离线测试与 Windows EXE 构建及离线自检；
   - 打包包含文档、LICENSE、第三方声明与 SHA256 校验文件的 zip；
   - 创建 GitHub Release 并上传产物。
