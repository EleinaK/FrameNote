# FrameNote 帧记

在 Windows 11 x64 上开发及验证。交付的 FrameNote.exe 可独立运行，启动后会打开默认浏览器。应用只使用本地回环地址。控制台需保持打开，使用页面右上角「退出」结束。程序未签名。

## 从源码运行

在本目录打开 PowerShell，使用 CPython 3.14 x64。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py app.py
```

## 测试和打包

```powershell
& $py benchmark.py
$env:Path = "$PWD\.venv\Scripts;$env:Path"
.\build.cmd
& $py -m pip install playwright==1.66.0
& $py -X utf8 test_ui.py .\dist\FrameNote.exe .\test_results
```

界面测试需要安装 Microsoft Edge、Windows 简体中文 OCR 和微软雅黑。内置的样片由 demo.py 合成。执行 demo.py 会覆盖 demo.mp4，执行 benchmark.py 会重写 benchmark.csv。evidence 下是交付时的实测输出，Markdown.zip 需要先解压。对照算法请看 evidence/benchmark.csv，测试脚本用了临时数据库，不会改变个人历史。

## 代码地图

- app.py 管理启动、路由、任务与 SQLite
- engine.py 负责转码、视频分析、声音与 OCR
- index.html 包含交互界面、CSS 和原生 JavaScript
- exports.py 实现图文与片段输出
- demo.py 和 benchmark.py 生成测试输入，test_ui.py 进行浏览器回归
- requirements.txt 为本次构建环境锁定依赖，build.cmd 生成 dist/FrameNote.exe

默认数据位于 %LOCALAPPDATA%\FrameNote，可设置 FRAMENOTE_DATA 隔离目录。历史记录包含原始文件名、转码视频、OCR、截图和用户笔记。应用只用于单用户本地操作，请勿分享启动地址。请使用可信的本地视频，留足转码和导出空间。单次请求上限 8 GiB、自动场景上限 2000。关闭前请保存笔记并等待导出完成。分析短片较快，长视频转码可能需要较长时间。

完整说明见 `docs/` 中的两份开发报告（[PDF](docs/FrameNote-Report.pdf) / [HTML](docs/FrameNote-Report.html)）。该程序和报告为 AI 生成的参考实现，未使用现成的完整课设项目。第三方组件保留各自的许可，详见 licenses 及依赖项目。
