"""课程公开资源的 HTTP 读取和本地图片缓存。"""
import io
import threading
import time
from pathlib import Path

import requests
from PIL import Image, UnidentifiedImageError

HEADERS = {"User-Agent": "TwoLonger22/DataBaseHW/1.0 (https://github.com/TwoLonger22/DataBaseHW)"}
_thread = threading.local()


def session():
    if not hasattr(_thread, "client"):
        _thread.client = requests.Session()
        _thread.client.headers.update(HEADERS)
    return _thread.client


def fetch(url, *, params=None, attempts=2):
    """超时、限流和临时服务故障重试一次，未开放的资源直接跳过。"""
    for attempt in range(attempts):
        try:
            response = session().get(url, params=params, timeout=(3, 9))
            if response.status_code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                time.sleep(min(10, int(response.headers.get("Retry-After", "2"))))
                continue
            response.raise_for_status()
            return response
        except (requests.RequestException, ValueError):
            if attempt + 1 < attempts:
                time.sleep(0.5)
    return None


def public_json(url, params=None):
    response = fetch(url, params=params)
    if response is not None:
        try:
            return response.json()
        except ValueError:
            pass
    return None


def save_image(url, dest):
    """解码实际图像后原子写入，错误页和下载中断不会成为本地图。"""
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size:
        return True
    if not url:
        return False
    if url.startswith("https://image.anitabi.cn/") and "?" not in url and "&plan=" in url:
        url = url.replace("&plan=", "?plan=", 1)
    response = fetch(url)
    if response is None:
        return False
    try:
        with Image.open(io.BytesIO(response.content)) as original:
            original.thumbnail((1400, 1400))
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(f".{threading.get_ident()}.tmp")
            original.convert("RGB").save(tmp, "JPEG", quality=86)
            tmp.replace(dest)
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False
