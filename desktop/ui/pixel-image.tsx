import React, { useLayoutEffect, useRef, useState } from 'react';

interface PixelImageProps extends React.ComponentProps<'img'> {
  /** Picture pixels per drawn pixel. */
  cell: number;
}

/** Shows pixel art at the largest whole multiple of its true size that fits, so every drawn pixel stays square. */
export function PixelImage({ cell, className, ...props }: PixelImageProps) {
  const image = useRef<HTMLImageElement>(null);
  const [width, setWidth] = useState<number>();
  const fit = () => {
    const el = image.current;
    const room = el?.parentElement;
    if (!el?.naturalWidth || !room) return;
    const style = getComputedStyle(room);
    const free = [room.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight), room.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom)];
    const sides = [el.naturalWidth / cell, el.naturalHeight / cell];
    const times = Math.floor(Math.min(free[0] / sides[0], free[1] / sides[1]) * devicePixelRatio);
    setWidth((sides[0] * Math.max(1, times)) / devicePixelRatio);
  };
  useLayoutEffect(() => {
    const observer = new ResizeObserver(fit);
    if (image.current?.parentElement) observer.observe(image.current.parentElement);
    return () => observer.disconnect();
  }, [cell, props.src]);
  return <img {...props} ref={image} onLoad={fit} style={{ width }} className={`pixelated ${className ?? ''}`} />;
}
