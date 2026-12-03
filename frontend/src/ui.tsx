import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  Image as ImageIcon,
  MapPin,
  SearchX,
  TriangleAlert,
  X,
} from 'lucide-react';
import { useData } from './api/client';

export function Photo({
  src,
  alt,
  className = '',
}: {
  src?: string | null;
  alt: string;
  className?: string;
}) {
  const [ready, setReady] = useState<string | null>(null);
  const [broken, setBroken] = useState<string | null>(null);
  if (!src || src === broken)
    return (
      <span
        className={'photo photo-missing ' + className}
        role="img"
        aria-label={alt + '，图片待补'}
      >
        <ImageIcon size={24} />
      </span>
    );
  return (
    <span className={'photo ' + className + (ready === src ? '' : ' skeleton')}>
      <img
        src={src}
        alt={alt}
        loading="lazy"
        onLoad={() => setReady(src)}
        onError={() => setBroken(src)}
      />
    </span>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <SearchX size={23} />
      <span>{children}</span>
    </div>
  );
}
export function Pager({
  page,
  total,
  pageSize,
  onChange,
}: {
  page: number;
  total: number;
  pageSize: number;
  onChange: (n: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className="pager" aria-label="分页">
      <span>共 {total.toLocaleString()} 条</span>
      <button
        type="button"
        aria-label="上一页"
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        <ChevronLeft size={16} />
      </button>
      <b>
        {page} / {pages}
      </b>
      <button
        type="button"
        aria-label="下一页"
        disabled={page >= pages}
        onClick={() => onChange(page + 1)}
      >
        <ChevronRight size={16} />
      </button>
    </nav>
  );
}
export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null),
    close = useRef(onClose),
    heading = useId();
  close.current = onClose;
  useEffect(() => {
    const last = document.activeElement as HTMLElement | null,
      old = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    ref.current?.focus();
    const key = (e: KeyboardEvent) => {
      if (
        document.querySelectorAll('.overlay')[document.querySelectorAll('.overlay').length - 1] !==
        ref.current?.parentElement
      )
        return;
      if (e.key === 'Escape') {
        e.preventDefault();
        close.current();
      }
      if (e.key === 'Tab' && ref.current) {
        const nodes = Array.from(
          ref.current.querySelectorAll<HTMLElement>(
            'button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]',
          ),
        ).filter((el) => el.offsetParent !== null);
        if (!nodes.length) return;
        const first = nodes[0],
          end = nodes[nodes.length - 1];
        if (
          e.shiftKey &&
          (document.activeElement === first || document.activeElement === ref.current)
        ) {
          e.preventDefault();
          end.focus();
        } else if (!e.shiftKey && document.activeElement === end) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener('keydown', key);
    return () => {
      document.removeEventListener('keydown', key);
      document.body.style.overflow = old;
      last?.focus();
    };
  }, []);
  return createPortal(
    <div
      className="overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby={heading}
        ref={ref}
        tabIndex={-1}
      >
        <header>
          <h2 id={heading}>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="关闭">
            <X size={20} />
          </button>
        </header>
        <section>{children}</section>
      </div>
    </div>,
    document.body,
  );
}
const levels = ['国家 / 地区', '省 / 都道府县', '城市', '区县'];
function RegionLevel({
  parent,
  index,
  selected,
  change,
}: {
  parent?: number;
  index: number;
  selected?: number;
  change: (id?: number, children?: boolean) => void;
}) {
  const { data } = useData('region_options', { query: { parent_id: parent } });
  if (data && !data.length) return null;
  return (
    <select
      aria-label={levels[index]}
      value={selected ?? ''}
      onChange={(e) => {
        const item = data?.find((r) => r.region_id === Number(e.target.value));
        change(item?.region_id, item?.has_children);
      }}
    >
      <option value="">{levels[index]}</option>
      {data?.map((r) => (
        <option key={r.region_id} value={r.region_id}>
          {r.region_name}
        </option>
      ))}
    </select>
  );
}
export function RegionSelect({
  value,
  onChange,
  requiredDepth,
}: {
  value?: number;
  onChange: (id?: number) => void;
  requiredDepth?: number;
}) {
  const [chain, setChain] = useState<number[]>([]);
  const [leaf, setLeaf] = useState(false);
  useEffect(() => {
    if (!requiredDepth && value === undefined) {
      setChain([]);
      setLeaf(false);
    }
  }, [value, requiredDepth]);
  return (
    <span className="region-select">
      <MapPin size={16} />
      {Array.from(
        { length: Math.min(requiredDepth ?? 4, chain.length + (leaf ? 0 : 1)) },
        (_, i) => (
          <RegionLevel
            key={i + '-' + (chain[i - 1] || 0)}
            index={i}
            parent={chain[i - 1]}
            selected={chain[i]}
            change={(id, child) => {
              const next = chain.slice(0, i);
              if (id) next.push(id);
              setChain(next);
              setLeaf(!!id && !child);
              onChange(requiredDepth && next.length !== requiredDepth ? undefined : next.at(-1));
            }}
          />
        ),
      )}
      {value && !chain.length && <small>当前 #{value}</small>}
    </span>
  );
}
export function Toasts() {
  const [items, setItems] = useState<{ id: number; message: string; kind: string }[]>([]);
  const next = useRef(0);
  useEffect(() => {
    const fn = (evt: Event) => {
      const d = (evt as CustomEvent).detail;
      const id = ++next.current;
      setItems((prev) => [...prev.slice(-2), { id, ...d }]);
      window.setTimeout(
        () => setItems((prev) => prev.filter((it) => it.id !== id)),
        d.kind === 'error' ? 8500 : 4000,
      );
    };
    window.addEventListener('seichi-toast', fn);
    return () => window.removeEventListener('seichi-toast', fn);
  }, []);
  return (
    <div className="toasts" aria-live="polite">
      {items.map((it) => (
        <div
          role={it.kind === 'error' ? 'alert' : 'status'}
          key={it.id}
          className={'toast ' + it.kind}
        >
          {it.kind === 'error' ? <TriangleAlert size={21} /> : <CheckCircle2 size={20} />}
          <span>{it.message}</span>
          <button
            onClick={() => setItems((prev) => prev.filter((i) => i.id !== it.id))}
            aria-label="关闭提示"
          >
            <X size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
