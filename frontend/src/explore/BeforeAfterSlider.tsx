import { useState } from 'react';
import { ChevronsLeftRight } from 'lucide-react';
import { Photo } from '../ui';

export function BeforeAfterSlider({
  frame,
  real,
  name,
}: {
  frame?: string | null;
  real?: string | null;
  name: string;
}) {
  const [split, setSplit] = useState(50);
  return (
    <div className="frame-compare">
      <Photo src={real || frame} alt={name + (real ? '实景' : '原画')} />
      {frame && real && (
        <>
          <div
            className="compare-front"
            style={{ clipPath: 'inset(0 ' + (100 - split) + '% 0 0)' }}
          >
            <Photo src={frame} alt={name + '原画'} />
          </div>
          <div className="split-mark" style={{ left: split + '%' }}>
            <span>
              <ChevronsLeftRight size={20} />
            </span>
          </div>
          <input
            aria-label="原画与实景对比比例"
            type="range"
            min="0"
            max="100"
            value={split}
            onChange={(e) => setSplit(Number(e.target.value))}
          />
        </>
      )}
      {frame && <small className="compare-tag first">动画 / 影视原画</small>}
      {real && <small className="compare-tag last">现实实景</small>}
    </div>
  );
}
