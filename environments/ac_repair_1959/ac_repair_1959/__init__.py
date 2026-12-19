"""ac-repair-1959: Source2Agent verifiers.v1 Prime Model Factory taskset."""

from __future__ import annotations

from typing import TYPE_CHECKING

__version__ = "0.1.2"

# Canonical verifiers.v1 single-Taskset export required by prime-rl hosted eval and RL runners.
__all__ = ["ACRepair1959Taskset"]

if TYPE_CHECKING:
    from ac_repair_1959.taskset import ACRepair1959Taskset


def __getattr__(name: str):
    if name in (
        "ACRepair1959Taskset",
        "ACRepair1959Config",
        "ACRepair1959Data",
        "ACRepair1959Task",
        "ACRepair1959TaskConfig",
    ):
        from ac_repair_1959 import taskset

        return getattr(taskset, name)
    raise AttributeError(f"module 'ac_repair_1959' has no attribute {name!r}")
