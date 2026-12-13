"""实验入口：一键复现课程设计的全部实验（E1—E4）。

用法（在 code/ 目录下执行）：
    python run_experiments.py --exp all              # 全部实验（约 3—5 分钟）
    python run_experiments.py --exp e1               # 只跑参数敏感性
    python run_experiments.py --exp e2 --runs 10     # 只跑消融实验
    python run_experiments.py --exp all --quick      # 快速自检（20 代，30 秒内）

输出：
    results/csv/e1_sensitivity.csv   参数敏感性（两种局部搜索强度对照）
    results/csv/e2_ablation.csv      消融实验逐次结果
    results/csv/e3_summary.csv       各算法统计汇总
    results/csv/e3_convergence.csv   最终配置的收敛曲线数据
    results/csv/e4_scale.csv         规模扩展对比
    results/logs/best_routes_*.json  最优解路径（供绘图）
    results/logs/run_log.json        本次运行的参数、种子与环境快照

实验规范：
- 调参集（seed 0—4）与评估集（A-n32-k5 用 seed 5—14，P-n16-k8 用 0—9）不重叠；
- 所有 ACO 变体在给定算例上使用相同的蚂蚁数与迭代代数（相同构造预算）；
- 确定性基线 CW 只运行一次，并在结果中标注 deterministic=yes；
- 每条结果落盘前都做可行性校验，不可行立即抛错。
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
import time
from pathlib import Path
from typing import Dict, List

import config
from src.aco import ACOParams, solve
from src.instance import Instance, parse_vrp
from src.local_search import vnd
from src.metrics import summarize
from src.savings import clarke_wright


# ----------------------------------------------------------------------
# 基础设施
# ----------------------------------------------------------------------
def ensure_dirs() -> None:
    for d in (config.CSV_DIR, config.FIG_DIR, config.LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def write_csv(path: Path, rows: List[Dict], fieldnames: List[str]) -> None:
    """写 CSV。用 utf-8-sig 编码，Excel 直接双击打开不中文乱码。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


_INST_CACHE: Dict[str, Instance] = {}


def get_instance(key: str) -> Instance:
    if key not in _INST_CACHE:
        _INST_CACHE[key] = parse_vrp(str(config.INSTANCES[key]["file"]))
    return _INST_CACHE[key]


def ls_flags(ls: str) -> Dict[str, bool]:
    """把局部搜索强度字符串翻译成算法参数。"""
    if ls == "none":
        return {"use_two_opt": False, "use_inter_route": False}
    if ls == "2opt":
        return {"use_two_opt": True, "use_inter_route": False}
    if ls == "vnd":
        return {"use_two_opt": True, "use_inter_route": True}
    raise ValueError(f"未知的局部搜索强度：{ls}")


def run_cw(inst: Instance, ls: str) -> Dict:
    """运行确定性基线 CW（可选接 2-opt 或 VND）。"""
    t0 = time.perf_counter()
    routes, cost = clarke_wright(inst)
    if ls == "vnd":
        routes, cost = vnd(inst, routes)
    elif ls == "2opt":
        from src.local_search import two_opt_solution
        routes, cost = two_opt_solution(inst, routes)
    elapsed = time.perf_counter() - t0
    feasible, msg = inst.check_feasible(routes)
    if not feasible:
        raise RuntimeError(f"CW 产生不可行解：{msg}")
    return {"routes": routes, "cost": cost, "time": elapsed}


def run_aco(inst: Instance, key: str, overrides: Dict, seed: int,
            quick: bool = False) -> Dict:
    """运行 ACO 变体，overrides 覆盖 BASE_PARAMS 与局部搜索开关。"""
    params_dict = dict(config.BASE_PARAMS)
    params_dict.update(overrides)
    params_dict["seed"] = seed
    params_dict["iterations"] = 20 if quick else config.INSTANCES[key]["iterations"]
    params = ACOParams(**params_dict)

    cw_routes, _ = clarke_wright(inst)     # 供 CW 先验使用
    t0 = time.perf_counter()
    result = solve(inst, params, cw_routes)
    result["time"] = time.perf_counter() - t0

    feasible, msg = inst.check_feasible(result["best_routes"])
    if not feasible:
        raise RuntimeError(f"ACO 产生不可行解：{msg}")
    result["params"] = params
    return result


