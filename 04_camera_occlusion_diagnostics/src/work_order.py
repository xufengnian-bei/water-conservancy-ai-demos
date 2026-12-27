"""告警、工单状态机及可审计导出。"""

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Shanghai")
STATES = ["待派单", "已派单", "处理中", "复核通过"]
RULES = {
    "蜘蛛网遮挡": ("黄色预警", 8, "清理防护罩蛛网，擦拭镜面并复核视野。"),
    "杂草遮挡": ("橙色预警", 4, "修剪镜头前枝叶，复核河道监测范围。"),
    "黑屏故障": ("红色告警", 1, "核查供电、视频链路及编码器，恢复图像后复核。"),
    "色彩异常": ("橙色预警", 4, "检查通道接线、白平衡与编码设置，复核色彩。"),
    "假在线冻结": ("红色告警", 1, "重连视频流，检查编码器并确认连续帧恢复更新。"),
    "失焦模糊": ("蓝色预警", 12, "清洁防护罩，调整焦距并复核画面。"),
    "异物污渍": ("黄色预警", 8, "排查镜面污渍和异物，清洁后复核。"),
}
COLORS = {
    "正常": "#15803D",
    "蓝色预警": "#1D4ED8",
    "黄色预警": "#B45309",
    "橙色预警": "#C2410C",
    "红色告警": "#B91C1C",
}


def now():
    return datetime.now(ZONE).replace(microsecond=0)


def create_order(point, fault):
    if fault == "正常":
        return None
    level, hours, advice = RULES[fault]
    stamp = now()
    return {
        "id": f"WO-{stamp.year}-{uuid4().hex[:10].upper()}",
        "point": point,
        "fault": fault,
        "level": level,
        "advice": advice,
        "sla_h": hours,
        "triggered_at": stamp.isoformat(),
        "due_at": (stamp + timedelta(hours=hours)).isoformat(),
        "status": STATES[0],
        "history": [{"status": STATES[0], "at": stamp.isoformat()}],
    }


def advance(order):
    index = STATES.index(order["status"])
    if index == len(STATES) - 1:
        raise ValueError("工单已复核归档")
    order["status"] = STATES[index + 1]
    order["history"].append({"status": order["status"], "at": now().isoformat()})
    return order


def export_orders(orders, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data, table = folder / "orders.json", folder / "orders.csv"
    data.write_text(json.dumps(orders, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with table.open("w", newline="", encoding="utf-8-sig") as fp:
        writer = csv.DictWriter(
            fp,
            fieldnames=[
                "id",
                "point",
                "fault",
                "level",
                "advice",
                "sla_h",
                "triggered_at",
                "due_at",
                "status",
                "history",
            ],
        )
        writer.writeheader()
        for order in orders:
            point = order["point"]
            if point.lstrip().startswith(("=", "+", "-", "@")):
                point = "'" + point
            writer.writerow(
                dict(order, point=point, history=json.dumps(order["history"], ensure_ascii=False))
            )
    return data, table
