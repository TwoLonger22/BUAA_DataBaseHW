import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Camera, CalendarDays, Check, Star, UploadCloud, MapPin, UserRound } from 'lucide-react';
import { call, notify, useData } from '../api/client';
import { useSession } from '../session';
import { Modal, Photo } from '../ui';
import {
  Intro,
  RegionLevel,
  ListEnd,
  SectionTabs,
  Status,
  fmt,
  size,
  timeText,
  useAction,
  orderStates,
  taskStates,
  titles,
  type Row,
  type Page,
} from './shared';

function Photographers() {
  const [pg, setPg] = useState(1),
    [path, setPath] = useState<Row[]>([]);
  const list = useData<Page>('list_photographers', {
    query: { page: pg, page_size: size, base_region_id: path[2]?.region_id },
  });
  return (
    <>
      <div className="b-filter">
        <span>按常驻城市筛选</span>
        {[0, 1, 2].map((level) => (
          <RegionLevel
            key={level}
            level={level}
            parent={path[level - 1]?.region_id}
            value={path[level]?.region_id}
            change={(region) => {
              const next = path.slice(0, level);
              if (region) next.push(region);
              setPath(next);
              setPg(1);
            }}
          />
        ))}
      </div>
      <div className="b-card-grid">
        {list.data?.items.map((p) => (
          <article key={p.photographer_id} className="b-person">
            <div className="b-person-head">
              <span className="b-avatar">
                <Camera size={23} />
              </span>
              <div>
                <h3>{p.nickname}</h3>
                <small>
                  <MapPin size={13} />
                  {p.base_region_name}
                </small>
              </div>
            </div>
            <p>{p.style_tags || '旅拍摄影'}</p>
            <div className="b-facts">
              <b>¥ {fmt(p.base_price)} 起</b>
              <span>
                <Star size={14} /> {fmt(p.rating_avg)}
              </span>
            </div>
            {p.portfolio_url && (
              <a className="b-text-link" href={p.portfolio_url} target="_blank" rel="noreferrer">
                查看作品集
              </a>
            )}
          </article>
        ))}
      </div>
      <ListEnd result={list} page={pg} setPage={setPg} />
    </>
  );
}
function Checkins() {
  const [pg, setPg] = useState(1),
    [audit, setAudit] = useState('');
  const list = useData<Page>('list_my_checkins', {
    query: { audit_status: audit || undefined, page: pg, page_size: size },
  });
  return (
    <>
      <div className="b-filter">
        <select
          aria-label="打卡审核状态"
          value={audit}
          onChange={(e) => {
            setAudit(e.target.value);
            setPg(1);
          }}
        >
          <option value="">全部审核状态</option>
          {['APPROVED', 'PENDING', 'REJECTED'].map((v) => (
            <option key={v} value={v}>
              {titles[v]}
            </option>
          ))}
        </select>
      </div>
      <div className="b-card-grid">
        {list.data?.items.map((c) => (
          <article className="b-photo-card" key={c.checkin_id}>
            {c.real_photo_url && <Photo src={c.real_photo_url} alt={c.spot_name + ' · 我的实拍'} />}
            <div>
              <Status value={c.audit_status} />
              <h3>
                <Link to={'/spots/' + c.spot_id}>{c.spot_name}</Link>
              </h3>
              <p>
                {c.title} · {c.shoot_date}
              </p>
              {c.comment && <p>{c.comment}</p>}
            </div>
          </article>
        ))}
      </div>
      <ListEnd result={list} page={pg} setPage={setPg} />
    </>
  );
}

