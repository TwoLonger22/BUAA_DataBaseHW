"""巡礼路线与区域横向比较。"""

from .core import fail
from .spot_images import SPOT_IMAGES

SUBTREE = """WITH RECURSIVE subtree(region_id) AS (
    SELECT region_id FROM regions WHERE region_id=%s
    UNION ALL SELECT r.region_id FROM regions r JOIN subtree t ON r.parent_id=t.region_id
) SELECT region_id FROM subtree"""
ROUTE = """r.route_id,r.route_name,r.region_id,r.est_days,r.est_cost,r.description,
           fn_calc_route_distance_km(r.route_id) total_distance_km"""


def page(ctx, params, fields, source, sort, args):
    number, size = params["page"], params["page_size"]
    total = ctx.one("SELECT COUNT(*) total " + source, args)["total"]
    items = ctx.all(
        f"SELECT {fields} {source} ORDER BY {sort} LIMIT %s OFFSET %s", (*args, size, (number - 1) * size)
    )
    return {"items": items, "total": total, "page": number, "page_size": size}


def list_routes(ctx, params, body):
    source = "FROM routes r WHERE r.audit_status='APPROVED'"
    args = []
    if params.get("region_id"):
        source += f" AND r.region_id IN ({SUBTREE})"
        args.append(params["region_id"])
    if params.get("keyword"):
        source += " AND r.route_name LIKE %s"
        args.append(f"%{params['keyword']}%")
    sort = {
        "created_at_desc": "r.created_at DESC",
        "est_cost_asc": "r.est_cost",
        "total_distance_km_asc": "total_distance_km",
    }
    return page(ctx, params, ROUTE, source, sort[params["sort"]] + ",r.route_id", args)


def get_route(ctx, params, body):
    rid = params["route_id"]
    data = ctx.one(
        f"SELECT {ROUTE} FROM routes r WHERE r.route_id=%s AND r.audit_status='APPROVED'", (rid,)
    )
    if not data:
        fail(40400)
    data["stops"] = ctx.all(
        f"""SELECT rs.spot_id,rs.step_order,rs.stay_minutes,rs.transport_note,s.spot_name,s.lng,s.lat,{SPOT_IMAGES}
        FROM route_spots rs JOIN spots s USING(spot_id) WHERE route_id=%s ORDER BY step_order""",
        (rid,),
    )
    return data


def submit_route(ctx, params, body):
    stops = body["stops"]
    spot_ids = [s["spot_id"] for s in stops]
    if len(set(spot_ids)) != len(stops) or sorted(s["step_order"] for s in stops) != list(
        range(1, len(stops) + 1)
    ):
        fail(40000, "路线中地标必须唯一，站序从 1 连续编号。")
    if not ctx.one("SELECT region_id FROM regions WHERE region_id=%s", (body["region_id"],)):
        fail(40400)
    matched = ctx.one(
        "SELECT COUNT(*) n FROM spots WHERE audit_status='APPROVED' AND spot_id IN %s", (spot_ids,)
    )
    if matched["n"] != len(stops):
        fail(40400, "路线中存在未公开或不存在的地标。")
    cur = ctx.run(
        """INSERT INTO routes(route_name,region_id,creator_id,est_days,est_cost,description)
                     VALUES(%s,%s,%s,%s,%s,%s)""",
        (
            body["route_name"],
            body["region_id"],
            ctx.user["user_id"],
            body.get("est_days"),
            body.get("est_cost"),
            body.get("description"),
        ),
    )
    rid = cur.lastrowid
    for s in stops:
        ctx.run(
            "INSERT INTO route_spots(route_id,spot_id,step_order,stay_minutes,transport_note) VALUES(%s,%s,%s,%s,%s)",
            (rid, s["spot_id"], s["step_order"], s.get("stay_minutes"), s.get("transport_note")),
        )
    return {"route_id": rid, "audit_status": "PENDING"}


# AVG ignores tasks without an accepted customer rating.
POSITIVE_RATE = "ROUND(100 * AVG(CASE WHEN t.task_status='ACCEPTED' THEN t.customer_rating >= 4 END), 2)"


def compare_routes(ctx, params, body):
    result = []
    for rid in body["route_ids"]:
        data = ctx.one(
            """SELECT r.route_id,r.route_name,r.region_id,r.est_cost,
            fn_calc_route_distance_km(r.route_id) total_distance_km,COUNT(s.spot_id) spot_count,
            AVG(s.checkin_count) avg_checkin_count FROM routes r LEFT JOIN route_spots rs USING(route_id)
            LEFT JOIN spots s USING(spot_id) WHERE r.route_id=%s AND r.audit_status='APPROVED'
            GROUP BY r.route_id""",
            (rid,),
        )
        if not data:
            fail(40400)
        data.update(
            ctx.one(
                f"""SELECT AVG(o.budget) local_avg_budget,
                           (SELECT {POSITIVE_RATE} FROM route_spots rs JOIN photo_orders p USING(spot_id)
                            JOIN dispatch_tasks t ON t.order_id=p.order_id
                            WHERE rs.route_id=%s) positive_rating_rate
                    FROM photo_orders o JOIN spots s USING(spot_id)
                    WHERE o.order_status IN ('DISPATCHED','COMPLETED') AND s.region_id IN ({SUBTREE})""",
                (rid, data.pop("region_id")),
            )
        )
        result.append(data)
    return result


def compare_regions(ctx, params, body):
    result = []
    for region in body["region_ids"]:
        data = ctx.one("SELECT region_id,region_name FROM regions WHERE region_id=%s", (region,))
        if not data:
            fail(40400)
        totals = ctx.one(
            f"""WITH RECURSIVE subtree AS (SELECT region_id FROM regions WHERE region_id=%s
            UNION ALL SELECT r.region_id FROM regions r JOIN subtree t ON r.parent_id=t.region_id),
            locations AS (SELECT s.spot_id,s.checkin_count,s.audit_status FROM spots s JOIN subtree USING(region_id))
            SELECT (SELECT COUNT(*) FROM subtree t WHERE NOT EXISTS
                   (SELECT 1 FROM regions r WHERE r.parent_id=t.region_id)) leaf_region_count,
                   (SELECT COUNT(*) FROM locations WHERE audit_status='APPROVED') spot_count,
                   (SELECT CAST(COALESCE(SUM(checkin_count),0) AS UNSIGNED) FROM locations WHERE audit_status='APPROVED') checkin_count,
                   COUNT(o.order_id) order_count,
                   AVG(CASE WHEN o.order_status IN ('DISPATCHED','COMPLETED') THEN o.budget END) avg_budget,
                   {POSITIVE_RATE} positive_rating_rate
            FROM locations JOIN photo_orders o USING(spot_id) LEFT JOIN dispatch_tasks t USING(order_id)""",
            (region,),
        )
        data.update(totals)
        data["spot_density"] = data["spot_count"] / data["leaf_region_count"]
        result.append(data)
    return result


HANDLERS = {f.__name__: f for f in (list_routes, submit_route, get_route, compare_routes, compare_regions)}
