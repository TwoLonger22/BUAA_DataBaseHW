"""同步作品、制作单位和可定位的动画场景。作品坐标仅用于地图初始视野。"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import time

from common import CACHE, DATA, MEDIA, connect
from public_media import public_json, save_image
from scene_coordinates import haversine, point_from_source


def japanese_regions(cur):
    cur.execute("""WITH RECURSIVE tree AS (
        SELECT region_id, level, center_lng, center_lat, region_code AS pref_code
        FROM regions WHERE parent_id=(SELECT region_id FROM regions WHERE region_code='JP')
        UNION ALL
        SELECT r.region_id,r.level,r.center_lng,r.center_lat,t.pref_code
        FROM regions r JOIN tree t ON r.parent_id=t.region_id
    ) SELECT region_id,center_lng,center_lat,level,pref_code FROM tree WHERE center_lng IS NOT NULL""")
    return [(i, float(x), float(y), level, pref) for i, x, y, level, pref in cur.fetchall()]


def nearest_region(lon, lat, regions, pref=None):
    """用已有日本行政中心估算属地，市区中心过远时仅归至都道府县。"""
    if pref:
        regions = [r for r in regions if r[4] == pref]
    cities = [r for r in regions if r[3] >= 3]
    prefectures = [r for r in regions if r[3] == 2]
    def dist(row):
        return haversine(lon, lat, row[1], row[2])
    if cities:
        city = min(cities, key=dist)
        if dist(city) <= 25:
            return city[0]
    return min(prefectures, key=dist)[0]


def infobox_value(info, key):
    for row in info.get("infobox", []):
        if row["key"] == key:
            if isinstance(row["value"], str):
                return row["value"]
            return "、".join(x["v"] for x in row["value"] if x.get("v"))
    return None


class SourceError(ValueError):
    """在线采集缺少本次作品或地标响应。"""


def sync_subject(seed, *, refresh=False, require_live=False):
    """从两站更新一部作品，用随库来源地图的地标坐标补全接口缺失值。"""
    sid = seed["id"]
    cache_file = CACHE / "subjects" / f"{sid}.json"
    if cache_file.exists() and not (refresh or require_live):
        return json.loads(cache_file.read_text(encoding="utf8"))
    work = dict(seed)
    subject = public_json(f"https://api.bgm.tv/v0/subjects/{sid}")
    lite = public_json(f"https://api.anitabi.cn/bangumi/{sid}/lite")
    detail = public_json(f"https://api.anitabi.cn/bangumi/{sid}/points/detail")
    if require_live and not (isinstance(subject, dict) and subject.get("id") == sid
                             and isinstance(lite, dict) and isinstance(detail, list)):
        raise SourceError("Bangumi 或 Anitabi 未返回作品与地标数据")
    if isinstance(subject, dict) and subject.get("id") == sid:
        updated = {"cn": subject.get("name_cn"), "title": subject.get("name"),
                   "date": subject.get("date"), "studio": infobox_value(subject, "动画制作"),
                   "director": infobox_value(subject, "导演"), "summary": subject.get("summary"),
                   "cover": (subject.get("images") or {}).get("common")}
        work.update({k: v for k, v in updated.items() if v})
    if isinstance(lite, dict):
        work["city"] = lite.get("city") or work.get("city")
        work["cn"] = work.get("cn") or lite.get("cn") or lite.get("title")
        work["title"] = work.get("title") or lite.get("title")
        work["cover"] = work.get("cover") or lite.get("cover")
    known = {p["id"]: p.copy() for p in work["scenes"]}
    if isinstance(detail, list):
        for p in detail:
            old = known.get(p["id"], {})
            geo = p.get("geo")
            if isinstance(geo, list) and len(geo) == 2:
                lat, lon = geo
            elif old:
                lon, lat = old["lon"], old["lat"]
            else:
                coords = point_from_source(p)
                if coords is None:
                    continue
                lon, lat = coords
            if not (120 < lon < 155 and 24 < lat < 47):
                continue
            source = p.get("originURL") or p.get("originLink") or old.get("source")
            known[p["id"]] = dict(id=p["id"], name=p["name"], lon=lon, lat=lat,
                                  ep=p.get("ep"), s=p.get("s"), image=p.get("image"),
                                  source=source, origin=p.get("origin"),
                                  coord_source=old.get("coord_source") or source, pref=old.get("pref"))
    if require_live:
        if not (work.get("title") or work.get("cn")):
            raise SourceError("采集源缺少作品标题")
        work["cn"] = work.get("cn") or work["title"]
        work["title"] = work.get("title") or work["cn"]
        live_ids = {point["id"] for point in detail}
        known = {key: scene for key, scene in known.items() if key in live_ids}
    work["scenes"] = list(known.values())
    if not require_live and (subject or lite or detail):
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(work, ensure_ascii=False), encoding="utf8")
    return work


def download_media(works):
    tasks = {}
    for w in works:
        tasks[MEDIA / "covers" / f"bgm-{w['id']}.jpg"] = w.get("cover")
        for p in w["scenes"]:
            tasks[MEDIA / "frames" / f"{w['id']}-{p['id']}.jpg"] = p.get("image")

    def download(item):
        path, url = item
        if not url:
            return 0
        if not path.exists():
            time.sleep(0.2)
        return int(save_image(url, path))
    with ThreadPoolExecutor(max_workers=4) as pool:
        count = sum(pool.map(download, tasks.items()))
    print(f"作品封面与场景截图：本地已就绪 {count}，有源地址 {sum(bool(u) for u in tasks.values())}")


def local_url(folder, name):
    path = MEDIA / folder / name
    return f"/media/{folder}/{name}" if path.is_file() else None


def import_subject(cur, work, regions, *, spot_status="APPROVED", submitter_id=None):
    sid = work["id"]
    studio_id = None
    if work.get("studio"):
        studio = re.split(r"[、，,；;]", work["studio"], maxsplit=1)[0].strip()[:200]
        if studio:
            cur.execute("INSERT INTO studios(studio_name) VALUES (%s) ON DUPLICATE KEY UPDATE studio_id=LAST_INSERT_ID(studio_id)", (studio,))
            cur.execute("SELECT studio_id FROM studios WHERE studio_name=%s", (studio,))
            studio_id = cur.fetchone()[0]
    cur.execute("""INSERT INTO works(external_bgm_id,title,original_title,work_type,studio_id,director,release_date,cover_url,synopsis)
        VALUES (%s,%s,%s,'ANIME',%s,%s,%s,%s,%s)
        ON DUPLICATE KEY UPDATE work_id=LAST_INSERT_ID(work_id),title=VALUES(title),original_title=VALUES(original_title),
        studio_id=COALESCE(VALUES(studio_id),studio_id),director=COALESCE(VALUES(director),director),
        release_date=VALUES(release_date),cover_url=COALESCE(VALUES(cover_url),cover_url),synopsis=VALUES(synopsis)""",
        (sid,work["cn"],work["title"],studio_id,(work.get("director") or "")[:255] or None,
         work.get("date") or None,local_url("covers",f"bgm-{sid}.jpg"),work.get("summary")))
    cur.execute("SELECT work_id FROM works WHERE external_bgm_id=%s", (sid,))
    wid = cur.fetchone()[0]
    new_spots = new_scenes = 0
    for scene in work["scenes"]:
        lon, lat = scene["lon"], scene["lat"]
        region = nearest_region(lon, lat, regions, scene.get("pref"))
        source_key = f"anitabi:{sid}:{scene['id']}"
        # 区划中心修订时保留同一地标编号，已排好的路线和订单仍指向原地点。
        cur.execute("""UPDATE work_spots ws JOIN spots s ON s.spot_id=ws.spot_id
            LEFT JOIN spots dest ON dest.region_id=%s AND dest.spot_name=s.spot_name
            SET s.region_id=%s
            WHERE ws.source_key=%s AND s.spot_name=%s AND s.lng=%s AND s.lat=%s
              AND s.region_id<>%s AND dest.spot_id IS NULL""",
            (region, region, source_key, scene["name"], lon, lat, region))
        cur.execute("""INSERT INTO spots(spot_name,region_id,lng,lat,audit_status,submitter_id)
            VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE spot_id=LAST_INSERT_ID(spot_id)""",
            (scene["name"],region,lon,lat,spot_status,submitter_id))
        new_spots += int(cur.rowcount == 1)
        cur.execute("SELECT spot_id FROM spots WHERE region_id=%s AND spot_name=%s", (region, scene["name"]))
        spot_id = cur.fetchone()[0]
        image = local_url("frames",f"{sid}-{scene['id']}.jpg")
        ep = scene.get("ep")
        notes = f"对照原作画面寻找「{scene['name']}」的拍摄视角。资料：{scene.get('origin') or 'Anitabi 动画巡礼'}。"
        cur.execute("""INSERT INTO work_spots(work_id,spot_id,episode_no,timestamp_sec,anime_frame_url,camera_guide,source_key,source_url)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE spot_id=VALUES(spot_id),episode_no=VALUES(episode_no),
            timestamp_sec=VALUES(timestamp_sec),anime_frame_url=COALESCE(VALUES(anime_frame_url),anime_frame_url),
            camera_guide=VALUES(camera_guide),source_url=VALUES(source_url)""",
            (wid,spot_id,str(ep) if ep is not None else None,scene.get("s"),image,notes,
             source_key,scene.get("source") or scene.get("coord_source")))
        new_scenes += int(cur.rowcount == 1)
    return wid, new_spots, new_scenes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit",type=int,default=80)
    parser.add_argument("--download-images",action="store_true")
    parser.add_argument("--subject-id",type=int,help="仅同步指定的 Bangumi 作品 ID")
    parser.add_argument("--refresh",action="store_true",help="忽略本机作品缓存，从公开接口重新读取")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("limit 不得为负数")
    seeds = json.loads((DATA / "anime_catalog.json").read_text(encoding="utf8"))[:args.limit]
    if args.subject_id:
        catalog = json.loads((DATA / "anime_catalog.json").read_text(encoding="utf8"))
        entry = next((w for w in catalog if w["id"] == args.subject_id), None)
        if entry is None:
            entry = sync_subject({"id":args.subject_id,"scenes":[]}, refresh=True)
            if not entry.get("title") or not entry.get("cn"):
                parser.error("公开接口未返回可编目的作品名称")
        seeds = [entry]
    def load(seed):
        return sync_subject(seed, refresh=args.refresh)
    with ThreadPoolExecutor(max_workers=2) as pool:
        works = list(pool.map(load, seeds))
    credits_file = DATA / "production_credits.json"
    if credits_file.is_file():
        credits = json.loads(credits_file.read_text(encoding="utf8"))
        for work in works:
            work["studio"] = credits.get(str(work["id"])) or work.get("studio")
    if args.download_images:
        download_media(works)
    with connect() as db, db.cursor() as cur:
        regions = japanese_regions(cur)
        if works and not any(r[3] == 2 for r in regions):
            raise RuntimeError("请先运行脚本 01 导入日本行政区划")
        for work in works:
            import_subject(cur,work,regions)
        db.commit()
    print(f"作品 {len(works)} 部；有经纬度并关联作品的场景 {sum(len(w['scenes']) for w in works)} 条。")


if __name__ == "__main__":
    main()
