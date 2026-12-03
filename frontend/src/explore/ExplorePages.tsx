import { useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Camera,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  Film,
  MapPin,
  MapPinned,
  Plus,
  Route as RouteIcon,
  ScanLine,
} from 'lucide-react';
import { call, useData } from '../api/client';
import { useSession } from '../session';
import { Empty, Modal, Pager, Photo, RegionSelect } from '../ui';
import { BeforeAfterSlider } from './BeforeAfterSlider';
import { LocationMap, JourneyPoint } from './LocationMap';
import { locationPhotoLabel, spotImage, isOverhead } from './spotImage';
import { SpotForm } from './Forms';
import {
  HomeData,
  PageData,
  FeaturedScene,
  Spot,
  Suggestions,
  Work,
  WorkInfo,
  placeName,
  prettyCount,
  typeName,
} from './models';
import './explore.css';
export { WorkDetail, SpotDetail, SearchPage } from './Details';

function Hero({ data }: { data: HomeData }) {
  const [index, setIndex] = useState(0),
    [paused, setPaused] = useState(false);
  const slides = useMemo(
    () =>
      [...data.hot_works]
        .sort(
          (a, b) =>
            Number(b.title === '你的名字。') - Number(a.title === '你的名字。'),
        )
        .slice(0, 4),
    [data],
  );
  const work = slides[index % Math.max(1, slides.length)];
  const details = useData<WorkInfo>(
    'get_work',
    { path: { work_id: work?.work_id ?? 0 } },
    !!work,
  );
  const current =
    details.data?.work_id === work?.work_id ? details.data : undefined;
  const scene =
    current?.scenes.find((s) =>
      s.anime_frame_url?.endsWith('160209-9ywpt3w.jpg'),
    ) || current?.scenes.find((s) => s.anime_frame_url);
  const featured =
    data.featured_scenes.find(
      (s) => s.work_id === work?.work_id && s.spot_name === '須賀神社男坂',
    ) || scene;
  useEffect(() => {
    if (
      paused ||
      slides.length < 2 ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    )
      return;
    const id = setInterval(
      () => setIndex((i) => (i + 1) % slides.length),
      18000,
    );
    return () => clearInterval(id);
  }, [paused, slides.length, index]);
  if (!work) return null;
  return (
    <section
      className="film-hero"
      aria-label="热门作品轮播"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <div className="hero-art">
        <Photo
          src={scene?.anime_frame_url || work.cover_url}
          alt={work.title + '取景画面'}
        />
      </div>
      <div className="hero-scrim" />
      <div className="hero-body">
        <span className="hero-flag">
          <Clapperboard size={15} />
          本期巡礼
        </span>
        <h1 className={work.title.length > 12 ? 'long-film-title' : undefined}>
          {work.title}
        </h1>
        <div className="hero-meta">
          <span>{typeName[work.work_type]}</span>
          {work.release_date && <span>{work.release_date.slice(0, 4)}</span>}
          {scene && (
            <span>
              <MapPin size={15} />
              {placeName(scene.spot_name)}
            </span>
          )}
        </div>
        {current?.synopsis && (
          <p className="hero-synopsis">
            {current.synopsis.replace(/\s+/g, ' ').trim()}
          </p>
        )}
        <div className="hero-actions">
          <Link
            className="hero-primary"
            to={
              featured ? '/spots/' + featured.spot_id : '/works/' + work.work_id
            }
          >
            <MapPin size={17} />
            探索取景地
          </Link>
          <Link className="hero-secondary" to={'/works/' + work.work_id}>
            {work.cover_url ? (
              <span className="hero-cover">
                <Photo src={work.cover_url} alt={work.title + '封面'} />
              </span>
            ) : (
              <Film size={16} />
            )}
            作品档案
          </Link>
        </div>
      </div>
      <div className="hero-rail">
        <div className="hero-slide-controls">
          <span>{String(index + 1).padStart(2, '0')}</span>
          <div className="slide-bars">
            {slides.map((s, i) => (
              <button
                aria-label={'切换到' + s.title}
                aria-current={i === index}
                key={s.work_id}
                onClick={() => setIndex(i)}
              />
            ))}
          </div>
          <small>{String(slides.length).padStart(2, '0')}</small>
        </div>
        <div className="round-controls">
          <button
            aria-label="上一部作品"
            onClick={() =>
              setIndex((i) => (i + slides.length - 1) % slides.length)
            }
          >
            <ChevronLeft />
          </button>
          <button
            aria-label="下一部作品"
            onClick={() => setIndex((i) => (i + 1) % slides.length)}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
    </section>
  );
}

