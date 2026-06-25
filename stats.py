"""Estadística en Python puro (sin numpy) — datasets pequeños de tableros."""
import math
from typing import Sequence, Optional


def mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def pstdev(xs: Sequence[float]) -> float:
    """Desviación estándar poblacional."""
    n = len(xs)
    if n == 0:
        return 0.0
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / n)


def zscore(value: float, history: Sequence[float]) -> Optional[float]:
    """Z-score del último valor vs su historia. None si no hay datos suficientes."""
    if len(history) < 4:
        return None
    sd = pstdev(history)
    if sd == 0:
        return None
    return (value - mean(history)) / sd


def pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Correlación de Pearson. None si no aplica."""
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def pct_change(value: float, previous: Optional[float]) -> Optional[float]:
    """Variación porcentual con guarda de división por cero."""
    if previous is None or previous == 0:
        return None
    return (value - previous) / abs(previous) * 100.0


def argmax_index(xs: Sequence[float]) -> Optional[int]:
    if not xs:
        return None
    return max(range(len(xs)), key=lambda i: xs[i])
