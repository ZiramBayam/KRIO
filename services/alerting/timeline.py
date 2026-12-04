"""Convert wall-clock timestamps to and from the demo device's faster clock."""

from datetime import datetime


def simulation_time(value: datetime, anchor: datetime, scale: float) -> datetime:
    return anchor + (value - anchor) * scale


def wall_time(value: datetime, anchor: datetime, scale: float) -> datetime:
    return anchor + (value - anchor) / scale
