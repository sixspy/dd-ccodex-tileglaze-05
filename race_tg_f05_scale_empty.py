"""tileglaze-05 并发双请求脚本：两名司磅同时对 TG-2026-1204-02 提交空秤估算。

用法：
  1) 起服务：uvicorn app:app --port 13811
  2) 另开终端：python3 race_tg_f05_scale_empty.py [base_url]

期望：恰一笔估算进影子扣留匣（HTTP 200），另一笔被互斥车道拦下（HTTP 400）。
注意：同批在途估算只许一笔，重复跑前请重置 data/tileglaze.db。
"""
from __future__ import annotations

import sys
import threading

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:13811"
RUN_NO = "TG-2026-1204-02"
ESTIMATE_G = 1150.0  # 昨夜便签上的估算克重
SEATS = [("glaze01", "glaze01"), ("glaze02", "glaze02")]  # 两名司磅


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=10.0) as client:
        tokens: dict[str, str] = {}
        for username, password in SEATS:
            r = client.post("/api/login", json={"username": username, "password": password})
            r.raise_for_status()
            tokens[username] = r.json()["token"]

        h = {"X-Token": tokens[SEATS[0][0]]}
        items = client.get("/api/mes/runs", params={"q": RUN_NO}, headers=h).json()["items"]
        run = next((r for r in items if r["run_no"] == RUN_NO), None)
        if run is None:
            print(f"找不到批次 {RUN_NO}")
            return 1
        rid = run["id"]
        print(f"批次 {RUN_NO}（id={rid}）湿釉克重格当前 = {run['wet_g']}（应为空）")

        barrier = threading.Barrier(len(SEATS))
        outcomes: dict[str, tuple[int, dict]] = {}

        def submit(username: str) -> None:
            barrier.wait()
            r = client.post(
                f"/api/mes/runs/{rid}/estimate",
                json={"grams": ESTIMATE_G},
                headers={"X-Token": tokens[username]},
            )
            outcomes[username] = (r.status_code, r.json())

        threads = [threading.Thread(target=submit, args=(u,)) for u, _ in SEATS]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        for username, (code, body) in sorted(outcomes.items()):
            print(f"司磅 {username}: HTTP {code} {body}")

        accepted = [u for u, (c, _) in outcomes.items() if c == 200]
        refused = [u for u, (c, _) in outcomes.items() if c == 400]
        if len(accepted) == 1 and len(refused) == 1:
            print(f"互斥车道拦住第二笔：胜者 {accepted[0]}，被拦 {refused[0]}")
            return 0
        print(f"互斥失效：{len(accepted)} 笔被接受（应为 1）")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
