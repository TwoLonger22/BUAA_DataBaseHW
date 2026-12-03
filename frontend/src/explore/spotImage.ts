export type SpotImages = {
  cover_img_url?: string | null;
  scene_image_url?: string | null;
  approved_photo_url?: string | null;
  work_cover_url?: string | null;
};

export function isOverhead(url?: string | null) {
  return !!url && /\/real_photos\/(?:gsi-air-|cn-satellite-)/.test(url);
}

export function photoCredit(url?: string | null) {
  if (!url) return undefined;
  if (url.includes('/gsi-air-'))
    return {
      href: 'https://maps.gsi.go.jp/development/ichiran.html#seamlessphoto',
      label: '航拍来源 · 日本国土地理院',
    };
  if (/\/real_photos\/(?:cn-satellite-|cn-flickr-|commons-cn-)/.test(url))
    return {
      href:
        '/media/real_photos/credits-cn.html#' +
        encodeURIComponent(url.slice(url.lastIndexOf('/') + 1)),
      label: '影像来源与署名',
    };
  const numeric = url.match(/\/real_photos\/commons-(\d+)\.jpg$/);
  if (numeric)
    return {
      href: 'https://commons.wikimedia.org/?curid=' + numeric[1],
      label: '照片作者与授权 · Wikimedia Commons',
    };
}

export function locationPhotoLabel(url: string) {
  if (url.includes('/cn-satellite-')) return '地标周边卫星图';
  return url.startsWith('/media/real_photos/gsi-air-')
    ? '国土地理院 · 航空影像'
    : '地标实景';
}

export function spotImage(spot: SpotImages) {
  if (spot.cover_img_url && !isOverhead(spot.cover_img_url))
    return {
      url: spot.cover_img_url,
      label: locationPhotoLabel(spot.cover_img_url),
    };
  if (spot.approved_photo_url)
    return { url: spot.approved_photo_url, label: '过审实拍' };
  if (spot.scene_image_url)
    return { url: spot.scene_image_url, label: '作品分镜' };
  if (spot.cover_img_url)
    return {
      url: spot.cover_img_url,
      label: locationPhotoLabel(spot.cover_img_url),
    };
  if (spot.work_cover_url)
    return { url: spot.work_cover_url, label: '关联作品海报' };
  return undefined;
}
