import { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  Camera,
  ChevronRight,
  Film,
  Heart,
  MapPin,
  Music,
  Search,
  Ticket,
  Video,
} from 'lucide-react';
import { call, useData } from '../api/client';
import { useSession } from '../session';
import { Empty, Photo } from '../ui';
import { locationPhotoLabel, photoCredit, isOverhead } from './spotImage';
import { BeforeAfterSlider } from './BeforeAfterSlider';
import { LocationMap } from './LocationMap';
import { BookingForm, CheckinForm } from './Forms';
import { Recommendations, useDelayed } from './ExplorePages';
import {
  Scene,
  SpotInfo,
  WorkInfo,
  placeName,
  prettyCount,
  typeName,
} from './models';

function sceneInfo(s: Scene) {
  const fields: string[] = [];
  if (s.episode_no) fields.push('第 ' + s.episode_no + ' 集');
  if (s.timestamp_sec != null)
    fields.push(
      Math.floor(s.timestamp_sec / 60) +
        ':' +
        String(s.timestamp_sec % 60).padStart(2, '0'),
    );
  return fields.join(' · ');
}
function Crumbs({ name }: { name: string }) {
  return (
    <div className="ex-crumbs">
      <Link to="/">巡礼探索</Link>
      <ChevronRight size={13} />
      <span>{name}</span>
    </div>
  );
}
export function WorkDetail() {
  const { id } = useParams();
  const q = useData<WorkInfo>('get_work', { path: { work_id: id ?? 0 } }, !!id);
  const work = q.data;
  const [count, setCount] = useState(18);
  const [badVideo, setBadVideo] = useState<string>(),
    [badAudio, setBadAudio] = useState<string>();
  useEffect(() => setCount(18), [id]);
  if (!work)
    return (
      <main className="page-wrap explore">
        <Empty>
          {q.loading ? '正在读取作品档案…' : '作品不存在或暂不可用'}
        </Empty>
      </main>
    );
  return (
    <main className="page-wrap explore">
      <Crumbs name={work.title} />
      <section className="work-profile">
        <div className="work-poster">
          <Photo src={work.cover_url} alt={work.title + '封面'} />
        </div>
        <div>
          <span className="type-pill">
            <Film size={14} />
            {typeName[work.work_type]}
          </span>
          <h1>{work.title}</h1>
          {work.original_title !== work.title && (
            <p className="orig-title">{work.original_title}</p>
          )}
          <dl className="ex-dl">
            {[
              ['制作公司', work.studio?.studio_name],
              ['导演', work.director],
              ['上映日期', work.release_date],
              ['作品热度', prettyCount(work.heat_score)],
            ].map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value || '暂无资料'}</dd>
              </div>
            ))}
          </dl>
          {work.synopsis && (
            <details className="film-intro">
              <summary>作品简介</summary>
              <p>{work.synopsis}</p>
            </details>
          )}
        </div>
      </section>
      <div className="media-duo">
        <section>
          <h3>
            <Video size={18} />
            预告片
          </h3>
          {work.trailer_video_url && badVideo !== work.trailer_video_url ? (
            <video
              controls
              preload="metadata"
              src={work.trailer_video_url}
              onError={() => setBadVideo(work.trailer_video_url || undefined)}
            />
          ) : (
            <p>暂未收录本地预告片。</p>
          )}
        </section>
        <section>
          <h3>
            <Music size={18} />
            原声音乐
          </h3>
          {work.ost_audio_url && badAudio !== work.ost_audio_url ? (
            <audio
              controls
              preload="none"
              src={work.ost_audio_url}
              onError={() => setBadAudio(work.ost_audio_url || undefined)}
            />
          ) : (
            <p>暂未收录本地原声。</p>
          )}
        </section>
      </div>
      <section className="ex-section">
        <div className="ex-heading">
          <div>
            <h2>取景分镜</h2>
            <p>{work.scenes.length} 个收录场景</p>
          </div>
        </div>
        <div className="scene-grid">
          {work.scenes.slice(0, count).map((s) => {
            const image =
              s.anime_frame_url || s.cover_img_url || work.cover_url;
            const label = s.anime_frame_url
              ? '作品分镜'
              : s.cover_img_url
                ? locationPhotoLabel(s.cover_img_url)
                : '关联作品海报';
            return (
              <Link
                key={s.ws_id}
                className="scene-item"
                to={'/spots/' + s.spot_id + '?scene=' + s.ws_id}
              >
                {image && (
                  <div className="scene-picture">
                    <Photo src={image} alt={s.spot_name + ' · ' + label} />
                    {!s.anime_frame_url && <span>{label}</span>}
                  </div>
                )}
                <b>{placeName(s.spot_name)}</b>
                <small>{sceneInfo(s) || '查看取景机位'}</small>
              </Link>
            );
          })}
        </div>
        {!work.scenes.length && <Empty>暂无关联取景分镜</Empty>}
        {work.scenes.length > count && (
          <button
            className="ex-btn more-btn"
            onClick={() => setCount((c) => c + 18)}
          >
            加载更多分镜
          </button>
        )}
      </section>
      <Recommendations workId={work.work_id} />
    </main>
  );
}

