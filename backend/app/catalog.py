"""作品、地标、实拍和推荐。"""

import re

from PIL import Image, UnidentifiedImageError

from .core import fail, media_path, save_upload
from . import exchange, routes
from .spot_images import SPOT_IMAGES

WORK = "w.work_id,w.title,w.original_title,w.work_type,w.studio_id,w.release_date,w.cover_url,w.heat_score"
SPOT = f"s.spot_id,s.spot_name,s.region_id,s.address,s.lng,s.lat,s.checkin_count,{SPOT_IMAGES}"
SCENE = """ws.ws_id,ws.work_id,w.title,ws.spot_id,s.spot_name,ws.episode_no,ws.timestamp_sec,
           ws.anime_frame_url,ws.camera_guide,ws.is_featured,ws.source_url,s.cover_img_url,w.cover_url AS work_cover_url"""
SCENE_FROM = """ FROM work_spots ws JOIN works w USING(work_id) JOIN spots s USING(spot_id)
                 WHERE s.audit_status='APPROVED' """
CHECKIN = "c.checkin_id,c.ws_id,c.real_photo_url,c.shoot_date,c.comment,c.like_count,c.created_at"


def get_explore_home(ctx, params, body):
    counts = ctx.one("""SELECT (SELECT COUNT(*) FROM works) work_count,
        (SELECT COUNT(*) FROM spots WHERE audit_status='APPROVED') spot_count,
        (SELECT COUNT(*) FROM routes WHERE audit_status='APPROVED') route_count,
        (SELECT COUNT(*) FROM checkins WHERE audit_status='APPROVED') checkin_count""")
    return {
        "hot_works": ctx.all(f"SELECT {WORK} FROM works w ORDER BY heat_score DESC,work_id LIMIT 10"),
        "featured_scenes": ctx.all(
            f"SELECT {SCENE} {SCENE_FROM} AND ws.is_featured=1 ORDER BY ws.ws_id"
        ),
        "counts": counts,
    }


def spot_conditions(params):
    conditions = ["s.audit_status='APPROVED'"]
    values = []
    if params.get("region_id"):
        conditions.append("s.region_id IN (" + routes.SUBTREE + ")")
        values.append(params["region_id"])
    if params.get("work_id"):
        conditions.append("EXISTS (SELECT 1 FROM work_spots m WHERE m.spot_id=s.spot_id AND m.work_id=%s)")
        values.append(params["work_id"])
    if params.get("keyword"):
        conditions.append("(s.spot_name LIKE %s OR s.address LIKE %s)")
        values.extend([f"%{params['keyword']}%"] * 2)
    return conditions, values


def get_map_points(ctx, params, body):
    conditions, values = spot_conditions(params)
    conditions.append("s.lng IS NOT NULL")
    bounds = [params.get(key) for key in ("west", "east", "south", "north")]
    if any(bound is not None for bound in bounds):
        if None in bounds or bounds[0] > bounds[1] or bounds[2] > bounds[3]:
            fail(40000, "请提供完整、有效的地图边界。")
        conditions.extend(["s.lng BETWEEN %s AND %s", "s.lat BETWEEN %s AND %s"])
        values.extend(bounds)
    rows = ctx.all(
        f"""SELECT {SPOT},ws.work_id FROM spots s LEFT JOIN work_spots ws USING(spot_id)
                       WHERE {" AND ".join(conditions)} ORDER BY s.spot_id,ws.work_id""",
        values,
    )
    by_spot = {}
    for row in rows:
        work_id = row.pop("work_id")
        point = by_spot.setdefault(row["spot_id"], row)
        ids = point.setdefault("work_ids", [])
        if work_id is not None and (not ids or ids[-1] != work_id):
            ids.append(work_id)
    return list(by_spot.values())


