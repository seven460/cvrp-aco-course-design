"""统计指标计算与结果汇总。

评分标准要求“对随机算法进行多次运行统计，报告均值、标准差、
最优/最差等适当指标”，本模块统一这些口径，避免各实验脚本
各自计算导致数字口径不一致。
"""

from __future__ import annotations

import statistics
from typing import Dict, List, Optional


def summarize(costs: List[int], best_known: Optional[int] = None,
              times: Optional[List[float]] = None) -> Dict[str, float]:
    """对多次独立运行的结果做统计汇总。

    参数
    ----
    costs : 每次运行得到的最优路径长度
    best_known : 官方公布的最优值（用于计算 gap，单位 %）
    times : 每次运行的耗时（秒）

    返回
    ----
    含 mean/std/best/worst/median/gap_* 的字典。
    std 采用样本标准差（n-1），与常见论文口径一致。
    """
    runs = len(costs)
    mean_cost = statistics.fmean(costs)
    std_cost = statistics.stdev(costs) if runs > 1 else 0.0
    out: Dict[str, float] = {
        "runs": runs,
        "mean": mean_cost,
        "std": std_cost,
        "best": float(min(costs)),
        "worst": float(max(costs)),
        "median": float(statistics.median(costs)),
    }

    if best_known:
        out["gap_mean"] = (mean_cost - best_known) / best_known * 100.0
        out["gap_best"] = (min(costs) - best_known) / best_known * 100.0
        out["hit_best"] = sum(1 for c in costs if c == best_known) / runs

    if times:
        out["time_mean"] = statistics.fmean(times)
        out["time_std"] = statistics.stdev(times) if len(times) > 1 else 0.0

    return out
