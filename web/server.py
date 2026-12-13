"""CVRP 蚁群算法在线演示服务（仅标准库）。

启动：
    cd code
    python web/server.py            # 默认 http://127.0.0.1:8000
    python web/server.py 9000       # 指定端口

接口：
    GET /                          -> 前端页面
    GET /api/solve?instance=A-n32-k5&variant=ACO+VND&alpha=1.0&beta=3.0&rho=0.1&ants=15&iters=60&seed=0
        -> JSON：总距离、偏差、耗时、各路径客户序列与载重、收敛曲线
"""

from __future__ import annotations

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.aco import ACOParams, solve          # noqa: E402
from src.instance import parse_vrp           # noqa: E402
from src.savings import clarke_wright        # noqa: E402

INSTANCES = {
    "A-n32-k5": {"file": ROOT / "data" / "A-n32-k5.vrp", "best": 784},
    "P-n16-k8": {"file": ROOT / "data" / "P-n16-k8.vrp", "best": 435},
}

VARIANTS = {
    "ACO":            {"two_opt": False, "inter": False, "cw_prior": False},
    "ACO+2opt":       {"two_opt": True,  "inter": False, "cw_prior": False},
    "ACO+VND":        {"two_opt": True,  "inter": True,  "cw_prior": False},
    "ACO+VND+CW":     {"two_opt": True,  "inter": True,  "cw_prior": True},
}

_cache: dict[str, object] = {}


def get_instance(name: str):
    if name not in _cache:
        _cache[name] = parse_vrp(str(INSTANCES[name]["file"]))
    return _cache[name]


def clamp(v: float, lo: float, hi: float, default: float) -> float:
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def run_solve(q: dict) -> dict:
    name = q.get("instance", "A-n32-k5")
    if name not in INSTANCES:
        name = "A-n32-k5"
    vname = q.get("variant", "ACO+VND")
    if vname not in VARIANTS:
        vname = "ACO+VND"
    spec = VARIANTS[vname]

    inst = get_instance(name)
    best_known = INSTANCES[name]["best"]

    params = ACOParams(
        n_ants=int(clamp(q.get("ants"), 5, 40, 15)),
        alpha=clamp(q.get("alpha"), 0.2, 3.0, 1.0),
        beta=clamp(q.get("beta"), 0.5, 8.0, 3.0),
        rho=clamp(q.get("rho"), 0.01, 0.9, 0.1),
        elite_weight=1.0,
        cw_kappa=2.0,
        q=1.0,
        iterations=int(clamp(q.get("iters"), 20, 200, 60)),
        seed=int(clamp(q.get("seed"), 0, 9999, 0)),
        use_two_opt=spec["two_opt"],
        use_inter_route=spec["inter"],
        init_from_cw=spec["cw_prior"],
    )

    cw_routes, _ = clarke_wright(inst)
    t0 = time.perf_counter()
    res = solve(inst, params, cw_routes)
    elapsed = time.perf_counter() - t0

    routes = res["best_routes"]
    cost = res["best_cost"]
    feasible, msg = inst.check_feasible(routes)
    if not feasible:
        raise RuntimeError(f"不可行解：{msg}")

    return {
        "instance": name,
        "variant": vname,
        "cost": cost,
        "best_known": best_known,
        "gap": round((cost - best_known) / best_known * 100, 3),
        "time": round(elapsed, 3),
        "coords": inst.coords,
        "demands": inst.demands,
        "capacity": inst.capacity,
        "routes": routes,
        "loads": [inst.route_load(r) for r in routes],
        "route_costs": [inst.route_cost(r) for r in routes],
        "history": res["history"],
        "params": {
            "ants": params.n_ants, "alpha": params.alpha, "beta": params.beta,
            "rho": params.rho, "iters": params.iterations, "seed": params.seed,
        },
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):          # 静音默认访问日志
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            html = (Path(__file__).parent / "index.html").read_bytes()
            self._send(200, html, "text/html; charset=utf-8")
            return

        if parsed.path == "/api/solve":
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            try:
                data = run_solve(q)
            except Exception as exc:                     # noqa: BLE001
                payload = json.dumps({"error": str(exc)}, ensure_ascii=False).encode()
                self._send(500, payload, "application/json; charset=utf-8")
                return
            payload = json.dumps(data, ensure_ascii=False).encode()
            self._send(200, payload, "application/json; charset=utf-8")
            return

        self._send(404, b'{"error":"not found"}', "application/json; charset=utf-8")


def main() -> None:
    # 云端部署时平台通过 $PORT 指定端口，需要绑定 0.0.0.0 才能被访问
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "0.0.0.0")
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"CVRP 演示服务已启动： http://127.0.0.1:{port}  (bind {host}:{port})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