export function SpotDetail() {
  const { id } = useParams(),
    [params] = useSearchParams();
  const req = useData<SpotInfo>(
    'get_spot',
    { path: { spot_id: id ?? 0 } },
    !!id,
  );
  const spot = req.data;
  const { user, openLogin } = useSession();
  const [sceneId, setScene] = useState(0),
    [photo, setPhoto] = useState(''),
    [dialog, setDialog] = useState(''),
    [limit, setLimit] = useState(6),
    [busyLike, setBusyLike] = useState(0);
  useEffect(() => {
    setScene(Number(params.get('scene')) || 0);
    setPhoto('');
    setLimit(6);
    setDialog('');
  }, [id, params]);
  const scene =
    spot?.scenes.find((s) => s.ws_id === sceneId) || spot?.scenes[0];
  const photos = useMemo(
    () =>
      Array.from(
        new Set(
          [
            !isOverhead(spot?.cover_img_url) && spot?.cover_img_url,
            ...(spot?.checkins || []).map((c) => c.real_photo_url),
            spot?.cover_img_url,
          ].filter((v): v is string => !!v),
        ),
      ),
    [spot],
  );
  const credit = photoCredit(photo || photos[0]);
  const points = useMemo(() => (spot ? [spot] : []), [spot]);
  if (!spot)
    return (
      <main className="page-wrap explore">
        <Empty>{req.loading ? '正在读取地标…' : '地标不存在或尚未公开'}</Empty>
      </main>
    );
  async function like(cid: number) {
    if (!user) {
      openLogin();
      return;
    }
    setBusyLike(cid);
    try {
      await call('like_checkin', { path: { checkin_id: cid } });
      req.reload();
    } catch {
    } finally {
      setBusyLike(0);
    }
  }
  const allow = !user || user.role_name === 'tourist';
  return (
    <main className="page-wrap explore">
      <Crumbs name={placeName(spot.spot_name)} />
      <header className="spot-title">
        <div>
          <span className="feature-work">
            <MapPin size={15} />
            {spot.region_path.map((r) => r.region_name).join(' / ')}
          </span>
          <h1>{placeName(spot.spot_name)}</h1>
        </div>
        {allow && (
          <div className="spot-actions">
            {scene && (
              <button
                className="ex-btn"
                onClick={() => (user ? setDialog('checkin') : openLogin())}
              >
                <Camera size={16} />
                上传实拍打卡
              </button>
            )}
            <button
              className="ex-btn accent"
              onClick={() => (user ? setDialog('book') : openLogin())}
            >
              <Ticket size={16} />
              预约旅拍
            </button>
          </div>
        )}
      </header>
      <BeforeAfterSlider
        frame={scene?.anime_frame_url}
        real={photo || photos[0]}
        name={spot.spot_name}
        poster={scene?.work_cover_url || spot.work_cover_url}
      />
      <div className="compare-selects">
        {spot.scenes.length > 0 && (
          <label>
            取景分镜
            <select
              value={scene?.ws_id}
              onChange={(e) => setScene(Number(e.target.value))}
            >
              {spot.scenes.map((s, i) => (
                <option key={s.ws_id} value={s.ws_id}>
                  {s.title} · {sceneInfo(s) || '机位 ' + (i + 1)}
                </option>
              ))}
            </select>
          </label>
        )}
        {photos.length > 0 && (
          <label>
            对比实景
            <select
              value={photo || photos[0]}
              onChange={(e) => setPhoto(e.target.value)}
            >
              {photos.map((url, i) => (
                <option key={url} value={url}>
                  {url === spot.cover_img_url
                    ? locationPhotoLabel(url)
                    : '过审实拍 ' + (i + 1)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {credit && (
        <a
          className="image-credit"
          href={credit.href}
          target="_blank"
          rel="noreferrer"
        >
          {credit.label}
        </a>
      )}
      <div className="spot-layout">
        <section className="spot-guide">
          <h2>机位指南</h2>
          {scene && (
            <Link className="feature-work" to={'/works/' + scene.work_id}>
              <Film size={16} />
              {scene.title}
            </Link>
          )}
          <p>{scene?.camera_guide || '暂无机位说明。'}</p>
          <dl className="ex-dl">
            <div>
              <dt>开放时间</dt>
              <dd>{spot.open_hours || '以现场公示为准'}</dd>
            </div>
            <div>
              <dt>坐标</dt>
              <dd>
                {spot.lat != null && spot.lng != null
                  ? spot.lat.toFixed(5) + ', ' + spot.lng.toFixed(5)
                  : '待核实'}
              </dd>
            </div>
            {spot.address && (
              <div>
                <dt>地址</dt>
                <dd>{spot.address}</dd>
              </div>
            )}
          </dl>
          {scene?.source_url && (
            <a
              className="text-action"
              href={scene.source_url}
              target="_blank"
              rel="noreferrer"
            >
              查阅取景出处
            </a>
          )}
        </section>
        <LocationMap points={points} />
      </div>
      <section className="ex-section">
        <div className="ex-heading">
          <div>
            <h2>巡礼实拍</h2>
            <p>{prettyCount(spot.checkin_count)} 次过审打卡</p>
          </div>
        </div>
        <div className="scene-grid">
          {spot.checkins.slice(0, limit).map((c) => (
            <article className="checkin-card" key={c.checkin_id}>
              {c.real_photo_url && (
                <div>
                  <Photo src={c.real_photo_url} alt={spot.spot_name + '实拍'} />
                </div>
              )}
              <p>{c.comment || (c.real_photo_url ? '实拍打卡' : '到访打卡')}</p>
              <footer>
                <span>{c.shoot_date}</span>
                {allow ? (
                  <button
                    aria-label="点赞"
                    disabled={busyLike === c.checkin_id}
                    onClick={() => void like(c.checkin_id)}
                  >
                    <Heart size={15} />
                    {c.like_count}
                  </button>
                ) : (
                  <span>♡ {c.like_count}</span>
                )}
              </footer>
            </article>
          ))}
        </div>
        {!spot.checkins.length && (
          <Empty>暂无过审打卡，来记录第一张实拍。</Empty>
        )}
        {spot.checkins.length > limit && (
          <button
            className="ex-btn more-btn"
            onClick={() => setLimit((n) => n + 9)}
          >
            查看更多打卡
          </button>
        )}
      </section>
      <Recommendations spotId={spot.spot_id} />
      {dialog === 'checkin' && scene && (
        <CheckinForm
          ws={scene.ws_id}
          onSaved={req.reload}
          onClose={() => setDialog('')}
        />
      )}
      {dialog === 'book' && (
        <BookingForm spotId={spot.spot_id} onClose={() => setDialog('')} />
      )}
    </main>
  );
}
interface Hit {
  work_id?: number;
  spot_id?: number;
  ws_id?: number;
  title?: string;
  spot_name?: string;
  highlight: { text: string; matched: boolean }[];
}
export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? params.get('keyword') ?? '';
  const [value, setValue] = useState(q);
  useEffect(() => setValue(q), [q]);
  const typed = useDelayed(value);
  const result = useData<Record<'works' | 'spots' | 'work_spots', Hit[]>>(
    'search_catalog',
    { query: { keyword: typed, limit: 30 } },
    !!typed,
  );
  return (
    <main className="page-wrap explore">
      <Crumbs name="全文检索" />
      <h1 className="detail-title">搜索巡礼档案</h1>
      <form
        className="search-inline"
        onSubmit={(e) => {
          e.preventDefault();
          setParams({ q: value.trim() });
        }}
      >
        <Search />
        <input
          type="search"
          placeholder="输入作品、地标或机位关键词"
          aria-label="搜索关键词"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <button className="ex-btn accent">搜索</button>
      </form>
      {(!typed || result.loading) && (
        <Empty>
          {typed ? '正在检索…' : '输入关键词以检索作品、地标和机位指南。'}
        </Empty>
      )}
      {typed &&
        result.data &&
        (['works', 'spots', 'work_spots'] as const).map((group, i) => (
          <section className="ex-section" key={group}>
            <h2>
              {['作品', '地标', '机位指南'][i]}{' '}
              <small>{result.data![group].length}</small>
            </h2>
            <div className="search-grid">
              {result.data![group].map((hit) => {
                const title = hit.title || hit.spot_name;
                const body = (
                  <>
                    <b>{title}</b>
                    <p>
                      {hit.highlight.map((h, j) =>
                        h.matched ? (
                          <mark key={j}>{h.text}</mark>
                        ) : (
                          <span key={j}>{h.text}</span>
                        ),
                      )}
                    </p>
                  </>
                );
                return hit.work_id || hit.spot_id ? (
                  <Link
                    className="search-hit"
                    key={hit.work_id || hit.spot_id}
                    to={
                      (hit.work_id ? '/works/' : '/spots/') +
                      (hit.work_id || hit.spot_id)
                    }
                  >
                    {body}
                  </Link>
                ) : (
                  <article className="search-hit" key={hit.ws_id}>
                    {body}
                  </article>
                );
              })}
            </div>
            {!result.data![group].length && (
              <p className="muted">没有匹配结果</p>
            )}
          </section>
        ))}
    </main>
  );
}
