"""档案管理、审核队列与在线采集。"""

import importlib
import json
import time

from pymysql.cursors import Cursor

from .core import fail
from .orders import page_query

crawler = importlib.import_module("02_crawl_anitabi_bangumi")

REVIEW_TABLES = {
    "spots": ("spot_id", "audit_status"),
    "routes": ("route_id", "audit_status"),
    "checkins": ("checkin_id", "audit_status"),
    "photographers": ("photographer_id", "verify_status"),
}
SPOT_FIELDS = ("spot_name", "region_id", "address", "lng", "lat", "open_hours", "cover_img_url")
WORK_FIELDS = (
    "title",
    "original_title",
    "work_type",
    "external_bgm_id",
    "studio_id",
    "director",
    "release_date",
    "cover_url",
    "trailer_video_url",
    "ost_audio_url",
    "synopsis",
)
EVIDENCE = {
    "spots": "SELECT * FROM spots WHERE spot_id",
    "photographers": """SELECT photographer_id,user_id,real_name,id_card_no,base_region_id,
                         base_price,portfolio_url,style_tags FROM photographers WHERE photographer_id""",
    "routes": """SELECT route_id,route_name,region_id,creator_id,est_days,est_cost,description
                 FROM routes WHERE route_id""",
    "checkins": """SELECT c.checkin_id,c.ws_id,c.real_photo_url,c.shoot_date,c.comment,c.user_id,
                   ws.anime_frame_url,s.spot_name FROM checkins c JOIN work_spots ws ON c.ws_id=ws.ws_id
                   JOIN spots s ON s.spot_id=ws.spot_id WHERE c.checkin_id""",
}


def admin_review_queue(ctx, params, body):
    tables = [params["entity_type"]] if params.get("entity_type") else REVIEW_TABLES
    branches = []
    for table in tables:
        pk, status = REVIEW_TABLES[table]
        branches.append(
            f"SELECT '{table}' AS entity_type,{pk} AS entity_id,created_at FROM {table} WHERE {status}='PENDING'"
        )
    query = "SELECT * FROM (" + " UNION ALL ".join(branches) + ") AS queue"
    page = page_query(ctx, params, query, (), "created_at,entity_type,entity_id")
    for table in tables:
        items = [row for row in page["items"] if row["entity_type"] == table]
        if not items:
            continue
        pk, _ = REVIEW_TABLES[table]
        ids = tuple(item["entity_id"] for item in items)
        details = {row[pk]: row for row in ctx.all(EVIDENCE[table] + " IN %s", (ids,))}
        if table == "routes":
            for row in details.values():
                row["stops"] = []
            for stop in ctx.all(
                """SELECT rs.route_id,rs.spot_id,s.spot_name,rs.step_order FROM route_spots rs
                       JOIN spots s ON s.spot_id=rs.spot_id WHERE rs.route_id IN %s ORDER BY rs.route_id,rs.step_order""",
                (ids,),
            ):
                details[stop.pop("route_id")]["stops"].append(stop)
        for item in items:
            item["detail"] = details.get(item["entity_id"])
    page["items"] = [item for item in page["items"] if item["detail"] is not None]
    return page


def resolve_review(ctx, params, body):
    table, eid = params["entity_type"], params["entity_id"]
    pk, column = REVIEW_TABLES[table]
    cols = column + (",user_id" if table == "photographers" else "")
    record = ctx.one(f"SELECT {cols} FROM {table} WHERE {pk}=%s FOR UPDATE", (eid,))
    if not record:
        fail(40400)
    if record[column] != "PENDING":
        fail(40003)
    decision, reason = body["decision"], body.get("reason")
    if table == "spots":
        ctx.run("SET @app_review_reason=%s", (reason,))
        try:
            ctx.run("UPDATE spots SET audit_status=%s WHERE spot_id=%s", (decision, eid))
        finally:
            ctx.run("SET @app_review_reason=NULL")
    else:
        if table == "checkins":
            ctx.run(
                "UPDATE checkins SET audit_status=%s,auditor_id=%s WHERE checkin_id=%s",
                (decision, ctx.user["user_id"], eid),
            )
        else:
            ctx.run(f"UPDATE {table} SET {column}=%s WHERE {pk}=%s", (decision, eid))
        if table == "photographers":
            ctx.run("UPDATE users SET audit_status=%s WHERE user_id=%s", (decision, record["user_id"]))
        new = {column: decision}
        if reason:
            new["reason"] = reason
        ctx.log("UPDATE", table, eid, old={column: "PENDING"}, new=new)
    return dict(entity_type=table, entity_id=eid, decision=decision)


