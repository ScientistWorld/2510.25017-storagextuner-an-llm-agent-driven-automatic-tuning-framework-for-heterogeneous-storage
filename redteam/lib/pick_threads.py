"""Pick the torch/OpenMP thread count that is actually fastest on this job's
CPU allocation (the scheduler may expose more cores than it lets us use)."""
import os
import sys
import time

import torch

n = os.cpu_count() or 1
try:
    n = len(os.sched_getaffinity(0))
except AttributeError:
    pass
cands = sorted({1, 2, 4, n} & set(range(1, n + 1)))
a = torch.randn(768, 768)
best, best_t = 1, float("inf")
for t in cands:
    torch.set_num_threads(t)
    for _ in range(3):
        a @ a
    s = time.perf_counter()
    for _ in range(40):
        a @ a
    el = time.perf_counter() - s
    print(f"threads={t} matmul_s={el:.3f}", file=sys.stderr)
    if el < best_t * 0.9:
        best, best_t = t, el
print(best)