function Featured({ scenes }: { scenes: FeaturedScene[] }) {
  const [all, setAll] = useState(false),
    [preview, setPreview] = useState<FeaturedScene>();
  const priorities = ['須賀神社男坂', '鎌倉高校前一号踏切', '李子坝'];
  const ordered = [...scenes].sort(
    (a, b) =>
      (priorities.includes(a.spot_name) ? priorities.indexOf(a.spot_name) : 9) -
      (priorities.includes(b.spot_name) ? priorities.indexOf(b.spot_name) : 9),
  );
  return (
    <section className="ex-section" id="featured">
      <div className="ex-heading">
        <div>
          <h2>精选巡礼机位</h2>
          <p>对照银幕里的画面，找到现实中的同一处风景。</p>
        </div>
        {scenes.length > 3 && (
          <button onClick={() => setAll(!all)} className="text-action">
            {all ? '收起机位' : '全部机位'}
            <span>{scenes.length}</span>
            <ChevronRight size={16} />
          </button>
        )}
      </div>
      <div className="featured-grid">
        {ordered.slice(0, all ? ordered.length : 3).map((s) => (
          <article className="feature-card" key={s.ws_id}>
            <div className="feature-img">
              <Link to={'/spots/' + s.spot_id}>
                <Photo
                  src={s.cover_img_url || s.anime_frame_url}
                  alt={
                    s.spot_name +
                    ' · ' +
                    (s.cover_img_url
                      ? locationPhotoLabel(s.cover_img_url)
                      : '作品分镜')
                  }
                />
              </Link>
              {s.cover_img_url &&
                !isOverhead(s.cover_img_url) &&
                s.anime_frame_url && (
                  <button
                    className="preview-pill"
                    onClick={() => setPreview(s)}
                  >
                    <ScanLine size={14} />
                    画面对比
                  </button>
                )}
            </div>
            <div className="feature-info">
              <span className="feature-work">
                <Film size={14} />
                {s.title}
              </span>
              <Link to={'/spots/' + s.spot_id}>
                <h3>{placeName(s.spot_name)}</h3>
                <ChevronRight size={18} />
              </Link>
            </div>
          </article>
        ))}
      </div>
      {preview && (
        <Modal
          title={placeName(preview.spot_name)}
          onClose={() => setPreview(undefined)}
        >
          <BeforeAfterSlider
            frame={preview.anime_frame_url}
            real={preview.cover_img_url}
            name={preview.spot_name}
          />
          <Link className="ex-btn accent" to={'/spots/' + preview.spot_id}>
            查看机位指南
          </Link>
        </Modal>
      )}
    </section>
  );
}

