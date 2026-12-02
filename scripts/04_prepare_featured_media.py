"""为中日巡礼地标选取有出处的 Commons 实景照并生成线下素材清单。"""
import json
from pathlib import Path
import shutil
import textwrap

from PIL import Image, ImageDraw, ImageFont

from common import CACHE, DATA, MEDIA, connect
from public_media import public_json, save_image


def local_photo(item):
    if not item:
        return None
    target = MEDIA / "real_photos" / f"commons-{item['page_id']}.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return target
    cached = CACHE / "commons" / f"{item['page_id']}.jpg"
    if not cached.is_file():
        params = dict(action="query", format="json", titles="File:" + item["file"],
                      prop="imageinfo", iiprop="url", iiurlwidth=640)
        response = public_json("https://commons.wikimedia.org/w/api.php", params)
        url = item["image"]
        if response and response.get("query"):
            page = next(iter(response["query"]["pages"].values()))
            if page.get("imageinfo"):
                image = page["imageinfo"][0]
                url = image.get("thumburl", image["url"])
        save_image(url, cached)
    if cached.is_file():
        shutil.copyfile(cached, target)
        return target
    return None


def placeholder(spot_id, name):
    path = MEDIA / "real_photos" / f"{spot_id}-placeholder.jpg"
    canvas = Image.new("RGB", (840,420), "#f0f2ec")
    draw = ImageDraw.Draw(canvas)
    for fontname in ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc",
                     "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "C:/Windows/Fonts/msyh.ttc"):
        if Path(fontname).exists():
            font=ImageFont.truetype(fontname,32)
            draw.multiline_text((35,130), "实景照片待补充\n" + "\n".join(textwrap.wrap(name,22)),
                                fill="#324b47",font=font,spacing=15)
            break
    else:
        draw.text((35,170),f"Real-world photo pending | POI {spot_id}",fill="#324b47",font=ImageFont.load_default())
    path.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(path)
    return path


def prepare_featured(db):
    sources = json.loads((DATA / "featured_photos.json").read_text(encoding="utf8"))
    by_name = {p["spot"]: p for p in sources}
    priority = {name: i for i, name in enumerate(by_name)}
    with db.cursor() as cur:
        cur.execute("""SELECT s.spot_id,s.spot_name,ws.ws_id,r.region_code,ws.anime_frame_url,r.level
            FROM spots s JOIN work_spots ws ON s.spot_id=ws.spot_id
            JOIN regions r ON r.region_id=s.region_id WHERE s.audit_status='APPROVED' ORDER BY ws.ws_id""")
        rows = sorted(cur.fetchall(), key=lambda r:(r[5]<3,r[1] not in by_name,not bool(r[4]),
                                                    priority.get(r[1],1000),r[2]))
        groups = {"JP": [], "CN": []}
        seen=set()
        for row in rows:
            if row[0] not in seen:
                groups["JP" if row[3].startswith("JP") else "CN"].append(row)
                seen.add(row[0])
        selected = groups["JP"][:9] + groups["CN"][:9]
        selected += (groups["JP"][9:] + groups["CN"][9:])[:18-len(selected)]
        cur.execute("UPDATE work_spots SET is_featured=0 WHERE is_featured=1")
        lines=["# 精选巡礼地标素材","", "## 实景照片",""]
        ok=0
        for spot_id, name, ws_id, region, frame, level in selected:
            item=by_name.get(name)
            path=local_photo(item)
            if path:
                ok+=1
                lines.append(f"- {name} — `real_photos/{path.name}`，作者 {item['author']}，"
                             f"[{item['license']}]({item['license_url']})。[原图及来源]({item['source']})。")
            else:
                path=placeholder(spot_id,name)
                lines.append(f"- [ ] {name} — `real_photos/{path.name}` 为待替换占位图，请补充同角度实拍及署名。")
            cur.execute("UPDATE spots SET cover_img_url=%s WHERE spot_id=%s",(f"/media/real_photos/{path.name}",spot_id))
            cur.execute("UPDATE work_spots SET is_featured=1 WHERE ws_id=%s",(ws_id,))
        db.commit()
    lines += ["","## 视频与音频","","按地点录制路线短片或自制现场讲解；提交前补全作者和授权来源。",""]
    for ix,row in enumerate(selected[:3],1):
        lines.append(f"- [ ] {row[1]} · 路线视频 `videos/route-{ix:02}.mp4`")
        lines.append(f"- [ ] {row[1]} · 实地导览音频 `audios/guide-{ix:02}.mp3`")
    (MEDIA/"MEDIA_CHECKLIST.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(f"精选场景 {len(selected)} 个，已下载实景 {ok} 张，占位图 {len(selected)-ok} 张。")


if __name__ == "__main__":
    with connect() as connection:
        prepare_featured(connection)
