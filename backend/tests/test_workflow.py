"""在测试库验证预约履约、审计触发器及在线采集的事务行为。"""

import importlib
import json

import pymysql
import pytest

API = "/api/v1"


def one(db, sql, args=()):
    with db.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def success(response):
    assert response.is_success, response.text
    return response.json()["data"]


def test_dispatch_and_delivery(client, headers, db):
    tourist, admin = headers["tourist"], headers["admin"]
    photographer = one(
        db,
        """SELECT p.photographer_id,p.base_region_id FROM photographers p
        JOIN users u USING(user_id) WHERE username='demo_photographer'""",
    )
    pid = photographer["photographer_id"]
    site = one(
        db,
        """WITH RECURSIVE tree AS (
        SELECT region_id FROM regions WHERE region_id=%s UNION ALL
        SELECT r.region_id FROM regions r JOIN tree t ON r.parent_id=t.region_id)
        SELECT spot_id FROM spots JOIN tree USING(region_id) WHERE audit_status='APPROVED' LIMIT 1""",
        (photographer["base_region_id"],),
    )

    def create_approved(start, end):
        receipt = success(
            client.post(
                API + "/orders",
                headers=tourist,
                json={
                    "spot_id": site["spot_id"],
                    "budget": 405,
                    "shoot_start_time": "2093-03-01T" + start + ":00+08:00",
                    "shoot_end_time": "2093-03-01T" + end + ":00+08:00",
                },
            )
        )
        assert receipt["task"] is None
        oid = receipt["order_id"]
        success(
            client.post(f"{API}/admin/orders/{oid}/audit", headers=admin, json={"decision": "APPROVED"})
        )
        return oid

    def dispatch(oid, photographer_id):
        return client.post(
            f"{API}/admin/orders/{oid}/dispatch", headers=admin, json={"photographer_id": photographer_id}
        )

    first = create_approved("09:00", "10:00")
    overlap = create_approved("09:45", "11:00")
    adjacent = create_approved("10:00", "11:00")
    task = success(dispatch(first, pid))["task_id"]

    candidates = f"{API}/admin/orders/{overlap}/candidate-photographers"
    rows = success(
        client.get(candidates, headers=admin, params={"include_conflicted": "true", "page_size": 100})
    )["items"]
    busy = next(row for row in rows if row["photographer_id"] == pid)
    assert busy["is_conflicted"] is True
    assert busy["conflict_windows"] == [{
        "shoot_start_time": "2093-03-01T09:00:00+08:00",
        "shoot_end_time": "2093-03-01T10:00:00+08:00",
    }]
    free = success(client.get(candidates, headers=admin, params={"page_size": 100}))["items"]
    assert pid not in {row["photographer_id"] for row in free}
    assert all(row["conflict_windows"] == [] for row in free)
    rejection = dispatch(overlap, pid)
    assert (rejection.status_code, rejection.json()["code"]) == (409, 40001)
    assert one(db, "SELECT task_id FROM dispatch_tasks WHERE order_id=%s", (overlap,)) is None
    assert (
        one(db, "SELECT order_status FROM photo_orders WHERE order_id=%s", (overlap,))["order_status"]
        == "APPROVED_WAIT_DISPATCH"
    )
    assert success(dispatch(adjacent, pid))["task_status"] == "ASSIGNED"

    unverified = one(db, "SELECT photographer_id FROM photographers WHERE verify_status='PENDING' LIMIT 1")[
        "photographer_id"
    ]
    not_verified = dispatch(overlap, unverified)
    assert (not_verified.status_code, not_verified.json()["code"]) == (409, 40002)
    admin_id = one(db, "SELECT user_id FROM users WHERE username='demo_admin'")["user_id"]
    with db.cursor() as cur, pytest.raises(pymysql.MySQLError) as blocked:
        cur.execute(
            """INSERT INTO dispatch_tasks(order_id,photographer_id,dispatcher_id)
                       VALUES (%s,%s,%s)""",
            (overlap, unverified, admin_id),
        )
    assert blocked.value.args[0] & 0xFFFF == 40002
    assert blocked.value.sqlstate == "45002"

    own = headers["photographer"]
    tasks = success(
        client.get(
            API + "/photographer/tasks", headers=own, params={"task_status": "ASSIGNED", "page_size": 100}
        )
    )
    assert all(row["photographer_id"] == pid for row in tasks["items"])
    assert (
        success(
            client.patch(
                f"{API}/photographer/tasks/{task}/status", headers=own, json={"task_status": "SHOOTING"}
            )
        )["task_status"]
        == "SHOOTING"
    )
    photo = one(db, "SELECT cover_img_url AS url FROM spots WHERE cover_img_url IS NOT NULL LIMIT 1")["url"]
    assert (
        success(
            client.post(
                f"{API}/photographer/tasks/{task}/deliver", headers=own, json={"delivery_url": photo}
            )
        )["task_status"]
        == "DELIVERED"
    )
    accepted = success(
        client.post(f"{API}/tasks/{task}/accept-and-rate", headers=tourist, json={"customer_rating": 2})
    )
    assert accepted["task_status"] == "ACCEPTED" and accepted["order_status"] == "COMPLETED"
    rating = one(
        db,
        """SELECT ROUND(AVG(customer_rating),2) AS expected FROM dispatch_tasks
                       WHERE photographer_id=%s AND task_status='ACCEPTED'""",
        (pid,),
    )["expected"]
    assert accepted["rating_avg"] == float(rating)
    assert (
        one(db, "SELECT rating_avg FROM photographers WHERE photographer_id=%s", (pid,))["rating_avg"]
        == rating
    )

    cancelled = success(client.post(f"{API}/orders/{adjacent}/cancel", headers=tourist))
    assert cancelled == {"order_id": adjacent, "order_status": "CANCELLED"}
    mine = success(client.get(API + "/me/orders", headers=tourist, params={"order_status": "CANCELLED"}))
    my_cancelled = next(row for row in mine["items"] if row["order_id"] == adjacent)
    assert my_cancelled["task"]["task_status"] == "CANCELLED"
    assert my_cancelled["task"]["photographer_id"] == pid
    complete = success(
        client.get(API + "/me/orders", headers=tourist, params={"order_status": "COMPLETED"})
    )
    my_finished = next(row for row in complete["items"] if row["order_id"] == first)
    assert my_finished["task"]["customer_rating"] == 2 and my_finished["task"]["delivery_url"] == photo


