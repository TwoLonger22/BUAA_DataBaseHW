from datetime import date
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from openpyxl import Workbook, load_workbook

API = "/api/v1"
SAMPLES = Path(__file__).resolve().parents[2] / "scripts" / "samples"


def ok(response):
    assert response.status_code in (200, 201), response.text
    envelope = response.json()
    assert envelope["code"] == 0
    return envelope["data"]


def test_catalog_search_and_map(client, headers):
    home = ok(client.get(API + "/explore/home"))
    assert home["counts"]["work_count"] >= 80
    scene = next(s for s in home["featured_scenes"] if s["anime_frame_url"])
    work = ok(client.get(API + f"/works/{scene['work_id']}"))
    assert any(s["ws_id"] == scene["ws_id"] for s in work["scenes"])
    filtered = ok(client.get(API + "/works", params={"keyword": work["title"], "type": work["work_type"]}))
    assert any(w["work_id"] == work["work_id"] for w in filtered["items"])
    spot = ok(client.get(API + f"/spots/{scene['spot_id']}"))
    country = spot["region_path"][0]
    assert country["level"] == 1
    selected = {"region_id": country["region_id"], "work_id": work["work_id"]}
    points = ok(client.get(API + "/explore/map-points", params=selected))
    assert all(work["work_id"] in p["work_ids"] for p in points)
    point = next(p for p in points if p["spot_id"] == spot["spot_id"])
    assert point["scene_image_url"] in {s["anime_frame_url"] for s in spot["scenes"]}
    assert point["cover_img_url"] == spot["cover_img_url"]
    for entry in work["scenes"]:
        assert entry["work_cover_url"] == work["cover_url"]
        if entry["spot_id"] == spot["spot_id"]:
            assert entry["cover_img_url"] == spot["cover_img_url"]
    assert client.get(API + "/explore/map-points", params={"west": 5}).json()["code"] == 40000
    spots = ok(client.get(API + "/spots", params=selected))
    assert spots["total"] == len(points)
    hits = ok(client.get(API + "/search", params={"keyword": "你的名字"}))
    assert any(
        "你的名字" in w["title"] and any(m["matched"] for m in w["highlight"]) for w in hits["works"]
    )
    assert client.get(API + "/recommendations").json()["code"] == 40000
    nearby = ok(client.get(API + "/recommendations", params={"spot_id": spot["spot_id"]}))
    assert nearby["works"] and nearby["spots"]
    city = next(r for r in spot["region_path"] if r["level"] == 3)
    city_spots = ok(client.get(API + "/explore/map-points", params={"region_id": city["region_id"]}))
    assert {s["spot_id"] for s in nearby["spots"]} <= {s["spot_id"] for s in city_spots}
    recommendations = ok(client.get(API + "/recommendations", headers=headers["tourist"]))
    assert recommendations["works"] and recommendations["spots"]


def test_compare_and_submit(client, headers, db):
    saved = ok(client.get(API + "/routes", params={"page_size": 3}))["items"]
    assert len(saved) == 3
    ids = [r["route_id"] for r in saved]
    route = ok(client.get(API + f"/routes/{ids[0]}"))
    comparison = ok(client.post(API + "/compare/routes", json={"route_ids": ids}))
    assert [r["route_id"] for r in comparison] == ids
    assert comparison[0]["total_distance_km"] == route["total_distance_km"] > 0
    countries = ok(client.get(API + "/regions/tree"))
    region_ids = [r["region_id"] for r in countries]
    regions = ok(client.post(API + "/compare/regions", json={"region_ids": region_ids}))
    assert [r["region_id"] for r in regions] == region_ids
    for region in regions:
        assert region["spot_count"] > 0 and region["leaf_region_count"] > 0
    # Compute the numerator and denominator from the individual rated tasks.
    with db.cursor() as cur:
        cur.execute("""SELECT t.customer_rating, o.spot_id, s.region_id
                       FROM dispatch_tasks t JOIN photo_orders o USING(order_id) JOIN spots s USING(spot_id)
                       WHERE t.task_status='ACCEPTED' AND t.customer_rating IS NOT NULL""")
        scored = cur.fetchall()
        cur.execute("SELECT region_id,parent_id FROM regions")
        parents = {r["region_id"]: r["parent_id"] for r in cur.fetchall()}

    def country(region_id):
        while parents[region_id] is not None:
            region_id = parents[region_id]
        return region_id

    def check_rate(actual, rows):
        ratings = [r["customer_rating"] for r in rows]
        if ratings:
            assert abs(actual - 100 * sum(r >= 4 for r in ratings) / len(ratings)) <= 0.00501
        else:
            assert actual is None

    stops = {s["spot_id"] for s in route["stops"]}
    check_rate(comparison[0]["positive_rating_rate"], (r for r in scored if r["spot_id"] in stops))
    for summary in regions:
        check_rate(summary["positive_rating_rate"],
                   (r for r in scored if country(r["region_id"]) == summary["region_id"]))
    submitted = ok(
        client.post(
            API + "/routes",
            headers=headers["tourist"],
            json={
                "route_name": "集成测试巡礼线",
                "region_id": route["region_id"],
                "stops": [{"spot_id": route["stops"][0]["spot_id"], "step_order": 1}],
            },
        )
    )
    assert submitted["audit_status"] == "PENDING"
    assert client.get(API + f"/routes/{submitted['route_id']}").status_code == 404


