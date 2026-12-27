"""Render the detected waterline and gauge calibration on a copy of the RGB frame."""

import cv2


def overlay(image, result, cal, water=None):
    out = image.copy()
    h, w = out.shape[:2]
    y = result["waterline_y"]
    if water is not None:
        mask = water > 0.5
        out[mask] = out[mask] * 0.8 + (7, 26, 49)
    color = (255, 214, 66)
    x = min(cal.right + 25, w - 175)
    for cm in range(
        int((cal.ref_y - h) / cal.px_per_cm),
        int(cal.ref_y / cal.px_per_cm) + 1,
        max(1, int(12 / cal.px_per_cm)),
    ):
        row = round(cal.ref_y - cm * cal.px_per_cm)
        cv2.line(out, (x, row), (x + (40 if cm % 5 == 0 else 20), row), (255, 255, 255), 2)
        if cm % 5 == 0:
            cv2.putText(
                out,
                f"{cal.elevation(row):.2f} m",
                (x + 46, row + 7),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
    cv2.rectangle(out, (cal.left, 0), (cal.right, h - 1), (61, 147, 255), 2)
    cv2.line(out, (0, y), (w, y), color, 3)
    cv2.putText(
        out,
        f"{result['level_m']:.3f} m",
        (20, max(38, y - 10)),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        color,
        2,
        cv2.LINE_AA,
    )
    return out
