import { lazy, Suspense, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import {
  BrowserRouter,
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import {
  Aperture,
  ArrowUpRight,
  BarChart3,
  BriefcaseBusiness,
  Camera,
  Check,
  ChevronDown,
  Compass,
  LayoutDashboard,
  LogIn,
  Menu,
  Route as RouteIcon,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  UserRound,
  X,
} from 'lucide-react';
import { SessionProvider, useSession, roles } from './session';
import { Empty, Toasts } from './ui';
import { useData } from './api/client';
import './style.css';
const explore = () => import('./explore/ExplorePages');
const Home = lazy(() => explore().then((m) => ({ default: m.Home }))),
  Work = lazy(() => explore().then((m) => ({ default: m.WorkDetail }))),
  Spot = lazy(() => explore().then((m) => ({ default: m.SpotDetail }))),
  SearchPage = lazy(() => explore().then((m) => ({ default: m.SearchPage })));
const RoutePage = lazy(() => import('./business/Routes').then((m) => ({ default: m.RoutesPage }))),
  Compare = lazy(() => import('./business/Compare').then((m) => ({ default: m.ComparePage }))),
  Workspace = lazy(() => import('./business/Workspace').then((m) => ({ default: m.Workspace }))),
  Operations = lazy(() => import('./business/Operations').then((m) => ({ default: m.Operations })));
const Analytics = lazy(() => import('./insights/Analytics')),
  Audit = lazy(() => import('./insights/Audit'));
const publicNav = [
  ['/', '探索', Compass],
  ['/routes', '巡礼路线', RouteIcon],
  ['/compare', '横向对比', SlidersHorizontal],
  ['/workspace', '工作台', BriefcaseBusiness],
] as const;
const adminNav = [
  ['/admin/operations', '运营调度', LayoutDashboard],
  ['/admin/analytics', '统计分析', BarChart3],
  ['/security/audit', '安全审计', ShieldCheck],
] as const;
function Brand() {
  return (
    <Link className="brand" to="/" aria-label="巡映首页">
      <span className="brand-mark">
        <Compass strokeWidth={1.7} size={29} />
      </span>
      <span className="brand-type">
        <b>巡映</b>
        <small>SEICHI ATLAS</small>
      </span>
    </Link>
  );
}
function SearchBox() {
  const location = useLocation(),
    navigate = useNavigate(),
    node = useRef<HTMLFormElement>(null),
    field = useRef<HTMLInputElement>(null);
  const [term, setTerm] = useState(''),
    [query, setQuery] = useState(''),
    [focus, setFocus] = useState(false);
  useEffect(() => {
    if (location.pathname === '/search')
      setTerm(new URLSearchParams(location.search).get('q') || '');
    setFocus(false);
  }, [location.pathname, location.search]);
  useEffect(() => {
    const id = setTimeout(() => setQuery(term.trim()), 350);
    return () => clearTimeout(id);
  }, [term]);
  useEffect(() => {
    const handler = (ev: KeyboardEvent) => {
      if (
        ev.key === '/' &&
        !['INPUT', 'TEXTAREA', 'SELECT'].includes((ev.target as HTMLElement).tagName)
      ) {
        ev.preventDefault();
        field.current?.focus();
      }
      if (ev.key === 'Escape') setFocus(false);
    };
    const pointer = (ev: PointerEvent) => {
      if (!node.current?.contains(ev.target as Node)) setFocus(false);
    };
    window.addEventListener('keydown', handler);
    document.addEventListener('pointerdown', pointer);
    return () => {
      window.removeEventListener('keydown', handler);
      document.removeEventListener('pointerdown', pointer);
    };
  }, []);
  const show = focus && query.length > 0 && query === term.trim(),
    result = useData('search_catalog', { query: { keyword: query, limit: 3 } }, show);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (term.trim()) {
      setFocus(false);
      field.current?.blur();
      navigate('/search?q=' + encodeURIComponent(term.trim()));
    }
  }
  return (
    <form className="global-search" role="search" ref={node} onSubmit={submit}>
      <Search size={17} />
      <input
        ref={field}
        value={term}
        onFocus={() => setFocus(true)}
        onChange={(e) => {
          setTerm(e.target.value);
          setFocus(true);
        }}
        placeholder="搜索作品、地标、机位"
        aria-label="全站搜索"
      />
      <kbd>/</kbd>
      {show && (
        <div className="search-menu">
          {result.loading ? (
            <p>搜索中…</p>
          ) : (
            <>
              {result.data?.works.map((w) => (
                <Link key={'w' + w.work_id} to={'/works/' + w.work_id}>
                  <Aperture size={14} />
                  {w.title}
                </Link>
              ))}
              {result.data?.spots.map((s) => (
                <Link key={'s' + s.spot_id} to={'/spots/' + s.spot_id}>
                  <Compass size={14} />
                  {s.spot_name}
                </Link>
              ))}
            </>
          )}
          <button type="submit">查看“{term.trim()}”的全部结果</button>
        </div>
      )}
    </form>
  );
}
function Header() {
  const { user, openLogin } = useSession(),
    [expanded, setExpanded] = useState(false);
  const location = useLocation();
  useEffect(() => setExpanded(false), [location.pathname, location.search]);
  const back =
    user?.role_name === 'admin'
      ? '/admin/operations'
      : user?.role_name === 'auditor'
        ? '/security/audit'
        : '';
  return (
    <header className="site-header">
      <div className="mast">
        <Brand />
        <nav className={'primary-nav ' + (expanded ? 'mobile-open' : '')} aria-label="主导航">
          {publicNav.map(([path, label, Icon]) => (
            <NavLink end={path === '/'} key={path} to={path}>
              <Icon size={16} />
              {label}
            </NavLink>
          ))}
          {back && (
            <NavLink
              className={
                location.pathname.startsWith('/admin') || location.pathname.startsWith('/security')
                  ? 'active'
                  : ''
              }
              to={back}
            >
              <LayoutDashboard size={16} />
              管理中心
            </NavLink>
          )}
        </nav>
        <SearchBox />
        <button
          className={'session-button ' + (user ? 'on' : '')}
          title={user ? '切换账号' : '登录 / 注册'}
          onClick={openLogin}
        >
          {user ? <UserRound size={16} /> : <LogIn size={16} />}
          <span>{user ? roles[user.role_name] : '登录 / 注册'}</span>
          {user && <ChevronDown size={13} />}
        </button>
        <button
          aria-label="主菜单"
          aria-expanded={expanded}
          className="mobile-menu"
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? <X /> : <Menu />}
        </button>
      </div>
    </header>
  );
}
function AdminLayout({ children, ops = false }: { children: ReactNode; ops?: boolean }) {
  const { user, openLogin, loading } = useSession();
  if (loading)
    return (
      <div className="page-wrap">
        <div className="skeleton chart-placeholder" />
      </div>
    );
  if (!user || !(ops ? user.role_name === 'admin' : ['admin', 'auditor'].includes(user.role_name)))
    return (
      <main className="page-wrap">
        <div className="restricted">
          <ShieldCheck size={37} />
          <h1>{user ? '当前角色无权访问此页' : '请登录管理工作台'}</h1>
          <p>
            {ops ? '运营审核与派单需要管理员账号。' : '统计分析与安全审计对管理员和审计员开放。'}
          </p>
          <button className="btn btn-primary" onClick={openLogin}>
            {user ? '切换账号' : '登录 / 注册'}
          </button>
        </div>
      </main>
    );
  return (
    <div className="admin-shell">
      <aside className="admin-sidebar">
        <div className="sidebar-title">
          <LayoutDashboard size={18} />
          管理工作台
        </div>
        <nav>
          {adminNav
            .filter(([p]) => user.role_name === 'admin' || p !== '/admin/operations')
            .map(([p, l, I]) => (
              <NavLink key={p} to={p}>
                <I size={18} />
                {l}
              </NavLink>
            ))}
        </nav>
        <div className="sidebar-user">
          <span>
            <UserRound size={17} />
          </span>
          <div>
            <b>{user.nickname}</b>
            <small>{roles[user.role_name]}</small>
          </div>
        </div>
      </aside>
      <main className="admin-content">{children}</main>
    </div>
  );
}
function Scroll() {
  const l = useLocation();
  useEffect(() => {
    if (!l.hash) window.scrollTo(0, 0);
    else document.getElementById(l.hash.slice(1))?.scrollIntoView();
  }, [l.pathname, l.hash]);
  return null;
}
function App() {
  const l = useLocation();
  return (
    <>
      <Scroll />
      <Header />
      <Suspense
        fallback={
          <div className="page-wrap">
            <div className="skeleton view-loading" />
          </div>
        }
      >
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/works/:id" element={<Work />} />
          <Route path="/spots/:id" element={<Spot />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/routes" element={<RoutePage />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/workspace" element={<Workspace />} />
          <Route
            path="/admin/operations"
            element={
              <AdminLayout ops>
                <Operations />
              </AdminLayout>
            }
          />
          <Route
            path="/admin/analytics"
            element={
              <AdminLayout>
                <Analytics />
              </AdminLayout>
            }
          />
          <Route
            path="/security/audit"
            element={
              <AdminLayout>
                <Audit />
              </AdminLayout>
            }
          />
          <Route
            path="*"
            element={
              <div className="page-wrap">
                <Empty>页面不存在</Empty>
                <Link to="/">回到探索首页</Link>
              </div>
            }
          />
        </Routes>
      </Suspense>
      {!/^\/(admin|security)\//.test(l.pathname) && (
        <footer className="site-footer">
          <div className="page-wrap">
            <Brand />
            <nav>
              <Link to="/">探索取景地</Link>
              <Link to="/routes">巡礼路线</Link>
              <Link to="/workspace">旅拍工作台</Link>
            </nav>
          </div>
        </footer>
      )}
      <Toasts />
    </>
  );
}
createRoot(document.getElementById('root')!).render(
  <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
    <SessionProvider>
      <App />
    </SessionProvider>
  </BrowserRouter>,
);
