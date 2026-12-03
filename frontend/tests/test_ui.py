"""真实浏览器场景使用课程库的临时副本；运行 python -m pytest -s frontend/tests。"""

import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
from urllib.error import URLError
from urllib.request import urlopen

import uvicorn


def dispatch_case(db):
    with db.cursor() as cur:
        cur.execute("""WITH RECURSIVE cities AS (
                SELECT region_id,region_id AS city_id FROM regions WHERE level=3
                UNION ALL SELECT r.region_id,c.city_id FROM regions r JOIN cities c ON r.parent_id=c.region_id
            ), waiting AS (
                SELECT o.order_id,o.shoot_start_time,o.shoot_end_time,c.city_id,
                    ROW_NUMBER() OVER (ORDER BY o.created_at,o.order_id) AS pos
                FROM photo_orders o JOIN spots s USING(spot_id) JOIN cities c USING(region_id)
                WHERE o.order_status='APPROVED_WAIT_DISPATCH'
            ), availability AS (
                SELECT w.pos,w.order_id,EXISTS(
                    SELECT 1 FROM dispatch_tasks t JOIN photo_orders b ON b.order_id=t.order_id
                    WHERE t.photographer_id=p.photographer_id AND t.task_status<>'CANCELLED'
                    AND b.shoot_start_time<w.shoot_end_time AND b.shoot_end_time>w.shoot_start_time
                ) AS busy FROM waiting w JOIN v_public_photographers p ON p.base_region_id=w.city_id
            ) SELECT order_id,CEIL(pos/12) AS page FROM availability GROUP BY order_id,pos
                HAVING MIN(busy)=0 AND MAX(busy)=1 ORDER BY pos LIMIT 1""")
        sample = cur.fetchone()
        assert sample, "请先运行 scripts/06_balance_cn_bookings.py 准备同城待派演示订单"
        return sample


def revenue_paths(db):
    with db.cursor() as cur:
        cur.execute("""SELECT country.region_name AS country, p.region_name AS province,
                c.region_name AS city, d.region_name AS district, COUNT(*) AS fulfilled
            FROM regions country JOIN regions p ON p.parent_id=country.region_id
            JOIN regions c ON c.parent_id=p.region_id JOIN regions d ON d.parent_id=c.region_id
            JOIN spots s ON s.region_id=d.region_id JOIN photo_orders o USING(spot_id)
            WHERE s.checkin_count>0 AND o.order_status IN ('DISPATCHED','COMPLETED')
            GROUP BY country.region_id,p.region_id,c.region_id,d.region_id
            ORDER BY fulfilled DESC,d.region_id""")
        paths = {}
        for row in cur:
            paths.setdefault(row["country"], [row[k] for k in ("country", "province", "city", "district")])
        return paths


def wait_http(url, child=None):
    for _ in range(240):
        if child and child.poll() is not None:
            raise RuntimeError("Vite 启动失败")
        try:
            with urlopen(url, timeout=2):
                return
        except URLError:
            time.sleep(0.25)
    raise RuntimeError("本地服务未就绪：" + url)


def test_real_browser(db, tmp_path):
    from backend.app.main import app

    order = dispatch_case(db)
    oid = order["order_id"]
    frontend = Path(__file__).resolve().parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        api = f"http://127.0.0.1:{port}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            wait_http(api + "/openapi.json")
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                ui_port = free.getsockname()[1]
            ui = f"http://127.0.0.1:{ui_port}"
            env = {
                **os.environ,
                "SEICHI_API_TARGET": api,
                "SMOKE_URL": ui,
                "SMOKE_ORDER_ID": str(oid),
                "SMOKE_ORDER_PAGE": str(order["page"]),
                "SMOKE_REGIONS": json.dumps(revenue_paths(db)),
                "SMOKE_OUTPUT": str(tmp_path),
            }
            vite = subprocess.Popen(
                [
                    "node",
                    "node_modules/vite/bin/vite.js",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(ui_port),
                    "--strictPort",
                ],
                cwd=frontend,
                env=env,
            )
            try:
                wait_http(ui, vite)
                subprocess.run(
                    ["node", "tests/real-browser.mjs"], cwd=frontend, env=env, check=True, timeout=240
                )
            finally:
                vite.terminate()
                vite.wait(timeout=10)
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    with db.cursor() as cur:
        cur.execute("SELECT order_status FROM photo_orders WHERE order_id=%s", (oid,))
        assert cur.fetchone()["order_status"] == "DISPATCHED"