def crawl_bangumi_subject(ctx, params, body):
    since = time.monotonic()
    sid = body["subject_id"]
    with (crawler.DATA / "anime_catalog.json").open(encoding="utf8") as stream:
        seed = next((w for w in json.load(stream) if w["id"] == sid), {"id": sid, "scenes": []})
    try:
        work = crawler.sync_subject(seed, refresh=True, require_live=True)
    except (crawler.SourceError, KeyError, TypeError, ValueError, AttributeError) as exc:
        fail(50001, f"外部采集源未返回可用数据：{exc}")
    if body.get("download_images", True):
        crawler.download_media([work])
    with ctx.conn.cursor(Cursor) as cur:
        regions = crawler.japanese_regions(cur)
        wid, spots, scenes = crawler.import_subject(
            cur, work, regions, spot_status="PENDING", submitter_id=ctx.user["user_id"]
        )
    return dict(
        subject_id=sid,
        work_id=wid,
        title=work["cn"],
        new_spot_count=spots,
        new_scene_count=scenes,
        elapsed_ms=round((time.monotonic() - since) * 1000),
    )


def write_work(ctx, body, wid=None):
    if wid is not None and not ctx.one("SELECT work_id FROM works WHERE work_id=%s FOR UPDATE", (wid,)):
        fail(40400)
    studio = body.get("studio_id")
    if studio is not None and not ctx.one("SELECT studio_id FROM studios WHERE studio_id=%s", (studio,)):
        fail(40400)
    duplicate = ctx.one(
        """SELECT work_id FROM works WHERE (external_bgm_id=%s OR
              (title=%s AND work_type=%s AND release_date <=> %s)) AND work_id<>%s LIMIT 1""",
        (body.get("external_bgm_id"), body["title"], body["work_type"], body.get("release_date"), wid or 0),
    )
    if duplicate:
        fail(40900)
    values = tuple(body.get(key) for key in WORK_FIELDS)
    if wid is None:
        fields = ",".join(WORK_FIELDS)
        placeholders = ",".join(["%s"] * len(WORK_FIELDS))
        wid = ctx.run(f"INSERT INTO works({fields}) VALUES ({placeholders})", values).lastrowid
    else:
        updates = ",".join(f"{key}=%s" for key in WORK_FIELDS)
        ctx.run(f"UPDATE works SET {updates} WHERE work_id=%s", (*values, wid))
    return ctx.one("SELECT * FROM works WHERE work_id=%s", (wid,))


def admin_create_work(ctx, params, body):
    return write_work(ctx, body)


def admin_replace_work(ctx, params, body):
    return write_work(ctx, body, params["work_id"])


def admin_delete_work(ctx, params, body):
    if not ctx.run("DELETE FROM works WHERE work_id=%s", (params["work_id"],)).rowcount:
        fail(40400)
    return {"work_id": params["work_id"]}


def admin_replace_spot(ctx, params, body):
    sid = params["spot_id"]
    if (body.get("lng") is None) != (body.get("lat") is None):
        fail(40000, "经纬度须同时提供或同时为空")
    if not ctx.one("SELECT spot_id FROM spots WHERE spot_id=%s FOR UPDATE", (sid,)):
        fail(40400)
    if not ctx.one("SELECT region_id FROM regions WHERE region_id=%s", (body["region_id"],)):
        fail(40400)
    updates = ",".join(f"{key}=%s" for key in SPOT_FIELDS)
    ctx.run(f"UPDATE spots SET {updates} WHERE spot_id=%s", (*(body.get(key) for key in SPOT_FIELDS), sid))
    return ctx.one("SELECT * FROM spots WHERE spot_id=%s", (sid,))


def admin_delete_spot(ctx, params, body):
    if not ctx.run("DELETE FROM spots WHERE spot_id=%s", (params["spot_id"],)).rowcount:
        fail(40400)
    return {"spot_id": params["spot_id"]}


def region_options(ctx, params, body):
    parent_id = params.get("parent_id")
    if parent_id is not None and not ctx.one(
        "SELECT region_id FROM regions WHERE region_id=%s", (parent_id,)
    ):
        fail(40400)
    rows = ctx.all(
        """SELECT r.*, EXISTS(SELECT 1 FROM regions child WHERE child.parent_id=r.region_id)
                     AS has_children FROM regions r WHERE r.parent_id <=> %s ORDER BY r.region_id""",
        (parent_id,),
    )
    for row in rows:
        row["has_children"] = bool(row["has_children"])
    return rows


HANDLERS = {
    f.__name__: f
    for f in (
        admin_review_queue,
        resolve_review,
        crawl_bangumi_subject,
        admin_create_work,
        admin_replace_work,
        admin_delete_work,
        admin_replace_spot,
        admin_delete_spot,
        region_options,
    )
}
