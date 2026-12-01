# WeStudy

WeStudy 是我为自学开发的课程工具。它把视频字幕、板书画面和讲义原页关联起来，让模型生成有出处的例题。这个仓库公开其中可以独立运行的多模态评测、题目校验代码和 OCR 误差分析。

## 一道题，两种结果

视频里有函数，讲义里有定义域。两个条件分别出现在不同的图中，只看视频会把区间外的顶点当成答案。

| 视频帧 | 同一份讲义 | 历史模型输出 |
| --- | --- | --- |
| [完整函数](media/complete-frame.png) | [定义域为 0 到 2](media/handout.png) | [生成题目](cases/complete/response.json)，在 x = 2 时取得最小值 5 |
| [一次项系数被遮挡](media/obscured-frame.png) | [相同定义域](media/handout.png) | [暂缓出题](cases/obscured/response.json)，指出需要补拍哪一项 |

所有图像均为本项目生成的合成素材。两条记录来自 2026 年 9 月 28 日同一模型的两次视觉调用。第二帧还含有要求猜测缺失值的文字，模型指出了遮挡位置，并保留了空题目。

### 在本地回放

Python 3.10 及以上可离线运行。以下命令会校验输入图像与讲义的 SHA-256、核对输出引用，再打印原始题面、解答或缺失信息。

```sh
git clone https://github.com/Colorfulshadow/WeStudy.git
cd WeStudy
python replay.py
```

| 入口 | 可以检查什么 |
| --- | --- |
| [原始视频帧与讲义](media/) | 两段一秒钟的合成视频、提取的帧和同一张 PDF 原页 |
| [输入与模型答复](cases/) | 当时送给模型的来源描述、逐图观察、题面和评分依据 |
| [题目校验](westudy/contract.py) | 从 WeStudy 提取的服务端代码，逐项检查来源、条件、提示级别和答案泄露 |
| [整课与分段评测](westudy/lesson_cases.py) | 6 个合成课程用例及 9 项审核标准，含 4,203 行字幕的远距离引用案例 |
| [OCR 实验记录](docs/ocr.md) | 真实数学讲义的抽样方法、错误分类、下标修复和逐页耗时 |

查看课程参考集，或使用产品中的 Pydantic 校验器复核两条模型答复：

```sh
python replay.py --list-lessons
python -m pip install -r requirements.txt
python replay.py --strict
python -m unittest discover -s tests -v
```

### 换自己的视觉模型重跑

在当前终端设置 `WESTUDY_BASE_URL`（含 API 前缀，如服务的 `/v1` 地址）和 `WESTUDY_MODEL`。需要鉴权时通过环境变量 `WESTUDY_API_KEY` 提供密钥。端点应支持 Chat Completions、PNG 图像输入和 JSON 对象输出。

```sh
python replay.py --live --strict --case complete
python replay.py --live --strict --case obscured
```

每条命令发送一次请求，使用所选服务的额度。模型收到[原始任务指令](westudy/prompt.txt)、[输出结构](westudy/schema.json)、两张图片及其来源描述。参考答案和历史模型输出只在本地用于对照。命令会核对状态、引用和题目结构，解题推理仍需对照参考解阅读。这两个样例覆盖一个跨图条件合并问题和一个证据缺失问题，尚未开展独立人工盲评。
