"""语音识别子进程。主程序启动它，一行一个 JSON 地对话：

    启动后       → {"ready": true, "device": "cuda:0", "device_name": "NVIDIA …"}
    ← {"audio": "窗口.wav", "hotwords": "洛必达 泰勒公式"}
    → {"segments": [{"start_ms": 0, "end_ms": 2300, "text": "……"}]}   或   {"error": "……"}

模型只从本地目录加载，不联网。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from .align import cut_subtitles, jieba_word_ends, timed_tokens

ROLES = ("seaco-paraformer", "fsmn-vad", "ct-punc")
BATCH_SIZE_S = 240


def pick_device(requested: str) -> tuple[str, str]:
    """（设备，给人看的名字）。auto：有 NVIDIA 显卡用显卡，否则用 CPU。"""
    import torch

    if requested != "cpu" and torch.cuda.is_available():
        return "cuda:0", torch.cuda.get_device_name(0)
    if requested == "mps" and torch.backends.mps.is_available():
        return "mps", "Apple 芯片"
    return "cpu", "CPU"


def load_model(models: Path, device: str) -> Any:
    from funasr import AutoModel

    return AutoModel(
        model=str(models / "seaco-paraformer"),
        vad_model=str(models / "fsmn-vad"),
        punc_model=str(models / "ct-punc"),
        device=device,
        disable_update=True,
        log_level="ERROR",
    )


def transcribe(model: Any, audio: str, hotwords: str, word_ends: Any) -> list[dict[str, Any]]:
    documents = model.generate(
        input=audio,
        hotword=hotwords or None,
        batch_size_s=BATCH_SIZE_S,
        sentence_timestamp=False,
        return_raw_text=True,
        disable_pbar=True,
    )
    segments: list[dict[str, Any]] = []
    for document in documents or []:
        segments.extend(cut_subtitles(timed_tokens(document), hotwords, word_ends))
    return segments


def main() -> int:
    parser = argparse.ArgumentParser(prog="westudy_stt")
    parser.add_argument("--models", required=True, help="三个模型所在的目录")
    parser.add_argument("--device", default="auto", choices=["auto", "cpu", "mps"])
    parser.add_argument("--check", action="store_true", help="只加载模型、报告设备，然后退出")
    args = parser.parse_args()

    # 库打印的东西一律去 stderr，stdout 只留给协议
    protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "MODELSCOPE_OFFLINE"):
        os.environ[name] = "1"

    def send(message: dict[str, Any]) -> None:
        protocol.write(json.dumps(message, ensure_ascii=False) + "\n")
        protocol.flush()

    models = Path(args.models)
    missing = [role for role in ROLES if not (models / role / "model.pt").is_file()]
    if missing:
        send({"ready": False, "error": f"缺少模型：{'、'.join(missing)}"})
        return 2
    try:
        device, device_name = pick_device(args.device)
        model = load_model(models, device)
    except Exception as exc:  # 加载失败的原因五花八门，原样报给主程序
        send({"ready": False, "error": f"{type(exc).__name__}: {exc}"})
        return 3
    send({"ready": True, "device": device, "device_name": device_name})
    if args.check:
        return 0

    word_ends = jieba_word_ends()
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            segments = transcribe(model, request["audio"], request.get("hotwords", ""), word_ends)
            send({"segments": segments})
        except Exception as exc:
            send({"error": f"{type(exc).__name__}: {exc}"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
