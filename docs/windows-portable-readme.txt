ScreenTrans Windows 便携版使用说明

一、启动软件
1. 解压整个文件夹，不要只单独拿出 exe。
2. 双击 Start ScreenTrans.bat。
3. 脚本会先检查本机 8000 端口的后端服务；如果后端没有运行，会自动启动后端，然后启动客户端。
4. 也可以右键 start-packaged.ps1，选择“使用 PowerShell 运行”。

二、第一次配置 API
1. ScreenTrans 主窗口打开后，在 API 配置区域选择 OpenAI 兼容。
2. 填写 Base URL、API Key、模型名称。
3. 点击“保存 API 配置”。
4. 关闭软件，再重新双击 Start ScreenTrans.bat。
5. API 配置会保存到当前便携版文件夹下的 scripts\server.local.ps1。这个文件只在你的电脑本地生成，发布包默认不包含它。

三、基本使用
1. F1：框选截图。
2. F2：把最新截图固定在屏幕上。
3. F3：翻译最新截图，并显示翻译覆盖图。
4. 翻译贴图可以点击切换原图和翻译图。

四、后端未连接的排查
1. 确认是通过 Start ScreenTrans.bat 启动，而不是只双击 ScreenTrans.exe。
2. 如果客户端显示后端不可用，关闭软件后重新运行 Start ScreenTrans.bat。
3. 如果 8000 端口被其他程序占用，可以先关闭占用端口的程序，再重新启动。
4. 如果真实 API 不生效，打开客户端设置，检查 Base URL、API Key、模型名称，然后保存并重启。
5. 如果要把软件发给别人，不要把 scripts\server.local.ps1 一起发出去，因为它可能包含你的 API Key。
