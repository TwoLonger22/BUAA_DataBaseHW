"""生成国内取景地 Excel 和路线 XML；读取工作簿后在同一事务中导入。"""
import argparse
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from lxml import etree
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from common import DATA, ROOT, connect

SAMPLES = ROOT / "scripts" / "samples"
HEADERS = ("作品名", "类型", "首播或公映日", "导演", "地标名", "区县代码", "经度", "纬度",
           "定位说明", "拍摄建议", "取景出处", "坐标出处")
ROUTES = (
    ("重庆江岸电影路线", "CITY-500000", ["皇冠大扶梯", "中山四路", "李子坝", "罗汉寺"]),
    ("大理古镇巡礼", "532900", ["大理古城", "喜洲", "凤阳邑"]),
    ("扬州红楼外景", "321000", ["何园", "瘦西湖", "大明寺"]),
    ("北京古装片外景", "CITY-110000", ["北京大观园", "太和殿", "颐和园"]),
    ("厦门海滨影像", "350200", ["镇邦路", "华新路", "五缘大桥"]),
)


def write_samples():
    SAMPLES.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    sheet = book.active
    sheet.title = "影视取景地"
    sheet.append(HEADERS)
    with (DATA / "cn_locations.csv").open(encoding="utf-8", newline="") as inp:
        for r in csv.DictReader(inp):
            sheet.append([r["title"], r["type"], date.fromisoformat(r["released"]), r["director"],
                          r["spot"], r["region"], float(r["lng"]), float(r["lat"]), r["address"],
                          r["guide"], r["source"], r["coordinate_source"]])
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="204E5A")
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center")
    sheet.row_dimensions[1].height = 25
    sheet.freeze_panes = "E2"
    sheet.auto_filter.ref = sheet.dimensions
    for n, width in enumerate((22, 10, 18, 20, 22, 14, 16, 16, 33, 48, 55, 48), start=1):
        sheet.column_dimensions[get_column_letter(n)].width = width
    for row in sheet.iter_rows(min_row=2):
        row[2].number_format = "yyyy-mm-dd"
        row[6].number_format = row[7].number_format = "0.000000"
    # 已生成同内容样本时保留原文件，避免 ZIP 时间戳变动造成无关的 Git 差异。
    path = SAMPLES / "cn_spots_import.xlsx"
    write = True
    if path.exists():
        old = load_workbook(path, read_only=True)
        try:
            def values(s):
                return [tuple(v.date() if hasattr(v, "date") else v for v in row)
                        for row in s.values]
            write = values(old.active) != values(sheet)
        finally:
            old.close()
    if write:
        book.save(path)
    book.close()
    root = etree.Element("routes", version="1")
    by_name = {}
    with (DATA / "cn_locations.csv").open(encoding="utf-8", newline="") as inp:
        for r in csv.DictReader(inp):
            by_name[r["spot"]] = r["region"]
    for name, city, stops in ROUTES:
        route = etree.SubElement(root, "route", name=name, region_code=city)
        for index, stop in enumerate(stops, 1):
            etree.SubElement(route, "stop", order=str(index), region_code=by_name[stop],
                             name=stop, stay_minutes="35")
    etree.ElementTree(root).write(str(SAMPLES / "routes_sample.xml"), encoding="UTF-8",
                                  pretty_print=True, xml_declaration=True)
    return path


