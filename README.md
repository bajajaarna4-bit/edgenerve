# EdgeNerve

**Deterministic real-time multimodal & agent runtime — C++20 lock-free core with Python orchestration.**

## Why EdgeNerve?

Real-time embodied, robotics, AR, and voice/video agents hit a wall in pure Python:
- **Unpredictable tail latency**: GC pauses and lock contention break 10–30ms sensory loops.
- **Copy-heavy pipelines**: Passing camera frames, audio buffers, and IMU packets across stages burns memory bandwidth.
- **No thermal/energy closed loop**: Edge SoCs silently thermally throttle and blow deadlines instead of gracefully degrading model tier or frame rate.

`EdgeNerve` splits the problem cleanly:
- **C++20 Hot Path (`cpp/`)**:
  - `SpscRingBuffer<T, Capacity>`: Wait-free single-producer/single-consumer ring buffer with cache-line padding (`alignas(64)`) to prevent false sharing.
  - `MediaFrame`: Zero-copy descriptor for typed multimodal payloads (vision, audio, IMU, tokens) with monotonic presentation timestamps (`pts_ns`).
  - `DeadlineScheduler`: Deterministic priority + deadline scheduler tracking jitter and deadline misses (`DeadlineStats`).
  - `ThermalGovernor`: Closed-loop thermal/battery policy engine selecting `PowerMode` (`NOMINAL`, `BALANCED`, `THROTTLED`, `EMERGENCY`) with hysteresis to prevent mode flapping.
- **C ABI (`edgenerve_c.h`) + Python Bindings (`python/edgenerve/`)**:
  - Automatically loads `libedgenerve` / `edgenerve.dll` via `ctypes` when compiled, with an API-identical pure-Python fallback for rapid prototyping and environments without a C++ toolchain.

## Building the C++20 Core & Tests

```bash
cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build --output-on-failure
```

## Python Quickstart

```python
from edgenerve import (
    AgentRuntime,
    Modality,
    PowerMode,
    ThermalState,
)

runtime = AgentRuntime(ring_capacity=64, max_temp_c=80.0)

@runtime.task(name="vision_ingest", deadline_ms=16.0, priority=10)
def on_frame(frame):
    return f"processed:{frame.seq}:{frame.modality.value}"

runtime.push_frame(Modality.VISION, b"\x00\x01\x02\x03", pts_ns=1_000_000)
mode = runtime.update_thermals(ThermalState(soc_temp_c=83.0, battery_pct=25.0))
assert mode in (PowerMode.THROTTLED, PowerMode.EMERGENCY)

results = runtime.step()
print(results, runtime.scheduler.stats())
```

## License

Apache-2.0
