import math
from typing import Tuple


def signed_distance_to_line(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    """
    Signed perpendicular distance from point (px, py) to directed line P1(x1,y1)->P2(x2,y2).
    Positive on one side, negative on the opposite side.
    """
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        raise ValueError("Counting line endpoints must not be identical.")
    return (dx * (py - y1) - dy * (px - x1)) / length


def line_normal_unit(x1: float, y1: float, x2: float, y2: float) -> Tuple[float, float]:
    dx = x2 - x1
    dy = y2 - y1
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return (0.0, 1.0)
    # Normal matching positive side of signed_distance_to_line
    return (-dy / length, dx / length)


def bottom_center(x1: float, y1: float, x2: float, y2: float) -> Tuple[float, float]:
    return ((x1 + x2) / 2.0, y2)
