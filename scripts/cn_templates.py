"""国内取景地模板及作品场景写入规则。"""

HEADERS = (
    "作品名",
    "类型",
    "首播或公映日",
    "导演",
    "地标名",
    "区县代码",
    "经度",
    "纬度",
    "定位说明",
    "拍摄建议",
    "取景出处",
    "坐标出处",
)


def write_cn_scene(cur, work_id, admin, region_id, row):
    title, _, day, _, place, code, lng, lat, addr, guide, ref, _ = row
    cur.execute(
        """INSERT INTO spots(spot_name,region_id,address,lng,lat,audit_status,submitter_id)
                   VALUES(%s,%s,%s,%s,%s,'APPROVED',%s)
                   ON DUPLICATE KEY UPDATE spot_id=LAST_INSERT_ID(spot_id),
                     address=VALUES(address),lng=VALUES(lng),lat=VALUES(lat)""",
        (place, region_id, addr, lng, lat, admin),
    )
    spot = cur.lastrowid
    if not spot:
        cur.execute("SELECT spot_id FROM spots WHERE region_id=%s AND spot_name=%s", (region_id, place))
        found = cur.fetchone()
        spot = found["spot_id"] if isinstance(found, dict) else found[0]
    source_key = f"cn:{title}:{day.year}:{code}:{place}"
    cur.execute(
        """INSERT INTO work_spots(work_id,spot_id,camera_guide,source_key,source_url)
                   VALUES(%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
                   work_id=VALUES(work_id),spot_id=VALUES(spot_id),
                   camera_guide=VALUES(camera_guide),source_url=VALUES(source_url)""",
        (work_id, spot, guide, source_key, ref),
    )
    return spot
