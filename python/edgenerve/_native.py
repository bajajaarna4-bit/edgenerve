"""Optional ctypes bridge to the compiled C++20 `edgenerve` shared library."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path


class FrameC(ctypes.Structure):
    _fields_ = [
        ("seq", ctypes.c_uint64),
        ("pts_ns", ctypes.c_int64),
        ("modality", ctypes.c_uint8),
        ("data", ctypes.POINTER(ctypes.c_uint8)),
        ("byte_len", ctypes.c_size_t),
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("sample_rate_hz", ctypes.c_uint32),
    ]


class PolicyC(ctypes.Structure):
    _fields_ = [
        ("mode", ctypes.c_uint8),
        ("fps_scale", ctypes.c_double),
        ("model_tier", ctypes.c_uint8),
    ]


def _candidate_library_paths() -> list[Path]:
    env_path = os.environ.get("EDGENERVE_LIB")
    candidates: list[Path] = []
    if env_path:
        candidates.append(Path(env_path))
    root = Path(__file__).resolve().parents[2]
    for name in ("edgenerve.dll", "libedgenerve.so", "libedgenerve.dylib"):
        candidates.append(root / "build" / name)
        candidates.append(root / "build" / "Release" / name)
        candidates.append(Path(__file__).resolve().parent / name)
    return candidates


def load_native() -> ctypes.CDLL | None:
    """Load the compiled C++20 shared library if available, otherwise return None."""
    for path in _candidate_library_paths():
        if path.is_file():
            lib = ctypes.CDLL(str(path))
            lib.en_ring_create.argtypes = [ctypes.c_size_t]
            lib.en_ring_create.restype = ctypes.c_void_p
            lib.en_ring_destroy.argtypes = [ctypes.c_void_p]
            lib.en_ring_push.argtypes = [ctypes.c_void_p, ctypes.POINTER(FrameC)]
            lib.en_ring_push.restype = ctypes.c_int
            lib.en_ring_pop.argtypes = [ctypes.c_void_p, ctypes.POINTER(FrameC)]
            lib.en_ring_pop.restype = ctypes.c_int
            lib.en_ring_size.argtypes = [ctypes.c_void_p]
            lib.en_ring_size.restype = ctypes.c_size_t
            lib.en_ring_dropped.argtypes = [ctypes.c_void_p]
            lib.en_ring_dropped.restype = ctypes.c_uint64
            lib.en_governor_create.argtypes = [ctypes.c_double, ctypes.c_double]
            lib.en_governor_create.restype = ctypes.c_void_p
            lib.en_governor_destroy.argtypes = [ctypes.c_void_p]
            lib.en_governor_update.argtypes = [
                ctypes.c_void_p,
                ctypes.c_double,
                ctypes.c_double,
            ]
            lib.en_governor_update.restype = PolicyC
            return lib
    return None


NATIVE_LIB: ctypes.CDLL | None = load_native()
