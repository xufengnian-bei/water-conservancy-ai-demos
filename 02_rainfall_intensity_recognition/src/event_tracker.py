"""连续两窗确认起停。离线报告回填首窗，末尾仍在下雨时保留开放事件。"""

from .config import ALERTS, LEVELS


class EventTracker:
    def __init__(self):
        self.events = []
        self.log = []
        self.total = 0.0
        self.active = None
        self.pending = None
        self.last_grade = 0
        self.until = 0.0

    def _log(self, t, message):
        self.log.append({"time_s": t, "event_id": self.active["event_id"], "message": message})

    def _start(self, t):
        self.active = {
            "event_id": len(self.events) + 1,
            "start_time_s": t,
            "end_time_s": None,
            "duration_s": 0.0,
            "peak_grade": 0,
            "peak_time_s": t,
            "max_mm_h": 0.0,
            "estimated_total_mm": 0.0,
            "alert_level": ALERTS[0],
        }
        self.events.append(self.active)
        self.last_grade = 0

    def _accumulate(self, row, until):
        event = self.active
        t, grade, rate = row["time_s"], row["grade"], row["mm_per_hour"]
        if grade and grade != self.last_grade:
            change = (
                "起雨" if not self.last_grade else "升级至" if grade > self.last_grade else "转弱至"
            )
            self._log(t, f"{change} · {LEVELS[grade]} · {ALERTS[grade]}")
            self.last_grade = grade
        if rate > event["max_mm_h"]:
            event.update(peak_grade=grade, max_mm_h=rate, peak_time_s=t, alert_level=ALERTS[grade])
        amount = rate * (until - t) / 3600
        self.total += amount
        event["duration_s"] = round(until - event["start_time_s"], 6)
        event["estimated_total_mm"] += amount
        row.update(event_id=event["event_id"], cumulative_mm=round(self.total, 7))

    def update(self, row, until):
        t = row["time_s"]
        if t != self.until or not until > t:
            raise ValueError("采样时间窗必须连续递增且从零开始")
        row.update(event_id=None, cumulative_mm=round(self.total, 7))
        self.until = until
        if bool(row["grade"]) == bool(self.active):
            if self.active:
                if self.pending is not None:
                    self._accumulate(self.pending, t)  # 单窗无雨计时但不补造雨量
                self._accumulate(row, until)
            self.pending = None
        elif self.pending is None:
            self.pending = row
        else:
            first = self.pending["time_s"]
            if not self.active:
                self._start(first)
                self._accumulate(self.pending, t)
                self._accumulate(row, until)
            else:
                self.active["end_time_s"] = first
                self._log(first, "停雨归档")
                self.active = None
            self.pending = None

    def finish(self):
        if self.active and self.pending is not None:
            self._accumulate(self.pending, self.until)
        logs = list(self.log)
        for e in self.events:
            e["estimated_total_mm"] = round(e["estimated_total_mm"], 7)
            logs.append(
                {
                    "event_id": e["event_id"],
                    "time_s": e["peak_time_s"],
                    "message": f"峰值 · {LEVELS[e['peak_grade']]} · {e['max_mm_h']:.2f} mm/h",
                }
            )
        return {
            "events": self.events,
            "duty_log": sorted(logs, key=lambda r: r["time_s"]),
            "estimated_total_mm": round(self.total, 7),
        }
