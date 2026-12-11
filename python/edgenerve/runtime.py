"""High-level Python orchestration for EdgeNerve's deterministic runtime."""

from __future__ import annotations

import ctypes
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from edgenerve._native import NATIVE_LIB, FrameC


class Modality(IntEnum):
    """Sensory and token stream modalities."""

    VISION = 0
    AUDIO = 1
    IMU = 2
    TEXT = 3
    CUSTOM = 255


class PowerMode(IntEnum):
    """Closed-loop thermal & battery power states."""

    NOMINAL = 0
    BALANCED = 1
    THROTTLED = 2
    EMERGENCY = 3


@dataclass(frozen=True, slots=True)
class MediaFrame:
    """Zero-copy-ready multimodal frame descriptor."""

    seq: int
    pts_ns: int
    modality: Modality
    payload: bytes | bytearray | memoryview
    width: int = 0
    height: int = 0
    sample_rate_hz: int = 0


@dataclass(frozen=True, slots=True)
class ThermalState:
    """Current device thermal and battery telemetry."""

    soc_temp_c: float = 45.0
    battery_pct: float = 100.0


@dataclass(frozen=True, slots=True)
class GovernorPolicy:
    """Recommended execution policy produced by ThermalGovernor."""

    mode: PowerMode
    fps_scale: float
    model_tier: int


@dataclass(frozen=True, slots=True)
class DeadlineStats:
    """Deterministic scheduler telemetry."""

    total_runs: int = 0
    deadline_misses: int = 0
    max_latency_ns: int = 0
    max_jitter_ns: int = 0


class RingBuffer:
    """Bounded SPSC-semantics ring buffer backed by C++20 when compiled, else Python deque."""

    def __init__(self, capacity: int = 64) -> None:
        if capacity < 2:
            raise ValueError("capacity must be >= 2")
        self.capacity = capacity
        self._dropped = 0
        self._native_ptr: int | None = None
        self._py_buf: deque[MediaFrame] = deque()
        self._backing_refs: dict[int, bytes] = {}

        if NATIVE_LIB is not None:
            self._native_ptr = NATIVE_LIB.en_ring_create(capacity)

    @property
    def using_native(self) -> bool:
        """True if backed by the compiled C++20 SPSC ring buffer."""
        return self._native_ptr is not None

    @property
    def dropped_count(self) -> int:
        if self._native_ptr is not None and NATIVE_LIB is not None:
            return int(NATIVE_LIB.en_ring_dropped(self._native_ptr))
        return self._dropped

    def __len__(self) -> int:
        if self._native_ptr is not None and NATIVE_LIB is not None:
            return int(NATIVE_LIB.en_ring_size(self._native_ptr))
        return len(self._py_buf)

    def try_push(self, frame: MediaFrame) -> bool:
        """Push a frame without blocking. Returns False and increments dropped_count if full."""
        if self._native_ptr is not None and NATIVE_LIB is not None:
            raw = bytes(frame.payload)
            arr = (ctypes.c_uint8 * len(raw)).from_buffer_copy(raw)
            self._backing_refs[frame.seq] = raw
            c_frame = FrameC(
                seq=frame.seq,
                pts_ns=frame.pts_ns,
                modality=int(frame.modality),
                data=arr,
                byte_len=len(raw),
                width=frame.width,
                height=frame.height,
                sample_rate_hz=frame.sample_rate_hz,
            )
            ok = bool(NATIVE_LIB.en_ring_push(self._native_ptr, ctypes.byref(c_frame)))
            if not ok:
                self._backing_refs.pop(frame.seq, None)
            return ok

        if len(self._py_buf) >= self.capacity - 1:
            self._dropped += 1
            return False
        self._py_buf.append(frame)
        return True

    def try_pop(self) -> MediaFrame | None:
        """Pop the oldest frame, or None if empty."""
        if self._native_ptr is not None and NATIVE_LIB is not None:
            out = FrameC()
            if not NATIVE_LIB.en_ring_pop(self._native_ptr, ctypes.byref(out)):
                return None
            raw = self._backing_refs.pop(out.seq, b"")
            return MediaFrame(
                seq=int(out.seq),
                pts_ns=int(out.pts_ns),
                modality=Modality(out.modality),
                payload=raw,
                width=int(out.width),
                height=int(out.height),
                sample_rate_hz=int(out.sample_rate_hz),
            )

        if not self._py_buf:
            return None
        return self._py_buf.popleft()

    def close(self) -> None:
        if self._native_ptr is not None and NATIVE_LIB is not None:
            NATIVE_LIB.en_ring_destroy(self._native_ptr)
            self._native_ptr = None


