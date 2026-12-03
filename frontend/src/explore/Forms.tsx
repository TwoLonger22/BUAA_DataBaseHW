import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { call, notify } from '../api/client';
import { Modal, RegionSelect } from '../ui';
import type { Work } from './models';

export function SpotForm({
  works,
  onClose,
}: {
  works: Work[];
  onClose: () => void;
}) {
  const [workId, setWorkId] = useState('');
  const [region, setRegion] = useState<number>(),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      v = (k: string) => String(f.get(k) || '').trim();
    if (!region) {
      notify('请选择地标所属行政区', 'error');
      return;
    }
    if (Boolean(v('lng')) !== Boolean(v('lat'))) {
      notify('经度和纬度请一起填写', 'error');
      return;
    }
    setBusy(true);
    try {
      await call('submit_spot', {
        body: {
          spot_name: v('spot_name'),
          region_id: region,
          address: v('address') || undefined,
          open_hours: v('open_hours') || undefined,
          work_id: v('work_id') ? Number(v('work_id')) : undefined,
          camera_guide: v('camera_guide') || undefined,
          source_url: v('source_url') || undefined,
          lng: v('lng') ? Number(v('lng')) : undefined,
          lat: v('lat') ? Number(v('lat')) : undefined,
        },
      });
      notify('地标投稿已进入待审队列');
      onClose();
    } catch {
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="投稿发现新取景地" onClose={onClose}>
      <form onSubmit={submit} className="explore-form">
        <label>
          地标名称
          <input name="spot_name" maxLength={240} required />
        </label>
        <div>
          <label>所属行政区</label>
          <RegionSelect value={region} onChange={setRegion} />
        </div>
        <label>
          对应作品
          <select
            name="work_id"
            value={workId}
            onChange={(e) => setWorkId(e.target.value)}
          >
            <option value="">暂未关联作品</option>
            {works.map((w) => (
              <option key={w.work_id} value={w.work_id}>
                {w.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          地址
          <input name="address" maxLength={500} />
        </label>
        <div className="form-pair">
          <label>
            经度
            <input type="number" step="any" min="-180" max="180" name="lng" />
          </label>
          <label>
            纬度
            <input type="number" step="any" min="-90" max="90" name="lat" />
          </label>
        </div>
        <label>
          开放时间
          <input name="open_hours" maxLength={255} />
        </label>
        {workId && (
          <>
            <label>
              机位指南
              <textarea name="camera_guide" />
            </label>
            <label>
              资料出处
              <input
                name="source_url"
                maxLength={1024}
                type="url"
                placeholder="https://"
              />
            </label>
          </>
        )}
        <button className="ex-btn accent" disabled={busy}>
          {busy ? '正在提交…' : '提交审核'}
        </button>
      </form>
    </Modal>
  );
}
export function CheckinForm({
  ws,
  onClose,
  onSaved,
}: {
  ws: number;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    f.set('ws_id', String(ws));
    setBusy(true);
    try {
      await call('submit_checkin', { body: f });
      notify('实拍打卡已提交，可在工作台查看审核进度');
      onSaved();
      onClose();
    } catch {
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="上传实拍打卡" onClose={onClose}>
      <form className="explore-form" onSubmit={submit}>
        <label>
          实拍照片
          <input
            name="file"
            type="file"
            required
            accept="image/jpeg,image/png,image/gif,image/webp"
          />
        </label>
        <label>
          拍摄日期
          <input
            name="shoot_date"
            type="date"
            defaultValue={new Date().toLocaleDateString('sv-SE')}
            required
          />
        </label>
        <label>
          打卡手记
          <textarea name="comment" placeholder="记录拍摄视角与现场感受" />
        </label>
        <button className="ex-btn accent" disabled={busy}>
          {busy ? '上传中…' : '提交打卡'}
        </button>
      </form>
    </Modal>
  );
}
export function BookingForm({
  spotId,
  onClose,
}: {
  spotId: number;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const start = f.get('start') as string,
      end = f.get('end') as string;
    if (!start || !end || end <= start) {
      notify('结束时间须晚于开始时间', 'error');
      return;
    }
    setBusy(true);
    try {
      await call('create_booking', {
        body: {
          spot_id: spotId,
          shoot_start_time: start + ':00+08:00',
          shoot_end_time: end + ':00+08:00',
          budget: Number(f.get('budget')),
          requirements: String(f.get('requirements') || ''),
        },
      });
      notify('预约已提交');
      onClose();
      navigate('/workspace?tab=orders');
    } catch {
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="预约同款机位旅拍" onClose={onClose}>
      <form className="explore-form booking-form" onSubmit={submit}>
        <label>
          开始时间（北京时间）
          <input required name="start" type="datetime-local" />
        </label>
        <label>
          结束时间（北京时间）
          <input required name="end" type="datetime-local" />
        </label>
        <label>
          旅拍预算（元）
          <input
            required
            type="number"
            min=".01"
            max="99999999.99"
            step=".01"
            name="budget"
          />
        </label>
        <label>
          拍摄要求
          <textarea
            name="requirements"
            placeholder="希望复刻的画面、人数与拍摄风格"
          />
        </label>
        <button className="ex-btn accent" disabled={busy}>
          {busy ? '提交预约中…' : '提交旅拍预约'}
        </button>
      </form>
    </Modal>
  );
}
