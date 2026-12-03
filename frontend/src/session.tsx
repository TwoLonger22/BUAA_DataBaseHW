import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react';
import { Camera, Compass, LogIn, ShieldCheck, SlidersHorizontal } from 'lucide-react';
import { call, getToken, notify, setToken, useData, useToken, type Result } from './api/client';
import { Modal, RegionSelect } from './ui';

type Account = Result<'get_current_account'>;
type Session = {
  user: Account | null;
  openLogin: () => void;
  logout: () => void;
  loading: boolean;
};
const Context = createContext<Session | null>(null);
export const roles = {
  tourist: '游客',
  photographer: '摄影师',
  admin: '管理员',
  auditor: '审计员',
};
export const useSession = () => useContext(Context)!;
const icons = {
  tourist: Compass,
  photographer: Camera,
  admin: SlidersHorizontal,
  auditor: ShieldCheck,
};
export function SessionProvider({ children }: { children: ReactNode }) {
  const token = useToken();
  const [user, setUser] = useState<Account | null>(null),
    [opened, setOpened] = useState(false),
    [loading, setLoading] = useState(!!token);
  const current = useRef('');
  useEffect(() => {
    if (!token) {
      setUser(null);
      setLoading(false);
      current.current = '';
      return;
    }
    if (current.current === token) return;
    let active = true;
    setLoading(true);
    call('get_current_account')
      .then((v) => {
        if (active && token === getToken()) {
          setUser(v);
          current.current = token;
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);
  function apply(result: Result<'login'>) {
    current.current = result.access_token;
    setUser(result.user);
    setToken(result.access_token);
    setLoading(false);
    setOpened(false);
    notify('已登录 · ' + result.user.nickname);
  }
  return (
    <Context.Provider
      value={{
        user,
        loading,
        openLogin: () => setOpened(true),
        logout: () => {
          setUser(null);
          setToken('');
          setOpened(false);
          notify('已退出登录');
        },
      }}
    >
      {children}
      {opened && (
        <LoginDialog
          current={user}
          close={() => setOpened(false)}
          apply={apply}
          logout={() => {
            setToken('');
            setOpened(false);
            setUser(null);
          }}
        />
      )}
    </Context.Provider>
  );
}
function LoginDialog({
  current,
  close,
  apply,
  logout,
}: {
  current: Account | null;
  close: () => void;
  apply: (r: Result<'login'>) => void;
  logout: () => void;
}) {
  const [mode, setMode] = useState<'login' | 'register'>('login'),
    [busy, setBusy] = useState(false),
    [role, setRole] = useState<'tourist' | 'photographer'>('tourist'),
    [region, setRegion] = useState<number>(),
    [username, setUsername] = useState(''),
    [password, setPassword] = useState('');
  const accounts = useData('list_demo_accounts');
  async function login(name: string, secret: string) {
    setBusy(true);
    try {
      apply(await call('login', { body: { username: name, password: secret } }));
    } catch {
      /* client displays the business error */
    } finally {
      setBusy(false);
    }
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (mode === 'login') {
      await login(username, password);
      return;
    }
    const f = new FormData(e.currentTarget);
    const body: Record<string, unknown> = {
      role_name: role,
      username,
      password,
      nickname: f.get('nickname'),
    };
    if (role === 'photographer') {
      if (!region) {
        notify('请选择常驻城市', 'error');
        return;
      }
      Object.assign(body, {
        real_name: f.get('real_name'),
        id_card_no: f.get('id_card_no'),
        base_region_id: region,
        base_price: Number(f.get('base_price')),
        style_tags: f.get('style_tags') || undefined,
        portfolio_url: f.get('portfolio_url') || undefined,
      });
    }
    setBusy(true);
    try {
      await call('register_account', { body });
      if (role === 'photographer') {
        notify('入驻申请已提交，请等待管理员审核。');
        setMode('login');
      } else await login(username, password);
    } catch {
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={current ? '切换账号' : '登录巡映'} onClose={close}>
      <div className="auth-body">
        <div className="tabs">
          <button className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>
            账号登录
          </button>
          <button
            className={mode === 'register' ? 'active' : ''}
            onClick={() => setMode('register')}
          >
            注册 / 入驻
          </button>
        </div>
        <form onSubmit={submit} className="form-stack">
          {mode === 'register' && (
            <label>
              注册身份
              <select value={role} onChange={(e) => setRole(e.target.value as typeof role)}>
                <option value="tourist">游客注册</option>
                <option value="photographer">摄影师入驻</option>
              </select>
            </label>
          )}
          <label>
            用户名
            <input
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
            />
          </label>
          <label>
            密码
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
          </label>
          {mode === 'register' && (
            <label>
              昵称
              <input name="nickname" required maxLength={120} />
            </label>
          )}
          {mode === 'register' && role === 'photographer' && (
            <>
              <label>
                真实姓名
                <input name="real_name" required />
              </label>
              <label>
                资质证件号
                <input name="id_card_no" required />
              </label>
              <div>
                <span className="field-label">常驻市级行政区</span>
                <RegionSelect requiredDepth={3} value={region} onChange={setRegion} />
              </div>
              <label>
                参考价（元）
                <input name="base_price" type="number" min="0" step=".01" required />
              </label>
              <label>
                拍摄风格
                <input name="style_tags" />
              </label>
              <label>
                作品集链接
                <input name="portfolio_url" />
              </label>
            </>
          )}
          <button type="submit" disabled={busy} className="btn btn-primary">
            <LogIn size={16} />
            {busy
              ? '正在提交…'
              : mode === 'login'
                ? '登录'
                : role === 'tourist'
                  ? '注册并登录'
                  : '提交入驻申请'}
          </button>
        </form>
        <h3 className="auth-divider">答辩快捷演示</h3>
        <div className="demo-grid">
          {accounts.data?.map((a) => {
            const Icon = icons[a.role_name];
            return (
              <button
                key={a.username}
                aria-label={roles[a.role_name] + '一键登录'}
                disabled={busy}
                onClick={() => {
                  setUsername(a.username);
                  setPassword('DemoSeichi2026!');
                  void login(a.username, 'DemoSeichi2026!');
                }}
              >
                <Icon size={19} />
                <span>{roles[a.role_name]}</span>
              </button>
            );
          })}
        </div>
        {current && (
          <button className="text-btn" onClick={logout}>
            退出当前账号
          </button>
        )}
      </div>
    </Modal>
  );
}
