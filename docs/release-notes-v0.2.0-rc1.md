# ScreenTrans v0.2.0-rc1 发布说明

发布日期：待定

版本类型：发布候选版

## 适合谁使用

这个版本适合想试用 ScreenTrans 核心流程的 Windows 用户：

- 截图后复制到剪贴板。
- 把截图固定在屏幕上。
- 对截图内容进行翻译并覆盖显示。
- 使用自己的 OpenAI 兼容接口、反代接口或中转站接口。

## 新增和完善

- 完成 `F1` 截图、智能建议选区、手动框选、确认后复制剪贴板。
- 增加截图标注工具栏，支持矩形、圆形、箭头、画笔、马赛克、颜色、线条粗细、撤销和保存。
- 完成 `F2` 单贴图流程，支持拖动、缩放、右键菜单、复制、保存、重置和关闭。
- 完成 `F3` 翻译流程，支持当前贴图或最近截图翻译，翻译后复用同一个贴图窗口。
- 增加译图和原图单击切换。
- 增加 OpenAI 兼容 provider，支持自定义 Base URL、API Key、视觉模型和文本翻译模型。
- 增加 OCR 快速模式和视觉模型模式。
- 增加翻译耗时诊断、错误提示、重试恢复和返回格式容错解析。
- 增加本地 API 配置保存和打包版配置持久化。
- 优化打包版启动体验，优先使用 `ScreenTransLauncher.exe` 静默启动。
- 增加发布包自检入口 `Run Diagnostics.bat`。

## 已知限制

- 翻译速度取决于用户配置的模型、接口网络、截图大小和 OCR 结果。
- 视觉模型模式通常比 OCR 快速模式慢。
- 覆盖渲染会尽量贴近原图排版，但复杂网页、深色背景、密集表格和小字号场景仍可能需要继续优化。
- 当前主要面向 Windows，本版本未提供 macOS 或 Linux 客户端。

## 下载文件

GitHub Release 建议上传以下附件：

```text
ScreenTrans-portable.zip
ScreenTrans-portable.zip.sha256
```

普通用户下载 `ScreenTrans-portable.zip`，解压后双击：

```text
ScreenTransLauncher.exe
```

如果启动异常，再运行：

```text
Run Diagnostics.bat
```

## 升级注意

- 不要把旧版本目录里的 `server.local.ps1` 发给别人，它可能包含 API Key。
- 新版本会优先读取 `%APPDATA%\ScreenTrans\server.local.ps1` 中保存的本机 API 配置。
- 如果 API 配置没有生效，打开客户端设置页，重新保存并点击测试 API。

## 发布前必须确认

- `python -m pytest` 通过。
- `.\scripts\build-windows.ps1` 能生成便携包。
- `.\scripts\verify-release.ps1` 通过。
- Git 状态没有误提交 `dist/`、`build/`、`.venv/`、`.env`、`server.local.ps1` 或真实 API Key。

