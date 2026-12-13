"""蚁群算法（ACO）求解容量约束车辆路径问题（CVRP）。

这是本课程设计的主算法，包含两个改进点：

- 改进一（嵌入 2-opt）：每只蚂蚁完成构造后，立即对它的各条路径
  执行 2-opt 局部搜索，再参与信息素更新。作用是把“蚂蚁构造的
  粗解”就地打磨，使信息素沉积在更好的边上。
- 改进二（CW 初始信息素）：用 Clarke-Wright 节约算法的解做先验，
  对 CW 解中出现过的边给一个更高的初始信息素，使搜索从有偏的
  起点出发，而非完全均匀的起点。

与 TSP 版 ACO 的关键区别在于**解的构造必须处理容量约束**：
蚂蚁选下一个客户时，只能从“未访问且加入后不超容量”的客户中选择；
若没有这样的客户，则返回仓库、开一辆新车继续。因此 CVRP 的 ACO
同时在做两件事——决定客户分组（哪辆车）和组内顺序（怎么走）。

术语与实现约定：
- 计算预算统一用“构造次数”度量，即 n_ants × iterations，
  四种对比变体使用相同预算，保证比较公平。
- 所有随机性来自 ACOParams.seed 指定的 Random 实例，
  不触碰全局随机状态，保证同一 seed 下结果可复现。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .instance import Instance, nearest_neighbor_length
from .local_search import two_opt_route, vnd


@dataclass
class ACOParams:
    """ACO 的全部超参数及其默认值。

    把参数集中在一个数据类里，便于消融实验时只改一个字段，
    也便于把参数整体写入运行日志（结果可追溯）。
    """

    n_ants: int = 20          # 蚂蚁数量 m，与客户规模同量级
    alpha: float = 1.0        # 信息素重要程度
    beta: float = 3.0         # 启发式信息（1/距离）重要程度
    rho: float = 0.1          # 信息素挥发率
    iterations: int = 200     # 迭代代数
    elite_weight: float = 1.0  # 精英蚂蚁额外沉积的权重
    use_two_opt: bool = True   # 是否嵌入 2-opt（改进一）
    use_inter_route: bool = False  # 是否对当代最优解施加跨路径邻域（Relocate/Swap）
    init_from_cw: bool = True  # 是否用 CW 解初始化信息素（改进二）
    cw_kappa: float = 2.0      # CW 边上的初始信息素放大倍数
    q: float = 1.0             # 信息素沉积常数
    seed: int = 0              # 随机种子

    @property
    def budget(self) -> int:
        """计算预算：总构造次数。"""
        return self.n_ants * self.iterations


def _initial_pheromone(inst: Instance) -> List[List[float]]:
    """构造均匀初始信息素矩阵，量级取 1/(n * L_nn)。

    选用这个量级是为了让初始信息素与后续沉积量（约 q/L）可比，
    否则信息素项会在早期完全压制或完全淹没启发式项。
    """
    l_nn = nearest_neighbor_length(inst)
    tau0 = 1.0 / (inst.n * l_nn)
    return [[tau0] * inst.n for _ in range(inst.n)]


def _apply_cw_prior(inst: Instance, tau: List[List[float]], cw_routes: List[List[int]],
                    kappa: float) -> None:
    """改进二的具体实现：把 CW 解中的边信息素放大 (1+kappa) 倍。

    只放大真实出现在 CW 路径上的边（含仓库到首尾客户的边），
    其余边保持基准值。kappa=0 时退化为均匀初始化，便于消融对比。
    """
    depot = inst.depot
    for route in cw_routes:
        seq = [depot] + route + [depot]
        for a, b in zip(seq, seq[1:]):
            tau[a][b] *= (1.0 + kappa)
            tau[b][a] *= (1.0 + kappa)


def _construct_solution(inst: Instance, tau: List[List[float]], eta: List[List[float]],
                        params: ACOParams, rng: random.Random) -> List[List[int]]:
    """单只蚂蚁构造一个完整解。

    构造规则：从仓库出发，在“未访问且剩余容量足够”的客户集合上
    按 tau^alpha * eta^beta 做轮盘赌选择；若无可行客户则回车换车。
    这是 CVRP 与 TSP 在 ACO 实现上的核心差异点。
    """
    depot = inst.depot
    dem = inst.demands
    cap = inst.capacity
    n = inst.n
    alpha, beta = params.alpha, params.beta

    unvisited = [True] * n
    unvisited[depot] = False
    remaining = n - 1

    routes: List[List[int]] = []
    route: List[int] = []
    load = 0
    cur = depot

    while remaining > 0:
        # 收集当前可行的候选客户（未访问 + 不超容量）
        candidates = []
        weights = []
        for c in range(n):
            if unvisited[c] and load + dem[c] <= cap:
                w = (tau[cur][c] ** alpha) * (eta[cur][c] ** beta)
                candidates.append(c)
                weights.append(w)

        if not candidates:
            # 当前车辆装不下任何未访问客户，返回仓库并派出新车
            routes.append(route)
            route = []
            load = 0
            cur = depot
            continue

        # 轮盘赌选择：按权重累积随机抽样
        total_w = 0.0
        for w in weights:
            total_w += w
        if total_w <= 0.0:
            idx = rng.randrange(len(candidates))
        else:
            r = rng.random() * total_w
            acc = 0.0
            idx = len(candidates) - 1
            for k, w in enumerate(weights):
                acc += w
                if acc >= r:
                    idx = k
                    break

        nxt = candidates[idx]
        route.append(nxt)
        unvisited[nxt] = False
        remaining -= 1
        load += dem[nxt]
        cur = nxt

    if route:
        routes.append(route)
    return routes


def _deposit(tau: List[List[float]], routes: List[List[int]], depot: int,
             amount: float) -> None:
    """沿解中的每条边沉积信息素（对称矩阵，双向都加）。"""
    for route in routes:
        seq = [depot] + route + [depot]
        for a, b in zip(seq, seq[1:]):
            tau[a][b] += amount
            tau[b][a] += amount


def solve(inst: Instance, params: ACOParams,
          cw_routes: Optional[List[List[int]]] = None) -> Dict[str, object]:
    """运行 ACO，返回最优解、收敛历史与运行统计。

    参数
    ----
    inst : 算例
    params : 超参数
    cw_routes : 可选的 CW 解，仅在 params.init_from_cw 为真时使用

    返回字典字段
    -------------
    best_routes / best_cost : 最优解及其总长度
    history : 每代“至今最优”长度列表（用于画收敛曲线）
    iter_best : 每代“当代最优”长度列表
    budget : 总构造次数
    """
    rng = random.Random(params.seed)
    n = inst.n
    depot = inst.depot

    tau = _initial_pheromone(inst)
    if params.init_from_cw:
        if cw_routes is None:
            raise ValueError("init_from_cw=True 时必须提供 cw_routes")
        _apply_cw_prior(inst, tau, cw_routes, params.cw_kappa)

    # 启发式信息预计算：eta = 1/d，避免在轮盘赌内层重复除法
    eta = [[0.0] * n for _ in range(n)]
    for i in range(n):
        row_d = inst.dist[i]
        row_e = eta[i]
        for j in range(n):
            if i != j and row_d[j] > 0:
                row_e[j] = 1.0 / row_d[j]

    best_routes: List[List[int]] = []
    best_cost = float("inf")
    history: List[int] = []
    iter_best_list: List[int] = []

    for _ in range(params.iterations):
        solutions: List[Tuple[List[List[int]], int]] = []

        for _ant in range(params.n_ants):
            routes = _construct_solution(inst, tau, eta, params, rng)

            # 改进一：嵌入 2-opt。注意只做路径内改进，可行性天然保持
            if params.use_two_opt:
                routes = [two_opt_route(r, inst.dist, depot) for r in routes]

            cost = inst.solution_cost(routes)
            solutions.append((routes, cost))

            if cost < best_cost:
                best_cost = cost
                best_routes = [r[:] for r in routes]

        # 改进一（加强版）：对当代最优个体施加跨路径邻域（Relocate/Swap），
        # 直接优化“客户分组”。只在每代最优解上执行，是为了控制计算开销：
        # 若对每只蚂蚁都做 VND，单代耗时会放大 m 倍，而收益集中在好解上。
        if params.use_inter_route and solutions:
            bi = min(range(len(solutions)), key=lambda k: solutions[k][1])
            cand_routes = [r[:] for r in solutions[bi][0]]
            cand_routes, cand_cost = vnd(inst, cand_routes)
            if cand_cost < solutions[bi][1]:
                solutions[bi] = (cand_routes, cand_cost)
                if cand_cost < best_cost:
                    best_cost = cand_cost
                    best_routes = [r[:] for r in cand_routes]

        # 本代最优，用于收敛曲线与统计分析
        iter_best_cost = min(c for _, c in solutions)

        # 信息素挥发
        decay = 1.0 - params.rho
        for i in range(n):
            row = tau[i]
            for j in range(n):
                row[j] *= decay
                if row[j] < 1e-12:
                    row[j] = 1e-12

        # 普通蚂蚁沉积：沉积量与路径长度成反比
        for routes, cost in solutions:
            if cost > 0:
                _deposit(tau, routes, depot, params.q / cost)

        # 精英策略：对全局最优额外沉积，避免优解信息被稀释
        if best_cost < float("inf"):
            _deposit(tau, best_routes, depot, params.elite_weight * params.q / best_cost)

        history.append(best_cost)
        iter_best_list.append(iter_best_cost)

    return {
        "best_routes": best_routes,
        "best_cost": best_cost,
        "history": history,
        "iter_best": iter_best_list,
        "budget": params.budget,
    }