def list_works(ctx, params, body):
    conditions, values = ["1=1"], []
    for key, expr in (
        ("type", "w.work_type"),
        ("studio_id", "w.studio_id"),
        ("year", "YEAR(w.release_date)"),
    ):
        if key in params:
            conditions.append(expr + "=%s")
            values.append(params[key])
    if params.get("keyword"):
        conditions.append("(w.title LIKE %s OR w.original_title LIKE %s OR w.synopsis LIKE %s)")
        values.extend([f"%{params['keyword']}%"] * 3)
    sort = {
        "heat_score_desc": "heat_score DESC",
        "release_date_desc": "release_date DESC",
        "title_asc": "title",
    }
    return routes.page(
        ctx,
        params,
        WORK,
        "FROM works w WHERE " + " AND ".join(conditions),
        sort[params["sort"]] + ",work_id",
        values,
    )


def get_work(ctx, params, body):
    wid = params["work_id"]
    result = ctx.one(
        f"""SELECT {WORK},external_bgm_id,director,synopsis,trailer_video_url,ost_audio_url
                        FROM works w WHERE work_id=%s""",
        (wid,),
    )
    if not result:
        fail(40400)
    result["studio"] = ctx.one(
        "SELECT studio_id,studio_name,country,founded_year,logo_url FROM studios WHERE studio_id=%s",
        (result["studio_id"],),
    )
    result["scenes"] = ctx.all(f"SELECT {SCENE} {SCENE_FROM} AND ws.work_id=%s ORDER BY ws.ws_id", (wid,))
    return result


def list_spots(ctx, params, body):
    conditions, values = spot_conditions(params)
    sort = {
        "checkin_count_desc": "checkin_count DESC",
        "created_at_desc": "created_at DESC",
        "spot_name_asc": "spot_name",
    }
    return routes.page(
        ctx,
        params,
        SPOT,
        "FROM spots s WHERE " + " AND ".join(conditions),
        sort[params["sort"]] + ",spot_id",
        values,
    )


def get_spot(ctx, params, body):
    sid = params["spot_id"]
    result = ctx.one(
        f"SELECT {SPOT},s.open_hours FROM spots s WHERE s.spot_id=%s AND s.audit_status='APPROVED'", (sid,)
    )
    if not result:
        fail(40400)
    result["region_path"] = ctx.all(
        """WITH RECURSIVE path AS (
        SELECT region_id,parent_id,region_name,level FROM regions WHERE region_id=%s UNION ALL
        SELECT r.region_id,r.parent_id,r.region_name,r.level FROM regions r JOIN path p ON r.region_id=p.parent_id)
        SELECT region_id,region_name,level FROM path ORDER BY level""",
        (result["region_id"],),
    )
    result["scenes"] = ctx.all(f"SELECT {SCENE} {SCENE_FROM} AND s.spot_id=%s ORDER BY ws.ws_id", (sid,))
    result["checkins"] = ctx.all(
        f"""SELECT {CHECKIN} FROM checkins c JOIN work_spots ws USING(ws_id)
        WHERE ws.spot_id=%s AND c.audit_status='APPROVED' ORDER BY c.created_at DESC,c.checkin_id DESC""",
        (sid,),
    )
    return result


def highlighted(text, keyword):
    # ngram 检索可能只命中查询中的一对相邻字。
    terms = sorted(set(keyword.split()), key=len, reverse=True)
    grams = [term[i : i + 2] for term in terms for i in range(len(term) - 1)]
    regex = re.compile("|".join(map(re.escape, dict.fromkeys(terms + grams))), re.IGNORECASE)
    hit = regex.search(text)
    start = max(0, hit.start() - 26) if hit else 0
    fragment = text[start : start + 110]
    parts = []
    last = 0
    for match in regex.finditer(fragment):
        if match.start() > last:
            parts.append({"text": fragment[last : match.start()], "matched": False})
        parts.append({"text": match[0], "matched": True})
        last = match.end()
    if last < len(fragment):
        parts.append({"text": fragment[last:], "matched": False})
    return parts


