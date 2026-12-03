import { useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Download,
  FileUp,
  Footprints,
  MapPin,
  Plus,
  Route as RouteIcon,
  Clock3,
  X,
} from 'lucide-react';
import { call, useData, download, notify, ApiError } from '../api/client';
import { useSession } from '../session';
import { Modal, RegionSelect, Empty, Photo } from '../ui';
import { spotImage } from '../explore/spotImage';
import { LocationMap } from '../explore/LocationMap';
import {
  Intro,
  ListEnd,
  Picker,
  RouteNav,
  fmt,
  size,
  useAction,
  type Page,
  type Row,
} from './shared';

function RouteCard({ row, open }: { row: Row; open: () => void }) {
  const route = useData<Row>('get_route', { path: { route_id: row.route_id } });
  const stops: Row[] = route.data?.stops ?? [];
  const illustratedStop = stops.find(
    (s) => s.cover_img_url || s.approved_photo_url || s.scene_image_url,
  );
  const illustration = illustratedStop && spotImage(illustratedStop);
  const coords = stops.filter((s) => s.lat != null && s.lng != null);
  const lats = coords.map((s) => s.lat),
    lngs = coords.map((s) => s.lng),
    cos = Math.cos(((lats[0] || 0) * Math.PI) / 180);
  const x0 = Math.min(...lngs),
    y1 = Math.max(...lats);
  const dx = (Math.max(...lngs) - x0) * cos,
    dy = y1 - Math.min(...lats),
    scale = Math.min(222 / (dx || 0.001), 60 / (dy || 0.001));
  const dots = coords.map((s) => [
    140 + (s.lng - x0) * cos * scale - (dx * scale) / 2,
    51 + (y1 - s.lat) * scale - (dy * scale) / 2,
  ]);
  return (
    <button type="button" className="b-route-card" onClick={open}>
      <div className={'b-route-plot' + (illustration ? ' illustrated' : '')}>
        {illustration && (
          <div className="b-route-image">
            <Photo
              src={illustration.url}
              alt={illustratedStop?.spot_name + ' · ' + illustration.label}
            />
            <small>
              {illustratedStop?.spot_name} · {illustration.label}
            </small>
          </div>
        )}
        <span>
          <RouteIcon size={14} />
          {coords.length ? '路线轨迹' : '行程站点'}
        </span>
        {coords.length ? (
          <svg viewBox="0 0 280 105" aria-label="路线站点坐标示意">
            <polyline
              points={dots.map((v) => v.join(',')).join(' ')}
              fill="none"
              stroke="currentColor"
              strokeWidth="2.4"
            />
            {dots.map(([x, y], i) => (
              <circle
                key={i}
                cx={x}
                cy={y}
                r={4}
                fill="white"
                stroke="currentColor"
                strokeWidth="2"
              />
            ))}
          </svg>
        ) : (
          <div className="b-stop-preview">
            {stops.slice(0, 3).map((s) => (
              <span key={s.spot_id}>{s.spot_name}</span>
            ))}
          </div>
        )}
      </div>
      <div className="b-route-copy">
        <h3>{row.route_name}</h3>
        <p>{stops.length ? stops.map((s) => s.spot_name).join(' · ') : row.description}</p>
        <div className="b-facts">
          <span>
            <Footprints size={15} />
            {row.total_distance_km == null ? '里程待补' : fmt(row.total_distance_km) + ' km'}
          </span>
          <span>
            <Clock3 size={15} />
            {fmt(row.est_days)} 天
          </span>
          <span>¥ {fmt(row.est_cost)}</span>
        </div>
      </div>
    </button>
  );
}

