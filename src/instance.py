"""CVRP 算例读取与距离矩阵构建。

本模块只依赖 Python 标准库。设计要点：
1. 严格遵守 VRPLIB 的 EUC_2D 距离口径（欧氏距离四舍五入取整），
   否则得到的路径长度与官方公布的最优值不可比。
2. 距离矩阵一次性预计算，供蚁群构造与 2-opt 局部搜索共用，
   避免在迭代内层重复计算平方根。

数据来源：VRPLIB / CVRPLIB（Augerat 等，Set A 与 Set P）。
"""

from __future__ import annotations

import math
from typing import List, Tuple


class Instance:
    """一个 CVRP 算例。

    节点编号统一重排为 0..n-1，其中 0 号为仓库（depot），
    1..n-1 为客户。原始文件中的编号从 1 开始，解析时做 -1 平移，
    这样后面的代码可以直接用下标访问客户列表。
    """

    def __init__(
        self,
        name: str,
        capacity: int,
        coords: List[Tuple[float, float]],
        demands: List[int],
        comment: str = "",
        depot: int = 0,
    ) -> None:
        self.name = name
        self.capacity = capacity
        self.coords = coords
        self.demands = demands
        self.comment = comment
        self.depot = depot
        self.n = len(coords)                  # 含仓库的节点数
        self.customers = list(range(self.n))
        self.customers.remove(depot)
        # 预计算对称距离矩阵，元素为整数（与 VRPLIB 口径一致）
        self.dist = self._build_dist_matrix()

    # ------------------------------------------------------------------
    # 距离
    # ------------------------------------------------------------------
    def _build_dist_matrix(self) -> List[List[int]]:
        """构建 n x n 的整数距离矩阵。

        EUC_2D 的官方定义是 nint(sqrt(dx^2+dy^2))，即四舍五入。
        这里用 floor(d + 0.5) 实现，避免 Python round() 的银行家舍入
        在 .5 处产生偶入偏差。
        """
        n = self.n
        mat = [[0] * n for _ in range(n)]
        for i in range(n):
            xi, yi = self.coords[i]
            row = mat[i]
            for j in range(i + 1, n):
                xj, yj = self.coords[j]
                d = math.hypot(xi - xj, yi - yj)
                dij = int(d + 0.5)
                row[j] = dij
                mat[j][i] = dij
        return mat

    # ------------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------------
    def route_cost(self, route: List[int]) -> int:
        """计算单条闭合路径（depot -> route -> depot）的长度。"""
        if not route:
            return 0
        total = self.dist[self.depot][route[0]]
        for a, b in zip(route, route[1:]):
            total += self.dist[a][b]
        total += self.dist[route[-1]][self.depot]
        return total

    def solution_cost(self, routes: List[List[int]]) -> int:
        """计算整个解（多条路径）的总长度。"""
        return sum(self.route_cost(r) for r in routes)

    def route_load(self, route: List[int]) -> int:
        """单条路径的载重之和。"""
        return sum(self.demands[c] for c in route)

    def check_feasible(self, routes: List[List[int]]) -> Tuple[bool, str]:
        """校验解的可行性：客户恰好访问一次、不超容量。

        该函数在实验中用于“结果自检”，一旦不可行立即报错，
        避免把不可行解写进结果文件。
        """
        seen = []
        for r in routes:
            if not r:
                return False, "存在空路径"
            load = self.route_load(r)
            if load > self.capacity:
                return False, f"路径载重 {load} 超过容量 {self.capacity}"
            seen.extend(r)
        if sorted(seen) != sorted(self.customers):
            return False, "存在重复访问或遗漏客户"
        return True, "ok"


def parse_vrp(path: str) -> Instance:
    """解析 VRPLIB 格式的 CVRP 算例文件。

    只解析本课程设计用到的字段：NAME / COMMENT / DIMENSION /
    CAPACITY / NODE_COORD_SECTION / DEMAND_SECTION / DEPOT_SECTION。
    解析器对空格数量、行尾空白不敏感。
    """
    name = ""
    comment = ""
    capacity = 0
    coords: List[Tuple[float, float]] = []
    demands: List[int] = []
    depot_raw = 1
    section = None

    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            upper = line.upper()

            if upper.startswith("EOF"):
                break
            if ":" in line and not line[0].isdigit():
                key, _, value = line.partition(":")
                key = key.strip().upper()
                value = value.strip()
                if key == "NAME":
                    name = value
                elif key == "COMMENT":
                    comment = value
                elif key == "CAPACITY":
                    capacity = int(float(value))
                continue

            if upper.startswith("NODE_COORD_SECTION"):
                section = "coord"
                continue
            if upper.startswith("DEMAND_SECTION"):
                section = "demand"
                continue
            if upper.startswith("DEPOT_SECTION"):
                section = "depot"
                continue

            parts = line.split()
            if section == "coord":
                coords.append((float(parts[1]), float(parts[2])))
            elif section == "demand":
                demands.append(int(float(parts[1])))
            elif section == "depot":
                value = int(float(parts[0]))
                if value > 0:
                    depot_raw = value

    if not coords or not demands:
        raise ValueError(f"算例文件解析失败：{path}")
    if len(coords) != len(demands):
        raise ValueError(f"坐标数与需求量个数不一致：{path}")

    return Instance(
        name=name or path,
        capacity=capacity,
        coords=coords,
        demands=demands,
        comment=comment,
        depot=depot_raw - 1,   # 文件名内编号从 1 开始，转成 0 基下标
    )


def nearest_neighbor_length(inst: Instance) -> int:
    """最近邻构造的路径长度，用作信息素初值的尺度基准。

    ACO 的信息素初值通常取 1/(n * L_nn)，其中 L_nn 为一个粗略的
    路径长度量级，这样初始信息素与后续沉积量处于同一数量级。
    """
    unvisited = set(inst.customers)
    cur = inst.depot
    total = 0
    while unvisited:
        nxt = min(unvisited, key=lambda c: inst.dist[cur][c])
        total += inst.dist[cur][nxt]
        unvisited.remove(nxt)
        cur = nxt
    total += inst.dist[cur][inst.depot]
    return total
