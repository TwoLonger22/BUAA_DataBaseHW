"""读取地标来源地图的公开 Placemark，为无 geo 的巡礼场景补坐标。"""
import io
import json
import math
import re
import unicodedata
from functools import lru_cache
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from common import CACHE
from public_media import fetch


def haversine(lon, lat, other_lon, other_lat):
    phi, other_phi = math.radians(lat), math.radians(other_lat)
    dx = math.radians(other_lon - lon)
    h = math.sin((other_phi - phi) / 2) ** 2 + math.cos(phi) * math.cos(other_phi) * math.sin(dx / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


@lru_cache(maxsize=128)
def map_markers(map_id):
    cache = CACHE / "maps" / f"{map_id}.json"
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf8"))
    response = fetch("https://www.google.com/maps/d/kml", params={"mid":map_id,"forcekml":"1"})
    if response is None:
        return []
    content = response.content
    try:
        if content.startswith(b"PK"):
            with ZipFile(io.BytesIO(content)) as archive:
                resource = next((n for n in archive.namelist() if n.endswith(".kml")),None)
                if not resource:
                    return []
                content = archive.read(resource)
        doc = ElementTree.fromstring(content)
    except (ElementTree.ParseError, BadZipFile):
        return []
    points=[]
    for m in doc.findall(".//{*}Placemark"):
        coord=m.findtext("{*}Point/{*}coordinates")
        if coord:
            try:
                x,y=map(float,coord.strip().split(",")[:2])
            except ValueError:
                continue
            points.append((m.findtext("{*}name"),x,y))
    if points:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(points,ensure_ascii=False),encoding="utf8")
    return points


def clean_name(name):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", name or "")).replace("站","駅").casefold()


def point_from_source(point):
    """只取来源地图中真实存在的地图标记；链接中的视野中心仅用于查找候选。"""
    source = point.get("originURL") or point.get("originLink")
    if not source:
        return None
    parts=urlsplit(source)
    if parts.hostname not in ("google.com","www.google.com","maps.google.com","www.google.co.jp"):
        return None
    query=parse_qs(parts.query)
    map_id=query.get("mid",[""])[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]{5,120}", map_id):
        return None
    pins=map_markers(map_id)
    if not pins:
        return None
    if "ll" in query:
        try:
            lat,lon = map(float,query["ll"][0].split(","))
        except ValueError:
            return None
        near = min(pins, key=lambda p: haversine(lon,lat,p[1],p[2]))
        if haversine(lon,lat,near[1],near[2]) <= .060:
            return near[1],near[2]
    name=clean_name(point.get("name"))
    candidates=[p for p in pins if len(name)>=3 and name in clean_name(p[0])]
    if candidates:
        first=candidates[0]
        if all(haversine(first[1],first[2],p[1],p[2])<=.075 for p in candidates):
            return first[1],first[2]
    return None