def test_submit_spot_and_checkin(client, headers):
    scene = ok(client.get(API + "/explore/home"))["featured_scenes"][0]
    spot = ok(client.get(API + f"/spots/{scene['spot_id']}"))
    pending = ok(
        client.post(
            API + "/spots/submit",
            headers=headers["tourist"],
            json={
                "spot_name": "集成测试待审地标",
                "work_id": scene["work_id"],
                "region_id": spot["region_id"],
            },
        )
    )
    assert pending["audit_status"] == "PENDING"
    assert client.get(API + f"/spots/{pending['spot_id']}").status_code == 404
    data = {
        "ws_id": scene["ws_id"],
        "shoot_date": date.today().isoformat(),
        "real_photo_url": scene["cover_img_url"],
    }
    checkin = ok(client.post(API + "/checkins", json=data, headers=headers["tourist"]))
    assert checkin["audit_status"] == "PENDING"
    mine = ok(
        client.get(API + "/me/checkins", params={"audit_status": "PENDING"}, headers=headers["tourist"])
    )
    assert any(c["checkin_id"] == checkin["checkin_id"] for c in mine["items"])
    assert (
        client.post(API + f"/checkins/{checkin['checkin_id']}/like", headers=headers["tourist"]).status_code
        == 404
    )
    cover = client.get(scene["cover_img_url"])
    assert cover.status_code == 200
    upload = ok(
        client.post(
            API + "/checkins",
            headers=headers["tourist"],
            files={"file": ("photo.jpg", cover.content, "image/jpeg")},
            data={"ws_id": scene["ws_id"], "shoot_date": "2026-01-01"},
        )
    )
    mine = ok(
        client.get(API + "/me/checkins", params={"audit_status": "PENDING"}, headers=headers["tourist"])
    )
    uploaded = next(c for c in mine["items"] if c["checkin_id"] == upload["checkin_id"])
    assert uploaded["real_photo_url"].startswith("/media/uploads/")
    assert client.get(uploaded["real_photo_url"]).content == cover.content
    recs = ok(
        client.get(
            API + "/recommendations", params={"spot_id": spot["spot_id"]}, headers=headers["tourist"]
        )
    )
    assert all(s["spot_id"] != spot["spot_id"] for s in recs["spots"])
    if spot["checkins"]:
        approved = spot["checkins"][0]
        liked = ok(
            client.post(API + f"/checkins/{approved['checkin_id']}/like", headers=headers["tourist"])
        )
        assert liked["like_count"] == approved["like_count"] + 1


def test_excel_import_export_and_rollback(client, headers, db):
    source = SAMPLES / "cn_spots_import.xlsx"

    def upload(data):
        return client.post(
            API + "/data/import/excel", files={"file": (source.name, data)}, headers=headers["admin"]
        )

    with source.open("rb") as stream:
        imported = ok(upload(stream))
    assert imported["success_count"] >= 50 and imported["failed_count"] == 0
    with db.cursor() as cur:
        cur.execute("SELECT work_id FROM works WHERE external_bgm_id IS NULL ORDER BY work_id LIMIT 1")
        wid = cur.fetchone()["work_id"]
    response = client.get(API + "/data/export/excel", params={"work_id": wid})
    assert response.status_code == 200 and response.headers["content-disposition"].startswith("attachment")
    export = load_workbook(BytesIO(response.content), read_only=True)
    try:
        assert export.active.max_column == 8 and export.active.max_row >= 2
    finally:
        export.close()
    template = load_workbook(source, read_only=True)
    try:
        columns, first = list(template.active.values)[:2]
    finally:
        template.close()
    book = Workbook()
    book.active.append(columns)
    changed = list(first)
    changed[0] = "集成测试回滚影片"
    book.active.append(changed)
    changed[5] = "缺失的区划"
    book.active.append(changed)
    output = BytesIO()
    book.save(output)
    book.close()
    failed = upload(output.getvalue()).json()
    assert failed["code"] == 40004 and failed["data"]["success_count"] == 0
    assert failed["data"]["failed"][0]["position"] == 3
    with db.cursor() as cur:
        cur.execute("SELECT work_id FROM works WHERE title=%s", (changed[0],))
        assert cur.fetchone() is None
    assert upload(b"invalid").json()["code"] == 40004


def test_xml_roundtrip_and_rollback(client, headers, db):
    def upload(data):
        return client.post(
            API + "/data/import/xml", files={"file": ("routes.xml", data)}, headers=headers["admin"]
        )

    source = (SAMPLES / "routes_sample.xml").read_bytes()
    result = ok(upload(source))
    assert result["success_count"] == 5
    first = ET.fromstring(source)[0]
    with db.cursor() as cur:
        cur.execute(
            "SELECT route_id FROM routes JOIN users ON creator_id=user_id WHERE route_name=%s AND username='demo_admin'",
            (first.attrib["name"],),
        )
        rid = cur.fetchone()["route_id"]
    response = client.get(API + "/data/export/xml", params={"route_id": rid})
    assert response.status_code == 200
    returned = ET.fromstring(response.content)[0]
    assert first.attrib == returned.attrib
    assert [n.attrib for n in first] == [n.attrib for n in returned]
    assert ok(upload(response.content))["success_count"] == 1
    first.attrib["name"] = "集成测试回滚路线"
    broken = ET.Element("routes", version="1")
    broken.append(first)
    ET.SubElement(broken, "route", name="坏路线", region_code="无效")
    failed = upload(ET.tostring(broken, encoding="UTF-8")).json()
    assert failed["code"] == 40004 and failed["data"]["failed"][0]["position"] == 2
    with db.cursor() as cur:
        cur.execute("SELECT route_id FROM routes WHERE route_name=%s", (first.attrib["name"],))
        assert cur.fetchone() is None
