"""地标卡片的图片来源，各类素材保留各自的含义。"""

SPOT_IMAGES = """s.cover_img_url,
    (SELECT ws.anime_frame_url FROM work_spots ws
     WHERE ws.spot_id=s.spot_id AND ws.anime_frame_url IS NOT NULL
     ORDER BY ws.is_featured DESC,ws.ws_id LIMIT 1) AS scene_image_url,
    (SELECT w.cover_url FROM work_spots ws JOIN works w USING(work_id)
     WHERE ws.spot_id=s.spot_id AND w.cover_url IS NOT NULL
     ORDER BY ws.is_featured DESC,ws.ws_id LIMIT 1) AS work_cover_url,
    (SELECT c.real_photo_url FROM work_spots ws JOIN checkins c USING(ws_id)
     WHERE ws.spot_id=s.spot_id AND c.audit_status='APPROVED' AND c.real_photo_url IS NOT NULL
     ORDER BY c.created_at DESC,c.checkin_id DESC LIMIT 1) AS approved_photo_url"""
