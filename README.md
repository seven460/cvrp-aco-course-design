# CVRP 课程设计代码说明

《智能计算原理与实践》课程设计 —— 选题 12：容量约束车辆路径问题（CVRP）的 ACO 求解

本目录是完整、可运行的源代码。核心算法**不依赖任何第三方包**，只需要 Python 3.8 及以上版本。

---

## 一、项目简介

实现并对比两类求解 CVRP 的算法：

- **Clarke-Wright 节约算法（CW）**：确定性构造启发式，作为基线；
- **蚁群算法（ACO）**：主算法，内嵌两级局部搜索——每只蚂蚁的解做路径内 2-opt，每代最优解再做含 Relocate/Swap 的变邻域下降（VND），并可选地用 CW 解初始化信息素。

在 VRPLIB 标准算例 `A-n32-k5`（31 客户）与 `P-n16-k8`（15 客户）上运行四组实验，输出 CSV 结果与图表。

## 在线演示

**https://cvrp-aco-demo.app.workbuddy.host/?sharecode=KLY7KSFFSJ**

选择算例与算法变体，点击「运行求解」即可看到路径方案与收敛曲线。服务端就是本目录的
`web/server.py`（纯标准库，零依赖），前端为单文件 `web/index.html`。

完整接口文档（参数、响应字段、示例、实测验证记录）见 **`web/README.md`**。

---

## 二、环境配置

| 项 | 要求 |
| --- | --- |
| Python | 3.8 及以上（开发环境 3.13.14） |
| 第三方包 | 无，仅标准库 |
| 操作系统 | Windows / Linux / macOS 均可 |
| MATLAB（可选） | R2020b 及以上，仅用于生成图表；不装也可核对全部数值结果 |

```bash
# 无需 pip install，确认 Python 版本即可
python --version
```

`requirements.txt` 中已注明"无第三方依赖"，这是刻意的设计：本机 pip 源不可用，同时也让评审者无需配置虚拟环境。

---

## 三、目录结构

```
code/
├── data/
│   ├── A-n32-k5.vrp           # VRPLIB 算例（31 客户，容量 100，最优 784）
│   └── P-n16-k8.vrp           # VRPLIB 算例（15 客户，容量 35，最优 435）
├── src/
│   ├── instance.py            # 算例解析、整数距离矩阵、可行性校验
│   ├── savings.py             # Clarke-Wright 节约算法
│   ├── local_search.py        # 2-opt 与 VND（Relocate / Swap）
│   ├── aco.py                 # 蚁群算法主循环
│   └── metrics.py             # 统计汇总（均值、标准差、gap、命中率）
├── config.py                  # 算例、参数、变体、种子划分（改这里即可复现）
├── run_experiments.py         # 实验入口（E1—E4）
├── figures/make_figures.m     # MATLAB 脚本：由 CSV 生成 6 张图
├── web/                       # 在线演示（server.py + index.html，零依赖）
├── results/
│   ├── csv/                   # 实验结果（5 个 CSV）
│   ├── figures/               # 图表（PDF 矢量 + PNG 300dpi）
│   └── logs/                  # 运行日志与最优路径 JSON
├── requirements.txt
└── README.md
```

---

## 四、运行方法

所有命令均在 `code/` 目录下执行。

```bash
# 1) 复现全部实验（约 6 分钟）
python run_experiments.py --exp all

# 2) 只跑某一组实验
python run_experiments.py --exp e1      # 参数敏感性（约 3 分钟）
python run_experiments.py --exp e2      # 消融实验（约 2 分钟）
python run_experiments.py --exp e3      # 汇总统计（复用 e2 结果）
python run_experiments.py --exp e4      # 规模扩展（复用 e2 结果）

# 3) 快速自检（每算例仅 20 代，约 1 分钟，用于确认环境可用）
python run_experiments.py --exp all --quick

# 4) 生成图表（需要 MATLAB）
matlab -batch "addpath('figures'); make_figures"
```

**参数含义**

| 参数 | 取值 | 说明 |
| --- | --- | --- |
| `--exp` | `all` / `e1` / `e2` / `e3` / `e4` | 选择实验组 |
| `--quick` | 开关 | 快速自检模式，迭代代数降为 20，结果不可用于正文 |

