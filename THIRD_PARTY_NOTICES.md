# 第三方组件与版权说明（Third-Party Notices）

本项目（Clip2Skill）本体代码使用 [MIT License](LICENSE) 开源。软件在运行和打包过程中会用到以下第三方开源组件，各自的许可证声明如下：

---

## 1. whisper.cpp（本地离线语音转写引擎）

- 项目主页：https://github.com/ggml-org/whisper.cpp
- 本项目使用的预编译版本：官方 Release `b5907` 中的 `whisper-bin-x64.zip`（仅提取 `whisper-cli.exe`、`whisper.dll` 与 `ggml*.dll`）。
- 分发方式：构建脚本 `scripts/fetch_whisper_engine.py` 在打包时实时从官方 Release 拉取并校验 SHA256，不将二进制文件提交进 Git 源码仓库；最终随桌面程序内置分发，并在首次解压引擎时同步释放 `LICENSE-whisper.cpp.txt` 到引擎目录。
- 许可证：MIT License

```
MIT License

Copyright (c) 2023 Georgi Gerganov

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 2. OpenAI Whisper 模型权重（ggml-*.bin）

- 原始项目：https://github.com/openai/whisper
- 转换版权重：https://github.com/ggerganov/whisper.cpp （模型格式 `ggml-*.bin`）
- 分发方式：**模型文件不随 Git 仓库或安装包分发**。首次使用本地离线转写时，程序运行时从镜像源下载到用户本机 `%APPDATA%\DouyinSkillKB\asr\models\`；用户也可自行从官方地址下载后放入该目录。
- 许可证：MIT License（Copyright (c) 2022 OpenAI）

---

## 3. Python `requests`（运行时依赖）

- 项目主页：https://github.com/psf/requests
- 许可证：Apache License 2.0

## 4. PyInstaller（仅用于构建打包）

- 项目主页：https://pyinstaller.org/
- 许可证：GPL-2.0-or-later **with special exception**（PyInstaller 允许按其特殊例外条款将任意许可证的程序打包为独立可执行文件；本项目打包为 MIT 授权的独立程序符合该例外条款）。

## 5. Python / Tcl/Tk（GUI 界面）

- 项目主页：https://www.python.org/ 与 https://www.tcl.tk/
- 许可证：Python Software Foundation License（PSF License）与 Tcl/Tk License（BSD 风格许可证）

---

**内容版权与商标说明**：「抖音」「Douyin」为其权利人的注册商标，本项目为第三方开源工具，与字节跳动/抖音官方无任何隶属或商业合作关系。通过本工具提取的原视频标题、字幕与转写文本版权归原内容创作者所有，生成的提炼文档请仅用于个人学习与技术参考，遵守平台用户协议与当地法律法规。
