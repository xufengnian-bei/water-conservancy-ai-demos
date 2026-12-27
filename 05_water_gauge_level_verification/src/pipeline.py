from time import perf_counter

import torch

from .gauge_reader import locate
from .preprocess import enhance


def run(reader, rgb, cal):
    if reader.device.type == "cuda":
        torch.cuda.synchronize(reader.device)
    start = perf_counter()
    enhanced, luma = enhance(rgb)
    water = reader.segment(enhanced)
    result = locate(enhanced, water, cal)
    if reader.device.type == "cuda":
        torch.cuda.synchronize(reader.device)
    result.update(
        elapsed_ms=round(1000 * (perf_counter() - start), 3),
        luma=round(luma, 2),
        enhanced=enhanced is not rgb,
    )
    return result, enhanced, water
