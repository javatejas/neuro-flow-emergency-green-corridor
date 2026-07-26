from enum import Enum


class TrafficState(Enum):
    NORMAL = 1
    WARNING = 2
    COUNTDOWN = 3
    YELLOW = 4
    ALL_RED = 5
    EMERGENCY_GREEN = 6
    RESTORE = 7