---

## 五、参数与变体

默认参数集中在 `config.py` 的 `BASE_PARAMS`：

```python
BASE_PARAMS = {
    "n_ants": 20,       # 蚂蚁数 m
    "alpha": 1.0,       # 信息素权重
    "beta": 3.0,        # 启发式权重
    "rho": 0.1,         # 挥发率
    "elite_weight": 1.0,
    "cw_kappa": 2.0,    # CW 先验强度
    "q": 1.0,
}
```

消融变体在 `config.VARIANTS` 中定义，7 个变体覆盖"局部搜索强度 × 是否用 CW 先验"的组合。**修改变体不需要改算法代码**，只改配置即可保证"只变一个因素"。

种子划分（`config.py`）：

```python
TUNING_SEEDS   = [0, 1, 2, 3, 4]        # 仅用于 E1 调参
EVAL_SEEDS = {
    "A-n32-k5": list(range(5, 15)),     # 评估用 10 个种子
    "P-n16-k8": list(range(0, 10)),
}
```

调参集与评估集不重叠，参数在评估开始前冻结。

---

## 六、如何查看结果

| 想看的 | 文件 |
| --- | --- |
| 各算法均值、标准差、gap、耗时 | `results/csv/e3_summary.csv` |
| 消融实验的逐次运行结果 | `results/csv/e2_ablation.csv` |
| 参数敏感性的每次运行 | `results/csv/e1_sensitivity.csv` |
| 最终方案的收敛曲线数据 | `results/csv/e3_convergence.csv` |
| 两算例的规模对比 | `results/csv/e4_scale.csv` |
| 最优路径的坐标与载重 | `results/logs/best_routes_A-n32-k5.json` |
| 本次运行的参数与种子 | `results/logs/run_log.json` |
| 图表 | `results/figures/*.pdf`、`*.png` |

CSV 使用 `utf-8-sig` 编码，Excel 直接双击打开不会乱码。

**核对正文数字的示例**：正文表 5-1 中"ACO+VND 均值 784.00、标准差 0.00"，对应 `e3_summary.csv` 里 `instance=A-n32-k5, variant=ACO+VND` 一行。

---

## 七、复现性说明

1. 所有随机性来自 `random.Random(seed)`，不触碰全局随机状态；
2. 同一 `seed`、同一参数、同一算例，结果完全一致；
3. 每条结果落盘前经 `check_feasible()` 校验（客户全覆盖、不超容量），不可行立即抛错；
4. `run_log.json` 记录命令、Python 版本、参数、变体定义与种子范围，可据此追溯任一次运行；
5. 距离采用 VRPLIB 的 EUC_2D 口径（四舍五入取整），否则与官方最优值不可比。

---

## 八、常见问题

**Q1：运行时报 `ModuleNotFoundError: No module named 'src'`**
A：没有在 `code/` 目录下执行。先 `cd code`，再运行 `python run_experiments.py`。

**Q2：MATLAB 命令报错或找不到**
A：图表生成依赖 MATLAB。若环境没有 MATLAB，可跳过本步：所有数值结果已在 CSV 中，图表已在 `results/figures/` 中提供 PDF 与 PNG，不影响核对。

**Q3：结果与正文数字略有差异**
A：先确认三件事：是否用了 `--quick`（会把代数降到 20）、是否改动过 `config.py` 的种子或参数、Python 版本是否一致（不同版本 `random` 实现相同，但浮点运算可能有极微小差异）。正常情况下，`--exp all` 的结果应与正文一致。

**Q4：为什么 P-n16-k8 上所有变体结果都一样？**
A：该算例容量紧（装载率 87.9%）、路径少，ACO 各变体都收敛到同一局部最优 450，与最优 435 相差 3.45%。这一现象在正文 5.2 节有分析，是真实结果，不是程序错误。

**Q5：为什么 CW 只运行一次？**
A：CW 是确定性算法，相同算例的结果唯一，多次运行得到同一个数，不构成统计样本。正文与 CSV 中均标注 `deterministic=yes`。
