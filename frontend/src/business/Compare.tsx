import type { EChartsOption } from 'echarts';
import { useState } from 'react';
import { ChartNoAxesCombined, Check, Plus, X } from 'lucide-react';
import { call, notify, useData } from '../api/client';
import { Chart } from '../charts';
import { Empty } from '../ui';
import {
  Intro,
  RegionLevel,
  RouteNav,
  SectionTabs,
  fmt,
  useAction,
  type Page,
  type Row,
} from './shared';

const metrics = {
  routes: [
    ['total_distance_km', '总里程', 'km'],
    ['spot_count', '取景地', '处'],
    ['est_cost', '预估费用', '元'],
    ['avg_checkin_count', '站均打卡', '次'],
    ['local_avg_budget', '当地旅拍均价', '元'],
    ['positive_rating_rate', '旅拍好评率', '%'],
  ],
  regions: [
    ['spot_density', '取景地密度', '处/末级区'],
    ['spot_count', '取景地', '处'],
    ['checkin_count', '打卡热度', '次'],
    ['order_count', '旅拍订单', '笔'],
    ['avg_budget', '旅拍均价', '元'],
    ['positive_rating_rate', '旅拍好评率', '%'],
  ],
};
export function ComparePage() {
  const [mode, setMode] = useState<'routes' | 'regions'>('routes'),
    [picked, setPicked] = useState<Row[]>([]),
    [path, setPath] = useState<Row[]>([]),
    [search, setSearch] = useState(''),
    [result, setResult] = useState<Row[]>();
  const list = useData<Page>(
    'list_routes',
    { query: { keyword: search || undefined, page_size: 100 } },
    mode === 'routes',
  );
  const action = useAction();
  const id = mode === 'routes' ? 'route_id' : 'region_id',
    name = mode === 'routes' ? 'route_name' : 'region_name';
  function toggle(row: Row) {
    setResult(undefined);
    if (picked.some((v) => v[id] === row[id])) setPicked(picked.filter((v) => v[id] !== row[id]));
    else if (picked.length < 3) setPicked([...picked, row]);
    else notify('最多可选择 3 项');
  }
  const axes = metrics[mode].filter(([key]) => result?.every((row) => row[key] != null)),
    hasChart = axes.length >= 3;
  const chartOption: EChartsOption | undefined = result && {
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, type: 'scroll' },
    radar: {
      radius: '58%',
      indicator: axes.map(([key, label, unit]) => ({
        name: label + '\n(' + unit + ')',
        max:
          key === 'positive_rating_rate'
            ? 100
            : Math.max(1, ...result.map((v) => Number(v[key]))) * 1.12,
      })),
      splitArea: { areaStyle: { color: ['#f3f7f8', '#fff'] } },
    },
    series: [
      {
        type: 'radar',
        areaStyle: { opacity: 0.12 },
        data: result.map((r) => ({ name: r[name], value: axes.map(([key]) => r[key]) })),
      },
    ],
  };
  return (
    <main className="page-wrap b-page">
      <Intro
        title="横向对比"
        subtitle="同时选择两到三个目的地或路线，比较行程成本、巡礼热度与当地旅拍行情。"
        icon={<ChartNoAxesCombined />}
      />
      <RouteNav compare />
      <div className="b-compare">
        <section className="b-box">
          <h2>选择对比对象</h2>
          <SectionTabs
            tabs={[
              ['routes', '巡礼路线'],
              ['regions', '城市与区域'],
            ]}
            active={mode}
            onChange={(v) => {
              setMode(v as typeof mode);
              setResult(undefined);
              setPicked([]);
            }}
          />
          {mode === 'routes' ? (
            <>
              <input
                className="b-full"
                aria-label="筛选路线"
                placeholder="输入路线名称"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <div className="b-choose-list">
                {list.data?.items.map((r) => (
                  <label key={r.route_id}>
                    <input
                      type="checkbox"
                      checked={picked.some((v) => v.route_id === r.route_id)}
                      onChange={() => toggle(r)}
                    />
                    <span>{r.route_name}</span>
                    <small>{fmt(r.total_distance_km)} km</small>
                  </label>
                ))}
              </div>
            </>
          ) : (
            <div className="b-form">
              {[0, 1, 2, 3].map((level) => (
                <RegionLevel
                  key={level}
                  level={level}
                  parent={path[level - 1]?.region_id}
                  value={path[level]?.region_id}
                  change={(r) => setPath(r ? [...path.slice(0, level), r] : path.slice(0, level))}
                />
              ))}
              <button
                className="btn"
                disabled={!path.length}
                onClick={() => toggle(path[path.length - 1])}
              >
                <Plus size={15} />
                切换选中区域
              </button>
            </div>
          )}
          <div className="b-chips">
            {picked.map((r) => (
              <button key={r[id]} onClick={() => toggle(r)}>
                {r[name]}
                <X size={13} />
              </button>
            ))}
          </div>
          <button
            className="btn btn-primary b-full"
            disabled={picked.length < 2 || action.busy}
            onClick={() =>
              void action.run(async () => {
                const ids = picked.map((v) => v[id]);
                const rows =
                  mode === 'routes'
                    ? await call('compare_routes', { body: { route_ids: ids } })
                    : await call('compare_regions', { body: { region_ids: ids } });
                setResult(rows);
              })
            }
          >
            <Check size={16} />
            开始对比 · {picked.length}/3
          </button>
        </section>
        <section className="b-box">
          <h2>指标对比</h2>
          {result && <p className="b-metric-note">好评率为已验收评分中 4–5 星的占比。</p>}
          {!result ? (
            <Empty>选择 2–3 项后开始对比</Empty>
          ) : (
            <>
              {chartOption && hasChart && <Chart option={chartOption} height={350} />}
              <div className="table-scroll">
                <table className="b-table">
                  <thead>
                    <tr>
                      <th>指标</th>
                      {result.map((row) => (
                        <th key={row[id]}>{row[name]}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {metrics[mode].map(([key, label, unit]) => (
                      <tr key={key}>
                        <th>
                          {label}
                          <small>{unit}</small>
                        </th>
                        {result.map((r) => (
                          <td key={r[id]}>{r[key] == null ? '暂无样本' : fmt(r[key])}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
