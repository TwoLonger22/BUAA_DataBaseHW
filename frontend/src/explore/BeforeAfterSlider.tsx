import { useState } from 'react';
import { ChevronsLeftRight } from 'lucide-react';
import { Photo } from '../ui';
import { isOverhead, locationPhotoLabel } from './spotImage';

export function BeforeAfterSlider({
  frame,
  real,
  name,
  poster,
}: {
  frame?: string | null;
  real?: string | null;
  name: string;
  poster?: string | null;
}) {
  const [split, setSplit] = useState(50);
  const rightLabel = real ? locationPhotoLabel(real) : undefined;
  if (frame && real && isOverhead(real)) {
    return (
      <div className="overhead-pair">
        <figure>
          <Photo src={frame} alt={name + '作品分镜'} />
          <figcaption>作品分镜</figcaption>
        </figure>
        <figure>
          <Photo src={real} alt={name + ' · ' + rightLabel} />
          <figcaption>{rightLabel}</figcaption>
        </figure>
      </div>
    );
  }
  if (!frame && !real && !poster) return null;
  return (
    <div className="frame-compare">
      <Photo
        src={real || frame || poster}
        alt={
          name + ' · ' + (rightLabel || (frame ? '作品分镜' : '关联作品海报'))
        }
      />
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
      {!frame && !real && (
        <small className="compare-tag first">关联作品海报</small>
      )}
      {frame && <small className="compare-tag first">动画 / 影视原画</small>}
      {real && <small className="compare-tag last">{rightLabel}</small>}
    </div>
  );
}