def test_checkin_heat_and_order_audit(client, headers, db):
    site = one(
        db,
        """SELECT ws.ws_id,ws.spot_id,ws.work_id,s.cover_img_url,s.checkin_count,w.heat_score
                     FROM work_spots ws JOIN spots s USING(spot_id) JOIN works w USING(work_id)
                     WHERE s.cover_img_url IS NOT NULL AND s.audit_status='APPROVED' LIMIT 1""",
    )
    cid = success(
        client.post(
            API + "/checkins",
            headers=headers["tourist"],
            json={
                "ws_id": site["ws_id"],
                "shoot_date": "2026-01-01",
                "real_photo_url": site["cover_img_url"],
            },
        )
    )["checkin_id"]
    success(
        client.post(
            f"{API}/admin/audit/checkins/{cid}", headers=headers["admin"], json={"decision": "APPROVED"}
        )
    )
    counts = one(
        db,
        """SELECT s.checkin_count,w.heat_score FROM spots s,works w WHERE s.spot_id=%s AND w.work_id=%s""",
        (site["spot_id"], site["work_id"]),
    )
    assert (
        counts["checkin_count"] == site["checkin_count"] + 1
        and counts["heat_score"] == site["heat_score"] + 1
    )

    oid = success(
        client.post(
            API + "/orders",
            headers=headers["tourist"],
            json={
                "spot_id": site["spot_id"],
                "budget": 280,
                "shoot_start_time": "2093-01-20T10:00:00+08:00",
                "shoot_end_time": "2093-01-20T11:00:00+08:00",
            },
        )
    )["order_id"]
    success(
        client.post(
            f"{API}/admin/orders/{oid}/audit",
            headers=headers["admin"],
            json={"decision": "REJECTED", "reason": "测试订单无档期"},
        )
    )
    admin = one(db, "SELECT user_id FROM users WHERE username='demo_admin'")["user_id"]
    logs = "FROM audit_logs WHERE target_table='photo_orders' AND record_id=%s AND action_type=%s ORDER BY log_id DESC LIMIT 1"
    event = one(db, "SELECT user_id,client_ip,old_data_json,new_data_json " + logs, (oid, "UPDATE"))
    assert event["user_id"] == admin and event["client_ip"]
    assert json.loads(event["old_data_json"])["order_status"] == "PENDING_AUDIT"
    after = json.loads(event["new_data_json"])
    assert after["order_status"] == "REJECTED" and after["reason"] == "测试订单无档期"
    with db.cursor() as cur:
        cur.execute("SET @app_user_id=%s,@app_client_ip='127.0.0.9'", (admin,))
        try:
            cur.execute("DELETE FROM photo_orders WHERE order_id=%s", (oid,))
        finally:
            cur.execute("SET @app_user_id=NULL,@app_client_ip=NULL")
    deleted = one(db, "SELECT user_id,client_ip,old_data_json,new_data_json " + logs, (oid, "DELETE"))
    assert deleted["user_id"] == admin and deleted["client_ip"] == "127.0.0.9"
    assert json.loads(deleted["old_data_json"])["order_id"] == oid and deleted["new_data_json"] is None


