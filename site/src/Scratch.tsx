import { useEffect, useRef, useState, type ReactNode } from "react";

type Props = {
  children: ReactNode; // what is under the coating
  paint: (c: CanvasRenderingContext2D, w: number, h: number) => void;
  brush?: number;
  threshold?: number;
  onDone?: () => void;
  open?: boolean; // reduced motion, or opened by the button
  label: string;
};

/** A coating you rub off with the pointer. The coating fades once enough of it is gone. */
export function Scratch({ children, paint, brush = 46, threshold = 0.45, onDone, open = false, label }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const [gone, setGone] = useState(open);
  const done = useRef(open);

  const finish = () => {
    if (done.current) return;
    done.current = true;
    setGone(true);
    onDone?.();
  };
  useEffect(() => { if (open) finish(); }, [open]);

  useEffect(() => {
    const c = cv.current!, b = box.current!;
    const ctx = c.getContext("2d", { willReadFrequently: true })!;
    let last: [number, number] | null = null, moves = 0, touched = false;
    const size = () => {
      if (touched) return;
      const d = Math.min(devicePixelRatio || 1, 2);
      c.width = b.clientWidth * d;
      c.height = b.clientHeight * d;
      ctx.setTransform(d, 0, 0, d, 0, 0);
      paint(ctx, b.clientWidth, b.clientHeight);
    };
    size();
    for (const f of ['100px "Instrument Serif"', '700 18px "Inter Variable"']) document.fonts?.load(f).then(size);
    const rub = (e: PointerEvent) => {
      const r = c.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * b.clientWidth, y = ((e.clientY - r.top) / r.height) * b.clientHeight;
      if (x < -brush || y < -brush || x > b.clientWidth + brush || y > b.clientHeight + brush) { last = null; return; }
      touched = true;
      ctx.globalCompositeOperation = "destination-out";
      ctx.lineWidth = brush * 2;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(...(last ?? [x, y - 0.01]));
      ctx.lineTo(x, y);
      ctx.stroke();
      last = [x, y];
      if (++moves % 6 === 0) {
        const px = ctx.getImageData(0, 0, c.width, c.height).data;
        let clear = 0, all = 0;
        for (let i = 3; i < px.length; i += 4 * 97) { all++; if (px[i] < 40) clear++; }
        if (clear / all >= threshold) finish();
      }
    };
    const leave = () => { last = null; };
    c.addEventListener("pointermove", rub);
    c.addEventListener("pointerdown", rub);
    c.addEventListener("pointerleave", leave);
    window.addEventListener("resize", size);
    return () => {
      c.removeEventListener("pointermove", rub);
      c.removeEventListener("pointerdown", rub);
      c.removeEventListener("pointerleave", leave);
      window.removeEventListener("resize", size);
    };
  }, [paint, brush, threshold]);

  return (
    <div className="scratch" ref={box}>
      {children}
      <canvas ref={cv} className={gone ? "coat gone" : "coat"} role="img" aria-label={label} />
    </div>
  );
}
