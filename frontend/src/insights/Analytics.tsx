import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  ChevronRight,
  Clapperboard,
  Download,
  FileText,
  Layers3,
  MapPin,
  Wallet,
} from 'lucide-react';
import { Chart, registerMap, palette } from '../charts';
import { download, useData, type Result } from '../api/client';
import geo from '../api/generated/east-asia.json';
import { Empty } from '../ui';

registerMap('east-asia', geo as unknown as Parameters<typeof registerMap>[1]);
export const num = (v: number) => v.toLocaleString('zh-CN', { maximumFractionDigits: 2 });
const money = (v: number) => '¥' + num(v);
const typeNames = { ANIME: '动画', MOVIE: '电影', DRAMA: '电视剧' };
export function Metric({
  label,
  value,
  icon,
  detail,
}: {
  label: string;
  value: string;
  icon: ReactNode;
  detail?: string;
}) {
  return (
    <article className="metric">
      <span className="metric-icon">{icon}</span>
      <span>{label}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </article>
  );
}
function Drill() {
  const [parent, setParent] = useState<number>();
  const { data, loading, error } = useData('region_drilldown', {
    query: { parent_region_id: parent },
  });
  const regions = useData('region_options', { query: { parent_id: parent } });
  const items = data?.items ?? [];
  const points = useData(
    'get_map_points',
    { query: { region_id: parent } },
    !!parent && items.some((v) => v.kind === 'spot'),
  );
  const [metric, setMetric] = useState<
    'total_revenue' | 'spot_count' | 'order_count' | 'checkin_count'
  >('total_revenue');
  const [spot, setSpot] = useState<number>();
  type Row = (typeof items)[number];
  const label = (r: Row) => (r.kind === 'region' ? r.region_name : r.spot_name);
  const choose = (r: Row | undefined) => {
    if (!r) return;
    if (r.kind === 'region') {
      setParent(r.region_id);
      setSpot(undefined);
    } else setSpot(r.spot_id);
  };
  const locations = items.flatMap((r, index) => {
    const coordinate =
      r.kind === 'region'
        ? regions.data?.find((v) => v.region_id === r.region_id)
        : points.data?.find((v) => v.spot_id === r.spot_id);
    if (!coordinate) return [];
    const lng = 'center_lng' in coordinate ? coordinate.center_lng : coordinate.lng,
      lat = 'center_lat' in coordinate ? coordinate.center_lat : coordinate.lat;
    return lng == null || lat == null
      ? []
      : [{ name: label(r), value: [lng, lat, r[metric]], row: index }];
  });
  let bounds: [[number, number], [number, number]] = [
    [75, 53],
    [150, 17],
  ];
  if (parent && locations.length) {
    const x = locations.map((p) => p.value[0]),
      y = locations.map((p) => p.value[1]);
    const l = Math.min(...x),
      r = Math.max(...x),
      b = Math.min(...y),
      t = Math.max(...y),
      dx = Math.max((r - l) * 0.16, 0.07),
      dy = Math.max((t - b) * 0.22, 0.06);
    bounds = [
      [l - dx, t + dy],
      [r + dx, b - dy],
    ];
  }
  const selected = items.find((r) => r.kind === 'spot' && r.spot_id === spot);
  const ranked = [...items].sort((a, b) => b[metric] - a[metric]).slice(0, 8);
  const metrics = {
    total_revenue: '预算营收',
    spot_count: '取景地数',
    order_count: '旅拍单量',
    checkin_count: '打卡热度',
  };
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>区域逐级钻取</h2>
          <p>按地标所在行政区汇总，点击区域进入下一级。</p>
        </div>
        <select
          aria-label="地图与排行指标"
          value={metric}
          onChange={(e) => setMetric(e.target.value as typeof metric)}
        >
          {Object.entries(metrics).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      <nav className="crumbs">
        <button
          onClick={() => {
            setParent(undefined);
            setSpot(undefined);
          }}
        >
          全部地区
        </button>
        {data?.breadcrumb.map((r) => (
          <span key={r.region_id}>
            <ChevronRight size={14} />
            <button
              onClick={() => {
                setParent(r.region_id);
                setSpot(undefined);
              }}
            >
              {r.region_name}
            </button>
          </span>
        ))}
      </nav>
      {error ? (
        <Empty>{error.message}</Empty>
      ) : loading ? (
        <div className="skeleton chart-placeholder" />
      ) : !items.length ? (
        <Empty>该行政区暂无地标和下级区域</Empty>
      ) : (
        <>
          <div className="drill-grid">
            <div className="geo-map">
              <Chart
                height={305}
                option={{
                  tooltip: {
                    trigger: 'item',
                    formatter: (p: any) =>
                      Array.isArray(p.value)
                        ? p.name + ' · ' + metrics[metric] + ' ' + num(p.value[2])
                        : p.name,
                  },
                  geo: {
                    map: 'east-asia',
                    boundingCoords: bounds,
                    roam: true,
                    layoutCenter: ['50%', '50%'],
                    layoutSize: '96%',
                    itemStyle: { areaColor: '#dce6e4', borderColor: '#a7bdb9' },
                    emphasis: { itemStyle: { areaColor: '#cadbd6' }, label: { show: false } },
                  },
                  series: [
                    {
                      type: 'scatter',
                      coordinateSystem: 'geo',
                      data: locations,
                      symbolSize: (v: number[]) => 12 + Math.min(17, Math.log10(1 + v[2]) * 2.6),
                      itemStyle: { color: '#29738a', borderColor: '#fff', borderWidth: 2 },
                      label: {
                        show: locations.length < 8,
                        position: 'top',
                        formatter: '{b}',
                        fontSize: 12,
                        color: '#223f49',
                      },
                    },
                  ],
                }}
                onClick={(e) =>
                  choose(
                    e.data?.row != null
                      ? items[e.data.row]
                      : !parent
                        ? items.find(
                            (r) =>
                              r.kind === 'region' &&
                              ((e.name === 'China' && r.region_name === '中华人民共和国') ||
                                (e.name === 'Japan' && r.region_name === '日本')),
                          )
                        : undefined,
                  )
                }
              />
              <small className="map-credit">行政区中心 / 地标坐标 · Natural Earth</small>
            </div>
            <Chart
              height={305}
              option={{
                grid: { left: 10, right: 32, bottom: 26, top: 14, containLabel: true },
                tooltip: { trigger: 'axis' },
                xAxis: {
                  type: 'value',
                  axisLabel: {
                    formatter: (v: number) => (v >= 10000 ? num(v / 10000) + '万' : String(v)),
                  },
                },
                yAxis: {
                  type: 'category',
                  inverse: true,
                  data: ranked.map(label),
                  axisLabel: { width: 102, overflow: 'truncate' },
                },
                series: [
                  {
                    type: 'bar',
                    barMaxWidth: 18,
                    itemStyle: { borderRadius: [0, 4, 4, 0] },
                    data: ranked.map((r) => r[metric]),
                  },
                ],
              }}
              onClick={(e) => choose(ranked[e.dataIndex])}
            />
          </div>
          <div className="table-scroll drill-table">
            <table>
              <thead>
                <tr>
                  <th>区域 / 地标</th>
                  <th>取景地</th>
                  <th>打卡热度</th>
                  <th>旅拍单量</th>
                  <th>预算营收</th>
                </tr>
              </thead>
              <tbody>
                {items.map((r) => (
                  <tr key={r.kind + ':' + (r.kind === 'region' ? r.region_id : r.spot_id)}>
                    <td>
                      {r.kind === 'region' ? (
                        <button className="table-link" onClick={() => choose(r)}>
                          {r.region_name}
                        </button>
                      ) : (
                        <Link to={'/spots/' + r.spot_id}>{r.spot_name}</Link>
                      )}
                    </td>
                    <td>{num(r.spot_count)}</td>
                    <td>{num(r.checkin_count)}</td>
                    <td>{num(r.order_count)}</td>
                    <td>{money(r.total_revenue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {selected?.kind === 'spot' && (
            <Link className="btn" to={'/spots/' + selected.spot_id}>
              查看 {selected.spot_name}
            </Link>
          )}
        </>
      )}
    </section>
  );
}
function Associations() {
  const [metric, setMetric] = useState<'revenue' | 'checkins'>('revenue'),
    [all, setAll] = useState(false);
  const { data, error } = useData('studio_city_associations', { query: { metric } });
  const unit = (v: number) => (metric === 'revenue' ? money(v) : num(v) + ' 次');
  if (!data)
    return error ? <Empty>{error.message}</Empty> : <div className="skeleton chart-placeholder" />;
  const sources = new Map(data.nodes.map((v) => [v.id, v.name]));
  const edges = new Map<string, number>();
  for (const r of data.ranking) {
    const ids = [
      'studio:' + (r.studio_id ?? 'unknown'),
      'work:' + (r.work_id ?? 'unknown'),
      'city:' + (r.region_id ?? 'unknown'),
    ];
    for (let i = 0; i < 2; i++) {
      const k = ids[i] + '|' + ids[i + 1];
      edges.set(
        k,
        (edges.get(k) ?? 0) + (metric === 'revenue' ? r.total_revenue : r.checkin_count),
      );
    }
  }
  const links = all
    ? data.links
    : Array.from(edges, ([k, value]) => ({
        source: k.split('|')[0],
        target: k.split('|')[1],
        value,
      }));
  const keys = new Set(links.flatMap((l) => [l.source, l.target]));
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>作品与城市的旅拍关联</h2>
          <p>制作公司 → 取景作品 → 拍摄城市。打卡按所选分镜归属，旅拍预算按作品分摊。</p>
        </div>
        <div className="actions">
          <select
            aria-label="关联统计指标"
            value={metric}
            onChange={(e) => setMetric(e.target.value as typeof metric)}
          >
            <option value="revenue">旅拍营收</option>
            <option value="checkins">过审打卡</option>
          </select>
          <select
            value={all ? 'all' : 'top'}
            aria-label="桑基图范围"
            onChange={(e) => setAll(e.target.value === 'all')}
          >
            <option value="top">前十组合</option>
            <option value="all">全部关联</option>
          </select>
        </div>
      </div>
      {links.length ? (
        <Chart
          height={all ? 510 : 340}
          option={{
            tooltip: {
              trigger: 'item',
              formatter: (p: any) =>
                p.data.source
                  ? sources.get(p.data.source) +
                    ' → ' +
                    sources.get(p.data.target) +
                    ' · ' +
                    unit(p.data.value)
                  : sources.get(p.name) || p.name,
              renderMode: 'richText',
            },
            series: [
              {
                type: 'sankey',
                left: 8,
                right: 110,
                top: 16,
                bottom: 12,
                data: [...keys].map((id) => ({ name: id })),
                links,
                nodeWidth: 10,
                nodeGap: 12,
                label: {
                  formatter: (p) => sources.get(p.name) ?? p.name,
                  width: 110,
                  overflow: 'truncate',
                },
                levels: [0, 1, 2].map((depth) => ({ depth, itemStyle: { color: palette[depth] } })),
                lineStyle: { color: 'gradient', opacity: 0.35 },
                emphasis: { focus: 'adjacency' },
              },
            ],
          }}
        />
      ) : (
        <Empty>当前指标暂无关联数据</Empty>
      )}
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>制作公司</th>
              <th>作品</th>
              <th>城市</th>
              <th>过审打卡</th>
              <th>归因单量</th>
              <th>预算营收</th>
            </tr>
          </thead>
          <tbody>
            {data.ranking.map((r, i) => (
              <tr key={i}>
                <td>{r.studio_name}</td>
                <td>{r.title}</td>
                <td>{r.region_name}</td>
                <td>{num(r.checkin_count)}</td>
                <td>{num(r.attributed_orders)}</td>
                <td>{money(r.total_revenue)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
export default function Analytics() {
  const { data, error } = useData('analytics_overview');
  const [start, setStart] = useState(''),
    [end, setEnd] = useState(''),
    [working, setWorking] = useState('');
  async function report(format: 'pdf' | 'docx') {
    setWorking(format);
    try {
      await download('export_analytics_report', {
        query: { format, start_date: start, end_date: end },
      });
    } catch {
    } finally {
      setWorking('');
    }
  }
  return (
    <div className="admin-page">
      <div className="page-title">
        <div>
          <h1>统计分析</h1>
          <p>查看巡礼热度、旅拍订单与城市间的作品关联。</p>
        </div>
      </div>
      <div className="report-bar">
        <div className="report-dates">
          <label>
            报告起日
            <input
              aria-label="报告起日"
              type="date"
              value={start}
              max={end || undefined}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label>
            止日
            <input
              aria-label="报告止日"
              type="date"
              value={end}
              min={start || undefined}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
        </div>
        <div className="actions">
          {(['pdf', 'docx'] as const).map((f) => (
            <button
              className={f === 'pdf' ? 'btn btn-primary' : 'btn'}
              key={f}
              disabled={!!working || !!(start && end && start > end)}
              onClick={() => report(f)}
            >
              {f === 'pdf' ? <Download size={16} /> : <FileText size={16} />}{' '}
              {working === f ? '生成中…' : f === 'pdf' ? '导出 PDF' : '导出 Word'}
            </button>
          ))}
        </div>
      </div>
      {error ? (
        <Empty>{error.message}</Empty>
      ) : !data ? (
        <div className="skeleton chart-placeholder" />
      ) : (
        <>
          <div className="metrics">
            <Metric label="收录作品" value={num(data.work_count)} icon={<Clapperboard />} />
            <Metric label="实地取景地" value={num(data.spot_count)} icon={<MapPin />} />
            <Metric
              label="旅拍订单"
              value={num(data.order_count)}
              icon={<Activity />}
              detail={'全站待审 ' + num(data.pending_count) + ' 项'}
            />
            <Metric label="预算营收" value={money(data.total_revenue)} icon={<Wallet />} />
          </div>
          <p className="basis">
            营收口径：已派单（DISPATCHED）与已完成（COMPLETED）订单的预算合计。
          </p>
          <section className="panel">
            <div className="panel-head">
              <h2>旅拍订单与营收趋势</h2>
              <span>近 12 个月 · 按拍摄时间</span>
            </div>
            <Chart
              option={{
                tooltip: { trigger: 'axis' },
                legend: { top: 0, right: 8 },
                grid: { left: 12, right: 16, top: 50, bottom: 10, containLabel: true },
                xAxis: { type: 'category', data: data.monthly_trend.map((r) => r.month) },
                yAxis: [
                  { type: 'value', name: '订单 / 笔' },
                  { type: 'value', name: '营收 / 万元', splitLine: { show: false } },
                ],
                series: [
                  {
                    name: '旅拍订单',
                    type: 'bar',
                    barMaxWidth: 32,
                    itemStyle: { borderRadius: [4, 4, 0, 0] },
                    data: data.monthly_trend.map((r) => r.order_count),
                  },
                  {
                    name: '预算营收',
                    type: 'line',
                    smooth: true,
                    yAxisIndex: 1,
                    data: data.monthly_trend.map((r) => +(r.total_revenue / 10000).toFixed(2)),
                  },
                ],
              }}
            />
          </section>
          <div className="insight-pair">
            <section className="panel">
              <h2>作品类型</h2>
              <Chart
                height={250}
                option={{
                  tooltip: { trigger: 'item' },
                  legend: { bottom: 0 },
                  series: [
                    {
                      type: 'pie',
                      radius: ['44%', '69%'],
                      center: ['50%', '46%'],
                      data: data.work_type_distribution.map((r) => ({
                        name: typeNames[r.work_type],
                        value: r.work_count,
                      })),
                    },
                  ],
                }}
              />
            </section>
            <section className="panel">
              <h2>订单预算区间</h2>
              <Chart
                height={250}
                option={{
                  tooltip: { trigger: 'axis' },
                  grid: { top: 24, bottom: 16, left: 8, right: 8, containLabel: true },
                  xAxis: {
                    type: 'category',
                    data: data.price_distribution.map((r) => r.price_band),
                  },
                  yAxis: { type: 'value' },
                  series: [
                    {
                      type: 'bar',
                      barMaxWidth: 35,
                      itemStyle: { color: palette[2] },
                      data: data.price_distribution.map((r) => r.order_count),
                    },
                  ],
                }}
              />
            </section>
          </div>
        </>
      )}
      <Drill />
      <Associations />
    </div>
  );
}
