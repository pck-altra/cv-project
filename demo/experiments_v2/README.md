# 循迹 V2 复现说明

[课堂演示入口](http://127.0.0.1:18645/) · [独立工作台](http://127.0.0.1:18645/workbench.html) · [演示操作说明](../classroom/README.md)

## 运行入口

双击上一级目录的 [启动演示.command](../启动演示.command)，打开 [工作台](http://127.0.0.1:18645/#demo) 或 [版本对照](http://127.0.0.1:18645/comparison.html)。旧标签页需刷新一次。运行环境沿用原项目的 Python 3.13、CLIP 与 Qwen3-VL-2B-Instruct Q4_K_M，详见 [演示说明](../通用视频问答演示指南.md)。

1. 选择场景和「选择实验题与提问时刻」。页面将视频定位到实验所用截止时间，自动填入原问题。
2. 点击「问到此刻」做实时推理。「分析至片尾」会改变前缀题的可见范围。点击「查看前后对照」载入当前策略对应的冻结记录，使用题库原问题，不发送现场推理请求。下拉选项旁的对照按钮用于实验题，上方「回放实测记录」仍为六个场景的原演示问题。
3. 右侧按阶段显示检索区间、输入帧、初答、逐条核验、保护原因、回看、联合复验及合成决策。比较 T1 的页码定位、K2 的跨段输入、P4 的拒答保护和 S2 的末段回看。点击左侧柱状图检查选帧原因。历史实验不需要重新推理即可离线查看 [本地看板](改进前后对照.html)。

## 代码

- [evidence_router.py](../evidence_router.py) 将自然语言问题映射到时间窗口。支持秒级定位、页码、开头、末尾、先后关系和首次局部变化。页码来自相邻候选缩略图的变化与静态条件，非 OCR 页码识别。默认保留当前帧与 CLIP 相关帧。页面定位没有关键帧时可回到候选池，指定时刻可直接读取原视频。
- [verification.py](../verification.py) 分开回答显式的多问句，按原文句界提取最多三条待核验陈述。拒绝把不确定回答重写成肯定句。长回答超过 70 字且不含拒答信号时，以结构化简答重试。首次核验沿用相同时间范围的原始证据，新上下文独立观察。对少量高风险前提改用开放式观察。数字、文件名和编号有独立复现检查。
- 对明确拒答，不调用视觉复验或回看，最终保留不确定性并去掉未经确认的附加描述。播放未结束且命中后续时间表达时先返回等待，用户继续播放后再问。等待使用播放进度元数据，不读取未来图像。该策略面向文件流演示，不能推断真实直播何时结束。
- 首验与复验联合判定。支持加不足保留原陈述，任一冲突降为不确定，两轮不足拒答。不直接把复核观察当作最终答案。此策略减少凭空补写，但不主动生成更正后的新答案。
- [semantic/ui.js](../semantic/ui.js) 负责呈现事件。对照数据由 compare.py 生成，读取路径和现场推理分离。输入给现场推理的只有当前问题、视频 ID、时间、采样策略和是否强制回看。

## 复核已有结果

在 demo 目录下运行，前三条只校验或汇总已有记录。compare.py 同时刷新演示系统的实验题、压缩记录解包后的静态回放与版本看板。

```sh
.runtime/vision/bin/python -B experiments_v2/test_v2.py
.runtime/vision/bin/python -B experiments_v2/analyze.py
.runtime/vision/bin/python -B experiments_v2/extra_review.py
.runtime/vision/bin/python -B experiments_v2/compare.py
.runtime/vision/bin/python -B verify_semantic.py
```

## 重新推理

保持服务运行。从 demo 目录执行下列命令。run.py 和 extra.py 支持断点续跑，默认跳过已有文件。要重新推理请复制 experiments_v2 到同级新目录，在副本内移走 raw、extra_raw 和旧评分，把命令中的目录换为副本。refresh.py 会更新六份演示快照。不要把新回答套用到旧评分上。

```sh
.runtime/vision/bin/python -B experiments_v2/run.py
.runtime/vision/bin/python -B experiments_v2/analyze.py --review
.runtime/vision/bin/python -B experiments_v2/extra.py
.runtime/vision/bin/python -B experiments_v2/extra_review.py --review
.runtime/vision/bin/python -B experiments_v2/refresh.py
```

30 道原题保留首轮 [评分口径](../experiments/README.md)，单题核心事实计分。grades.tsv 四列依次为题号、输出指纹、四位判定、依据。四位顺序为等间隔初答、等间隔最终、主动初答、主动最终。新题 extra_grades.tsv 两位分别为旧版最终和新版最终。C 正确、W 错误、H 无依据断言、R 拒答、M 未作答。参考答案不参与检索、生成或核验。所有标注均为本次逐题对照画面的单次复核，未做独立双人盲评。

## 数据边界

- baseline.sha256 校验上一轮 60 条原始记录及对应题目、打分和回答，旧源码快照在 [baseline](../experiments/baseline)。V1 原题复用此前实测。V2 正式 raw 只收录确定最终代码后从空目录运行的结果。pilot、development 为修改中的调试记录，均不纳入分析。
- extra.tsv 的 12 道新问题使用同一批视频、仅测主动采样。extra.py 在相同 Memory 上分别调用旧版与新版 pipeline，交替先后次序。旧版从冻结的 verification.py 动态加载，底层语义采样文件与首轮相同。两组均使用实际模型，等待分支不调用视觉生成。
- 原题观察过失败案例，对照属于开发集回归。新增问题也未跨视频。问题间相关，没有据此推断总体显著性。耗时只作说明，拒答跳过了部分调用。没有重测采样脉冲，因为底层采样器未变，V2 分析中的脉冲表沿用首轮数据。

正式批次的问答代码保存于 verification_frozen.py。部署前又对含多个问句且后续子问以“后来”开头的场景补充了末段定位，重新生成了电脑操作回放。已检查全部 42 道实验题均只含单个问句，不会进入此分支。改动与验证记录的差异可用 `diff -u experiments_v2/verification_frozen.py verification.py` 核对。