class ThermalGovernor:
    """Closed-loop thermal/battery governor with hysteresis."""

    def __init__(self, max_temp_c: float = 80.0, hysteresis_c: float = 3.0) -> None:
        self.max_temp_c = max_temp_c
        self.hysteresis_c = hysteresis_c
        self._mode = PowerMode.NOMINAL
        self._native_ptr: int | None = None
        if NATIVE_LIB is not None:
            self._native_ptr = NATIVE_LIB.en_governor_create(max_temp_c, hysteresis_c)

    @property
    def mode(self) -> PowerMode:
        return self._mode

    def update(self, state: ThermalState) -> GovernorPolicy:
        """Update thermal/battery state and return the active GovernorPolicy."""
        if self._native_ptr is not None and NATIVE_LIB is not None:
            pol = NATIVE_LIB.en_governor_update(
                self._native_ptr, state.soc_temp_c, state.battery_pct
            )
            self._mode = PowerMode(pol.mode)
            return GovernorPolicy(
                mode=self._mode,
                fps_scale=float(pol.fps_scale),
                model_tier=int(pol.model_tier),
            )

        emergency_temp = self.max_temp_c + 8.0
        balanced_temp = self.max_temp_c - 10.0

        if state.soc_temp_c >= emergency_temp or state.battery_pct <= 5.0:
            self._mode = PowerMode.EMERGENCY
        elif state.soc_temp_c >= self.max_temp_c or state.battery_pct <= 15.0:
            if (
                self._mode != PowerMode.EMERGENCY
                or state.soc_temp_c <= emergency_temp - self.hysteresis_c
            ):
                self._mode = PowerMode.THROTTLED
        elif state.soc_temp_c >= balanced_temp or state.battery_pct <= 35.0:
            if self._mode == PowerMode.THROTTLED and state.soc_temp_c > (
                self.max_temp_c - self.hysteresis_c
            ):
                self._mode = PowerMode.THROTTLED
            elif self._mode == PowerMode.EMERGENCY and state.soc_temp_c > (
                emergency_temp - self.hysteresis_c
            ):
                self._mode = PowerMode.EMERGENCY
            else:
                self._mode = PowerMode.BALANCED
        else:
            if self._mode == PowerMode.NOMINAL or state.soc_temp_c <= (
                balanced_temp - self.hysteresis_c
            ):
                self._mode = PowerMode.NOMINAL

        return self.current_policy()

    def current_policy(self) -> GovernorPolicy:
        if self._mode == PowerMode.NOMINAL:
            return GovernorPolicy(PowerMode.NOMINAL, 1.0, 2)
        if self._mode == PowerMode.BALANCED:
            return GovernorPolicy(PowerMode.BALANCED, 0.75, 1)
        if self._mode == PowerMode.THROTTLED:
            return GovernorPolicy(PowerMode.THROTTLED, 0.5, 1)
        return GovernorPolicy(PowerMode.EMERGENCY, 0.25, 0)

    def close(self) -> None:
        if self._native_ptr is not None and NATIVE_LIB is not None:
            NATIVE_LIB.en_governor_destroy(self._native_ptr)
            self._native_ptr = None


@dataclass
class _TaskEntry:
    name: str
    deadline_ns: int
    priority: int
    fn: Callable[[MediaFrame], Any]
    last_latency_ns: int = 0


