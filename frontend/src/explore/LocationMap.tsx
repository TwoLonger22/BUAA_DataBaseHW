import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Layers } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import './explore.css';
import { spotImage, type SpotImages } from './spotImage';

export interface JourneyPoint extends SpotImages {
  spot_id: number;
  spot_name: string;
  lng: number | null;
  lat: number | null;
  checkin_count?: number;
  titles?: string[];
  step_order?: number;
}
let coastline: Promise<GeoJSON.FeatureCollection> | undefined;
function baseLayer() {
  return (coastline ??= fetch('/maps/east-asia.geo.json').then((r) =>
    r.json(),
  ));
}
export function LocationMap({
  points,
  route = false,
}: {
  points: JourneyPoint[];
  route?: boolean;
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map>();
  const [streets, setStreets] = useState(navigator.onLine);
  const [visible, setVisible] = useState(false);
  const [tileError, setTileError] = useState<'partial' | 'offline' | null>(null);
  const navigate = useNavigate();
  useEffect(() => {
    if (!container.current) return;
    const m = L.map(container.current, {
      scrollWheelZoom: false,
      preferCanvas: true,
      minZoom: 2,
    }).setView([36, 128], 4);
    map.current = m;
    m.attributionControl.setPrefix(false);
    L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(m);
    const visibility = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setVisible(true);
        visibility.disconnect();
      }
    });
    visibility.observe(container.current);
    m.createPane('offlineLand').style.zIndex = '180';
    m.attributionControl.addAttribution('Natural Earth · World Atlas');
    let active = true;
    baseLayer()
      .then((g) => {
        if (active)
          L.geoJSON(g, {
            pane: 'offlineLand',
            interactive: false,
            style: {
              weight: 1,
              color: '#aabbad',
              fillColor: '#edf0de',
              fillOpacity: 1,
            },
          })
            .addTo(m)
            .bringToBack();
      })
      .catch(() => {});
    const resize = new ResizeObserver(() => m.invalidateSize());
    resize.observe(container.current);
    return () => {
      active = false;
      resize.disconnect();
      visibility.disconnect();
      map.current = undefined;
      m.remove();
    };
  }, []);
  useEffect(() => {
    const m = map.current;
    if (!m || !streets || !visible) return;
    const tile = L.tileLayer(
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      {
        maxZoom: 19,
        attribution:
          '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>',
      },
    );
    const failed = new Set<string>();
    const key = ({ x, y, z }: L.Coords) => `${z}/${x}/${y}`;
    const report = () => {
      if (tile.isLoading()) return;
      const zoom = m.getZoom();
      const bounds = m.getPixelBounds();
      const size = tile.getTileSize();
      const first = bounds.min!.unscaleBy(size).floor();
      const last = bounds.max!.unscaleBy(size).ceil().subtract([1, 1]);
      let total = 0;
      let missing = 0;
      for (let y = Math.max(0, first.y); y <= Math.min(last.y, 2 ** zoom - 1); y++) {
        for (let x = first.x; x <= last.x; x++) {
          total++;
          if (failed.has(`${zoom}/${x}/${y}`)) missing++;
        }
      }
      if (missing && missing === total) {
        setTileError('offline');
        setStreets(false);
      } else {
        setTileError(missing ? 'partial' : null);
      }
    };
    tile.on('tileerror', (e: L.TileErrorEvent) => failed.add(key(e.coords)));
    tile.on('tileunload', (e: L.TileEvent) => failed.delete(key(e.coords)));
    tile.on('load', report).addTo(m);
    m.on('moveend', report);
    return () => {
      m.off('moveend', report);
      tile.off('load', report);
      tile.remove();
    };
  }, [streets, visible]);
  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const pins = L.layerGroup().addTo(m),
      coords: L.LatLngTuple[] = [];
    points.forEach((p) => {
      if (
        p.lat === null ||
        p.lng === null ||
        !Number.isFinite(p.lat) ||
        !Number.isFinite(p.lng)
      )
        return;
      const pos: L.LatLngTuple = [p.lat, p.lng];
      coords.push(pos);
      const marker = L.circleMarker(pos, {
        radius: route ? 7 : 5,
        color: '#fff',
        weight: 1.5,
        fillColor: route ? '#ce8525' : '#166680',
        fillOpacity: 0.92,
      }).addTo(pins);
      marker.bindPopup(() => {
        const card = document.createElement('div');
        card.className = 'map-popup';
        const picture = spotImage(p);
        if (picture) {
          const img = document.createElement('img');
          img.src = picture.url;
          img.alt = p.spot_name + ' · ' + picture.label;
          img.onerror = () => img.remove();
          const caption = document.createElement('small');
          caption.textContent = picture.label;
          card.append(img, caption);
        }
        const title = document.createElement('strong');
        title.textContent =
          (p.step_order ? p.step_order + ' · ' : '') + p.spot_name;
        card.append(title);
        if (p.titles?.length) {
          const s = document.createElement('small');
          s.textContent = p.titles.join(' / ');
          card.append(s);
        }
        if (p.checkin_count != null) {
          const count = document.createElement('small');
          count.textContent = p.checkin_count + ' 次打卡';
          card.append(count);
        }
        const link = document.createElement('a');
        link.href = '/spots/' + p.spot_id;
        link.textContent = '查看取景地';
        link.onclick = (e) => {
          e.preventDefault();
          navigate(link.pathname);
        };
        card.append(link);
        return card;
      });
      if (route && p.step_order != null) {
        const label = document.createElement('span');
        label.textContent = String(p.step_order);
        marker.bindTooltip(label, {
          permanent: true,
          direction: 'top',
          offset: [0, -4],
        });
      }
    });
    if (route && coords.length > 1)
      L.polyline(coords, { color: '#dd872e', weight: 3, dashArray: '7 5' })
        .addTo(pins)
        .bringToBack();
    if (coords.length)
      m.fitBounds(L.latLngBounds(coords), {
        padding: [28, 28],
        maxZoom: route ? 14 : 12,
      });
    return () => {
      pins.remove();
    };
  }, [points, route, navigate]);
  return (
    <div className="location-map">
      <div ref={container} aria-label="巡礼地标地图" className="map-canvas" />
      <button
        type="button"
        className="map-switch"
        aria-pressed={streets}
        onClick={() => {
          setTileError(null);
          setStreets((x) => !x);
        }}
      >
        <Layers size={15} />
        {streets ? '返回离线底图' : '街道底图'}
      </button>
      {tileError && (
        <small className="tile-fallback" role="status">
          {tileError === 'partial' ? '部分区域显示离线底图' : '已显示离线底图'}
        </small>
      )}
    </div>
  );
}
