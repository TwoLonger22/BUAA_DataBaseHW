import { useState, type FormEvent } from 'react';
import { Activity, Eye, Filter, ShieldAlert, ShieldCheck, Users } from 'lucide-react';
import { Chart, palette } from '../charts';
import { useData, type Result } from '../api/client';
import { Empty, Modal, Pager } from '../ui';
import { roles } from '../session';

type Entry = Result<'audit_log_search'>['items'][number];
type Filters = {
  user_id: string;
  action_type: string;
  target_table: string;
  start_time: string;
  end_time: string;
  only_anomaly: boolean;
};
const clean: Filters = {
  user_id: '',
  action_type: '',
  target_table: '',
  start_time: '',
  end_time: '',
  only_anomaly: false,
};
const ops = {
  LOGIN: '登录',
  QUERY: '查询',
  INSERT: '新增',
  UPDATE: '更新',
  DELETE: '删除',
  EXPORT: '导出',
};
const views = {
  tourist: '公开摄影师视图 · 隐藏证件与联系方式',
  photographer: '摄影师任务视图 · 仅本人任务',
  admin: '运营权限 · 审核、派单及档案维护',
  auditor: '审计汇总视图 · 只读统计与日志',
};
const clock = (s: string) => (s ? s.slice(0, 19).replace('T', ' ') : '—');
function Diff({ row, close }: { row: Entry; close: () => void }) {
  const before = row.old_data_json ?? {},
    after = row.new_data_json ?? {};
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])];
  return (
    <Modal title={'审计快照 #' + row.log_id} onClose={close}>
      <div className="drawer-diff">
        <p>
          <span className="badge">{row.action_type}</span> {row.target_table} · 记录 #
          {row.record_id ?? '—'} · {clock(row.created_at)}
        </p>
        <div className="diff-grid">
          {(
            [
              ['修改前', before],
              ['修改后', after],
            ] as const
          ).map(([label, data], i) => (
            <section key={label}>
              <h3>{label}</h3>
              {keys.map((k) => {
                const exists = Object.prototype.hasOwnProperty.call(data, k),
                  changed = JSON.stringify(before[k]) !== JSON.stringify(after[k]);
                return (
                  <div
                    key={k}
                    className={
                      'diff-line ' + (changed && exists ? (i ? 'diff-add' : 'diff-del') : '')
                    }
                  >
                    <b>{k}</b>
                    <code>{exists ? JSON.stringify(data[k], null, 2) : '—'}</code>
                  </div>
                );
              })}
              {!keys.length && <span>空快照</span>}
            </section>
          ))}
        </div>
      </div>
    </Modal>
  );
}
export default function Audit() {
  const staff = useData('audit_role_directory'),
    [draft, setDraft] = useState<Filters>(clean),
    [applied, setApplied] = useState<Filters>(clean),
    [page, setPage] = useState(1),
    [detail, setDetail] = useState<Entry>();
  const times = {
    start_time: applied.start_time ? applied.start_time + ':00+08:00' : undefined,
    end_time: applied.end_time ? applied.end_time + ':00+08:00' : undefined,
  };
  const stats = useData('audit_log_statistics', { query: times });
  const logs = useData('audit_log_search', {
    query: { ...applied, ...times, page, page_size: 15 },
  });
  const set = (key: keyof Filters, val: string | boolean) =>
    setDraft((p) => ({ ...p, [key]: val }));
  const search = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    setApplied({ ...draft });
  };
  const anomaly = () => {
    const n = { ...clean, only_anomaly: true };
    setPage(1);
    setDraft(n);
    setApplied(n);
    requestAnimationFrame(() =>
      document
        .getElementById('audit-log-table')
        ?.scrollIntoView({ block: 'start', behavior: 'smooth' }),
    );
  };
  const s = stats.data;
  return (
    <div className="admin-page">
      <div className="page-title">
        <div>
          <h1>安全审计</h1>
          <p>追踪访问记录、审核操作与数据变更。</p>
        </div>
        <span className="badge">
          <ShieldCheck size={15} /> 只读审计
        </span>
      </div>
      <div className="audit-top">
        <button className="anomaly-card" onClick={anomaly}>
          <ShieldAlert size={28} />
          <div>
            <strong>凌晨高危删改</strong>
            <small>02:00–04:59 · UPDATE / DELETE</small>
          </div>
          <b>{s?.anomaly_count.toLocaleString() ?? '…'}</b>
          <span>查看告警</span>
        </button>
        <div className="audit-total">
          <Activity size={23} />
          <div>
            <small>当前时段操作总数</small>
            <b>
              {s
                ? s.action_distribution.reduce((n, r) => n + r.log_count, 0).toLocaleString()
                : '…'}
            </b>
          </div>
        </div>
      </div>
      {s && (
        <>
          <div className="insight-pair">
            <section className="panel">
              <h2>操作类型分布</h2>
              <Chart
                height={250}
                option={{
                  tooltip: { trigger: 'item' },
                  legend: { bottom: 0 },
                  series: [
                    {
                      type: 'pie',
                      radius: ['40%', '67%'],
                      center: ['50%', '43%'],
                      data: s.action_distribution.map((v) => ({
                        name: ops[v.action_type],
                        value: v.log_count,
                      })),
                    },
                  ],
                }}
              />
            </section>
            <section className="panel">
              <h2>高频操作用户 Top 10</h2>
              <Chart
                height={250}
                option={{
                  grid: { left: 8, right: 8, top: 10, bottom: 8, containLabel: true },
                  tooltip: { trigger: 'axis' },
                  yAxis: {
                    type: 'category',
                    inverse: true,
                    data: s.top_users.map((v) => '#' + v.user_id),
                  },
                  xAxis: { type: 'value' },
                  series: [
                    {
                      type: 'bar',
                      barMaxWidth: 12,
                      itemStyle: { color: palette[2] },
                      data: s.top_users.map((v) => v.log_count),
                    },
                  ],
                }}
              />
            </section>
          </div>
          <section className="panel">
            <div className="panel-head">
              <h2>24 小时操作热度</h2>
              <span>北京时间 · 按小时汇总</span>
            </div>
            <Chart
              height={140}
              option={{
                tooltip: {
                  position: 'top',
                  formatter: (p: any) =>
                    String(p.value[0]).padStart(2, '0') + ':00 · ' + p.value[2] + ' 次',
                },
                grid: { left: 16, right: 16, top: 12, bottom: 65 },
                xAxis: {
                  type: 'category',
                  data: Array.from({ length: 24 }, (_, i) => String(i).padStart(2, '0')),
                  axisLabel: { interval: 'auto' },
                },
                yAxis: { type: 'category', data: ['操作次数'], show: false },
                visualMap: {
                  min: 0,
                  max: Math.max(1, ...s.hourly_activity.map((v) => v.log_count)),
                  orient: 'horizontal',
                  bottom: 0,
                  left: 'center',
                  inRange: { color: ['#eef3f3', '#a9cdc6', '#176278'] },
                  text: ['高', '低'],
                },
                series: [
                  {
                    type: 'heatmap',
                    data: s.hourly_activity.map((h) => [h.hour, 0, h.log_count]),
                    itemStyle: { borderWidth: 2, borderColor: '#fff' },
                  },
                ],
              }}
            />
          </section>
        </>
      )}
      <section className="panel" id="audit-log-table">
        <div className="panel-head">
          <div>
            <h2>审计日志</h2>
            <p>查看操作人的身份、时间与变更前后快照。</p>
          </div>
          <span className="badge">{logs.data?.total.toLocaleString() ?? '…'} 条</span>
        </div>
        <form onSubmit={search} className="audit-filter">
          <label>
            用户编号
            <input
              type="number"
              min="1"
              value={draft.user_id}
              placeholder="全部用户"
              onChange={(e) => set('user_id', e.target.value)}
            />
          </label>
          <label>
            操作类型
            <select value={draft.action_type} onChange={(e) => set('action_type', e.target.value)}>
              <option value="">全部操作</option>
              {Object.entries(ops).map(([k, v]) => (
                <option value={k} key={k}>
                  {v} / {k}
                </option>
              ))}
            </select>
          </label>
          <label>
            目标表
            <input
              value={draft.target_table}
              placeholder="如 photo_orders"
              onChange={(e) => set('target_table', e.target.value)}
            />
          </label>
          <label>
            开始时间
            <input
              type="datetime-local"
              value={draft.start_time}
              onChange={(e) => set('start_time', e.target.value)}
            />
          </label>
          <label>
            结束时间
            <input
              type="datetime-local"
              value={draft.end_time}
              min={draft.start_time || undefined}
              onChange={(e) => set('end_time', e.target.value)}
            />
          </label>
          <label className="check-label">
            <input
              type="checkbox"
              checked={draft.only_anomaly}
              onChange={(e) => set('only_anomaly', e.target.checked)}
            />
            仅看异常
          </label>
          <div className="actions">
            <button className="btn btn-primary">
              <Filter size={15} />
              筛选日志
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setPage(1);
                setDraft(clean);
                setApplied(clean);
              }}
            >
              重置
            </button>
          </div>
        </form>
        {logs.loading ? (
          <div className="skeleton chart-placeholder" />
        ) : logs.error ? (
          <Empty>{logs.error.message}</Empty>
        ) : (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>用户</th>
                    <th>操作</th>
                    <th>目标表</th>
                    <th>记录 ID</th>
                    <th>来源 IP</th>
                    <th>快照</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.data?.items.map((r) => (
                    <tr key={r.log_id} data-log-id={r.log_id}>
                      <td>{clock(r.created_at)}</td>
                      <td>{r.user_id == null ? '匿名' : '#' + r.user_id}</td>
                      <td>
                        <span className="badge">{r.action_type}</span>
                      </td>
                      <td>{r.target_table}</td>
                      <td>{r.record_id ?? '—'}</td>
                      <td>{r.client_ip ?? '—'}</td>
                      <td>
                        <button className="table-link" onClick={() => setDetail(r)}>
                          <Eye size={15} /> 查看变更
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!logs.data?.items.length && <Empty>没有符合条件的日志</Empty>}
            <Pager page={page} total={logs.data?.total ?? 0} pageSize={15} onChange={setPage} />
          </>
        )}
      </section>
      <section className="panel">
        <div className="panel-head">
          <h2>角色与外模式权限</h2>
          <Users size={20} />
        </div>
        <div className="role-grid">
          {staff.data?.map((r) => (
            <div key={r.role_id}>
              <strong>{roles[r.role_name]}</strong>
              <p>{r.permissions_desc}</p>
              <small>{views[r.role_name]}</small>
            </div>
          ))}
        </div>
      </section>
      {detail && <Diff row={detail} close={() => setDetail(undefined)} />}
    </div>
  );
}
