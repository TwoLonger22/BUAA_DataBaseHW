import './business.css';
import { useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Route as RouteIcon, SlidersHorizontal } from 'lucide-react';
import { useData } from '../api/client';
import { Empty, Pager } from '../ui';

export type Row = Record<string, any>;
export type Page = { items: Row[]; total: number; page: number; page_size: number };
export const size = 12;
export const titles: Record<string, string> = {
  PENDING_AUDIT: '待审单',
  APPROVED_WAIT_DISPATCH: '待派单',
  DISPATCHED: '已派单',
  COMPLETED: '已完成',
  CANCELLED: '已取消',
  REJECTED: '已驳回',
  PENDING: '待审核',
  APPROVED: '已通过',
  ASSIGNED: '待开拍',
  SHOOTING: '拍摄中',
  DELIVERED: '待验收',
  ACCEPTED: '已验收',
  spots: '取景地',
  checkins: '实拍打卡',
  routes: '巡礼路线',
  photographers: '摄影师资质',
  ANIME: '动画',
  MOVIE: '电影',
  DRAMA: '电视剧',
};
export const orderStates = [
  'PENDING_AUDIT',
  'APPROVED_WAIT_DISPATCH',
  'DISPATCHED',
  'COMPLETED',
  'CANCELLED',
  'REJECTED',
];
export const taskStates = ['ASSIGNED', 'SHOOTING', 'DELIVERED', 'ACCEPTED', 'CANCELLED'];
export const fmt = (v: number | null | undefined, digits = 2) =>
  v == null ? '—' : new Intl.NumberFormat('zh-CN', { maximumFractionDigits: digits }).format(v);
export const timeText = (s: string | null | undefined) => (s ? s.slice(0, 16).replace('T', ' ') : '—');
export function useAction() {
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  async function run(fn: () => Promise<unknown>) {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    try {
      await fn();
    } catch {
      /* client displays the API error */
    } finally {
      running.current = false;
      setBusy(false);
    }
  }
  return { busy, run };
}
export function Status({ value }: { value: string }) {
  return <span className={'b-status state-' + value.toLowerCase()}>{titles[value] || value}</span>;
}
export function Intro({
  title,
  subtitle,
  icon,
  children,
}: {
  title: string;
  subtitle: string;
  icon?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="b-intro">
      <div>
        {icon && <div className="b-title-icon">{icon}</div>}
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div className="b-actions">{children}</div>
    </header>
  );
}
export function SectionTabs({
  tabs,
  active,
  onChange,
}: {
  tabs: [string, string][];
  active: string;
  onChange: (v: string) => void;
}) {
  return (
    <nav className="b-tabs" aria-label="切换面板">
      {tabs.map(([v, t]) => (
        <button
          key={v}
          type="button"
          data-active={active === v}
          aria-pressed={active === v}
          onClick={() => onChange(v)}
        >
          {t}
        </button>
      ))}
    </nav>
  );
}
export function ListEnd({
  result,
  page,
  setPage,
}: {
  result: { loading: boolean; error: any; data?: Page };
  page: number;
  setPage: (v: number) => void;
}) {
  if (result.loading && !result.data) return <div className="b-skeleton" aria-label="载入中" />;
  if (result.error) return <Empty>暂时无法读取数据，请稍后重试。</Empty>;
  if (!result.data?.items.length) return <Empty>当前条件下没有记录。</Empty>;
  return <Pager page={page} total={result.data.total} pageSize={size} onChange={setPage} />;
}
export function Picker({
  kind,
  value,
  onSelect,
  placeholder,
}: {
  kind: 'routes' | 'spots' | 'works';
  value?: number;
  onSelect: (item: Row) => void;
  placeholder?: string;
}) {
  const [query, setQuery] = useState('');
  const op = kind === 'routes' ? 'list_routes' : kind === 'spots' ? 'list_spots' : 'list_works';
  const result = useData<Page>(op, { query: { keyword: query || undefined, page_size: 30 } });
  const id = kind === 'routes' ? 'route_id' : kind === 'spots' ? 'spot_id' : 'work_id',
    name = kind === 'routes' ? 'route_name' : kind === 'spots' ? 'spot_name' : 'title';
  return (
    <div className="b-picker">
      <input
        aria-label={'检索' + (placeholder || '选项')}
        value={query}
        placeholder={'搜索' + (placeholder || '档案')}
        onChange={(e) => setQuery(e.target.value)}
      />
      <select
        aria-label={placeholder || '选择档案'}
        value={value && result.data?.items.some((r) => r[id] === value) ? value : ''}
        onChange={(e) => {
          const item = result.data?.items.find((r) => r[id] === +e.target.value);
          if (item) onSelect(item);
        }}
      >
        <option value="">选择{placeholder || '档案'}</option>
        {result.data?.items.map((r) => (
          <option key={r[id]} value={r[id]}>
            {r[name]}
          </option>
        ))}
      </select>
    </div>
  );
}
export function RouteNav({ compare = false }: { compare?: boolean }) {
  return (
    <div className="b-route-nav">
      <Link to="/routes" aria-current={compare ? undefined : 'page'}>
        <RouteIcon size={17} />
        路线档案
      </Link>
      <Link to="/compare" aria-current={compare ? 'page' : undefined}>
        <SlidersHorizontal size={17} />
        横向对比
      </Link>
    </div>
  );
}

export function RegionLevel({
  level,
  parent,
  change,
  value,
}: {
  level: number;
  parent?: number;
  value?: number;
  change: (r?: Row) => void;
}) {
  const data = useData<Row[]>(
    'region_options',
    { query: { parent_id: parent } },
    level === 0 || !!parent,
  );
  return (
    <select
      aria-label={['国家', '省级区域', '市级区域', '区县'][level]}
      value={value ?? ''}
      disabled={level > 0 && !parent}
      onChange={(e) => change(data.data?.find((r) => r.region_id === +e.target.value))}
    >
      <option value="">{['选择国家', '选择省级区域', '选择城市', '选择区县'][level]}</option>
      {data.data?.map((r) => (
        <option key={r.region_id} value={r.region_id}>
          {r.region_name}
        </option>
      ))}
    </select>
  );
}
