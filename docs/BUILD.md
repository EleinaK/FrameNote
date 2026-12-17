# 开发与验证

## 准备资源

使用 Windows x64、CPython 3.14 x64 和 PowerShell，在仓库根目录执行命令。首次准备 Python 开发依赖需要包源，也可以使用已有的本地依赖缓存。

从同一版 Release 获取安装器和 `FrameNote-4.2.0-DevModels.zip`。安装后将开发资源 ZIP 放在仓库的上一级目录。资源脚本从该 ZIP 取出语音和检索模型，从安装目录复用 Writer 组件，按 `packaging/assets.json` 逐一校验。校验失败时不覆盖不匹配的文件。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip check
& $py packaging/prepare.py ../FrameNote-4.2.0-DevModels.zip
& $py app.py
```

使用自定义安装路径时，给 prepare.py 增加 `--installed "安装目录"` 参数，目录内应有 Writer 文件夹及随包说明与许可。程序支持用环境变量 `FRAMENOTE_DATA` 指定独立的本地资料库。默认与已安装版本共用历史记录。

## 测试与打包

先正常退出正在调试的程序。以下命令沿用上面的 PowerShell 环境。

```powershell
& $py -B -m unittest -q test_content test_upgrade test_fusion test_agent test_generation test_notes42
$env:Path = "$PWD\.venv\Scripts;$env:Path"
.\build.cmd
& $py -m pip install playwright==1.66.0
& $py -X utf8 test_summary_ui.py .\dist\FrameNote42.exe .\summary_tests
& $py -X utf8 test_workflow.py .\dist\FrameNote42.exe .\workflow_tests
```

界面测试依赖 Edge 和 Windows 简体中文 OCR，使用临时资料库。构建 Windows 安装器另需 Unicode NSIS 3。把 makensis.exe 的目录加入 PATH，或用 `--nsis` 指定完整路径。

```powershell
& $py packaging/make_setup.py
```

输出在 release 目录。发布新版本时应核对版本号、依赖授权文件和资源哈希，更新安装器与 README 中的版本。不要提交 dist、Writer、模型、数据库或测试导出的个人资料。

## 模块分工

| 模块 | 职责 |
| --- | --- |
| app.py、index.html | 本地服务、资料库、播放与交互 |
| engine.py、captions.py、speech.py | 视频解析、字幕检测与语音识别 |
| digest.py、fusion.py | 分句、章节和多源对照 |
| generation.py、notes42.py | 本地模型推理、增量缓存和笔记整理 |
| local_agent.py、study.py、exports.py | 检索、笔记视图和导出 |

