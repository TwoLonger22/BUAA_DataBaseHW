"""按行政区和地标名称补入已确认出处的国内实景照片。"""

import csv
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from html import escape

from PIL import Image, ImageDraw

from common import CACHE, DATA, MEDIA, connect
from public_media import save_image


def locations():
    with (DATA / "cn_locations.csv").open(encoding="utf-8", newline="") as stream:
        return {(row["region"], row["spot"]) for row in csv.DictReader(stream)}


def is_photo(path):
    try:
        with Image.open(path) as image:
            image.verify()
        return True
    except (OSError, ValueError):
        return False


def filename_for(item):
    return item.get("filename") or f"commons-{item['page_id']}.jpg"


def label_satellite(path):
    with Image.open(path) as raw:
        image = raw.convert("RGB")
    x, y = image.width // 2, image.height // 2
    draw = ImageDraw.Draw(image)
    draw.ellipse((x-7, y-7, x+7, y+7), outline="white", width=3)
    draw.ellipse((x-3, y-3, x+3, y+3), fill="#f98937")
    draw.rectangle((0, image.height-35, image.width, image.height), fill="#173341")
    draw.text((8, image.height-33), "EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH", fill="white")
    draw.text((8, image.height-17), "(Contains modified Copernicus Sentinel data 2024)  |  CC BY-NC-SA 4.0", fill="white")
    image.save(path, "JPEG", quality=92)


def download(item):
    filename = filename_for(item)
    target = MEDIA / "real_photos" / filename
    cache = CACHE / "commons" / f"{item['page_id']}.jpg" if "page_id" in item else None
    if not is_photo(target):
        if cache and is_photo(cache):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cache, target)
        else:
            # save_image 复用已有目标文件，使用独立的新路径以便替换坏图。
            pending = target.with_suffix(".download")
            if not is_photo(pending):
                pending.unlink(missing_ok=True)
                if not save_image(item["image"], pending):
                    return None
            if item.get("kind") == "satellite":
                label_satellite(pending)
            pending.replace(target)
    return "/media/real_photos/" + filename


def write_credits(entries):
    rows = []
    for item in entries:
        reference = ""
        if "ground_photo_source" in item:
            reference = ' · <a href="{}">街景原文（{}）</a>'.format(
                escape(item["ground_photo_source"], quote=True), escape(item["ground_photo_credit"])
            )
        rows.append(
            '<li id="{}"><strong>{}</strong> · <a href="{}">{}</a> · {} · <a href="{}">{}</a>{}</li>'.format(
                escape(filename_for(item), quote=True), escape(item["spot"]), escape(item["source"], quote=True),
                escape(item["file"]), escape(item["author"]), escape(item["license_url"], quote=True),
                escape(item["license"]), reference,
            )
        )
    page = MEDIA / "real_photos" / "credits-cn.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>国内地标配图署名</title>'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<style>body{max-width:64rem;margin:2rem auto;padding:0 1rem;font:16px/1.8 system-ui}'
        'li{margin:.45rem 0}a{color:#16556c}</style><h1>国内地标配图署名</h1>'
        '<p>地面照片以 JPEG 展示；卫星图按地标坐标裁取并标出中心点，附街景原文。</p><ul>'
        + "\n".join(rows) + "</ul></html>\n",
        encoding="utf-8",
    )


def main():
    pairs = sorted(locations())
    known = {}
    for filename in ("featured_photos.json", "cn_spot_photos.json"):
        for item in json.loads((DATA / filename).read_text(encoding="utf-8")):
            known[item["spot"]] = item
    items = [known[name] for _, name in pairs if name in known]
    with ThreadPoolExecutor(max_workers=3) as pool:
        fetched = dict(zip((item["spot"] for item in items), pool.map(download, items)))
    active = [item for item in items if fetched[item["spot"]]]
    changed = 0
    with connect() as db, db.cursor() as cur:
        for code, name in pairs:
            url = fetched.get(name)
            if url:
                cur.execute(
                    """UPDATE spots s JOIN regions r USING(region_id) SET s.cover_img_url=%s
                    WHERE r.region_code=%s AND s.spot_name=%s AND
                    (s.cover_img_url IS NULL OR s.cover_img_url='' OR s.cover_img_url LIKE '%%-placeholder.jpg')""",
                    (url, code, name),
                )
                changed += cur.rowcount
        db.commit()
    write_credits(active)
    satellites = sum(item.get("kind") == "satellite" for item in active)
    print(f"国内地标配图 {len(active)}/{len(pairs)}（地面实拍 {len(active)-satellites}、卫星区位 {satellites}），本次新增关联 {changed}。")
    for _, name in pairs:
        if not fetched.get(name):
            print("待补：" + name)


if __name__ == "__main__":
    main()