def import_excel(path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        with connect() as db, db.cursor() as cur:
            rows = iter(book.active.values)
            if tuple(next(rows, ())) != HEADERS:
                raise ValueError("取景地模板列名或顺序与标准模板不一致")
            cur.execute("SELECT region_code,region_id FROM regions WHERE level=4")
            regions = dict(cur.fetchall())
            cur.execute("SELECT user_id FROM users WHERE username='demo_admin'")
            admin = cur.fetchone()[0]
            works, spots = {}, set()
            for n, row in enumerate(rows, 2):
                if not any(row):
                    continue
                title, kind, day, director, place, code, lng, lat, addr, guide, ref, geo_ref = row
                day = day.date() if hasattr(day, "date") else date.fromisoformat(str(day))
                code = str(code)
                if code not in regions or not title or not place or not ref or not geo_ref:
                    raise ValueError(f"第 {n} 行缺少名称、四级区划或来源")
                if not (-180 <= Decimal(str(lng)) <= 180 and -90 <= Decimal(str(lat)) <= 90):
                    raise ValueError(f"第 {n} 行坐标超出范围")
                key = (title, kind, day)
                if key not in works:
                    cur.execute("""SELECT work_id FROM works
                                   WHERE title=%s AND work_type=%s AND release_date=%s LIMIT 1""", key)
                    found = cur.fetchone()
                    if found:
                        works[key] = found[0]
                    else:
                        cur.execute("""INSERT INTO works(title,work_type,release_date,original_title,director)
                                       VALUES (%s,%s,%s,%s,%s)""", (*key, title, director))
                        works[key] = cur.lastrowid
                cur.execute("""INSERT INTO spots(spot_name,region_id,address,lng,lat,audit_status,submitter_id)
                               VALUES(%s,%s,%s,%s,%s,'APPROVED',%s)
                               ON DUPLICATE KEY UPDATE spot_id=LAST_INSERT_ID(spot_id),
                                 address=VALUES(address),lng=VALUES(lng),lat=VALUES(lat)""",
                            (place, regions[code], addr, lng, lat, admin))
                spot = cur.lastrowid
                spots.add(spot)
                source_key = f"cn:{title}:{day.year}:{code}:{place}"
                cur.execute("""INSERT INTO work_spots(work_id,spot_id,camera_guide,source_key,source_url)
                               VALUES(%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
                               work_id=VALUES(work_id),spot_id=VALUES(spot_id),
                               camera_guide=VALUES(camera_guide),source_url=VALUES(source_url)""",
                            (works[key], spot, guide, source_key, ref))
            db.commit()
        print(f"国内 Excel 已导入：{len(works)} 部作品，{len(spots)} 处地标")
    finally:
        book.close()


def import_routes(path):
    root = etree.parse(str(path), etree.XMLParser(resolve_entities=False, no_network=True)).getroot()
    if root.tag != "routes":
        raise ValueError("路线 XML 根节点应为 routes")
    with connect() as db, db.cursor() as cur:
        cur.execute("SELECT user_id FROM users WHERE username='demo_admin'")
        admin = cur.fetchone()[0]
        for route in root.findall("route"):
            cur.execute("SELECT region_id FROM regions WHERE region_code=%s", (route.get("region_code"),))
            region = cur.fetchone()[0]
            name = route.attrib["name"]
            cur.execute("SELECT route_id FROM routes WHERE creator_id=%s AND region_id=%s AND route_name=%s",
                        (admin, region, name))
            existing = cur.fetchone()
            if existing:
                route_id = existing[0]
                cur.execute("DELETE FROM route_spots WHERE route_id=%s", (route_id,))
            else:
                cur.execute("""INSERT INTO routes(route_name,region_id,creator_id,est_days,est_cost,audit_status)
                               VALUES (%s,%s,%s,1,0,'APPROVED')""", (name, region, admin))
                route_id = cur.lastrowid
            for stop in route.findall("stop"):
                cur.execute("""SELECT spot_id FROM spots JOIN regions USING(region_id)
                               WHERE region_code=%s AND spot_name=%s""",
                            (stop.attrib["region_code"], stop.attrib["name"]))
                match = cur.fetchone()
                if not match:
                    raise ValueError(f"路线 {name} 中的地标尚未导入：{stop.get('name')}")
                cur.execute("""INSERT INTO route_spots(route_id,spot_id,step_order,stay_minutes)
                               VALUES (%s,%s,%s,%s)""",
                            (route_id, match[0], int(stop.attrib["order"]), int(stop.attrib["stay_minutes"])))
        db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--excel", type=Path, help="导入指定工作簿")
    parser.add_argument("--routes-xml", type=Path, help="导入指定路线 XML")
    parser.add_argument("--samples-only", action="store_true", help="仅生成两个样本文件")
    args = parser.parse_args()
    if args.routes_xml:
        import_routes(args.routes_xml)
    elif args.excel:
        import_excel(args.excel)
    else:
        sample = write_samples()
        if not args.samples_only:
            import_excel(sample)


if __name__ == "__main__":
    main()