function RouteDetails({ id, close }: { id: number; close: () => void }) {
  const { data, loading } = useData<Row>('get_route', { path: { route_id: id } });
  return (
    <Modal title={data?.route_name || '路线档案'} onClose={close}>
      {data ? (
        <>
          <div className="b-facts">
            <span>全程 {fmt(data.total_distance_km)} km</span>
            <span>约 {fmt(data.est_days)} 天</span>
            <span>预计 ¥ {fmt(data.est_cost)}</span>
          </div>
          {data.description && <p>{data.description}</p>}
          <LocationMap points={data.stops} route />
          <ol className="b-itinerary">
            {data.stops.map((s: Row) => (
              <li key={s.spot_id}>
                <strong>{s.step_order}</strong>
                <div>
                  <Link to={'/spots/' + s.spot_id}>{s.spot_name}</Link>
                  <p>
                    {s.stay_minutes != null ? '停留 ' + s.stay_minutes + ' 分钟' : '停留时长自定'}
                    {s.transport_note && ' · ' + s.transport_note}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <Empty>{loading ? '载入路线…' : '未找到路线'}</Empty>
      )}
    </Modal>
  );
}
function SubmitRoute({ close }: { close: () => void }) {
  const [region, setRegion] = useState<number>();
  const [stops, setStops] = useState<Row[]>([]);
  const action = useAction();
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!region || !stops.length) {
      notify('请选择路线所属地区和至少一个站点');
      return;
    }
    const f = new FormData(e.currentTarget);
    void action.run(async () => {
      const res = await call('submit_route', {
        body: {
          route_name: String(f.get('name')).trim(),
          region_id: region,
          description: f.get('description') || undefined,
          est_days: f.get('days') ? Number(f.get('days')) : undefined,
          est_cost: f.get('cost') ? Number(f.get('cost')) : undefined,
          stops: stops.map((s, i) => ({
            spot_id: s.spot_id,
            step_order: i + 1,
            stay_minutes: s.stay === '' ? undefined : Number(s.stay),
            transport_note: s.note || undefined,
          })),
        },
      });
      notify('路线 #' + res.route_id + ' 已提交审核');
      close();
    });
  }
  return (
    <Modal title="投稿巡礼路线" onClose={close}>
      <form className="b-form" onSubmit={save}>
        <label>
          路线名称
          <input name="name" maxLength={220} required />
        </label>
        <label>所属地区</label>
        <RegionSelect value={region} onChange={setRegion} />
        <div className="b-form-grid">
          <label>
            预估天数
            <input type="number" min=".01" step=".01" name="days" />
          </label>
          <label>
            预估费用（元）
            <input type="number" min="0" step=".01" name="cost" />
          </label>
        </div>
        <label>
          路线简介
          <textarea name="description" />
        </label>
        <label>按游览顺序添加站点</label>
        <Picker
          kind="spots"
          placeholder="取景地"
          onSelect={(s) => {
            if (!stops.some((r) => s.spot_id === r.spot_id))
              setStops([...stops, { ...s, stay: '', note: '' }]);
          }}
        />
        {stops.map((s, i) => (
          <div className="b-stop-edit" key={s.spot_id}>
            <b>
              {i + 1} · {s.spot_name}
            </b>
            <button
              type="button"
              aria-label={'移除' + s.spot_name}
              onClick={() => setStops(stops.filter((r) => r !== s))}
            >
              <X size={16} />
            </button>
            <input
              aria-label="停留分钟"
              type="number"
              min="0"
              max="65535"
              placeholder="停留分钟"
              value={s.stay}
              onChange={(e) =>
                setStops(stops.map((r) => (r === s ? { ...r, stay: e.target.value } : r)))
              }
            />
            <input
              placeholder="交通提示"
              value={s.note}
              onChange={(e) =>
                setStops(stops.map((r) => (r === s ? { ...r, note: e.target.value } : r)))
              }
            />
          </div>
        ))}
        <button disabled={action.busy} className="btn btn-primary">
          提交审核
        </button>
      </form>
    </Modal>
  );
}
export function Exchange() {
  const { user } = useSession();
  const [format, setFormat] = useState('xlsx'),
    [scope, setScope] = useState('works'),
    [choice, setChoice] = useState<Row>(),
    [region, setRegion] = useState<number>();
  const [kind, setKind] = useState('xlsx'),
    [report, setReport] = useState<Row>(),
    [file, setFile] = useState<File | null>(null);
  const action = useAction();
  const query =
    scope === 'regions'
      ? { region_id: region }
      : scope === 'works'
        ? { work_id: choice?.work_id }
        : { route_id: choice?.route_id };
  async function doImport() {
    if (!file) return;
    const fd = new FormData();
    fd.set('file', file);
    setReport(undefined);
    try {
      const res =
        kind === 'xlsx'
          ? await call('import_excel', { body: fd })
          : await call('import_xml', { body: fd });
      setReport(res);
      notify('文件已导入');
    } catch (err) {
      if (err instanceof ApiError && err.data) setReport(err.data as Row);
      throw err;
    }
  }
  return (
    <div className="b-exchange">
      <section>
        <h3>
          <Download size={18} />
          下载巡礼档案
        </h3>
        <div className="b-form">
          <label>
            文件格式
            <select
              value={format}
              onChange={(e) => {
                setFormat(e.target.value);
                setScope('works');
                setChoice(undefined);
              }}
            >
              <option value="xlsx">Excel 巡礼清单 (.xlsx)</option>
              <option value="xml">XML 档案 (.xml)</option>
            </select>
          </label>
          <label>
            导出范围
            <select
              value={scope}
              onChange={(e) => {
                setScope(e.target.value);
                setChoice(undefined);
              }}
            >
              <option value="works">按作品</option>
              {format === 'xml' ? (
                <option value="routes">按路线</option>
              ) : (
                <option value="regions">按地区</option>
              )}
            </select>
          </label>
          {scope === 'regions' ? (
            <RegionSelect value={region} onChange={setRegion} />
          ) : (
            <Picker
              kind={scope === 'routes' ? 'routes' : 'works'}
              value={choice?.route_id || choice?.work_id}
              onSelect={setChoice}
              placeholder={scope === 'routes' ? '路线' : '作品'}
            />
          )}
          <button
            className="btn btn-primary"
            disabled={!Object.values(query)[0] || action.busy}
            onClick={() =>
              void action.run(() =>
                format === 'xlsx'
                  ? download('export_excel', { query })
                  : download('export_xml', { query }),
              )
            }
          >
            <Download size={16} />
            下载文件
          </button>
        </div>
      </section>
      {user?.role_name === 'admin' && (
        <section>
          <h3>
            <FileUp size={18} />
            批量导入
          </h3>
          <div className="b-form">
            <select
              aria-label="导入格式"
              value={kind}
              onChange={(e) => {
                setKind(e.target.value);
                setFile(null);
                setReport(undefined);
              }}
            >
              <option value="xlsx">国内影视取景地 Excel</option>
              <option value="xml">路线 XML</option>
            </select>
            <label
              className="b-drop"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                setFile(e.dataTransfer.files[0] || null);
              }}
            >
              <FileUp size={28} />
              {file?.name || '拖入文件，或点击选择'}
              <input
                type="file"
                accept={'.' + kind}
                aria-label="导入文件"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>
            <button
              className="btn btn-primary"
              disabled={!file || action.busy}
              onClick={() => void action.run(doImport)}
            >
              开始导入
            </button>
            {report && (
              <div className="b-event">
                <strong>
                  已导入 {report.success_count} 条，失败 {report.failed_count} 条
                </strong>
                {report.failed?.map((r: Row) => (
                  <p key={r.position}>
                    第 {r.position} 项 · {r.label} · {r.message}
                  </p>
                ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

export function RoutesPage() {
  const { user, openLogin } = useSession(),
    [params, setParams] = useSearchParams();
  const selected = Number(params.get('route')) || undefined;
  const [page, setPage] = useState(1),
    [keyword, setKeyword] = useState(''),
    [region, setRegion] = useState<number>(),
    [sort, setSort] = useState('created_at_desc'),
    [modal, setModal] = useState('');
  const data = useData<Page>('list_routes', {
    query: { page, page_size: size, keyword: keyword || undefined, region_id: region, sort },
  });
  return (
    <main className="page-wrap b-page">
      <Intro
        title="巡礼路线"
        subtitle="沿着电影与动画的镜头，规划一段实地旅程。"
        icon={<RouteIcon />}
      >
        <button className="btn" onClick={() => setModal('exchange')}>
          <Download size={16} />
          数据交换
        </button>
        <button
          className="btn btn-primary"
          onClick={() => {
            if (!user) return openLogin();
            if (user.role_name !== 'tourist') {
              notify('请切换游客账号投稿');
              return;
            }
            setModal('new');
          }}
        >
          <Plus size={16} />
          投稿路线
        </button>
      </Intro>
      <RouteNav />
      <div className="b-filter">
        <input
          aria-label="搜索巡礼路线"
          placeholder="搜索路线名称"
          value={keyword}
          onChange={(e) => {
            setPage(1);
            setKeyword(e.target.value);
          }}
        />
        <RegionSelect
          value={region}
          onChange={(v) => {
            setRegion(v);
            setPage(1);
          }}
        />
        <select
          aria-label="路线排序"
          value={sort}
          onChange={(e) => {
            setSort(e.target.value);
            setPage(1);
          }}
        >
          <option value="created_at_desc">最近发布</option>
          <option value="est_cost_asc">费用从低到高</option>
          <option value="total_distance_km_asc">里程从短到长</option>
        </select>
      </div>
      <div className="b-section-head">
        <h2>
          <MapPin />
          路线档案
        </h2>
        <span>{data.data?.total ?? '…'} 条路线</span>
      </div>
      <div className="b-card-grid">
        {data.data?.items.map((r) => (
          <RouteCard
            key={r.route_id}
            row={r}
            open={() => setParams({ route: String(r.route_id) })}
          />
        ))}
      </div>
      <ListEnd result={data} page={page} setPage={setPage} />
      {selected && <RouteDetails id={selected} close={() => setParams({})} />}{' '}
      {modal === 'new' && <SubmitRoute close={() => setModal('')} />}{' '}
      {modal === 'exchange' && (
        <Modal title="巡礼数据交换" onClose={() => setModal('')}>
          <Exchange />
        </Modal>
      )}
    </main>
  );
}