function Schedule({ photographer }: { photographer: boolean }) {
  const [page, setPage] = useState(1),
    [state, setState] = useState(''),
    [target, setTarget] = useState<Row>(),
    [verb, setVerb] = useState(''),
    [rating, setRating] = useState(5),
    [file, setFile] = useState<File | null>(null);
  const tour = useData<Page>(
    'my_bookings',
    { query: { order_status: state || undefined, page, page_size: size } },
    !photographer,
  );
  const jobs = useData<Page>(
    'my_shoot_tasks',
    { query: { task_status: state || undefined, page, page_size: size } },
    photographer,
  );
  const list = photographer ? jobs : tour,
    action = useAction();
  function choose(row: Row, v: string) {
    setTarget(row);
    setVerb(v);
    setRating(5);
    setFile(null);
  }
  async function submit() {
    if (!target) return;
    if (verb === 'cancel') await call('cancel_booking', { path: { order_id: target.order_id } });
    if (verb === 'rate')
      await call('accept_and_rate_task', {
        path: { task_id: target.task.task_id },
        body: { customer_rating: rating },
      });
    if (verb === 'start')
      await call('start_shoot_task', {
        path: { task_id: target.task_id },
        body: { task_status: 'SHOOTING' },
      });
    if (verb === 'deliver') {
      if (!file) return;
      const fd = new FormData();
      fd.set('file', file);
      await call('deliver_shoot_task', { path: { task_id: target.task_id }, body: fd });
    }
    setTarget(undefined);
    list.reload();
    notify(
      {
        cancel: '预约已取消',
        rate: '已验收并提交评分',
        start: '已开始拍摄',
        deliver: '成片已交付',
      }[verb] || '已更新',
    );
  }
  return (
    <>
      <div className="b-filter">
        <select
          aria-label="订单或任务状态"
          value={state}
          onChange={(e) => {
            setState(e.target.value);
            setPage(1);
          }}
        >
          <option value="">全部状态</option>
          {(photographer ? taskStates : orderStates).map((v) => (
            <option key={v} value={v}>
              {titles[v]}
            </option>
          ))}
        </select>
        <span>共 {list.data?.total ?? '…'} 项</span>
      </div>
      <div className="b-orders">
        {list.data?.items.map((o) => {
          const task = photographer ? o : o.task;
          return (
            <article className="b-order" key={o.order_id}>
              <header>
                <div>
                  <small>旅拍预约 #{o.order_id}</small>
                  <h3>{o.spot_name}</h3>
                </div>
                <Status value={photographer ? o.task_status : o.order_status} />
              </header>
              <div className="b-facts">
                <span>
                  <CalendarDays size={16} />
                  {timeText(o.shoot_start_time)} 至 {timeText(o.shoot_end_time).slice(5)}
                </span>
                <b>预算 ¥ {fmt(o.budget)}</b>
              </div>
              <p>{o.requirements || '暂无额外拍摄要求'}</p>
              {!photographer && (
                <div className="b-trail">
                  <span>预约提交 · {timeText(o.created_at)}</span>
                  {o.auditor_id && <span>订单已审核</span>}
                  {task && <span>派单 · {timeText(task.dispatched_at)}</span>}
                  {task && <Status value={task.task_status} />}{' '}
                  {task?.completed_at && <span>验收 · {timeText(task.completed_at)}</span>}
                </div>
              )}
              <div className="b-actions">
                {task?.delivery_url && (
                  <a className="btn" href={task.delivery_url} target="_blank" rel="noreferrer">
                    查看成片
                  </a>
                )}
                {task?.customer_rating && (
                  <span>
                    <Star size={14} />
                    {task.customer_rating} 分
                  </span>
                )}
                {!photographer && task?.task_status === 'DELIVERED' && (
                  <button className="btn btn-primary" onClick={() => choose(o, 'rate')}>
                    验收评分
                  </button>
                )}
                {!photographer &&
                  ['PENDING_AUDIT', 'APPROVED_WAIT_DISPATCH', 'DISPATCHED'].includes(
                    o.order_status,
                  ) && (
                    <button className="btn" onClick={() => choose(o, 'cancel')}>
                      取消预约
                    </button>
                  )}
                {photographer && o.task_status === 'ASSIGNED' && (
                  <button className="btn btn-primary" onClick={() => choose(o, 'start')}>
                    接单并开拍
                  </button>
                )}
                {photographer && o.task_status === 'SHOOTING' && (
                  <button className="btn btn-primary" onClick={() => choose(o, 'deliver')}>
                    <UploadCloud size={15} />
                    上传交付成片
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
      <ListEnd result={list} page={page} setPage={setPage} />
      {target && (
        <Modal
          title={
            { cancel: '取消预约', rate: '验收成片并评分', start: '开始拍摄', deliver: '交付成片' }[
              verb
            ] || ''
          }
          onClose={() => setTarget(undefined)}
        >
          <div className="b-form">
            <p>
              订单 #{target.order_id} · {target.spot_name}
            </p>
            {verb === 'cancel' && <p>确认取消后，已派任务的档期将释放。</p>}
            {verb === 'rate' && (
              <div aria-label="评分" className="b-rating">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    aria-label={n + ' 星'}
                    aria-pressed={n === rating}
                    onClick={() => setRating(n)}
                  >
                    <Star fill={n <= rating ? 'currentColor' : 'none'} />
                  </button>
                ))}
                <b>{rating} 分</b>
              </div>
            )}
            {verb === 'deliver' && (
              <label>
                选择成片文件
                <input
                  type="file"
                  required
                  accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.zip,.pdf"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
              </label>
            )}
            <button
              className="btn btn-primary"
              disabled={action.busy || (verb === 'deliver' && !file)}
              onClick={() => void action.run(submit)}
            >
              <Check size={16} />
              确认{verb === 'rate' ? '验收' : ''}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

export function Workspace() {
  const { user, openLogin } = useSession();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'orders',
    isPh = user?.role_name === 'photographer',
    isTour = user?.role_name === 'tourist';
  const tabs: [string, string][] = isPh
    ? [
        ['tasks', '我的外拍任务'],
        ['people', '摄影师名录'],
      ]
    : isTour
      ? [
          ['orders', '我的预约'],
          ['checkins', '我的打卡'],
          ['people', '摄影师名录'],
        ]
      : [['people', '摄影师名录']];
  const active = tabs.some(([v]) => v === tab) ? tab : tabs[0][0];
  return (
    <main className="page-wrap b-page">
      <Intro
        title={isPh ? '摄影师工作台' : '旅拍工作台'}
        subtitle={
          isPh
            ? '查看派工安排、开始拍摄，并向游客交付成片。'
            : '查询巡礼打卡、预约进度与签约摄影师。'
        }
        icon={<Camera />}
      >
        {user ? (
          <span className="b-identity">
            <UserRound size={16} />
            {user.nickname}
          </span>
        ) : (
          <button className="btn btn-primary" onClick={openLogin}>
            登录查看我的预约
          </button>
        )}
      </Intro>
      <SectionTabs tabs={tabs} active={active} onChange={(v) => setParams({ tab: v })} />
      {active === 'people' ? (
        <Photographers />
      ) : active === 'checkins' ? (
        <Checkins />
      ) : (
        <Schedule key={active} photographer={!!isPh} />
      )}
    </main>
  );
}