def search_catalog(ctx, params, body):
    keyword = params["keyword"].strip()
    if not keyword:
        fail(40000)
    searches = [
        (
            "works",
            "w.work_id,w.title",
            "w.title,w.original_title,w.synopsis",
            "works w",
            "1=1",
            "w.work_id",
        ),
        (
            "spots",
            "s.spot_id,s.spot_name",
            "s.spot_name,s.address",
            "spots s",
            "s.audit_status='APPROVED'",
            "s.spot_id",
        ),
        (
            "work_spots",
            "ws.ws_id,s.spot_name",
            "ws.camera_guide",
            "work_spots ws JOIN spots s USING(spot_id)",
            "s.audit_status='APPROVED'",
            "ws.ws_id",
        ),
    ]
    result = {}
    for key, fields, columns, tables, extra, tie in searches:
        match = f"MATCH({columns}) AGAINST (%s IN NATURAL LANGUAGE MODE)"
        rows = ctx.all(
            f"""SELECT {fields},{match} relevance, CONCAT_WS(' ',{columns}) source_text
             FROM {tables} WHERE {match} AND {extra} ORDER BY relevance DESC,{tie} LIMIT %s""",
            (keyword, keyword, params["limit"]),
        )
        for row in rows:
            row["highlight"] = highlighted(row.pop("source_text"), keyword)
        result[key] = rows
    ctx.log("QUERY", "works", new={"keyword": keyword, "scope": "catalog"})
    return result


def get_recommendations(ctx, params, body):
    spot, work = params.get("spot_id"), params.get("work_id")
    uid = ctx.user["user_id"] if ctx.user else None
    if not (spot or work or uid):
        fail(40000, "请选择一部作品或一个地标。")
    if spot and not ctx.one(
        "SELECT spot_id FROM spots WHERE spot_id=%s AND audit_status='APPROVED'", (spot,)
    ):
        fail(40400)
    if work and not ctx.one("SELECT work_id FROM works WHERE work_id=%s", (work,)):
        fail(40400)
    if (
        work
        and spot
        and not ctx.one(
            "SELECT ws_id FROM work_spots WHERE work_id=%s AND spot_id=%s LIMIT 1", (work, spot)
        )
    ):
        fail(40000, "该作品与指定地标没有取景关联。")
    # 有明确上下文时从该作品或地点出发；没有上下文时用本人的打卡及预约建立偏好。
    if work or spot:
        seeds = """SELECT spot_id FROM spots WHERE spot_id=%s UNION
                   SELECT ws.spot_id FROM work_spots ws JOIN spots s USING(spot_id)
                   WHERE ws.work_id=%s AND s.audit_status='APPROVED'"""
        args = [spot, work]
    else:
        seeds = """SELECT ws.spot_id FROM checkins c JOIN work_spots ws USING(ws_id) WHERE c.user_id=%s
                   UNION SELECT spot_id FROM photo_orders WHERE customer_id=%s AND order_status NOT IN ('CANCELLED','REJECTED')"""
        args = [uid, uid]
    cte = f"""WITH RECURSIVE seed_spots AS ({seeds}), seed_works AS (
        SELECT work_id FROM works WHERE work_id=%s UNION
        SELECT ws.work_id FROM work_spots ws JOIN seed_spots seed USING(spot_id)),
        cities AS (SELECT region_id,region_id city FROM regions WHERE level=3 UNION ALL
                   SELECT r.region_id,c.city FROM regions r JOIN cities c ON c.region_id=r.parent_id),
        seed_cities AS (SELECT DISTINCT city FROM seed_spots JOIN spots USING(spot_id) JOIN cities USING(region_id))
        """
    args.append(work)
    spots = ctx.all(
        cte
        + f"""SELECT {SPOT} FROM spots s LEFT JOIN cities c USING(region_id)
        WHERE s.audit_status='APPROVED' AND NOT (s.spot_id <=> %s)
          AND (NOT EXISTS (SELECT 1 FROM seed_cities) OR c.city IN (SELECT city FROM seed_cities))
          AND NOT EXISTS (
            SELECT 1 FROM checkins ci JOIN work_spots ws USING(ws_id) WHERE ci.user_id=%s AND ws.spot_id=s.spot_id)
        ORDER BY EXISTS (SELECT 1 FROM work_spots ws JOIN seed_works sw USING(work_id) WHERE ws.spot_id=s.spot_id) DESC,
                 s.checkin_count DESC,s.spot_id LIMIT %s""",
        (*args, spot, uid, params["limit"]),
    )
    works = ctx.all(
        cte
        + f"""SELECT {WORK} FROM works w WHERE NOT (w.work_id <=> %s)
        ORDER BY EXISTS (SELECT 1 FROM works sw JOIN seed_works USING(work_id) WHERE sw.studio_id=w.studio_id) DESC,
                 EXISTS (SELECT 1 FROM works sw JOIN seed_works USING(work_id) WHERE sw.work_type=w.work_type) DESC,
                 w.heat_score DESC,w.work_id LIMIT %s""",
        (*args, work, params["limit"]),
    )
    return {"spots": spots, "works": works}


