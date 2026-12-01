"""子进程跟着服务一起退出。

服务被直接结束时（计划任务“停止”、崩溃、关机）走不到清理代码，它启动的 FFmpeg、语音识别、PDF 识别
就成了没人管的孤儿：继续占着 CPU，还锁着安装目录里的 ffmpeg.exe，让更新失败。

Windows 上把这些子进程放进一个“作业对象”，设成“最后一个句柄关闭时结束里面的所有进程”。句柄只有
本进程持有，本进程不管怎么退出，系统都会关掉句柄，子进程随之结束。其他系统上什么也不做。
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading

log = logging.getLogger("westudy.children")

_lock = threading.Lock()
_job: int | None = None
_failed = False

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9

    class _IoCounters(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_ulonglong)
            for name in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )
        ]

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

    def _create_job() -> int:
        job = _kernel32.CreateJobObjectW(None, None)
        if not job:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = _kernel32.SetInformationJobObject(
            job, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info), ctypes.sizeof(info)
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        return int(job)

    def _assign(job: int, process: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
        # Popen 在 Windows 上把进程句柄放在 _handle 里，没有公开的取法
        handle = int(getattr(process, "_handle"))  # noqa: B009
        if not _kernel32.AssignProcessToJobObject(job, handle):
            raise ctypes.WinError(ctypes.get_last_error())


def adopt(process: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
    """让这个子进程在本进程退出时一起结束。做不到时只记日志，不影响子进程本身。"""
    global _job, _failed
    if sys.platform != "win32":
        return
    with _lock:
        if _failed:
            return
        try:
            if _job is None:
                _job = _create_job()
            _assign(_job, process)
        except OSError as exc:
            # 比如本进程所在的作业不允许再嵌套（很旧的 Windows）；那就和以前一样
            _failed = True
            log.warning("子进程没能跟服务绑定，服务被直接结束时它们会留下：%s", exc)
