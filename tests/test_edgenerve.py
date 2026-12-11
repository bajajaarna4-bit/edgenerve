"""Unit tests for EdgeNerve runtime, ring buffer, scheduler, and thermal governor."""

from edgenerve import (
    AgentRuntime,
    MediaFrame,
    Modality,
    PowerMode,
    RingBuffer,
    ThermalGovernor,
    ThermalState,
)


def test_ring_buffer_backpressure_and_drop_count() -> None:
    rb = RingBuffer(capacity=4)
    f1 = MediaFrame(seq=1, pts_ns=100, modality=Modality.VISION, payload=b"a")
    f2 = MediaFrame(seq=2, pts_ns=200, modality=Modality.AUDIO, payload=b"b")
    f3 = MediaFrame(seq=3, pts_ns=300, modality=Modality.IMU, payload=b"c")
    f4 = MediaFrame(seq=4, pts_ns=400, modality=Modality.TEXT, payload=b"d")

    assert rb.try_push(f1) is True
    assert rb.try_push(f2) is True
    assert rb.try_push(f3) is True
    assert rb.try_push(f4) is False  # capacity-1 sentinel
    assert rb.dropped_count == 1
    assert len(rb) == 3

    assert rb.try_pop() == f1
    assert rb.try_pop() == f2
    assert rb.try_pop() == f3
    assert rb.try_pop() is None


def test_thermal_governor_hysteresis_and_battery() -> None:
    gov = ThermalGovernor(max_temp_c=80.0, hysteresis_c=3.0)

    assert gov.update(ThermalState(soc_temp_c=50.0, battery_pct=90.0)).mode == PowerMode.NOMINAL
    assert gov.update(ThermalState(soc_temp_c=81.0, battery_pct=90.0)).mode == PowerMode.THROTTLED
    # Remains THROTTLED inside hysteresis band (80 - 3 = 77C)
    assert gov.update(ThermalState(soc_temp_c=78.5, battery_pct=90.0)).mode == PowerMode.THROTTLED
    assert gov.update(ThermalState(soc_temp_c=60.0, battery_pct=90.0)).mode == PowerMode.NOMINAL

    # Critical battery forces EMERGENCY
    pol = gov.update(ThermalState(soc_temp_c=45.0, battery_pct=4.0))
    assert pol.mode == PowerMode.EMERGENCY
    assert pol.model_tier == 0
    assert pol.fps_scale == 0.25


def test_agent_runtime_deterministic_order_and_stats() -> None:
    rt = AgentRuntime(ring_capacity=16, max_temp_c=80.0)
    execution_order: list[str] = []

    @rt.task(name="low_prio", deadline_ms=10.0, priority=1)
    def low_task(frame: MediaFrame) -> int:
        execution_order.append("low_prio")
        return frame.seq

    @rt.task(name="high_tight", deadline_ms=5.0, priority=10)
    def high_tight(frame: MediaFrame) -> int:
        execution_order.append("high_tight")
        return frame.seq * 10

    @rt.task(name="high_loose", deadline_ms=20.0, priority=10)
    def high_loose(frame: MediaFrame) -> int:
        execution_order.append("high_loose")
        return frame.seq * 100

    assert rt.push_frame(Modality.VISION, b"\x01\x02", width=640, height=480)
    results = rt.step()

    assert len(results) == 1
    assert execution_order == ["high_tight", "high_loose", "low_prio"]
    assert results[0] == {"high_tight": 10, "high_loose": 100, "low_prio": 1}

    stats = rt.scheduler.stats()
    assert stats.total_runs == 3
    assert stats.deadline_misses == 0