class DeadlineScheduler:
    """Deterministic priority + earliest-deadline-first task scheduler."""

    def __init__(self) -> None:
        self._tasks: list[_TaskEntry] = []
        self._total_runs = 0
        self._deadline_misses = 0
        self._max_latency_ns = 0
        self._max_jitter_ns = 0

    def register(
        self,
        name: str,
        fn: Callable[[MediaFrame], Any],
        *,
        deadline_ms: float = 16.0,
        priority: int = 0,
    ) -> None:
        self._tasks.append(
            _TaskEntry(
                name=name,
                deadline_ns=int(deadline_ms * 1_000_000),
                priority=priority,
                fn=fn,
            )
        )

    def run_for_frame(self, frame: MediaFrame) -> dict[str, Any]:
        """Execute all registered tasks for `frame` in deterministic priority/deadline order."""
        ordered = sorted(self._tasks, key=lambda t: (-t.priority, t.deadline_ns))
        outputs: dict[str, Any] = {}
        for task in ordered:
            t0 = time.perf_counter_ns()
            outputs[task.name] = task.fn(frame)
            elapsed_ns = time.perf_counter_ns() - t0

            self._total_runs += 1
            if task.deadline_ns > 0 and elapsed_ns > task.deadline_ns:
                self._deadline_misses += 1
            if elapsed_ns > self._max_latency_ns:
                self._max_latency_ns = elapsed_ns
            if task.last_latency_ns > 0:
                jitter = abs(elapsed_ns - task.last_latency_ns)
                if jitter > self._max_jitter_ns:
                    self._max_jitter_ns = jitter
            task.last_latency_ns = elapsed_ns
        return outputs

    def stats(self) -> DeadlineStats:
        return DeadlineStats(
            total_runs=self._total_runs,
            deadline_misses=self._deadline_misses,
            max_latency_ns=self._max_latency_ns,
            max_jitter_ns=self._max_jitter_ns,
        )


class AgentRuntime:
    """Unified deterministic runtime combining RingBuffer, DeadlineScheduler, and ThermalGovernor."""

    def __init__(
        self,
        *,
        ring_capacity: int = 64,
        max_temp_c: float = 80.0,
        hysteresis_c: float = 3.0,
    ) -> None:
        self.ring = RingBuffer(capacity=ring_capacity)
        self.scheduler = DeadlineScheduler()
        self.governor = ThermalGovernor(max_temp_c=max_temp_c, hysteresis_c=hysteresis_c)
        self._seq = 0

    def task(
        self,
        *,
        name: str,
        deadline_ms: float = 16.0,
        priority: int = 0,
    ) -> Callable[[Callable[[MediaFrame], Any]], Callable[[MediaFrame], Any]]:
        """Decorator registering a deterministic sensory/agent task."""

        def decorator(fn: Callable[[MediaFrame], Any]) -> Callable[[MediaFrame], Any]:
            self.scheduler.register(name, fn, deadline_ms=deadline_ms, priority=priority)
            return fn

        return decorator

    def push_frame(
        self,
        modality: Modality,
        payload: bytes | bytearray | memoryview,
        *,
        pts_ns: int | None = None,
        width: int = 0,
        height: int = 0,
        sample_rate_hz: int = 0,
    ) -> bool:
        self._seq += 1
        frame = MediaFrame(
            seq=self._seq,
            pts_ns=pts_ns if pts_ns is not None else time.monotonic_ns(),
            modality=modality,
            payload=payload,
            width=width,
            height=height,
            sample_rate_hz=sample_rate_hz,
        )
        return self.ring.try_push(frame)

    def update_thermals(self, state: ThermalState) -> PowerMode:
        return self.governor.update(state).mode

    def step(self) -> list[dict[str, Any]]:
        """Drain available frames and execute scheduled tasks deterministically."""
        results: list[dict[str, Any]] = []
        while (frame := self.ring.try_pop()) is not None:
            results.append(self.scheduler.run_for_frame(frame))
        return results
