"""巡礼清单和路线档案的文件交换。"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from lxml import etree
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pymysql import DataError
from starlette.responses import Response

from .core import fail
from cn_templates import HEADERS, write_cn_scene
from .routes import SUBTREE

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def file_response(content, mime, name):
    return Response(
        content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


def finish_import(succeeded, failed):
    result = {
        "success_count": len(succeeded),
        "failed_count": len(failed),
        "succeeded": succeeded,
        "failed": failed,
    }
    if failed:
        result.update(success_count=0, succeeded=[])
        fail(40004, "文件有无效记录，整批导入已回滚。", result)
    return result


def add_excel_row(ctx, row, regions):
    title, kind, day, director, place, code, lng, lat, addr, guide, ref, geo_ref = row
    code = str(code)
    if not all(isinstance(value, str) and value.strip() for value in (title, place, ref, geo_ref)):
        raise ValueError("缺少作品名、地标名或出处")
    if kind not in ("MOVIE", "DRAMA", "ANIME") or code not in regions:
        raise ValueError("作品类型或四级区划代码无效")
    try:
        day = day.date() if isinstance(day, datetime) else date.fromisoformat(str(day))
        lng, lat = Decimal(str(lng)), Decimal(str(lat))
        if not (-180 <= lng <= 180 and -90 <= lat <= 90):
            raise ValueError("坐标越界")
    except (ValueError, InvalidOperation) as exc:
        raise ValueError("上映日期或经纬度无效") from exc
    work = ctx.one(
        """SELECT work_id FROM works WHERE title=%s AND work_type=%s AND release_date=%s
                      ORDER BY work_id LIMIT 1""",
        (title, kind, day),
    )
    if work:
        wid = work["work_id"]
    else:
        wid = ctx.run(
            """INSERT INTO works(title,work_type,release_date,original_title,director)
                         VALUES(%s,%s,%s,%s,%s)""",
            (title, kind, day, title, director),
        ).lastrowid
    with ctx.conn.cursor() as cur:
        write_cn_scene(
            cur,
            wid,
            ctx.user["user_id"],
            regions[code],
            (title, kind, day, director, place, code, lng, lat, addr, guide, ref, geo_ref),
        )
    return place


def import_excel(ctx, params, body):
    try:
        book = load_workbook(body["file"].file, read_only=True, data_only=True)
    except (
        OSError,
        BadZipFile,
        InvalidFileException,
        KeyError,
        ValueError,
        ParseError,
        etree.XMLSyntaxError,
    ):
        fail(40004, "无法读取 Excel 工作簿。")
    succeeded, failed = [], []
    try:
        if book.active is None or not hasattr(book.active, "values"):
            fail(40004, "活动页须为取景地工作表。")
        rows = iter(book.active.values)
        if tuple(next(rows, ())) != HEADERS:
            fail(40004, "表头名称或排列顺序与取景地模板不符。")
        regions = {
            r["region_code"]: r["region_id"]
            for r in ctx.all("SELECT region_code,region_id FROM regions WHERE level=4")
        }
        for position, row in enumerate(rows, 2):
            if not any(v is not None for v in row):
                continue
            try:
                label = add_excel_row(ctx, row, regions)
                succeeded.append({"position": position, "label": label, "message": "取景关系已导入"})
            except (ValueError, DataError) as exc:
                failed.append({"position": position, "label": str(row[4] or ""), "message": str(exc)})
    except (BadZipFile, ParseError, etree.XMLSyntaxError, KeyError, OSError):
        fail(40004, "工作表内容无法解析。")
    finally:
        book.close()
    return finish_import(succeeded, failed)


def export_excel(ctx, params, body):
    if not params.get("work_id") and not params.get("region_id"):
        fail(40000, "请选择作品或区域。")
    sql = """SELECT w.title,w.work_type,s.spot_name,r.region_name,s.lng,s.lat,ws.camera_guide,ws.source_url
             FROM work_spots ws JOIN works w USING(work_id) JOIN spots s USING(spot_id)
             JOIN regions r USING(region_id) WHERE s.audit_status='APPROVED'"""
    args = []
    if params.get("work_id"):
        sql += " AND ws.work_id=%s"
        args.append(params["work_id"])
    if params.get("region_id"):
        sql += f" AND s.region_id IN ({SUBTREE})"
        args.append(params["region_id"])
    book = Workbook()
    try:
        sheet = book.active
        sheet.title = "巡礼清单"
        sheet.append(["作品名", "类型", "地标名", "行政区", "经度", "纬度", "拍摄建议", "取景出处"])
        for row in ctx.all(sql + " ORDER BY w.work_id,s.spot_id,ws.ws_id", args):
            sheet.append(list(row.values()))
        output = BytesIO()
        book.save(output)
    finally:
        book.close()
    ctx.log("EXPORT", "spots", new={"format": "xlsx", **params})
    return file_response(output.getvalue(), XLSX, "spots.xlsx")


def add_xml_route(ctx, node):
    name = node.get("name", "").strip()
    if node.tag != "route" or not name or not len(node):
        raise ValueError("需要有名称且至少有一站的 route 元素")
    region = ctx.one("SELECT region_id FROM regions WHERE region_code=%s", (node.get("region_code"),))
    if not region:
        raise ValueError("路线区划不存在")
    stops = []
    for stop in node:
        if stop.tag != "stop":
            raise ValueError("route 下只接受 stop 元素")
        order = int(stop.attrib["order"])
        stay = stop.attrib["stay_minutes"]
        minutes = int(stay) if stay else None
        if minutes is not None and not 0 <= minutes <= 65535:
            raise ValueError("停留分钟数越界")
        found = ctx.one(
            """SELECT spot_id FROM spots s JOIN regions r USING(region_id)
                           WHERE r.region_code=%s AND s.spot_name=%s AND s.audit_status='APPROVED'""",
            (stop.attrib["region_code"], stop.attrib["name"]),
        )
        if not found:
            raise ValueError("地标不存在或未公开：" + stop.attrib["name"])
        stops.append((found["spot_id"], order, minutes))
    if sorted(s[1] for s in stops) != list(range(1, len(stops) + 1)) or len({s[0] for s in stops}) != len(
        stops
    ):
        raise ValueError("站序必须连续，每一站的地标须唯一")
    uid = ctx.user["user_id"]
    rid = region["region_id"]
    existing = ctx.one(
        """SELECT route_id FROM routes WHERE creator_id=%s AND region_id=%s AND route_name=%s
                          ORDER BY route_id LIMIT 1 FOR UPDATE""",
        (uid, rid, name),
    )
    if existing:
        route_id = existing["route_id"]
        ctx.run("DELETE FROM route_spots WHERE route_id=%s", (route_id,))
    else:
        route_id = ctx.run(
            """INSERT INTO routes(route_name,region_id,creator_id,est_days,est_cost,audit_status)
                              VALUES(%s,%s,%s,1,0,'APPROVED')""",
            (name, rid, uid),
        ).lastrowid
    for spot_id, order, minutes in stops:
        ctx.run(
            "INSERT INTO route_spots(route_id,spot_id,step_order,stay_minutes) VALUES(%s,%s,%s,%s)",
            (route_id, spot_id, order, minutes),
        )
    return name


def import_xml(ctx, params, body):
    try:
        root = etree.parse(
            body["file"].file,
            etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True),
        ).getroot()
    except (etree.XMLSyntaxError, OSError, ValueError):
        fail(40004, "无法解析路线 XML。")
    if root.tag != "routes" or root.get("version") != "1" or not len(root):
        fail(40004, '需要含路线的 <routes version="1"> 根节点。')
    succeeded, failed = [], []
    for pos, node in enumerate(root, 1):
        try:
            name = add_xml_route(ctx, node)
            succeeded.append({"position": pos, "label": name, "message": "路线及站点已导入"})
        except (ValueError, KeyError, DataError) as exc:
            failed.append({"position": pos, "label": node.get("name", ""), "message": str(exc)})
    return finish_import(succeeded, failed)


def export_xml(ctx, params, body):
    rid, wid = params.get("route_id"), params.get("work_id")
    if bool(rid) == bool(wid):
        fail(40000, "请选择一条路线或一部作品。")
    if rid:
        route = ctx.one(
            """SELECT route_name,region_code FROM routes JOIN regions USING(region_id)
                           WHERE route_id=%s AND audit_status='APPROVED'""",
            (rid,),
        )
        if not route:
            fail(40400)
        root = etree.Element("routes", version="1")
        node = etree.SubElement(root, "route", name=route["route_name"], region_code=route["region_code"])
        for stop in ctx.all(
            """SELECT step_order,region_code,spot_name,stay_minutes FROM route_spots
                JOIN spots USING(spot_id) JOIN regions USING(region_id) WHERE route_id=%s ORDER BY step_order""",
            (rid,),
        ):
            mins = stop["stay_minutes"]
            etree.SubElement(
                node,
                "stop",
                order=str(stop["step_order"]),
                region_code=stop["region_code"],
                name=stop["spot_name"],
                stay_minutes="" if mins is None else str(mins),
            )
    else:
        work = ctx.one("SELECT title,work_type FROM works WHERE work_id=%s", (wid,))
        if not work:
            fail(40400)
        root = etree.Element("work", id=str(wid))
        for field in ("title", "work_type"):
            etree.SubElement(root, field).text = work[field]
        scenes = etree.SubElement(root, "scenes")
        for row in ctx.all(
            """SELECT ws_id,spot_id,spot_name FROM work_spots JOIN spots USING(spot_id)
                WHERE work_id=%s AND audit_status='APPROVED' ORDER BY ws_id""",
            (wid,),
        ):
            etree.SubElement(scenes, "scene", **{k: str(v) for k, v in row.items()})
    data = etree.tostring(root, encoding="UTF-8", xml_declaration=True, pretty_print=True)
    ctx.log("EXPORT", "routes" if rid else "works", rid or wid, new={"format": "xml"})
    return file_response(data, "application/xml", "archive.xml")


HANDLERS = {f.__name__: f for f in (import_excel, export_excel, import_xml, export_xml)}