def test_crawl_review_and_source_failure(client, headers, db, monkeypatch):
    crawler = importlib.import_module("02_crawl_anitabi_bangumi")
    sid = 999999990

    def source(url):
        if "bgm.tv" in url:
            return {"id": sid, "name": "在线采集集成样本"}
        if url.endswith("/lite"):
            return {"title": "在线采集集成样本"}
        return [{"id": "integration-1", "name": "在线采集集成样本取景点", "geo": [35.68, 139.72]}]

    monkeypatch.setattr(crawler, "public_json", source)

    def crawl():
        return client.post(
            API + "/admin/crawl/bangumi",
            headers=headers["admin"],
            json={"subject_id": sid, "download_images": False},
        )

    first = success(crawl())
    assert first["new_spot_count"] == 1 and first["new_scene_count"] == 1
    status = one(
        db,
        "SELECT s.audit_status FROM spots s JOIN work_spots ws USING(spot_id) WHERE ws.work_id=%s",
        (first["work_id"],),
    )
    assert status["audit_status"] == "PENDING"
    repeat = success(crawl())
    assert (
        repeat["work_id"] == first["work_id"] and repeat["new_scene_count"] == repeat["new_spot_count"] == 0
    )
    monkeypatch.setattr(crawler, "public_json", lambda url: None if url.endswith("/lite") else source(url))
    failure = crawl()
    assert (failure.status_code, failure.json()["code"]) == (502, 50001)


def test_admin_catalog_and_review_queue(client, headers, db):
    admin = headers["admin"]
    queue = success(
        client.get(API + "/admin/audit-queue", headers=admin, params={"entity_type": "photographers"})
    )
    assert queue["items"]
    applicant = queue["items"][0]
    assert applicant["entity_id"] == applicant["detail"]["photographer_id"]
    assert "id_card_no" in applicant["detail"]
    current = success(
        client.get(
            API + "/admin/orders", headers=admin, params={"order_status": "PENDING_AUDIT", "page_size": 2}
        )
    )
    assert all(o["order_status"] == "PENDING_AUDIT" and o["task"] is None for o in current["items"])
    work = {"title": "档案编辑集成样本", "work_type": "MOVIE"}
    wid = success(client.post(API + "/admin/works", headers=admin, json=work))["work_id"]
    duplicate = client.post(API + "/admin/works", headers=admin, json=work)
    assert duplicate.json()["code"] == 40900
    work["title"] += "修订版"
    assert (
        success(client.put(f"{API}/admin/works/{wid}", headers=admin, json=work))["title"] == work["title"]
    )
    assert success(client.delete(f"{API}/admin/works/{wid}", headers=admin)) == {"work_id": wid}
    country = success(client.get(API + "/regions/tree"))[0]
    region = success(client.get(API + "/regions/tree", params={"parent_id": country["region_id"]}))[0]
    spot = {"spot_name": "档案编辑集成样本地标", "region_id": region["region_id"]}
    sid = success(client.post(API + "/spots/submit", headers=headers["tourist"], json=spot))["spot_id"]
    spot["spot_name"] += "修订版"
    assert (
        success(client.put(f"{API}/admin/spots/{sid}", headers=admin, json=spot))["audit_status"]
        == "PENDING"
    )
    assert success(client.delete(f"{API}/admin/spots/{sid}", headers=admin)) == {"spot_id": sid}
    linked = one(db, "SELECT spot_id FROM photo_orders LIMIT 1")["spot_id"]
    in_use = client.delete(f"{API}/admin/spots/{linked}", headers=admin)
    assert (in_use.status_code, in_use.json()["code"]) == (409, 40901)
