"""Isolated Windows process launcher. Run this script in a dedicated Python process."""

import ctypes
import subprocess
import sys
from pathlib import Path

if sys.platform == "win32":
    from ctypes import WinDLL, WinError, get_last_error
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPVOID


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("per_process_user_time", ctypes.c_int64),
        ("per_job_user_time", ctypes.c_int64),
        ("limit_flags", ctypes.c_uint32),
        ("minimum_working_set", ctypes.c_size_t),
        ("maximum_working_set", ctypes.c_size_t),
        ("active_process_limit", ctypes.c_uint32),
        ("affinity", ctypes.c_size_t),
        ("priority_class", ctypes.c_uint32),
        ("scheduling_class", ctypes.c_uint32),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits),
        ("io_counters", ctypes.c_uint64 * 6),
        ("process_memory", ctypes.c_size_t),
        ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t),
        ("peak_job_memory", ctypes.c_size_t),
    ]


if sys.platform == "win32":

    def _join_job() -> None:
        kernel = WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.argtypes = [LPVOID, LPCWSTR]
        kernel.CreateJobObjectW.restype = HANDLE
        kernel.GetCurrentProcess.argtypes = []
        kernel.GetCurrentProcess.restype = HANDLE
        kernel.SetInformationJobObject.argtypes = [HANDLE, ctypes.c_int, LPVOID, DWORD]
        kernel.SetInformationJobObject.restype = BOOL
        kernel.AssignProcessToJobObject.argtypes = [HANDLE, HANDLE]
        kernel.AssignProcessToJobObject.restype = BOOL
        kernel.CloseHandle.argtypes = [HANDLE]
        kernel.CloseHandle.restype = BOOL

        job = kernel.CreateJobObjectW(None, None)  # Anonymous and non-inheritable.
        if not job:
            raise WinError(get_last_error())
        limits = _ExtendedLimits()
        limits.basic.limit_flags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        extended_limit_information = 9
        if not kernel.SetInformationJobObject(
            job, extended_limit_information, ctypes.byref(limits), ctypes.sizeof(limits)
        ) or not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
            error = WinError(get_last_error())
            kernel.CloseHandle(job)
            raise error
        # Keep the single handle open until this launcher exits. Its children
        # inherit job membership, but not the handle that keeps the job alive.

else:

    def _join_job() -> None:
        raise OSError("Windows job objects are unavailable")


def main(args: list[str]) -> int:
    if args != ["--probe"] and len(args) < 2:
        return 2
    try:
        _join_job()
        if args == ["--probe"]:
            return 0
        started, *command = args
        process = subprocess.Popen(command)
        Path(started).touch(exist_ok=False)
        return process.wait()
    except OSError:
        print("OpenCard Windows process launcher failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
