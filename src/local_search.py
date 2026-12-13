"""2-opt 局部搜索（路径内改进）。

2-opt 是 TSP/CVRP 最常用的邻域算子：在一条路径中取两条边 (a,b)
与 (c,e)，把它们替换成 (a,c) 与 (b,e)，等价于把 b..c 这一段反向。
只有当替换后长度变小才接受，因此不会破坏可行性——注意这一点：
**路径内 2-opt 不会改变客户分组，也不会改变各路径的载重**，
所以对 CVRP 是天然可行的算子，无需额外的约束修复。

在本课程设计中，2-opt 有两个用途：
1. 作为 ACO 的嵌入算子（每只蚂蚁构造完立即改进，即创新点一）；
2. 单独作用于 CW 解，用于说明“改进来自算法还是来自局部搜索”。
"""

from __future__ import annotations

from typing import List, Tuple

from .instance import Instance


def two_opt_route(route: List[int], d: List[List[int]], depot: int = 0) -> List[int]:
    """对单条路径做 2-opt 改进，返回改进后的路径（可能原地修改副本）。

    使用“首次改进”（first improvement）策略：一旦找到能缩短的
    反转就立即执行并重新扫描。相比最优改进策略，首次改进在
    本问题的规模下速度更快，且最终解质量差异很小。

    增量计算公式：
        原长度 = d[a][b] + d[c][e]
        新长度 = d[a][c] + d[b][e]
    其中 b..c 为被反转的片段，a 为片段前一个节点，e 为片段后一个节点。
    """
    if len(route) < 3:
        return route

    # 在首尾补上 depot，使边界情形（反转从头或到尾）也能统一处理
    nodes = [depot] + route + [depot]
    improved = True
    while improved:
        improved = False
        m = len(nodes)
        for i in range(m - 2):
            a, b = nodes[i], nodes[i + 1]
            dab = d[a][b]
            for j in range(i + 2, m - 1):
                c, e = nodes[j], nodes[j + 1]
                delta = d[a][c] + d[b][e] - dab - d[c][e]
                if delta < 0:
                    nodes[i + 1:j + 1] = reversed(nodes[i + 1:j + 1])
                    improved = True
                    break
            if improved:
                break
    return nodes[1:-1]


def two_opt_solution(inst: Instance, routes: List[List[int]]) -> Tuple[List[List[int]], int]:
    """对解中的所有路径逐条执行 2-opt。"""
    improved_routes = [two_opt_route(r, inst.dist, inst.depot) for r in routes]
    return improved_routes, inst.solution_cost(improved_routes)


# ----------------------------------------------------------------------
# 跨路径邻域：Relocate（迁移）与 Swap（交换）
#
# 为什么需要它：2-opt 只在一条路径内部调整访问顺序，改变不了"哪个客户
# 归哪辆车"这一分组决策。而 CVRP 的解质量主要由分组决定——本设计中
# 仅用 2-opt 时，A-n32-k5 的结果在 820 附近停滞，正是分组未被优化的表现。
# 因此补充两个跨路径算子，并在载重约束下只接受可行移动。
# ----------------------------------------------------------------------


def _best_relocate(inst: Instance, routes: List[List[int]]):
    """寻找最优的单客户迁移移动。

    把客户 c 从路径 r1 的第 i 位移出、插入路径 r2 的第 j 位，
    长度为 d 的变化量可由四个端点局部算出，无需重算整条路径。
    返回 (delta, r1, i, r2, j) 或 None。
    """
    d = inst.dist
    depot = inst.depot
    dem = inst.demands
    cap = inst.capacity
    best = None
    best_delta = -1e-9

    loads = [inst.route_load(r) for r in routes]

    for r1, route1 in enumerate(routes):
        m1 = len(route1)
        for i in range(m1):
            c = route1[i]
            a = route1[i - 1] if i > 0 else depot
            b = route1[i + 1] if i + 1 < m1 else depot
            gain = d[a][c] + d[c][b] - d[a][b]      # 移出后节省的长度

            for r2, route2 in enumerate(routes):
                if r2 == r1:
                    continue
                if loads[r2] + dem[c] > cap:        # 容量约束
                    continue
                m2 = len(route2)
                for j in range(m2 + 1):
                    x = route2[j - 1] if j > 0 else depot
                    y = route2[j] if j < m2 else depot
                    cost = d[x][c] + d[c][y] - d[x][y]   # 插入后增加的长度
                    delta = cost - gain
                    if delta < best_delta:
                        best_delta = delta
                        best = (delta, r1, i, r2, j)
    return best


