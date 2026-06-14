# ScreenTrans

ScreenTrans 是一款 Windows 截图翻译贴图工具。它的目标是把类似 Snipaste 的截图、标注、贴图体验，和截图内容翻译合到一个轻量桌面软件里。

当前版本是 `0.2.0-rc1`，定位为发布候选版，适合个人试用、小范围测试和继续迭代。

## 主要功能

- `F1` 截图：支持智能建议选区、手动框选、确认后复制到系统剪贴板。
- 截图标注：支持矩形、圆形、箭头、画笔、马赛克、颜色、线条粗细、撤销和保存图片。
- `F2` 贴图：把最近截图固定在屏幕上，支持拖动、滚轮缩放、右键复制/保存/重置/关闭。
- `F3` 翻译：翻译当前贴图或最近截图，并把译文覆盖渲染到原截图上。
- 单贴图流程：翻译后复用当前贴图，单击可在原图和译图之间切换。
- OpenAI 兼容接口：支持自定义 Base URL、API Key、视觉模型、文本翻译模型。
- OCR 快速模式：先 OCR 再用文本模型翻译，用于降低视觉模型翻译耗时。
- 本地配置保存：API Key 只保存在用户本机配置文件中，不写入仓库和发布包。
- Windows 便携版：可生成 `ScreenTrans-portable.zip`，普通用户解压后双击启动器使用。

## 普通用户使用

从 GitHub Release 下载：

```text
ScreenTrans-portable.zip
```

解压后优先双击：

```text
ScreenTransLauncher.exe
```

备用入口：

```text
Start ScreenTrans.bat
Run Diagnostics.bat
```

不要只单独双击 `app\ScreenTrans.exe`，因为翻译后端也需要一起启动。

## API 配置

首次使用真实翻译时，在客户端设置页填写：

- `Provider`：选择 `openai_compatible` 或界面中的 OpenAI 兼容选项。
- `Base URL`：你的 OpenAI 兼容接口地址，例如 `http://127.0.0.1:8317/v1`。
- `API Key`：你的反代或中转站 Key。
- `视觉模型`：支持图片理解的模型，用于视觉模型模式。
- `文本翻译模型`：更快的文本模型，用于 OCR 快速模式。

也可以用 PowerShell 临时启动：

```powershell
$env:TRANSLATION_PROVIDER = "openai_compatible"
$env:OPENAI_COMPATIBLE_BASE_URL = "http://127.0.0.1:8317/v1"
$env:OPENAI_COMPATIBLE_API_KEY = "<your local reverse proxy key>"
$env:OPENAI_COMPATIBLE_MODEL = "<your vision model name>"
$env:OPENAI_COMPATIBLE_TEXT_MODEL = "<your faster text model name>"
.\scripts\run-server.ps1
```

仓库不会包含真实 API Key。客户端保存的真实配置位于用户本机，例如 `%APPDATA%\ScreenTrans\server.local.ps1`，这个文件不要上传、不要发给别人。

## 开发环境

要求：

- Windows 10 或更高版本
- Python 3.11 或更高版本

安装依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r client\requirements.txt -r server\requirements.txt
```

一键启动开发版：

```powershell
.\scripts\start-all.ps1
```

单独启动：

```powershell
.\scripts\run-server.ps1
.\scripts\run-client.ps1
```

运行测试：

```powershell
python -m pytest
```

## 打包发布

生成 Windows 便携版：

```powershell
.\scripts\build-windows.ps1
```

验证发布包：

```powershell
.\scripts\verify-release.ps1
```

生成结果：

```text
dist\windows\ScreenTrans-portable
dist\windows\ScreenTrans-portable.zip
dist\windows\ScreenTrans-portable.zip.sha256
```

`dist/` 和 `build/` 不提交到 Git。发布到 GitHub 时，把 `ScreenTrans-portable.zip` 和 `.sha256` 作为 Release 附件上传。

## 项目结构

```text
client/    PySide6 Windows 客户端
server/    FastAPI 本地翻译后端
shared/    客户端和后端共享配置、版本和工具
scripts/   启动、配置、打包和验证脚本
docs/      用户说明、API 说明、发布说明和检查清单
```

## 隐私和安全

- 截图默认只复制到剪贴板，不长期保存到本地历史。
- 翻译历史只保存时间、语言、request_id、尺寸、文本块数量和译文摘要，不保存截图原图。
- API Key 不应写入代码、README、测试、提交记录或 GitHub Release。
- 打包验证会检查发布包里是否误包含 `server.local.ps1` 等本地配置文件。

## 当前状态

ScreenTrans 目前仍处于 `0.2.0-rc1` 发布候选阶段。核心截图、贴图、翻译、配置保存、打包和诊断流程已经可用，但真实翻译速度和覆盖渲染质量仍会受模型能力、接口速度、截图区域大小和 OCR 效果影响。
