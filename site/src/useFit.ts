import { useLayoutEffect, useRef } from "react";

/** Size a one-line title so it spans the frame, capped by width and by height like the reference. */
export function useFit(capVw = 0.19, capVh = 0.34, pad = 0.024) {
  const ref = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const fit = () => {
      const w = el.parentElement!.clientWidth;
      el.style.fontSize = "100px";
      const per = el.scrollWidth / 100;
      const portrait = window.innerHeight > window.innerWidth;
      const size = Math.min((w * (1 - 2 * pad)) / per, w * (portrait ? 0.34 : capVw), window.innerHeight * capVh);
      el.style.fontSize = `${size}px`;
    };
    fit();
    document.fonts?.load('100px "Instrument Serif"').then(fit);
    document.fonts?.load('italic 100px "Instrument Serif"').then(fit);
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [capVw, capVh, pad]);
  return ref;
}
