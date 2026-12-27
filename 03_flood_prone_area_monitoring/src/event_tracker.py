"""按视频时间更新，双窗确认后回填首个达标窗，不把视频结束当退水。"""

from collections import deque
from math import isfinite

from .config import GRADES, RAPID, grade_for


class EventTracker:
    def __init__(self):
        self.history = deque(maxlen=4)
        self.records = []
        self.events = []
        self.duty_log = []
        self.active = None
        self.pending = None

    def log(self, row, message):
        self.duty_log.append(
            {
                "time_s": row["time_s"],
                "message": message,
                "grade": row["grade"],
                "alert_level": row["alert_level"],
                "advice": row["advice"],
                "expansion_rate": row["expansion_rate"],
            }
        )

    def update(self, time_s, inundation_ratio, semantic_score, water_ratio):
        prev = self.records[-1] if self.records else None
        t = round(time_s, 4)
        if not isfinite(t) or t < 0 or (prev and t <= prev["time_s"]):
            raise ValueError("采样时间须非负且严格递增")
        if not all(0 <= n <= 100 for n in (inundation_ratio, semantic_score, water_ratio)):
            raise ValueError("占比和语义分必须在 0–100 之间")
        area = round(inundation_ratio, 4)
        rate = round((area - prev["inundation_ratio"]) / (t - prev["time_s"]), 4) if prev else 0.0
        # 低占比阶段提高局部积水的灵敏度，高占比阶段以相机投影面积为主。
        area_score = min(area * 4, area + 6, 100)
        bonus = 2 if rate >= RAPID else 0
        self.history.append(min(100, 0.55 * area_score + 0.45 * semantic_score + bonus))
        score = round(sum(self.history) / len(self.history), 4)
        grade = grade_for(score)
        row = dict(
            time_s=t,
            water_ratio=round(water_ratio, 4),
            inundation_ratio=area,
            semantic_score=round(semantic_score, 4),
            expansion_rate=rate,
            flood_score=score,
            grade=grade,
            **GRADES[grade],
        )
        self.records.append(row)
        if rate >= RAPID:
            self.log(row, "淹没范围快速扩张")
        if self.active is None:
            if not grade:
                self.pending = None
            elif self.pending is None:
                self.pending = row
            else:
                start = self.pending
                self.active = {
                    "event_id": f"F-{len(self.events) + 1:03d}",
                    "onset_time_s": start["time_s"],
                    "confirmed_time_s": t,
                    "end_time_s": None,
                    "cleared_time_s": None,
                    "duration_s": 0,
                    "peak_time_s": start["time_s"],
                    "peak_inundation_ratio": start["inundation_ratio"],
                    "peak_grade": start["grade"],
                    "max_expansion_rate": max(0, start["expansion_rate"]),
                    "alert_level": start["alert_level"],
                }
                self.events.append(self.active)
                self.log(row, "险情确认")
                self.pending = None
        elif not grade:
            if self.pending is None:
                self.pending = row
            else:
                end = self.pending["time_s"]
                self.active.update(
                    end_time_s=end,
                    cleared_time_s=t,
                    duration_s=round(end - self.active["onset_time_s"], 4),
                )
                self.log(row, "退水解除")
                self.active = self.pending = None
        else:
            self.pending = None
            if grade != prev["grade"]:
                self.log(row, "告警等级调整")
        if self.active:
            e = self.active
            e["duration_s"] = round(t - e["onset_time_s"], 4)
            if grade:
                if area > e["peak_inundation_ratio"]:
                    e.update(peak_time_s=t, peak_inundation_ratio=area)
                e["peak_grade"] = max(grade, e["peak_grade"])
                e["alert_level"] = GRADES[e["peak_grade"]]["alert_level"]
                e["max_expansion_rate"] = max(rate, e["max_expansion_rate"])
        return row

    def finish(self, duration_s):
        if self.active:
            self.active["duration_s"] = round(duration_s - self.active["onset_time_s"], 4)
