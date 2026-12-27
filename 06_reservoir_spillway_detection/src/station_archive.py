"""教学档案。站名指向素材所在地，曲线、机位、参数和时钟仅用于联动演示。"""

import math
from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class Station:
    name: str
    gates: int
    camera: str
    limit_m: float
    design_m: float
    curve: tuple  # 水位 m → 库容 万 m³
    levels: tuple

    def profile(self):
        return {**asdict(self), "total": self.curve[-1][1], "demo": True}

    def reading(self, level):
        x, y = zip(*self.curve)
        if not math.isfinite(level) or not x[0] <= level <= x[-1]:
            raise ValueError(f"水位须在库容曲线范围 {x[0]}–{x[-1]} m 内")
        return {
            "level_m": round(level, 2),
            "delta_m": round(level - self.limit_m, 2),
            "storage": round(float(np.interp(level, x, y)), 1),
        }


STATIONS = {
    "KRB": Station(
        "黑部水库",
        2,
        "CAM-01",
        1440,
        1448,
        ((1400, 6700), (1435, 16200), (1440, 17700), (1445, 19100), (1450, 20000)),
        (1437.6, 1439.8, 1441.2, 1440.7, 1439.5),
    ),
    "ORV": Station(
        "奥罗维尔水库",
        8,
        "CAM-02",
        270,
        277,
        ((230, 158000), (265, 351000), (270, 385000), (275, 420000), (280, 440000)),
        (267.4, 270.6, 273.3, 275.8, 274.9),
    ),
    "SCH": Station(
        "舍姆巴赫水库",
        3,
        "CAM-03",
        200,
        204,
        ((184, 60), (195, 345), (200, 580), (205, 780)),
        (195.2, 196.1, 196.8, 197.4, 197.2),
    ),
}
