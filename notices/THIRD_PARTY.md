# FrameNote R4 组件与模型来源

本项目保留第三方组件的名称、作者和许可。下列许可仅适用于相应组件。解压目录的「第三方许可.zip」内另附 Python 依赖许可、FFmpeg 构建信息及语义模型说明。

| 组件 | 来源与版本 | 许可材料 |
|---|---|---|
| SenseVoiceSmall | Alibaba Group / FunAudioLLM，[原模型](https://huggingface.co/FunAudioLLM/SenseVoiceSmall)，[csukuangfj 的 sherpa-onnx 2024-07-17 INT8 转换](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17) | [FunASR 模型许可](FunASR-MODEL_LICENSE.txt) |
| Silero VAD | [Silero Team](https://github.com/snakers4/silero-vad)，[sherpa-onnx 分发的 ONNX](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) | [MIT](Silero-VAD.txt) |
| BGE-small-zh-v1.5 | [BAAI](https://huggingface.co/BAAI/bge-small-zh-v1.5)，[Xenova 量化转换](https://huggingface.co/Xenova/bge-small-zh-v1.5) | [MIT](BGE-LICENSE.txt) |
| Qwen2.5-1.5B-Instruct | [Qwen Team，GGUF Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) | [Apache 2.0](Qwen-license.txt) |
| llama.cpp | [ggml-org b13409 Windows CPU x64](https://github.com/ggml-org/llama.cpp/releases/tag/b13409) | [MIT](llama-license.txt)、[OpenMP](LICENSE-LLVM-OpenMP) |
| FFmpeg | [FFmpeg 团队](https://ffmpeg.org/)，经 imageio-ffmpeg 提供的 [Gyan essentials](https://www.gyan.dev/ffmpeg/builds/) 独立命令行程序 | [GPLv3](FFmpeg-COPYING.GPLv3)，[上游源代码](https://ffmpeg.org/download.html) |

程序本身可离线运行。以上链接供核对来源，运行时无需访问。各组件的授权条件由其上游规定。


R4 的 Windows 包还附有课程适配器 lesson19.gguf，与 Qwen2.5 1.5B 一起用于整讲总结。模型与运行库不在 Git 源码树内。仓库内的示例视频由 samples.py 在本地合成。