def submit_spot(ctx, params, body):
    if (body.get("lat") is None) != (body.get("lng") is None):
        fail(40000, "经纬度须成对填写。")
    if not ctx.one("SELECT region_id FROM regions WHERE region_id=%s", (body["region_id"],)):
        fail(40400)
    work = body.get("work_id")
    if work and not ctx.one("SELECT work_id FROM works WHERE work_id=%s", (work,)):
        fail(40400)
    cur = ctx.run(
        """INSERT INTO spots(spot_name,region_id,address,lng,lat,open_hours,submitter_id)
                  VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        tuple(body.get(k) for k in ("spot_name", "region_id", "address", "lng", "lat", "open_hours"))
        + (ctx.user["user_id"],),
    )
    spot = cur.lastrowid
    if work:
        ctx.run(
            "INSERT INTO work_spots(work_id,spot_id,camera_guide,source_url) VALUES(%s,%s,%s,%s)",
            (work, spot, body.get("camera_guide"), body.get("source_url")),
        )
    return {"spot_id": spot, "audit_status": "PENDING"}


def submit_checkin(ctx, params, body):
    if not ctx.one(
        """SELECT ws_id FROM work_spots JOIN spots USING(spot_id)
                   WHERE ws_id=%s AND audit_status='APPROVED'""",
        (body["ws_id"],),
    ):
        fail(40400)
    if "file" in body:
        url = save_upload(ctx, body["file"], image_only=True)
    else:
        url = body["real_photo_url"]
        path = media_path(url)
        try:
            with Image.open(path) as image:
                image.verify()
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
            fail(40000, "所选媒体不能作为实拍图片。")
    cur = ctx.run(
        "INSERT INTO checkins(user_id,ws_id,shoot_date,real_photo_url,comment) VALUES(%s,%s,%s,%s,%s)",
        (ctx.user["user_id"], body["ws_id"], body["shoot_date"], url, body.get("comment")),
    )
    return {"checkin_id": cur.lastrowid, "audit_status": "PENDING"}


def like_checkin(ctx, params, body):
    cid = params["checkin_id"]
    cur = ctx.run(
        """UPDATE checkins c JOIN work_spots ws USING(ws_id) JOIN spots s USING(spot_id)
                     SET c.like_count=c.like_count+1 WHERE c.checkin_id=%s AND c.audit_status='APPROVED'
                     AND s.audit_status='APPROVED'""",
        (cid,),
    )
    if not cur.rowcount:
        fail(40400)
    return ctx.one("SELECT checkin_id,like_count FROM checkins WHERE checkin_id=%s", (cid,))


def list_my_checkins(ctx, params, body):
    sql = """FROM checkins c JOIN work_spots ws USING(ws_id) JOIN spots s USING(spot_id) JOIN works w USING(work_id)
             WHERE c.user_id=%s"""
    args = [ctx.user["user_id"]]
    if params.get("audit_status"):
        sql += " AND c.audit_status=%s"
        args.append(params["audit_status"])
    return routes.page(
        ctx,
        params,
        CHECKIN + ",c.audit_status,s.spot_id,s.spot_name,w.work_id,w.title",
        sql,
        "c.created_at DESC,c.checkin_id DESC",
        args,
    )


HANDLERS = {
    f.__name__: f
    for f in (
        get_explore_home,
        get_map_points,
        list_works,
        get_work,
        list_spots,
        get_spot,
        search_catalog,
        get_recommendations,
        submit_spot,
        submit_checkin,
        like_checkin,
        list_my_checkins,
    )
}
HANDLERS.update(routes.HANDLERS)
HANDLERS.update(exchange.HANDLERS)
