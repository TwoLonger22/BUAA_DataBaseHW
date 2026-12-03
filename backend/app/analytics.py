"""统计均按拍摄地和开始时间归属，一笔订单只汇总一次。"""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from starlette.responses import Response

from .core import BEIJING, fail
from .reports import make_report

REVENUE = "CASE WHEN order_status IN ('DISPATCHED','COMPLETED') THEN budget ELSE 0 END"
BANDS = ("<300", "300-599.99", "600-999.99", ">=1000")
BAND_SQL = "CASE WHEN budget<300 THEN 0 WHEN budget<600 THEN 1 WHEN budget<1000 THEN 2 ELSE 3 END"


def date_range(params, column="shoot_start_time"):
    start, end = params.get("start_date"), params.get("end_date")
    if start and end and start > end:
        fail(40000, "结束日期须不早于开始日期。")
    conditions, args = [], []
    if start:
        conditions.append(f"{column} >= %s")
        args.append(start)
    if end:
        conditions.append(f"{column} < DATE_ADD(%s, INTERVAL 1 DAY)")
        args.append(end)
    return (" WHERE " + " AND ".join(conditions) if conditions else ""), tuple(args)


def totals(ctx, where="", args=()):
    return ctx.one(
        f"""SELECT COUNT(*) AS order_count, COALESCE(SUM({REVENUE}),0) AS total_revenue
                       FROM photo_orders{where}""",
        args,
    )


def months(ctx, where="", args=()):
    return ctx.all(
        f"""SELECT CONCAT(YEAR(shoot_start_time),'-',LPAD(MONTH(shoot_start_time),2,'0')) AS month,
                       COUNT(*) AS order_count, SUM({REVENUE}) AS total_revenue
                       FROM photo_orders{where} GROUP BY month ORDER BY month""",
        args,
    )


def bands(ctx, where="", args=()):
    rows = ctx.all(f"SELECT {BAND_SQL} AS band,COUNT(*) AS n FROM photo_orders{where} GROUP BY band", args)
    counts = {r["band"]: r["n"] for r in rows}
    return [{"price_band": name, "order_count": counts.get(i, 0)} for i, name in enumerate(BANDS)]


def overview(ctx, params, body):
    result = ctx.one("""SELECT (SELECT COUNT(*) FROM works) AS work_count,
                 (SELECT COUNT(*) FROM spots) AS spot_count,
                 (SELECT COUNT(*) FROM spots WHERE audit_status='PENDING') +
                 (SELECT COUNT(*) FROM routes WHERE audit_status='PENDING') +
                 (SELECT COUNT(*) FROM checkins WHERE audit_status='PENDING') +
                 (SELECT COUNT(*) FROM photographers WHERE verify_status='PENDING') +
                 (SELECT COUNT(*) FROM photo_orders WHERE order_status='PENDING_AUDIT') AS pending_count""")
    result.update(totals(ctx))
    now = datetime.now(BEIJING).date()
    month_number = now.year * 12 + now.month - 1
    names = [f"{i // 12:04}-{i % 12 + 1:02}" for i in range(month_number - 11, month_number + 1)]
    records = months(
        ctx,
        " WHERE shoot_start_time >= %s AND shoot_start_time < DATE_ADD(%s,INTERVAL 1 MONTH)",
        (names[0] + "-01", names[-1] + "-01"),
    )
    by_month = {r["month"]: r for r in records}
    result["monthly_trend"] = [
        by_month.get(m, {"month": m, "order_count": 0, "total_revenue": 0}) for m in names
    ]
    result["price_distribution"] = bands(ctx)
    count = {
        r["work_type"]: r["n"]
        for r in ctx.all("SELECT work_type,COUNT(*) AS n FROM works GROUP BY work_type")
    }
    result["work_type_distribution"] = [
        {"work_type": k, "work_count": count.get(k, 0)} for k in ("ANIME", "MOVIE", "DRAMA")
    ]
    return result


def drilldown(ctx, params, body):
    parent = params.get("parent_region_id")
    breadcrumb = []
    if parent is not None:
        breadcrumb = ctx.all(
            """WITH RECURSIVE ancestors AS (
            SELECT region_id,region_name,level,parent_id FROM regions WHERE region_id=%s UNION ALL
            SELECT r.region_id,r.region_name,r.level,r.parent_id FROM regions r JOIN ancestors a ON r.region_id=a.parent_id)
            SELECT region_id,region_name,level FROM ancestors ORDER BY level""",
            (parent,),
        )
        if not breadcrumb:
            fail(40400)
    order_facts = f"""orders_at_spot AS (SELECT spot_id,COUNT(*) AS n,SUM({REVENUE}) AS revenue
                                       FROM photo_orders GROUP BY spot_id)"""
    items = ctx.all(
        f"""WITH RECURSIVE descendants(root_id,region_id) AS (
        SELECT region_id,region_id FROM regions WHERE parent_id <=> %s UNION ALL
        SELECT d.root_id,r.region_id FROM descendants d JOIN regions r ON r.parent_id=d.region_id
        ), {order_facts}
        SELECT 'region' AS kind,h.region_id,h.region_name,h.level,COUNT(s.spot_id) AS spot_count,
        COALESCE(SUM(s.checkin_count),0) AS checkin_count,COALESCE(SUM(o.n),0) AS order_count,
        COALESCE(SUM(o.revenue),0) AS total_revenue FROM descendants d JOIN regions h ON h.region_id=d.root_id
        LEFT JOIN spots s ON s.region_id=d.region_id LEFT JOIN orders_at_spot o ON o.spot_id=s.spot_id
        GROUP BY h.region_id,h.region_name,h.level ORDER BY h.region_id""",
        (parent,),
    )
    if parent is not None:
        items = list(items) + list(
            ctx.all(
                f"""WITH {order_facts} SELECT 'spot' AS kind,s.spot_id,s.spot_name,1 AS spot_count,
            s.checkin_count,COALESCE(o.n,0) AS order_count,COALESCE(o.revenue,0) AS total_revenue
            FROM spots s LEFT JOIN orders_at_spot o USING(spot_id) WHERE s.region_id=%s ORDER BY s.spot_id""",
                (parent,),
            )
        )
    return {"breadcrumb": breadcrumb, "items": items}


