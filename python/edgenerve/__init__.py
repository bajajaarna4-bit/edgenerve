"""EdgeNerve: Deterministic real-time multimodal & agent runtime."""

from edgenerve._native import NATIVE_LIB
from edgenerve.runtime import (
    AgentRuntime,
    DeadlineScheduler,
    DeadlineStats,
    GovernorPolicy,
    MediaFrame,
    Modality,
    PowerMode,
    RingBuffer,
    ThermalGovernor,
    ThermalState,
)

__all__ = [
    "NATIVE_LIB",
    "AgentRuntime",
    "DeadlineScheduler",
    "DeadlineStats",
    "GovernorPolicy",
    "MediaFrame",
    "Modality",
    "PowerMode",
    "RingBuffer",
    "ThermalGovernor",
    "ThermalState",
]

__version__ = "0.1.0"
