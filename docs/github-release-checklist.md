# GitHub 发布检查清单

这个清单用于把 ScreenTrans 发布到 GitHub 前最后检查一遍。

## 一、你需要准备

- GitHub 账号。
- 一个仓库名称，例如 `ScreenTrans`。
- 仓库可见性决定：公开仓库或私有仓库。
- 软件授权协议决定：暂不开放许可证、MIT、Apache-2.0 或其他商业授权。
- Release 版本号：当前建议 `v0.2.0-rc1`。
- GitHub Release 标题：建议 `ScreenTrans v0.2.0-rc1`。
- 软件截图：建议准备主界面、截图框选、贴图、翻译结果、设置页各一张。
- Release 附件：`dist\windows\ScreenTrans-portable.zip` 和 `dist\windows\ScreenTrans-portable.zip.sha256`。

## 二、敏感信息检查

发布前确认不要提交或上传：

- 真实 API Key。
- `.env`。
- `server.local.ps1`。
- `%APPDATA%\ScreenTrans\server.local.ps1`。
- 本地反代地址里带有私密 token 的配置。
- 个人截图原图。
- 临时日志文件。

可用命令：

```powershell
git status --short --branch
git ls-files | Select-String -Pattern '(^|/)(dist|build|\.venv|__pycache__)/|\.exe$|\.zip$|\.env$|server\.local\.ps1$|\.pyc$'
git grep -n -I "OPENAI_COMPATIBLE_API_KEY" -- .
git grep -n -I "CPAMC_API_KEY" -- .
git grep -n -I "OPENAI_API_KEY" -- .
git grep -n -I "sk-" -- .
```

说明：这些命令可能会扫到 README 里的占位符或测试里的假 Key。只有真实 Key 才需要立刻处理。

## 三、.gitignore 检查

当前 `.gitignore` 应至少覆盖：

```text
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/
dist/
build/
*.spec
.env
server/.env
client/.env
scripts/server.local.ps1
*.log
```

如果后续新增本地私密配置文件，也要同步加入 `.gitignore`。

## 四、测试和打包检查

发布前运行：

```powershell
python -m pytest
.\scripts\build-windows.ps1
.\scripts\verify-release.ps1
```

确认生成：

```text
dist\windows\ScreenTrans-portable
dist\windows\ScreenTrans-portable.zip
dist\windows\ScreenTrans-portable.zip.sha256
```

确认不要把 `dist/` 或 `build/` 提交到 Git。GitHub Release 附件是手动上传，不是提交进仓库。

## 五、GitHub Release 文案

Release 标题建议：

```text
ScreenTrans v0.2.0-rc1
```

Release 正文可使用：

```text
见 docs/release-notes-v0.2.0-rc1.md
```

附件上传：

```text
ScreenTrans-portable.zip
ScreenTrans-portable.zip.sha256
```

## 六、发布后验证

- 在 GitHub Release 页面下载 `ScreenTrans-portable.zip`。
- 解压到一个新的空目录。
- 双击 `ScreenTransLauncher.exe`。
- 打开设置页，保存并测试 API。
- 测试 `F1` 截图、`F2` 贴图、`F3` 翻译。
- 如有异常，运行 `Run Diagnostics.bat`。

