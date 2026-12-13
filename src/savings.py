"""Clarke-Wright 节约算法（CW），作为 ACO 的对比基线。

CW 是求解 CVRP 的经典确定性构造启发式，1954 年提出，至今仍是
物流软件中的常用初始解生成方法。它的核心思想是“从最省钱的合并
开始”：两条分别服务客户 i 与 j 的路径，如果合并后总长度增加得最少
（节省量 s_ij = d(0,i) + d(0,j) - d(i,j) 最大），就优先合并。

本实现采用**并行版（parallel version）**：一次性对全部客户对
计算节省量并排序，然后按序尝试合并路径端点。与串行版相比，
并行版的解质量通常更好且结果唯一（不依赖客户遍历顺序），
因此它作为基线是确定性的、可复现的。

参考文献：Clarke G., Wright J.W. Scheduling of vehicles from a
central depot to a number of delivery points. Operations Research,
1964, 12(4): 568-581.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from .instance import Instance


def clarke_wright(inst: Instance) -> Tuple[List[List[int]], int]:
    """用节约算法求解 CVRP。

    返回 (routes, total_cost)。routes 中每条路径都是从 depot 出发
    并回到 depot 的客户序列。

    算法步骤：
    1. 初始解：每个客户单独一条路径，共 n-1 条。
    2. 对每个客户对 (i, j) 计算节省量 s_ij，按降序排列。
    3. 依次取出 (i, j)：
       - 若 i、j 分属不同路径，且都是各自路径的端点（非内部点），
         且两条路径载重之和不超过容量 Q，则合并两条路径；
       - 否则跳过。
    4. 直到所有客户对处理完毕。
    """
    depot = inst.depot
    d = inst.dist
    dem = inst.demands
    cap = inst.capacity

    # 步骤 1：每客户一条路径。用“路径号”数组记录每个客户当前所属路径，
    # 避免反复在列表里查找，降低复杂度。
    routes: Dict[int, List[int]] = {c: [c] for c in inst.customers}
    route_of: Dict[int, int] = {c: c for c in inst.customers}
    load: Dict[int, int] = {c: dem[c] for c in inst.customers}

    # 步骤 2：计算并排序全部节省量。排序时以 (i, j) 作为次级键，
    # 保证相同节省量下的合并顺序唯一，从而保证结果可复现。
    savings: List[Tuple[float, int, int]] = []
    customers = inst.customers
    for idx, i in enumerate(customers):
        for j in customers[idx + 1:]:
            s = d[depot][i] + d[depot][j] - d[i][j]
            if s > 0:
                savings.append((s, i, j))
    savings.sort(key=lambda t: (-t[0], t[1], t[2]))

    # 步骤 3：按节约量从大到小尝试合并
    for s, i, j in savings:
        ri, rj = route_of[i], route_of[j]
        if ri == rj:
            continue                      # 已在同一条路径内，合并会成环
        if load[ri] + load[rj] > cap:
            continue                      # 合并后超容量
        path_i, path_j = routes[ri], routes[rj]

        # 端点判断：只有端点才能直接相连，内部点相连会破坏路径结构
        i_is_head = path_i[0] == i
        i_is_tail = path_i[-1] == i
        j_is_head = path_j[0] == j
        j_is_tail = path_j[-1] == j
        if not (i_is_head or i_is_tail) or not (j_is_head or j_is_tail):
            continue

        # 统一成“path_i 以 i 结尾、path_j 以 j 开头”的方向再拼接
        if i_is_head:
            path_i = path_i[::-1]
        if j_is_tail:
            path_j = path_j[::-1]
        merged = path_i + path_j

        # 更新结构：保留 ri 作为合并后路径号，删除已并入的 rj。
        # 注意必须真的从字典中移除 rj，否则同一条路径会被统计两次，
        # 表现为“客户重复访问”的不可行解。
        routes[ri] = merged
        load[ri] += load[rj]
        for c in merged:
            route_of[c] = ri
        del routes[rj]
        del load[rj]

    final_routes = list(routes.values())
    total = inst.solution_cost(final_routes)
    return final_routes, total
