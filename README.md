# 流式视频MLLM主动感知与幻觉检测研究

用视频文件模拟实时视频流。用户在任意时刻提问，系统只读取截至该时刻的画面，展示采样帧、初始回答、原子事实、检索证据、核验结果、回看过程和最终回答。当前版本只分析画面，不处理音频。

**项目入口在 [demo/](demo/)**。现场问答请运行 [启动演示.command](demo/启动演示.command)。只想浏览课件时，下载或克隆仓库后直接打开 [课堂演示.html](demo/课堂演示.html)，无需安装模型。

![问答工作台](demo/experiments_v2/工作台预览.png)

## 首次启动（macOS）

先安装 [Homebrew](https://brew.sh/)，确保终端可以运行 brew。建议预留至少 5 GB 可用空间。首次安装需要访问 GitHub、Python 软件源及 Hugging Face。

~~~bash
brew install git uv llama.cpp
git clone https://github.com/pck-altra/cv-project.git
cd cv-project
zsh demo/启动演示.command
~~~

脚本自动建立 Python 3.13 环境，安装 [依赖](demo/requirements.txt)，下载并校验 Qwen3-VL-2B-Instruct Q4_K_M、视觉投影模型、CLIP 图像与文本编码器及分词器。环境和模型缓存在 demo/.runtime/，不随仓库上传。推理在本机完成，无需 API 密钥。

保持终端开启，等待浏览器自动打开。以后在项目根目录执行最后一条命令，或在 Finder 中双击 demo/启动演示.command。若不希望自动打开浏览器，可用以下命令。

~~~bash
NO_BROWSER=1 zsh demo/启动演示.command
~~~

| 页面 | 用途 |
| --- | --- |
| [课堂演示](http://127.0.0.1:18645/) | 左右方向键翻页，F 切换全屏 |
| [演示环节](http://127.0.0.1:18645/#demo) | 在课件内操作问答系统 |
| [独立工作台](http://127.0.0.1:18645/workbench.html) | 选择内置视频或上传自己的视频，查看证据 |
| [V1 与 V2 对照](http://127.0.0.1:18645/comparison.html) | 查看已保存的实验记录和指标 |

### 第一次提问

1. 在独立工作台选择课件视频和实验题 T1。页面会填入问题并定位到实验的提问时刻。
2. 点击「问到此刻」，查看模型收到的帧是否覆盖第二页，再核对回答与画面上的 960 × 540 是否一致。「分析至片尾」会改变模型可见的时间范围。
3. 点击「查看前后对照」读取同题的历史记录，对比两个版本的证据。也可以选择 P4 观察证据不足时的拒答保护。历史回放不会重新运行模型。

### 检查与停止

另开终端检查服务。返回的 ready 为 true 表示已就绪。

~~~bash
curl -fsS http://127.0.0.1:18645/health
~~~

- 在启动服务的终端按 Ctrl+C 停止。重复启动时脚本会复用已运行的演示服务。
- 若找不到 llama-server 或 uv，检查 Homebrew 安装结果，用 command -v llama-server 和 command -v uv 确认路径。
- 若模型下载中断，检查 Hugging Face 网络连接后重新启动，脚本会尝试断点续传。
- 若页面无法访问，检查启动日志，并查看本机模型服务（18644）及网页服务（18645）的端口占用情况。

~~~bash
lsof -nP -iTCP:18644 -iTCP:18645 -sTCP:LISTEN
~~~

## 系统实现

![项目架构](demo/classroom/architecture.svg)

| 模块 | 主要实现 |
| --- | --- |
| 主动采样与分层视觉记忆 | [semantic_memory.py](demo/semantic_memory.py) 提取视觉特征，保存候选帧、关键帧与片段信息 |
| 时间与证据检索 | [evidence_router.py](demo/evidence_router.py) 根据问题定位时间窗口，组织模型输入 |
| 事实核验与回答保护 | [verification.py](demo/verification.py) 判断证据是否支持各项事实，约束答案改写 |
| 问答与自适应回看 | [semantic_server.py](demo/semantic_server.py) 串联检索、推理、回看与复验 |
| 课堂展示 | [classroom/](demo/classroom/) 存放课件源码，[semantic/](demo/semantic/) 存放工作台和演示素材 |

## 测试与复现

完成首次启动后，在项目根目录另开终端。第一项是离线单元测试，后两项需要服务运行。最后一项会实际调用模型，耗时较长。

~~~bash
cd demo
.runtime/vision/bin/python -B experiments_v2/test_v2.py
.runtime/vision/bin/python -B verify_semantic.py
.runtime/vision/bin/python -B verify_semantic.py --live
~~~

修改课件源码后，在 demo 目录运行以下命令重新生成页面。

~~~bash
.runtime/vision/bin/python -B classroom/build.py
~~~

六段视频的 30 道原题用于开发和对照。在主动采样条件下，核验后答对的题数从 V1 的 16/30 提高至 V2 的 29/30。同一批视频的 12 道补充题上，结果从 10/12 降至 9/12。原题结果不能直接外推到新视频。

- [初版实验报告](demo/experiments/实验报告.md) · [改进前后分析](demo/experiments_v2/改进报告.md) · [实验复现步骤](demo/experiments_v2/README.md)
- [课堂操作指南](demo/classroom/README.md) · [视频来源、使用条件与演示说明](demo/通用视频问答演示指南.md) · [项目创新点](项目创新点与传统CV对比.md)

使用或转载视频和模型时，请分别遵守原始素材与模型的许可条件。
