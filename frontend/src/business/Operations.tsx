import { useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  BadgeCheck,
  Loader2,
  Pencil,
  Plus,
  Radio,
  Send,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react';
import { ApiError, call, notify, useData } from '../api/client';
import { Empty, Modal, Photo } from '../ui';
import { Exchange } from './Routes';
import {
  Intro,
  ListEnd,
  SectionTabs,
  Status,
  fmt,
  size,
  timeText,
  useAction,
  orderStates,
  titles,
  type Row,
  type Page,
} from './shared';

function Decision({
  order,
  item,
  close,
  done,
}: {
  order?: Row;
  item?: Row;
  close: () => void;
  done: (approved: boolean) => void;
}) {
  const [decision, setDecision] = useState('APPROVED'),
    [reason, setReason] = useState('');
  const action = useAction();
  async function save() {
    const body = { decision, reason: reason.trim() || undefined };
    if (order) await call('audit_booking', { path: { order_id: order.order_id }, body });
    else if (item)
      await call('resolve_review', {
        path: { entity_type: item.entity_type, entity_id: item.entity_id },
        body,
      });
    done(decision === 'APPROVED');
    close();
    notify(decision === 'APPROVED' ? '审核已通过' : '已驳回并记录原因');
  }
  const d = item?.detail;
  return (
    <Modal title={order ? '审核旅拍预约' : '审核' + titles[item!.entity_type]} onClose={close}>
      <div className="b-form">
        {order ? (
          <div className="b-event">
            <b>
              #{order.order_id} · {order.spot_name}
            </b>
            <p>
              {timeText(order.shoot_start_time)} 至 {timeText(order.shoot_end_time)} · ¥{' '}
              {fmt(order.budget)}
            </p>
            <p>{order.requirements || '暂无附加要求'}</p>
          </div>
        ) : (
          d && (
            <div className="b-evidence">
              <h3>{d.route_name || d.spot_name || d.real_name}</h3>
              {item?.entity_type === 'checkins' && (
                <>
                  <div className="b-pair">
                    <figure>
                      {d.anime_frame_url && <Photo src={d.anime_frame_url} alt="原画" />}
                      <figcaption>{d.anime_frame_url ? '原画' : '该机位尚未收录原画'}</figcaption>
                    </figure>
                    <figure>
                      {d.real_photo_url && <Photo src={d.real_photo_url} alt="实拍" />}
                      <figcaption>{d.real_photo_url ? '实拍' : '此次打卡未附照片'}</figcaption>
                    </figure>
                  </div>
                  <p>
                    {d.shoot_date} · {d.comment || '无附言'}
                  </p>
                </>
              )}
              {item?.entity_type === 'routes' && (
                <>
                  <p>{d.description}</p>
                  <p>{d.stops.map((s: Row) => s.spot_name).join(' → ')}</p>
                  <div className="b-facts">
                    预计 {fmt(d.est_days)} 天 · ¥ {fmt(d.est_cost)}
                  </div>
                </>
              )}
              {item?.entity_type === 'spots' && (
                <>
                  <p>{d.address || '未登记地址'}</p>
                  <p>
                    经纬度 {d.lng ?? '待补'} / {d.lat ?? '待补'} · 地区 #{d.region_id}
                  </p>
                </>
              )}
              {item?.entity_type === 'photographers' && (
                <>
                  <p>证件号 {d.id_card_no ?? '未提供'}</p>
                  <p>
                    {d.style_tags} · 常驻区 #{d.base_region_id} · 报价 ¥ {fmt(d.base_price)}
                  </p>
                  {d.portfolio_url && (
                    <a href={d.portfolio_url} target="_blank" rel="noreferrer">
                      查看作品集
                    </a>
                  )}
                </>
              )}
            </div>
          )
        )}
        <label>
          审核结论
          <select value={decision} onChange={(e) => setDecision(e.target.value)}>
            <option value="APPROVED">通过</option>
            <option value="REJECTED">驳回</option>
          </select>
        </label>
        <label>
          审核意见{decision === 'REJECTED' ? '（必填）' : '（选填）'}
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        <button
          disabled={action.busy || (decision === 'REJECTED' && !reason.trim())}
          className="btn btn-primary"
          onClick={() => void action.run(save)}
        >
          提交审核结果
        </button>
      </div>
    </Modal>
  );
}
function Queue() {
  const [filter, setFilter] = useState(''),
    [page, setPage] = useState(1),
    [selected, setSelected] = useState<Row>();
  const result = useData<Page>('admin_review_queue', {
    query: { entity_type: filter || undefined, page, page_size: size },
  });
  return (
    <section className="b-box">
      <div className="b-section-head">
        <h2>待审内容</h2>
        <span>共 {result.data?.total ?? '…'} 项</span>
      </div>
      <div className="b-chips">
        {['', 'spots', 'checkins', 'routes', 'photographers'].map((t) => (
          <button
            key={t}
            aria-pressed={filter === t}
            onClick={() => {
              setFilter(t);
              setPage(1);
            }}
          >
            {titles[t] || '全部内容'}
          </button>
        ))}
      </div>
      <div className="table-scroll">
        <table className="b-table">
          <thead>
            <tr>
              <th>内容 / 档案</th>
              <th>类别</th>
              <th>提交时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {result.data?.items.map((i) => (
              <tr key={i.entity_type + i.entity_id}>
                <td>
                  <b>
                    {i.detail?.spot_name ||
                      i.detail?.route_name ||
                      i.detail?.real_name ||
                      '#' + i.entity_id}
                  </b>
                  <small>#{i.entity_id}</small>
                </td>
                <td>{titles[i.entity_type]}</td>
                <td>{timeText(i.created_at)}</td>
                <td>
                  <button className="btn" onClick={() => setSelected(i)}>
                    查看并审核
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ListEnd result={result} page={page} setPage={setPage} />
      {selected && (
        <Decision item={selected} close={() => setSelected(undefined)} done={result.reload} />
      )}
    </section>
  );
}
function Candidates({ order, close, done }: { order: Row; close: () => void; done: () => void }) {
  const [withConflict, setWithConflict] = useState(false),
    [page, setPage] = useState(1),
    [err, setErr] = useState('');
  const action = useAction();
  const result = useData<Page>('dispatch_candidates', {
    path: { order_id: order.order_id },
    query: { include_conflicted: withConflict, page, page_size: size },
  });
  async function assign(pid: number) {
    setErr('');
    try {
      await call('dispatch_booking', {
        path: { order_id: order.order_id },
        body: { photographer_id: pid },
      });
      done();
      close();
      notify('订单已成功派单');
    } catch (e) {
      if (e instanceof ApiError) {
        setErr(String(e.code) + ' · ' + e.message);
        result.reload();
      }
      throw e;
    }
  }
  return (
    <Modal title="指派摄影师" onClose={close}>
      <div className="b-dispatch">
        <div className="b-event">
          <strong>
            #{order.order_id} · {order.spot_name}
          </strong>
          <p>
            预约时段　{timeText(order.shoot_start_time)} 至 {timeText(order.shoot_end_time)}
          </p>
        </div>
        <label className="b-switch">
          <input
            type="checkbox"
            checked={withConflict}
            onChange={(e) => {
              setWithConflict(e.target.checked);
              setPage(1);
            }}
          />
          <span>
            显示档期冲突摄影师<small>可选择冲突候选以验证数据库回滚</small>
          </span>
        </label>
        {err && (
          <div className="b-error" role="alert">
            <AlertTriangle size={18} />
            {err}
          </div>
        )}{' '}
        {result.data?.items.map((p) => (
          <article
            key={p.photographer_id}
            data-photographer-id={p.photographer_id}
            data-conflicted={p.is_conflicted}
            className="b-candidate"
          >
            <div>
              <b>{p.nickname}</b>
              <small>
                评分 {fmt(p.rating_avg)} · ¥ {fmt(p.base_price)} 起
              </small>
              <span
                className={'b-status ' + (p.is_conflicted ? 'state-rejected' : 'state-approved')}
              >
                {p.is_conflicted ? '与本单预约时段重叠' : '档期可用'}
              </span>
              {p.conflict_windows?.map((w: Row, i: number) => (
                <small className="b-window" key={i}>
                  已约 {timeText(w.shoot_start_time)} 至 {timeText(w.shoot_end_time)}
                </small>
              ))}
            </div>
            <button
              disabled={action.busy}
              className={'btn ' + (p.is_conflicted ? 'b-danger' : 'btn-primary')}
              onClick={() => void action.run(() => assign(p.photographer_id))}
            >
              确认指派
            </button>
          </article>
        ))}
        <ListEnd result={result} page={page} setPage={setPage} />
      </div>
    </Modal>
  );
}
function Orders() {
  const [params, setParams] = useSearchParams(),
    filter = params.get('status') || '',
    page = Math.max(1, Number(params.get('page')) || 1);
  const setQuery = (status: string, n: number) =>
    setParams({ tab: 'orders', ...(status ? { status } : {}), page: String(n) });
  const [decision, setDecision] = useState<Row>(),
    [dispatch, setDispatch] = useState<Row>();
  const orders = useData<Page>('review_bookings', {
    query: { order_status: filter || undefined, page, page_size: size },
  });
  return (
    <section className="b-box">
      <div className="b-section-head">
        <div>
          <h2>旅拍调度</h2>
          <p>待审核与待派单预约优先显示。</p>
        </div>
        <select
          value={filter}
          aria-label="筛选订单状态"
          onChange={(e) => setQuery(e.target.value, 1)}
        >
          <option value="">全部订单状态</option>
          {orderStates.map((s) => (
            <option key={s} value={s}>
              {titles[s]}
            </option>
          ))}
        </select>
      </div>
      <div className="table-scroll">
        <table className="b-table">
          <thead>
            <tr>
              <th>取景地 / 单号</th>
              <th>预约时段</th>
              <th>预算</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {orders.data?.items.map((o) => (
              <tr key={o.order_id} data-order-id={o.order_id}>
                <td>
                  <b>{o.spot_name}</b>
                  <small>#{o.order_id}</small>
                </td>
                <td>
                  {timeText(o.shoot_start_time)}
                  <small>至 {timeText(o.shoot_end_time)}</small>
                </td>
                <td>¥ {fmt(o.budget)}</td>
                <td>
                  <Status value={o.order_status} />
                </td>
                <td>
                  {o.order_status === 'PENDING_AUDIT' ? (
                    <button className="btn" onClick={() => setDecision(o)}>
                      审核订单
                    </button>
                  ) : o.order_status === 'APPROVED_WAIT_DISPATCH' ? (
                    <button className="btn btn-primary" onClick={() => setDispatch(o)}>
                      <Send size={14} />
                      指派摄影师
                    </button>
                  ) : (
                    <span>{o.task ? titles[o.task.task_status] : '—'}</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ListEnd result={orders} page={page} setPage={(n) => setQuery(filter, n)} />
      {decision && (
        <Decision
          order={decision}
          close={() => setDecision(undefined)}
          done={(approved) => {
            orders.reload();
            if (approved) setDispatch(decision);
          }}
        />
      )}{' '}
      {dispatch && (
        <Candidates order={dispatch} close={() => setDispatch(undefined)} done={orders.reload} />
      )}
    </section>
  );
}
function Crawl() {
  const [sid, setSid] = useState(''),
    [images, setImages] = useState(true),
    [summary, setSummary] = useState<Row>();
  const action = useAction();
  return (
    <section className="b-box">
      <div className="b-section-head">
        <div>
          <h2>
            <Radio size={21} />
            在线采集
          </h2>
          <p>同步 Bangumi 作品资料与 Anitabi 动画取景场景，新地标进入待审队列。</p>
        </div>
      </div>
      <form
        className="b-form b-narrow"
        onSubmit={(e) => {
          e.preventDefault();
          setSummary(undefined);
          void action.run(async () =>
            setSummary(
              await call('crawl_bangumi_subject', {
                body: { subject_id: Number(sid), download_images: images },
              }),
            ),
          );
        }}
      >
        <label>
          Bangumi 条目编号
          <input
            type="number"
            min="1"
            required
            value={sid}
            onChange={(e) => setSid(e.target.value)}
          />
        </label>
        <div className="b-chips">
          {[
            ['1608', '灌篮高手'],
            ['362577', '铃芽之旅'],
            ['328609', '孤独摇滚！'],
          ].map(([n, t]) => (
            <button type="button" key={n} onClick={() => setSid(n)}>
              {t}
            </button>
          ))}
        </div>
        <label className="b-check">
          <input type="checkbox" checked={images} onChange={(e) => setImages(e.target.checked)} />
          下载图片到本地
        </label>
        <button className="btn btn-primary" disabled={action.busy}>
          {action.busy ? (
            <>
              <Loader2 className="b-spin" size={16} />
              正在向公开数据源请求
            </>
          ) : (
            <>开始采集</>
          )}
        </button>
      </form>
      {summary && (
        <div className="b-event">
          <h3>
            <BadgeCheck size={18} />
            {summary.title}
          </h3>
          <p>
            新增 {summary.new_spot_count} 个地标 · 新增 {summary.new_scene_count} 个分镜 · 耗时{' '}
            {fmt(summary.elapsed_ms / 1000)} 秒
          </p>
          <Link to={'/works/' + summary.work_id}>查看作品档案</Link>
        </div>
      )}
    </section>
  );
}

const workFields = [
  ['title', '作品名称'],
  ['original_title', '原名'],
  ['director', '导演'],
  ['release_date', '上映日期'],
  ['studio_id', '制作公司 ID'],
  ['external_bgm_id', 'Bangumi 条目 ID'],
  ['cover_url', '封面路径'],
  ['trailer_video_url', '预告片路径'],
  ['ost_audio_url', 'OST 路径'],
  ['synopsis', '简介'],
];
const spotFields = [
  ['spot_name', '地标名称'],
  ['region_id', '行政区 ID'],
  ['address', '地址'],
  ['lng', '经度'],
  ['lat', '纬度'],
  ['open_hours', '开放时间'],
  ['cover_img_url', '地标资料图路径'],
];
function Editor({
  kind,
  id,
  close,
  done,
}: {
  kind: string;
  id?: number;
  close: () => void;
  done: () => void;
}) {
  const work = kind === 'works';
  const dataWork = useData<Row>('get_work', { path: { work_id: id ?? 0 } }, work && !!id),
    dataSpot = useData<Row>('get_spot', { path: { spot_id: id ?? 0 } }, !work && !!id);
  const data = work ? dataWork : dataSpot,
    action = useAction();
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget),
      body: Row = {};
    for (const [key] of work ? workFields : spotFields) {
      const value = String(fd.get(key) || '').trim();
      body[key] = value
        ? ['studio_id', 'external_bgm_id', 'region_id', 'lng', 'lat'].includes(key)
          ? Number(value)
          : value
        : null;
    }
    if (work) body.work_type = fd.get('work_type');
    void action.run(async () => {
      if (work && id) await call('admin_replace_work', { path: { work_id: id }, body });
      else if (work) await call('admin_create_work', { body });
      else if (id) await call('admin_replace_spot', { path: { spot_id: id }, body });
      done();
      close();
      notify('档案已保存');
    });
  }
  return (
    <Modal title={(id ? '编辑' : '新增') + (work ? '作品' : '取景地')} onClose={close}>
      {!id || data.data ? (
        <form className="b-form" onSubmit={save}>
          {work && (
            <label>
              作品类型
              <select name="work_type" defaultValue={data.data?.work_type || 'ANIME'}>
                {['ANIME', 'MOVIE', 'DRAMA'].map((v) => (
                  <option key={v} value={v}>
                    {titles[v]}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="b-form-grid">
            {(work ? workFields : spotFields).map(([key, label]) => (
              <label key={key}>
                {label}
                {key === 'synopsis' ? (
                  <textarea name={key} defaultValue={data.data?.[key] ?? ''} />
                ) : (
                  <input
                    name={key}
                    type={
                      key === 'release_date'
                        ? 'date'
                        : ['region_id', 'external_bgm_id', 'studio_id', 'lng', 'lat'].includes(key)
                          ? 'number'
                          : 'text'
                    }
                    step={['lng', 'lat'].includes(key) ? 'any' : undefined}
                    min={
                      ['region_id', 'external_bgm_id', 'studio_id'].includes(key) ? 1 : undefined
                    }
                    defaultValue={data.data?.[key] ?? ''}
                    required={['title', 'spot_name', 'region_id'].includes(key)}
                  />
                )}
              </label>
            ))}
          </div>
          <button className="btn btn-primary" disabled={action.busy}>
            保存档案
          </button>
        </form>
      ) : (
        <Empty>{data.loading ? '正在读取完整档案…' : '档案读取失败'}</Empty>
      )}
    </Modal>
  );
}
function Catalog() {
  const [kind, setKind] = useState('works'),
    [page, setPage] = useState(1),
    [q, setQ] = useState(''),
    [edit, setEdit] = useState<Row>(),
    [del, setDel] = useState<Row>();
  const isWork = kind === 'works',
    action = useAction(),
    query = { keyword: q || undefined, page, page_size: size };
  const works = useData<Page>('list_works', { query }, isWork),
    spots = useData<Page>('list_spots', { query }, !isWork),
    result = isWork ? works : spots;
  return (
    <section className="b-box">
      <div className="b-section-head">
        <h2>档案管理</h2>
        {isWork && (
          <button className="btn btn-primary" onClick={() => setEdit({})}>
            <Plus size={16} />
            新增作品
          </button>
        )}
      </div>
      <div className="b-filter">
        <select
          aria-label="档案类别"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setPage(1);
            setQ('');
          }}
        >
          <option value="works">作品</option>
          <option value="spots">取景地</option>
        </select>
        <input
          placeholder="检索档案名称"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
      </div>
      <div className="table-scroll">
        <table className="b-table">
          <thead>
            <tr>
              <th>档案名</th>
              <th>编号</th>
              <th>{isWork ? '类型' : '打卡数'}</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {result.data?.items.map((r) => (
              <tr key={r.work_id || r.spot_id}>
                <td>{r.title || r.spot_name}</td>
                <td>#{r.work_id || r.spot_id}</td>
                <td>{isWork ? titles[r.work_type] : r.checkin_count}</td>
                <td>
                  <div className="b-actions">
                    <button className="btn" onClick={() => setEdit(r)}>
                      <Pencil size={14} />
                      编辑
                    </button>
                    <button className="btn b-danger" onClick={() => setDel(r)}>
                      <Trash2 size={14} />
                      删除
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ListEnd result={result} page={page} setPage={setPage} />
      {edit && (
        <Editor
          kind={kind}
          id={edit.work_id || edit.spot_id}
          done={result.reload}
          close={() => setEdit(undefined)}
        />
      )}{' '}
      {del && (
        <Modal title="确认删除档案" onClose={() => setDel(undefined)}>
          <div className="b-form">
            <p>删除「{del.title || del.spot_name}」后无法从档案库恢复。</p>
            <button
              className="btn b-danger"
              disabled={action.busy}
              onClick={() =>
                void action.run(async () => {
                  if (isWork) await call('admin_delete_work', { path: { work_id: del.work_id } });
                  else await call('admin_delete_spot', { path: { spot_id: del.spot_id } });
                  setDel(undefined);
                  result.reload();
                  notify('档案已删除');
                })
              }
            >
              确认删除
            </button>
          </div>
        </Modal>
      )}
    </section>
  );
}
export function Operations() {
  const [params, setParams] = useSearchParams(),
    tab = params.get('tab') || 'orders';
  return (
    <section className="b-page b-ops">
      <Intro
        title="运营调度中心"
        subtitle="审核巡礼档案，安排旅拍档期，维护作品与取景地。"
        icon={<SlidersHorizontal />}
      />
      <SectionTabs
        active={tab}
        tabs={[
          ['orders', '旅拍派单'],
          ['review', '内容审核'],
          ['catalog', '档案管理'],
          ['crawl', '在线采集'],
          ['exchange', '数据交换'],
        ]}
        onChange={(v) => setParams({ tab: v })}
      />
      {tab === 'review' ? (
        <Queue />
      ) : tab === 'catalog' ? (
        <Catalog />
      ) : tab === 'crawl' ? (
        <Crawl />
      ) : tab === 'exchange' ? (
        <div className="b-box">
          <Exchange />
        </div>
      ) : (
        <Orders />
      )}
    </section>
  );
}
