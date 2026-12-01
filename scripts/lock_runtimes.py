"""生成本地模型运行环境在各平台上的锁文件（每个文件都带校验值）。

用法：uv run --no-project python scripts/lock_runtimes.py [stt|pdf] [变体…]
语音识别（stt）的变体：windows-cuda windows-cpu linux-cuda linux-cpu macos
PDF 识别（pdf）的变体：windows linux macos（PyTorch 只用 CPU 版，识别模型跑在 llama.cpp 里）
不给运行环境就两个都生成；不给变体就生成这个运行环境的全部变体。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TORCH_INDEX = "https://download.pytorch.org/whl"

# 运行环境 → 变体 → (输入文件, uv 的平台名, PyTorch 的包索引)
RUNTIMES: dict[str, dict[str, tuple[str, str, str | None]]] = {
    "stt": {
        "windows-cuda": ("torch-cuda.in", "x86_64-pc-windows-msvc", f"{TORCH_INDEX}/cu130"),
        "windows-cpu": ("torch-cpu.in", "x86_64-pc-windows-msvc", f"{TORCH_INDEX}/cpu"),
        "linux-cuda": ("torch-cuda.in", "x86_64-manylinux_2_28", f"{TORCH_INDEX}/cu130"),
        "linux-cpu": ("torch-cpu.in", "x86_64-manylinux_2_28", f"{TORCH_INDEX}/cpu"),
        "macos": ("torch-macos.in", "aarch64-apple-darwin", None),
    },
    "pdf": {
        "windows": ("base.in", "x86_64-pc-windows-msvc", f"{TORCH_INDEX}/cpu"),
        "linux": ("base.in", "x86_64-manylinux_2_28", f"{TORCH_INDEX}/cpu"),
        "macos": ("base.in", "aarch64-apple-darwin", None),
    },
}


def lock(runtime: str, variant: str) -> int:
    requirements = ROOT / "runtimes" / runtime / "requirements"
    source, platform, torch_index = RUNTIMES[runtime][variant]
    command = ["uv", "pip", "compile", str(requirements / source)]
    command += ["--python-version", "3.12", "--python-platform", platform]
    command += ["--constraints", str(requirements / "constraints.txt")]
    command += ["--generate-hashes", "--no-header", "--no-annotate", "--quiet"]
    command += ["--output-file", str(requirements / f"{variant}.txt")]
    if torch_index:
        # 只有 torch 这几个包从 PyTorch 的索引取，其余都从 PyPI 取
        command += ["--extra-index-url", torch_index, "--index-strategy", "unsafe-best-match"]
    print(f"== {runtime} {variant}", flush=True)
    env = dict(os.environ)
    if runtime == "pdf" and variant == "macos":
        # 这一版 PyTorch 在 Mac 上只有 macOS 14 及以上的包：Mac 上的 PDF 识别要求 macOS 14+
        env["MACOSX_DEPLOYMENT_TARGET"] = "14.0"
    return subprocess.run(command, check=False, env=env).returncode


def main() -> int:
    args = sys.argv[1:]
    runtimes = [args.pop(0)] if args and args[0] in RUNTIMES else list(RUNTIMES)
    codes = []
    for runtime in runtimes:
        for variant in args or list(RUNTIMES[runtime]):
            if variant in RUNTIMES[runtime]:
                codes.append(lock(runtime, variant))
    return max(codes, default=2)


if __name__ == "__main__":
    raise SystemExit(main())
