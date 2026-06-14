ScreenTrans Windows 便携版使用说明

一、启动软件
1. 解压整个文件夹，不要只单独拿出 exe。
2. 优先双击 ScreenTransLauncher.exe，这是普通用户推荐入口，会尽量静默启动，不显示终端黑框。
3. ScreenTransLauncher.exe 会优先打开客户端界面，并在后台检查或启动本机 8000 端口的后端服务。
4. Start ScreenTrans.bat 保留为备用和排障入口；如果 EXE 启动器被杀毒软件误拦截，可以双击 Start ScreenTrans.bat，但它可能会显示终端窗口。
5. 不要只双击 ScreenTrans.exe，因为它只打开客户端，后端服务可能没有一起启动。
6. 如果检测到旧的 ScreenTrans 后端配置和当前本地 API 配置不一致，启动脚本会自动重启 ScreenTrans 后端；客户端会在启动后自动重试刷新后端状态。
7. 如果启动、后端连接或翻译异常，可以双击 Run Diagnostics.bat 做本地自检。
8. RELEASE-MANIFEST.json 记录当前发布包版本、构建时间和关键文件列表。

二、第一次配置 API
1. ScreenTrans 主窗口打开后，在 API 配置区域选择 OpenAI 兼容。
2. 填写 Base URL、API Key、视觉模型名称；如果使用 OCR 快速模式，也可以填写文本翻译模型。
3. 点击“保存 API 配置”。
4. 保存后设置页会显示保存结果；后端通常会自动重新加载配置，不需要重启软件。
5. 保存后后端通常会自动重新加载配置。
6. 点击“测试后端”和“测试 API”，确认当前 provider、模型和连接状态正常。
7. API 配置会保存到 Windows 用户配置目录 `%APPDATA%\ScreenTrans\server.local.ps1`。旧版便携目录下的 `scripts\server.local.ps1` 会在首次启动时自动迁移过去。

三、基本使用
1. F1：框选截图。松开鼠标后会停留在选区确认状态，可以添加标注；点击对号或按 Enter 后，截图会复制到剪贴板，不会自动贴图。
2. 标注工具：支持矩形、椭圆、箭头、画笔和马赛克，颜色支持绿色、红色、黄色、蓝色。
3. 撤销标注：点击撤销按钮或按 Ctrl+Z，可以一笔一笔撤回标注。
4. 保存按钮：只有你主动点击保存按钮时，才会弹出保存窗口；默认不会把截图写入硬盘。
5. F2：把最新截图固定在屏幕上。
6. F3：翻译最新截图，并显示翻译覆盖图。
7. 翻译贴图可以点击切换原图和翻译图。
8. 右键：有标注时撤销最近一次标注；没有标注时取消或关闭当前选区。
9. 日志区域可以查看截图、贴图、翻译、耗时和错误提示；日志太多时可以点击“清空日志”。
10. 最小化或隐藏主窗口后，可以在系统托盘右键 ScreenTrans 图标，快速执行截图、贴图、翻译、取消翻译、打开设置或查看历史记录。

四、后端未连接的排查
1. 确认是通过 ScreenTransLauncher.exe 或 Start ScreenTrans.bat 启动，而不是只双击 ScreenTrans.exe。
2. 双击 Run Diagnostics.bat，查看是否缺少文件、客户端/后端 smoke test 是否通过、后端健康状态是否正常。
3. 如果客户端显示后端不可用，关闭软件后重新运行 ScreenTransLauncher.exe。
4. 如果 8000 端口被其他程序占用，可以先关闭占用端口的程序，再重新启动。
5. 如果真实 API 不生效，打开客户端设置，检查 Base URL、API Key、模型名称，保存后点击“测试 API”。
6. 如果保存后客户端提示后端没有重新加载配置，再关闭软件并重新运行 ScreenTransLauncher.exe。
7. 需要发给开发者排查时，可以点击“复制诊断信息”，并附上 RELEASE-MANIFEST.json；诊断内容会隐藏 API Key，不会复制截图原图。
8. 如果要把软件发给别人，不要把 `%APPDATA%\ScreenTrans\server.local.ps1` 或旧版 `scripts\server.local.ps1` 一起发出去，因为它可能包含你的 API Key。
