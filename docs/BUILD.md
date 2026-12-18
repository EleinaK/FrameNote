# 在 Windows 上构建 FrameNote R4

已验证的开发环境为 Windows x64、CPython 3.14 x64、PowerShell。首次安装依赖需要可用的软件源或本地 wheel 缓存。已打包的应用运行时无需联网。

## 准备本地资源

从同一版 Release 下载 `FrameNote-R4-Win64.zip`、`FrameNote-R4-DevModels.zip` 和 `SHA256SUMS.txt`。保留原文件名，放在与仓库并列的 `Release` 目录。以下命令在仓库根目录运行。

```powershell
Get-FileHash ..\Release\*.zip -Algorithm SHA256
Get-Content ..\Release\SHA256SUMS.txt
```

核对两份哈希后继续。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py tools/prepare.py ../Release
& $py app.py
```

恢复脚本使用 Python 标准库，从 Windows 包恢复 Writer 和配套说明，从开发包恢复 models 和 semantic。文件清单在 [assets.json](../tools/assets.json)。脚本逐个核对 SHA-256，发现已有文件不同会停止。可用 `FRAMENOTE_DATA` 指定单独的调试资料库。

## 测试与打包

```powershell
& $py -B tools/test_units.py
$env:Path = "$PWD\.venv\Scripts;$env:Path"
.\build.cmd
```

可执行文件输出到 `dist/Windows`，配套资源由 `tools/finish_build.py` 校验并复制。分发时保留整个 Windows 目录。打包使用 PyInstaller，生成的是便携程序。

可选的浏览器测试需要本机 Edge、Playwright 及对应的 Windows OCR 语言组件。部分 test_ 脚本是端到端工具，直接运行全目录测试发现会同时启动这些工具。

```powershell
& $py -m pip install playwright
& $py -X utf8 test_summary_ui.py .\dist\Windows\FrameNote-R4.exe .\summary_tests
```

## 模块索引

| 文件 | 职责 |
| --- | --- |
| app.py、index.html | 本地服务、视频播放与资料库 |
| engine.py、speech.py、captions.py、fusion.py | 解码、语音识别、字幕及多源对照 |
| digest.py、lecture_flow.py | 分章与章内选材 |
| generation.py、lesson_staged.py、stages.py | 本地推理、缓存和整讲处理 |
| lecture_check.py、relation_guard.py、meaning.py | 术语、逻辑关系及语义校验 |
| local_agent.py、study.py、exports.py | 检索、学习视图和导出 |