# ----------------------------------------------------------------------
# E1 参数敏感性（调参集 seed 0—4，两种局部搜索强度对照）
# ----------------------------------------------------------------------
def exp_sensitivity(quick: bool) -> List[Dict]:
    key = config.TUNING_INSTANCE
    inst = get_instance(key)
    best_known = config.INSTANCES[key]["best_known"]
    seeds = config.TUNING_SEEDS
    rows: List[Dict] = []
    total = (len(config.SENSITIVITY_MODES) * sum(len(v) for v in config.SENSITIVITY.values())
             * len(seeds))
    print(f"[E1] 参数敏感性：{total} 次运行（算例 {key}，种子 {seeds}）", flush=True)
    done = 0

    for mode_name, mode_spec in config.SENSITIVITY_MODES.items():
        for param, values in config.SENSITIVITY.items():
            for value in values:
                for seed in seeds:
                    overrides = dict(ls_flags(mode_spec["ls"]))
                    overrides.update({"init_from_cw": True, param: value})
                    res = run_aco(inst, key, overrides, seed, quick)
                    cost = res["best_cost"]
                    rows.append({
                        "instance": key,
                        "mode": mode_name,
                        "param": param,
                        "value": value,
                        "seed": seed,
                        "cost": cost,
                        "gap_pct": round((cost - best_known) / best_known * 100, 4),
                        "n_routes": len(res["best_routes"]),
                        "time_s": round(res["time"], 4),
                        "budget": res["budget"],
                    })
                    done += 1
                print(f"    [{mode_name:4s}] {param}={value:<5} 完成 ({done}/{total})", flush=True)

    write_csv(config.CSV_DIR / "e1_sensitivity.csv", rows,
              ["instance", "mode", "param", "value", "seed", "cost", "gap_pct",
               "n_routes", "time_s", "budget"])
    return rows


# ----------------------------------------------------------------------
# E2 消融实验（评估集）+ 收敛数据
# ----------------------------------------------------------------------
def exp_ablation(quick: bool) -> List[Dict]:
    rows: List[Dict] = []
    conv_rows: List[Dict] = []
    print(f"[E2] 消融实验：{len(config.INSTANCES)} 算例 × {len(config.VARIANTS)} 变体", flush=True)

    for key in config.INSTANCES:
        inst = get_instance(key)
        best_known = config.INSTANCES[key]["best_known"]
        seeds = config.EVAL_SEEDS[key]
        customers = inst.n - 1

        for vname, spec in config.VARIANTS.items():
            if spec["kind"] == "cw":
                # 确定性基线：只跑一次，seed 记为空
                res = run_cw(inst, spec["ls"])
                cost = res["cost"]
                routes = res["routes"]
                rows.append({
                    "instance": key, "customers": customers, "variant": vname,
                    "label": spec["label"], "kind": "cw", "run": 0, "seed": "",
                    "cost": cost,
                    "gap_pct": round((cost - best_known) / best_known * 100, 4),
                    "n_routes": len(routes), "time_s": round(res["time"], 4),
                    "budget": "",
                })
            else:
                overrides = dict(ls_flags(spec["ls"]))
                overrides["init_from_cw"] = spec["init_from_cw"]
                for run_idx, seed in enumerate(seeds):
                    res = run_aco(inst, key, overrides, seed, quick)
                    cost = res["best_cost"]
                    rows.append({
                        "instance": key, "customers": customers, "variant": vname,
                        "label": spec["label"], "kind": "aco", "run": run_idx,
                        "seed": seed, "cost": cost,
                        "gap_pct": round((cost - best_known) / best_known * 100, 4),
                        "n_routes": len(res["best_routes"]),
                        "time_s": round(res["time"], 4),
                        "budget": res["budget"],
                    })
                    # 收敛数据只保留最终方案在主算例上的全部种子，供画收敛曲线
                    if vname == config.FINAL_VARIANT and key == "A-n32-k5":
                        for it, (h, ib) in enumerate(zip(res["history"], res["iter_best"])):
                            conv_rows.append({
                                "instance": key, "variant": vname, "seed": seed,
                                "iteration": it + 1,
                                "best_so_far": h, "iter_best": ib,
                            })
            print(f"    {key:9s} {vname:18s} 完成", flush=True)

    write_csv(config.CSV_DIR / "e2_ablation.csv", rows,
              ["instance", "customers", "variant", "label", "kind", "run", "seed",
               "cost", "gap_pct", "n_routes", "time_s", "budget"])
    write_csv(config.CSV_DIR / "e3_convergence.csv", conv_rows,
              ["instance", "variant", "seed", "iteration", "best_so_far", "iter_best"])
    return rows


# ----------------------------------------------------------------------
# E3 汇总统计
# ----------------------------------------------------------------------
def exp_summary(rows: List[Dict]) -> List[Dict]:
    print("[E3] 汇总统计", flush=True)
    groups: Dict[tuple, List[Dict]] = {}
    for row in rows:
        groups.setdefault((row["instance"], row["variant"]), []).append(row)

    out: List[Dict] = []
    for (key, vname), items in groups.items():
        best_known = config.INSTANCES[key]["best_known"]
        costs = [int(it["cost"]) for it in items]
        times = [float(it["time_s"]) for it in items]
        stat = summarize(costs, best_known, times)
        out.append({
            "instance": key,
            "variant": vname,
            "label": items[0]["label"],
            "deterministic": "yes" if items[0]["kind"] == "cw" else "no",
            "runs": stat["runs"],
            "mean": round(stat["mean"], 2),
            "std": round(stat["std"], 2),
            "best": int(stat["best"]),
            "worst": int(stat["worst"]),
            "median": round(stat["median"], 2),
            "gap_mean_pct": round(stat.get("gap_mean", 0.0), 3),
            "gap_best_pct": round(stat.get("gap_best", 0.0), 3),
            "hit_best_rate": round(stat.get("hit_best", 0.0), 3),
            "time_mean_s": round(stat.get("time_mean", 0.0), 3),
            "n_routes_mean": round(sum(it["n_routes"] for it in items) / len(items), 2),
        })

    order = {k: i for i, k in enumerate(config.INSTANCES)}
    var_order = {v: i for i, v in enumerate(config.VARIANTS)}
    out.sort(key=lambda r: (order.get(r["instance"], 99), var_order.get(r["variant"], 99)))
    write_csv(config.CSV_DIR / "e3_summary.csv", out,
              ["instance", "variant", "label", "deterministic", "runs", "mean", "std",
               "best", "worst", "median", "gap_mean_pct", "gap_best_pct",
               "hit_best_rate", "time_mean_s", "n_routes_mean"])
    return out