def _best_swap(inst: Instance, routes: List[List[int]]):
    """寻找最优的两客户交换移动（跨路径）。"""
    d = inst.dist
    depot = inst.depot
    dem = inst.demands
    cap = inst.capacity
    best = None
    best_delta = -1e-9

    loads = [inst.route_load(r) for r in routes]

    for r1 in range(len(routes)):
        route1 = routes[r1]
        m1 = len(route1)
        for r2 in range(r1 + 1, len(routes)):
            route2 = routes[r2]
            m2 = len(route2)
            for i in range(m1):
                c1 = route1[i]
                a1 = route1[i - 1] if i > 0 else depot
                b1 = route1[i + 1] if i + 1 < m1 else depot
                for j in range(m2):
                    c2 = route2[j]
                    # 交换后两条路径的载重都必须可行
                    if loads[r1] - dem[c1] + dem[c2] > cap:
                        continue
                    if loads[r2] - dem[c2] + dem[c1] > cap:
                        continue
                    a2 = route2[j - 1] if j > 0 else depot
                    b2 = route2[j + 1] if j + 1 < m2 else depot
                    delta = (d[a1][c2] + d[c2][b1] - d[a1][c1] - d[c1][b1]
                             + d[a2][c1] + d[c1][b2] - d[a2][c2] - d[c2][b2])
                    if delta < best_delta:
                        best_delta = delta
                        best = (delta, r1, i, r2, j)
    return best


def vnd(inst: Instance, routes: List[List[int]], max_moves: int = 200
        ) -> Tuple[List[List[int]], int]:
    """变邻域下降（VND）：交替使用 2-opt、Relocate、Swap 直到无法改进。

    采用“最优改进”策略：每轮先对每条路径做 2-opt，再在各跨路径邻域中
    选出使总长度下降最多的一个移动执行，然后重新开始。三个邻域互补——
    2-opt 优化组内顺序，Relocate/Swap 优化客户分组，二者缺一都会
    在某个局部最优处停滞。

    max_moves 限制接受的移动次数，防止在极端情况下耗时失控。
    """
    routes = [r[:] for r in routes if r]
    routes = [two_opt_route(r, inst.dist, inst.depot) for r in routes]

    for _ in range(max_moves):
        move_reloc = _best_relocate(inst, routes)
        move_swap = _best_swap(inst, routes)

        # 在两个邻域中取更优的一个；都不改进则收敛退出
        candidates = [m for m in (move_reloc, move_swap) if m is not None]
        if not candidates:
            break
        best_move = min(candidates, key=lambda m: m[0])
        delta, r1, i, r2, j = best_move

        if best_move is move_reloc:
            # 执行 Relocate：把客户从 r1 的第 i 位移到 r2 的第 j 位
            c = routes[r1].pop(i)
            routes[r2].insert(j, c)
            if not routes[r1]:
                # 源路径被搬空则删除；删除后 r2 的下标需要左移一位
                routes.pop(r1)
                if r2 > r1:
                    r2 -= 1
                touched = [r2]
            else:
                touched = [r1, r2]
        else:
            # 执行 Swap：交换两条路径中的两个客户
            routes[r1][i], routes[r2][j] = routes[r2][j], routes[r1][i]
            touched = [r1, r2]

        # 移动后对被改动的路径重新做 2-opt，保持组内顺序最优
        for idx in touched:
            routes[idx] = two_opt_route(routes[idx], inst.dist, inst.depot)

    return routes, inst.solution_cost(routes)
