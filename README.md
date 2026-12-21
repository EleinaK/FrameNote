# FrameNote R4 Connect

项目题名为“基于多模态信息融合的会议及授课类视频解析与笔记生成系统”。

FrameNote 将课程和会议录屏整理为带时间码的笔记。字幕识别、关键帧和自动分章在本机执行，整讲、单章和选段总结默认离线运行。

下载 Release 附件 FrameNote-R4-Connect-Win64.zip，完整解压后启动 Windows 目录中的 FrameNote-Connect.exe。程序未签名。启动后仍在本机处理音视频、字幕与章节。默认使用离线模型，沿用原 R4 的本地资料库。不要同时用两个版本编辑同一个视频。若要独立试用，可以使用同目录下的“独立试用.cmd”。

在右上角选择“总结模型”。小窗口可从“更多”进入。

1. 本机离线
使用随附的 Qwen2.5 1.5B 及相应的本地推理组件。首次启动、切回离线、重新启动程序均不会自动请求外部模型。请保留 Writer 目录。离线生成的工作流程与 R4 相同。

2. API Key
选择兼容 OpenAI Chat Completions 的服务，填入 Base URL、模型 ID 和 API Key。请从服务商复制准确的前缀（如以 /v1 结尾），程序自动补齐 /chat/completions。也可直接填写完整接口地址。远端须用 HTTPS，HTTP 仅可连接本机 localhost、127.0.0.1 或 [::1]。本机服务可留空密钥。需要非流式文本响应。测试连接会发送固定短句，可能计费。没有自动重试或跨地址重定向。
仅当前应用进程使用密钥。切换到离线、dsh 或退出后需要重新输入。刷新页面不等同于退出。更换地址时请重新输入密钥。不要把密钥写在地址或模型名里。

3. DeepSeek Harness
先在本机完成 Harness 登录与模型设置。程序检测桌面安装或 PATH 中的 dsh，通过 ACP 与它通信。此方式不需要把密钥填到 FrameNote。测试连接只执行初始化握手，无法确认登录、额度和实际回复。使用时会启动新的 dsh 会话，使用临时工作目录，不注入 MCP 工具，并拒绝权限请求。请仅使用可信的本机配置和插件。Harness 自己的模型服务可能联网、记录会话和计费。

使用外部总结
选择方式后点“应用”，在概览、章节或选段内生成。先检查预览中的字幕、画面文字、时间码、目标和请求次数，确认后才发送。长内容按约 12000 字符分段并合并，超过 12 段时请缩小范围。不会发送视频、音频、图片或个人笔记。跨选段边界的字幕按整句保留。外部请求可能收费，取消无法撤回服务已经收到的文字。
本地、API、dsh 各存一组草稿。切回相应方式查看或导出。更换同一方式内的模型后，再次生成会更新该方式的生成稿，人工校订稿保留。外部生成有本地原句和基础检查，不使用 R3 课程适配器。输出可能遗漏条件或误认期限，请回听核实。


![离线授课示例](docs/course.png)

## 开发环境

适用于 Windows x64 和 CPython 3.14 x64。请先完整解压到一个新目录，再在 app.py 所在目录打开 PowerShell。不要从压缩包内部启动。项目的输入视频、转写和笔记默认在本地处理。

## 从源码运行

仓库不包含大模型。下载同版 Release 的两个 ZIP 和 SHA256SUMS.txt 到项目旁的 Release 目录。保持原始文件名，无需解压。先运行下面的命令从两个本地包恢复模型和启动脚本，再按后续步骤安装。

    python -B tools/prepare.py ..\Release


    python -V
    python tools/check_assets.py
    python -m venv .venv
    $py = ".\.venv\Scripts\python.exe"
    & $py -m pip install -r requirements.txt
    & $py -m pip check
    & $py -B tools/test_units.py
    & $py app.py

首次安装依赖可使用本地软件源。完全断网安装时，请自行在同一平台预先用 python -m pip download -r requirements.txt -d ..\wheels 备好依赖，再将安装行换成下面这条命令。此包仅供 Windows x64 标准版 CPython 3.14。

    & $py -m pip install --no-index --find-links ..\wheels -r requirements.txt

程序在 127.0.0.1 的随机端口启动，自动打开浏览器。若未弹出，打开终端显示的完整本地地址。退出请关闭控制台或按 Ctrl+C。画面字幕识别需要 Windows 对应语言的 OCR 组件。建议先关闭高内存占用的软件。

## 快速验收

1. 选择授课，导入 lesson.mp4 或打开内置授课示例，等待字幕和章节生成。点击“生成整讲总结”，展开原句，点击时间码应能跳转到讲解处。遇到“海样率”等误识别时回听并修改，保存后重新生成。
2. 导入 meeting.mp4 并选择会议模式。核对小王周五前提交测试报告、小李明天下午更新使用说明，正式发布时间仍待定。模型可能遗漏限定词，请核对原句。
3. 修改笔记，导出 HTML，在浏览器重新打开。检查历史记录与时间码。运行时禁止联网也可完成以上操作。请勿把自己的资料库放入提交目录。

## 离线模型及目录

默认启用 R3 课程适配器。运行 python app.py --light 可使用 0.55 强度，python app.py --base 可使用基础模型。仅离线授课模式的整讲总结使用课程适配器。默认资料库位于 %LOCALAPPDATA% 下的 FrameNoteCourseR4，另外两个入口分别带 Light 和 Base 后缀。可设置 FRAMENOTE_DATA 另选资料库。离线总结仅用 CPU，最多两条线程，剩余内存过低可能暂停。请保留所有原始模型和推理库。

app.py 为本地服务，index.html 为界面。engine.py、speech.py、captions.py 与 fusion.py 完成音视频、字幕及多源对照。digest.py 与 lecture_flow.py 执行分章和选材。generation.py、lesson_staged.py、lecture_check.py 等生成并核验总结。study.py 与 exports.py 组织笔记和导出。

docs/EVALUATION.md 说明固定字幕评测的适用范围。notices/THIRD_PARTY.md 与 support/第三方许可.zip 说明第三方组件来源。示例为本地合成素材。程序使用已经训练好的适配器，不附真实课程、私人资料库或训练集。源码测试如需浏览器联调，另安装 Playwright 与 Edge 后运行 python -X utf8 test_summary_ui.py source ../ui-check。请勿直接自动发现全部 test_ 脚本，部分脚本是独立的集成测试入口。

如需打包程序，在已安装依赖的虚拟环境中运行 build.cmd。support 里的启动脚本供编译后的 Windows 目录使用。日常运行源码无需打包。

## Connect 接口验收

providers.py 负责接口配置、文本预览、请求和长文本合并。app.py 在发送前复核当前范围、文本和配置。generation.py 分别存放三种方式的草稿。切换模型后可回到原方式查看校订稿。

单元测试使用临时目录和模拟服务，无需真实密钥。安装 Playwright 与 Edge 后，可运行 python -X utf8 test_connect_ui.py source ../connect-check。该脚本使用本机回环模拟 API。如果检测到可信的本机 DeepSeek Harness，还会以临时 DSH_HOME 启动 ACP 握手，不请求真实模型。实际鉴权、可用额度、费用和外部总结质量需要自行核实。37 讲数据只适用于原 R4 的本地对照。