def associations(ctx, params, body):
    where, args = date_range(params)
    where += (" AND " if where else " WHERE ") + "order_status IN ('DISPATCHED','COMPLETED')"
    checkin_where, checkin_args = date_range(params, "c.shoot_date")
    checkin_where += (" AND " if checkin_where else " WHERE ") + "c.audit_status='APPROVED'"
    metric = "checkin_count" if params.get("metric") == "checkins" else "total_revenue"
    rows = ctx.all(
        f"""WITH RECURSIVE cities(city_id,region_id) AS (
        SELECT region_id,region_id FROM regions WHERE level=3 UNION ALL
        SELECT c.city_id,r.region_id FROM cities c JOIN regions r ON r.parent_id=c.region_id),
        films AS (SELECT DISTINCT spot_id,work_id FROM work_spots),
        weights AS (SELECT spot_id,work_id,COUNT(*) OVER (PARTITION BY spot_id) AS n FROM films),
        booked AS (SELECT spot_id,COUNT(*) AS n,SUM(budget) AS revenue FROM photo_orders{where} GROUP BY spot_id),
        facts AS (
          SELECT b.spot_id,f.work_id,b.n/COALESCE(f.n,1) AS orders,
                 b.revenue/COALESCE(f.n,1) AS revenue,0 AS checkins
          FROM booked b LEFT JOIN weights f ON f.spot_id=b.spot_id
          UNION ALL
          SELECT ws.spot_id,ws.work_id,0,0,COUNT(*)
          FROM checkins c JOIN work_spots ws ON ws.ws_id=c.ws_id{checkin_where}
          GROUP BY ws.spot_id,ws.work_id)
        SELECT st.studio_id,COALESCE(st.studio_name,'未知制作公司') AS studio_name,
        w.work_id,COALESCE(w.title,'未关联作品') AS title,r.region_id,COALESCE(r.region_name,'未定位城市') AS region_name,
        SUM(f.orders) AS attributed_orders,SUM(f.revenue) AS total_revenue,SUM(f.checkins) AS checkin_count
        FROM facts f JOIN spots s ON s.spot_id=f.spot_id
        LEFT JOIN works w ON w.work_id=f.work_id LEFT JOIN studios st ON st.studio_id=w.studio_id
        LEFT JOIN cities c ON c.region_id=s.region_id LEFT JOIN regions r ON r.region_id=c.city_id
        GROUP BY st.studio_id,st.studio_name,w.work_id,w.title,r.region_id,r.region_name
        HAVING {metric}>0 ORDER BY {metric} DESC,st.studio_id,w.work_id,r.region_id""",
        args + checkin_args,
    )
    nodes, edges = {}, defaultdict(Decimal)
    for row in rows:
        ids = []
        for kind, key, label in (
            ("studio", "studio_id", "studio_name"),
            ("work", "work_id", "title"),
            ("city", "region_id", "region_name"),
        ):
            node = f"{kind}:{row[key] or 'unknown'}"
            nodes[node] = {"id": node, "kind": kind, "name": row[label]}
            ids.append(node)
        for pair in zip(ids, ids[1:]):
            edges[pair] += row[metric]
    return {
        "nodes": list(nodes.values()),
        "links": [{"source": a, "target": b, "value": round(v, 2)} for (a, b), v in edges.items()],
        "ranking": rows[:10],
    }


def export_report(ctx, params, body):
    where, args = date_range(params)
    report = totals(ctx, where, args)
    fmt = params["format"]
    blob = make_report(
        fmt,
        params.get("start_date"),
        params.get("end_date"),
        months(ctx, where, args),
        bands(ctx, where, args),
        report["order_count"],
        report["total_revenue"],
    )
    ctx.log(
        "EXPORT",
        "photo_orders",
        new={"format": fmt, "start_date": params.get("start_date"), "end_date": params.get("end_date")},
    )
    mime = (
        "application/pdf"
        if fmt == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return Response(
        blob,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="seichi-report.{fmt}"'},
    )


HANDLERS = {
    "analytics_overview": overview,
    "region_drilldown": drilldown,
    "studio_city_associations": associations,
    "export_analytics_report": export_report,
}