# ----------------------------------------------------------------------
# E4 规模扩展对比
# ----------------------------------------------------------------------
def exp_scale(rows: List[Dict]) -> List[Dict]:
    print("[E4] 规模扩展对比", flush=True)
    by_key: Dict[tuple, List[Dict]] = {}
    for row in rows:
        by_key.setdefault((row["variant"], row["instance"]), []).append(row)

    out: List[Dict] = []
    for (vname, key), items in by_key.items():
        best_known = config.INSTANCES[key]["best_known"]
        costs = [int(it["cost"]) for it in items]
        out.append({
            "variant": vname,
            "instance": key,
            "customers": items[0]["customers"],
            "capacity": get_instance(key).capacity,
            "best_known": best_known,
            "best": min(costs),
            "mean": round(sum(costs) / len(costs), 2),
            "gap_best_pct": round((min(costs) - best_known) / best_known * 100, 3),
            "time_mean_s": round(sum(float(it["time_s"]) for it in items) / len(items), 3),
        })
    out.sort(key=lambda r: (r["customers"], r["variant"]))
    write_csv(config.CSV_DIR / "e4_scale.csv", out,
              ["variant", "instance", "customers", "capacity", "best_known",
               "best", "mean", "gap_best_pct", "time_mean_s"])
    return out


# ----------------------------------------------------------------------
# 最优路径归档（供绘图脚本使用）
# ----------------------------------------------------------------------
def save_best_routes(quick: bool) -> None:
    key = "A-n32-k5"
    inst = get_instance(key)
    overrides = dict(ls_flags(config.VARIANTS[config.FINAL_VARIANT]["ls"]))
    overrides["init_from_cw"] = config.VARIANTS[config.FINAL_VARIANT]["init_from_cw"]
    res = run_aco(inst, key, overrides, config.EVAL_SEEDS[key][0], quick)
    payload = {
        "instance": key,
        "variant": config.FINAL_VARIANT,
        "seed": config.EVAL_SEEDS[key][0],
        "cost": res["best_cost"],
        "best_known": config.INSTANCES[key]["best_known"],
        "capacity": inst.capacity,
        "coords": inst.coords,
        "demands": inst.demands,
        "routes": res["best_routes"],
        "loads": [inst.route_load(r) for r in res["best_routes"]],
        "route_costs": [inst.route_cost(r) for r in res["best_routes"]],
    }
    path = config.LOG_DIR / f"best_routes_{key}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print(f"[归档] 最优路径写入 {path.name}（cost={res['best_cost']}）", flush=True)


def write_run_log(args, started: float) -> None:
    payload = {
        "command": " ".join(sys.argv),
        "exp": args.exp,
        "quick": args.quick,
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)),
        "duration_s": round(time.time() - started, 2),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "instances": {k: {kk: str(vv) for kk, vv in v.items()} for k, v in config.INSTANCES.items()},
        "base_params": config.BASE_PARAMS,
        "variants": {k: {kk: vv for kk, vv in v.items()} for k, v in config.VARIANTS.items()},
        "final_variant": config.FINAL_VARIANT,
        "tuning_seeds": config.TUNING_SEEDS,
        "eval_seeds": config.EVAL_SEEDS,
    }
    path = config.LOG_DIR / "run_log.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="CVRP 课程设计实验入口")
    parser.add_argument("--exp", default="all", choices=["all", "e1", "e2", "e3", "e4"])
    parser.add_argument("--quick", action="store_true", help="快速自检模式（仅 20 代）")
    args = parser.parse_args()

    ensure_dirs()
    started = time.time()
    print(f"Python {platform.python_version()} | 实验={args.exp} | quick={args.quick}")

    if args.exp in ("all", "e1"):
        exp_sensitivity(args.quick)
    if args.exp in ("all", "e2", "e3", "e4"):
        rows = exp_ablation(args.quick)
        exp_summary(rows)
        exp_scale(rows)
        save_best_routes(args.quick)
    write_run_log(args, started)
    print(f"完成，用时 {time.time() - started:.1f} s")


if __name__ == "__main__":
    main()
