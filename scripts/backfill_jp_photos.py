"""为日本巡礼地标匹配已核实的实景照片，无原帧或实景的地标使用有坐标的地理院航拍。"""

import io
import json
import math
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from common import CACHE, DATA, MEDIA, connect
from public_media import fetch, save_image


def jpeg_ok(path):
    try:
        with Image.open(path) as photo:
            if photo.format != "JPEG":
                return False
            photo.load()
        return True
    except (OSError, ValueError):
        return False


def gsi_tile(zoom, x, y):
    cache = CACHE / "gsi" / str(zoom) / str(x) / f"{y}.jpg"
    if cache.exists():
        with Image.open(cache) as photo:
            return photo.convert("RGB")
    response = fetch(f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{zoom}/{x}/{y}.jpg")
    if response is None:
        return None
    try:
        with Image.open(io.BytesIO(response.content)) as tile:
            if tile.format != "JPEG" or tile.size != (256, 256):
                return None
            photo = tile.convert("RGB")
    except OSError:
        return None
    cache.parent.mkdir(parents=True, exist_ok=True)
    # 邻近地标可能同时下载同一块；每个线程先写完自己的临时文件。
    staging = cache.with_suffix(f".{threading.get_ident()}.tmp")
    staging.write_bytes(response.content)
    staging.replace(cache)
    return photo


def aerial(path, lng, lat):
    width, height, zoom = 576, 384, 18
    world = 256 * 2 ** zoom
    left = round((lng + 180) / 360 * world - width / 2)
    top = round((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * world - height / 2)
    photo = Image.new("RGB", (width, height))
    for x in range(left // 256, (left + width - 1) // 256 + 1):
        for y in range(top // 256, (top + height - 1) // 256 + 1):
            tile = gsi_tile(zoom, x, y)
            if tile is None:
                return False
            photo.paste(tile, (x * 256 - left, y * 256 - top))
    staging = path.with_suffix(".tmp")
    photo.save(staging, "JPEG", quality=89)
    staging.replace(path)
    return True


def prepare(row, licensed, aerial_keys):
    spot_id, lng, lat, keys, frames, current = row
    point_keys = keys.split(",")
    source = next((licensed[k] for k in point_keys if k in licensed), None)
    if source:
        filename = f"commons-{source['page_id']}.jpg"
    else:
        point = next((k for k in point_keys if k in aerial_keys), None)
        if not point or frames:
            return None
        filename = "gsi-air-" + point.removeprefix("anitabi:").replace(":", "-") + ".jpg"
    url = "/media/real_photos/" + filename
    if current and current != url and not current.startswith("/media/real_photos/gsi-air-"):
        return None
    path = MEDIA / "real_photos" / filename
    if not jpeg_ok(path):
        if source:
            cached = CACHE / "commons" / filename.removeprefix("commons-")
            if jpeg_ok(cached):
                shutil.copyfile(cached, path)
            else:
                staging = path.with_suffix(".download")
                if not save_image(source["image"], staging) or not jpeg_ok(staging):
                    return None
                staging.replace(path)
        elif not aerial(path, float(lng), float(lat)):
            return None
    return spot_id, url


def main():
    catalog = json.loads((DATA / "jp_spot_photos.json").read_text(encoding="utf8"))
    licensed = {item["source_key"]: item for item in catalog["photos"]}
    aerial_keys = set(catalog["aerial"])
    (MEDIA / "real_photos").mkdir(parents=True, exist_ok=True)
    with connect() as db, db.cursor() as cur:
        cur.execute("""SELECT s.spot_id,s.lng,s.lat,
                GROUP_CONCAT(w.source_key ORDER BY w.ws_id),COUNT(w.anime_frame_url),s.cover_img_url
            FROM spots s JOIN work_spots w USING(spot_id)
            WHERE w.source_key LIKE 'anitabi:%' GROUP BY s.spot_id ORDER BY s.spot_id""")
        rows = cur.fetchall()
    with ThreadPoolExecutor(4) as pool:
        ready = [p for p in pool.map(lambda row: prepare(row, licensed, aerial_keys), rows) if p]
    with connect() as db, db.cursor() as cur:
        changed = cur.executemany("""UPDATE spots SET cover_img_url=%s WHERE spot_id=%s
            AND (cover_img_url IS NULL OR cover_img_url LIKE '/media/real_photos/gsi-air-%%')
            AND NOT (cover_img_url <=> %s)""", [(url, i, url) for i, url in ready]) if ready else 0
        db.commit()
    print(f"可读取本地图像 {len(ready)}，本次更新日本地标封面 {changed}。")


if __name__ == "__main__":
    main()