function MapAtlas({ works }: { works: Work[] }) {
  const [region, setRegion] = useState<number>(),
    [work, setWork] = useState('');
  const { data, loading } = useData<(JourneyPoint & { work_ids: number[] })[]>(
    'get_map_points',
    { query: { region_id: region, work_id: work || undefined } },
  );
  const points = useMemo(() => {
    const titles = new Map(works.map((w) => [w.work_id, w.title]));
    return (data || []).map((p) => ({
      ...p,
      titles: p.work_ids.map((i) => titles.get(i) || '').filter(Boolean),
    }));
  }, [data, works]);
  return (
    <section id="atlas" className="ex-section">
      <div className="ex-heading">
        <div>
          <h2>巡礼地图</h2>
          <p>
            {loading
              ? '正在定位取景地…'
              : '当前视野可探索 ' + prettyCount(points.length) + ' 处取景地'}
          </p>
        </div>
      </div>
      <div className="ex-filters">
        <RegionSelect value={region} onChange={setRegion} />
        <select
          aria-label="地图筛选作品"
          value={work}
          onChange={(e) => setWork(e.target.value)}
        >
          <option value="">全部作品</option>
          {works.map((w) => (
            <option key={w.work_id} value={w.work_id}>
              {w.title}
            </option>
          ))}
        </select>
      </div>
      <LocationMap points={points} />
    </section>
  );
}
export function WorkCard({ work }: { work: Work }) {
  return (
    <Link className="work-card" to={'/works/' + work.work_id}>
      <div>
        <Photo src={work.cover_url} alt={work.title} />
      </div>
      <b>{work.title}</b>
      <small>
        {typeName[work.work_type]}
        {work.release_date ? ' · ' + work.release_date.slice(0, 4) : ''}
      </small>
    </Link>
  );
}
export function SpotCard({ spot }: { spot: Spot }) {
  const thumbnail = spotImage(spot);
  return (
    <Link className="spot-card" to={'/spots/' + spot.spot_id}>
      {thumbnail && (
        <Photo
          src={thumbnail.url}
          alt={spot.spot_name + ' · ' + thumbnail.label}
        />
      )}
      <div>
        <b>{placeName(spot.spot_name)}</b>
        {thumbnail && <small>{thumbnail.label}</small>}
        <small>
          <Camera size={13} />
          {prettyCount(spot.checkin_count)} 次打卡
        </small>
      </div>
    </Link>
  );
}
function Library({ works }: { works: Work[] }) {
  const [tab, setTab] = useState<'works' | 'spots'>('works'),
    [page, setPage] = useState(1),
    [keyword, setKeyword] = useState(''),
    [type, setType] = useState(''),
    [studio, setStudio] = useState(''),
    [year, setYear] = useState(''),
    [sort, setSort] = useState(''),
    [region, setRegion] = useState<number>(),
    [spotForm, setSpotForm] = useState(false);
  const { user, openLogin } = useSession();
  const pagesize = tab === 'works' ? 12 : 9;
  const stableQ = useDelayed(keyword);
  const workPage = useData<PageData<Work>>(
    'list_works',
    {
      query: {
        page,
        page_size: pagesize,
        keyword: stableQ || undefined,
        type: type || undefined,
        studio_id: studio || undefined,
        sort: tab === 'works' ? sort || undefined : undefined,
        year: year || undefined,
      },
    },
    tab === 'works',
  );
  const spotPage = useData<PageData<Spot>>(
    'list_spots',
    {
      query: {
        page,
        page_size: pagesize,
        keyword: stableQ || undefined,
        region_id: region,
        sort: tab === 'spots' ? sort || undefined : undefined,
      },
    },
    tab === 'spots',
  );
  const [studioOpen, setStudioOpen] = useState(false);
  const [studios, setStudios] = useState<{ id: number; name: string }[]>([]);
  useEffect(() => {
    if (!works.length || !studioOpen) return;
    let active = true;
    const representatives = new Map<number, Work>();
    works.forEach((w) => {
      if (w.studio_id && !representatives.has(w.studio_id))
        representatives.set(w.studio_id, w);
    });
    Promise.allSettled(
      Array.from(representatives, async ([id, w]) => {
        const detail = await call<WorkInfo>('get_work', {
          path: { work_id: w.work_id },
        });
        return { id, name: detail.studio?.studio_name || String(id) };
      }),
    ).then((rows) => {
      if (active)
        setStudios(
          rows.flatMap((r) => (r.status === 'fulfilled' ? [r.value] : [])),
        );
    });
    return () => {
      active = false;
    };
  }, [works, studioOpen]);
  const source = tab === 'works' ? workPage : spotPage;
  const sorts =
    tab === 'works'
      ? [
          ['heat_score_desc', '热度优先'],
          ['release_date_desc', '最新上映'],
          ['title_asc', '标题顺序'],
        ]
      : [
          ['checkin_count_desc', '打卡最多'],
          ['created_at_desc', '最新投稿'],
          ['spot_name_asc', '名称顺序'],
        ];
  const fields =
    (set: (v: string) => void) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      set(e.target.value);
      setPage(1);
    };
  return (
    <section id="library" className="ex-section">
      <div className="ex-heading">
        <div>
          <h2>巡礼档案库</h2>
        </div>
        {(!user || user.role_name === 'tourist') && (
          <button
            className="ex-btn"
            onClick={() => (user ? setSpotForm(true) : openLogin())}
          >
            <Plus size={16} />
            投稿新地标
          </button>
        )}
      </div>
      <div className="ex-tabs">
        {(['works', 'spots'] as const).map((k) => (
          <button
            key={k}
            onClick={() => {
              setTab(k);
              setPage(1);
              setSort('');
            }}
            aria-pressed={k === tab}
          >
            {k === 'works' ? '作品库' : '取景地'}
          </button>
        ))}
      </div>
      <div className="ex-filters">
        <input
          aria-label="筛选档案关键词"
          placeholder={tab === 'works' ? '查找作品' : '查找地标或地址'}
          value={keyword}
          onChange={fields(setKeyword)}
        />
        {tab === 'works' ? (
          <>
            <select
              aria-label="作品类型"
              value={type}
              onChange={fields(setType)}
            >
              <option value="">全部类型</option>
              {Object.entries(typeName).map(([v, n]) => (
                <option key={v} value={v}>
                  {n}
                </option>
              ))}
            </select>
            <select
              aria-label="制作公司"
              onFocus={() => setStudioOpen(true)}
              value={studio}
              onChange={fields(setStudio)}
            >
              <option value="">全部制作公司</option>
              {studios.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <select
              aria-label="上映年份"
              value={year}
              onChange={fields(setYear)}
            >
              <option value="">全部年份</option>
              {Array.from(
                new Set(
                  works.map((w) => w.release_date?.slice(0, 4)).filter(Boolean),
                ),
              )
                .sort()
                .reverse()
                .map((y) => (
                  <option key={y}>{y}</option>
                ))}
            </select>
          </>
        ) : (
          <RegionSelect
            value={region}
            onChange={(r) => {
              setRegion(r);
              setPage(1);
            }}
          />
        )}
        <select
          aria-label="档案排序"
          value={sort || sorts[0][0]}
          onChange={fields(setSort)}
        >
          {sorts.map(([v, n]) => (
            <option key={v} value={v}>
              {n}
            </option>
          ))}
        </select>
      </div>
      {source.loading && !source.data ? (
        <div className="ex-loading" />
      ) : source.data?.total === 0 ? (
        <Empty>没有符合条件的档案</Empty>
      ) : tab === 'works' ? (
        <div className="work-grid">
          {workPage.data?.items.map((w) => (
            <WorkCard key={w.work_id} work={w} />
          ))}
        </div>
      ) : (
        <div className="spot-grid">
          {spotPage.data?.items.map((s) => (
            <SpotCard key={s.spot_id} spot={s} />
          ))}
        </div>
      )}
      <Pager
        page={page}
        pageSize={pagesize}
        total={source.data?.total || 0}
        onChange={setPage}
      />
      {spotForm && (
        <SpotForm works={works} onClose={() => setSpotForm(false)} />
      )}
    </section>
  );
}
export function useDelayed(text: string) {
  const [value, set] = useState(text);
  useEffect(() => {
    const id = setTimeout(() => set(text.trim()), 260);
    return () => clearTimeout(id);
  }, [text]);
  return value;
}
export function Recommendations({
  spotId,
  workId,
}: {
  spotId?: number;
  workId?: number;
}) {
  const { user } = useSession();
  const { data } = useData<Suggestions>(
    'get_recommendations',
    { query: { spot_id: spotId, work_id: workId, limit: 4 } },
    !!user || !!spotId || !!workId,
  );
  if (!data || (!data.spots.length && !data.works.length)) return null;
  return (
    <section className="ex-section">
      <div className="ex-heading">
        <div>
          <h2>下一站推荐</h2>
          <p>
            {spotId || workId
              ? '根据当前作品与地标推荐'
              : '根据你的打卡与预约记录推荐'}
          </p>
        </div>
      </div>
      <div className="spot-grid">
        {data.spots.map((s) => (
          <SpotCard key={s.spot_id} spot={s} />
        ))}
      </div>
      <div className="suggest-works">
        {data.works.map((w) => (
          <Link key={w.work_id} to={'/works/' + w.work_id}>
            <Clapperboard size={14} />
            {w.title}
          </Link>
        ))}
      </div>
    </section>
  );
}
export function Home() {
  const home = useData<HomeData>('get_explore_home');
  const catalogue = useData<PageData<Work>>('list_works', {
    query: { page_size: 100 },
  });
  const [remaining, setRemaining] = useState<Work[]>([]);
  useEffect(() => {
    const first = catalogue.data;
    if (!first || first.total <= first.page_size) {
      setRemaining([]);
      return;
    }
    const cancel = new AbortController();
    const count = Math.ceil(first.total / first.page_size) - 1;
    Promise.all(
      Array.from({ length: count }, (_, i) =>
        call(
          'list_works',
          { query: { page: i + 2, page_size: first.page_size } },
          cancel.signal,
        ),
      ),
    )
      .then((pages) => {
        if (!cancel.signal.aborted)
          setRemaining(pages.flatMap((page) => page.items));
      })
      .catch(() => {});
    return () => cancel.abort();
  }, [catalogue.data]);
  const works = useMemo(
    () =>
      catalogue.data
        ? [...catalogue.data.items, ...remaining]
        : home.data?.hot_works || [],
    [catalogue.data, remaining, home.data],
  );
  const { user } = useSession();
  const { hash } = useLocation();
  useEffect(() => {
    if (hash && home.data)
      requestAnimationFrame(() =>
        document.getElementById(hash.slice(1))?.scrollIntoView(),
      );
  }, [hash, home.data]);
  if (!home.data)
    return (
      <main className="page-wrap explore">
        {home.loading ? (
          <div className="film-hero ex-loading" />
        ) : (
          <Empty>首页暂时无法加载</Empty>
        )}
      </main>
    );
  const h = home.data;
  const metrics = [
    [Film, '收录作品', h.counts.work_count],
    [MapPinned, '取景地标', h.counts.spot_count],
    [RouteIcon, '巡礼路线', h.counts.route_count],
    [Camera, '实景打卡', h.counts.checkin_count],
  ] as const;
  return (
    <main className="page-wrap explore">
      <Hero data={h} />
      <div className="ex-metrics">
        {metrics.map(([Icon, label, n]) => (
          <div key={label}>
            <span>
              <Icon size={22} strokeWidth={1.65} />
            </span>
            <div>
              <strong>{prettyCount(n)}</strong>
              <small>{label}</small>
            </div>
          </div>
        ))}
      </div>
      <Featured scenes={h.featured_scenes} />
      <MapAtlas works={works} />
      <Library works={works} />
      <Recommendations workId={user ? undefined : h.hot_works[0]?.work_id} />
    </main>
  );
}
