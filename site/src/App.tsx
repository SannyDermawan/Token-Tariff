import Lenis from "lenis";
import { useEffect, useRef, useState } from "react";
import { Film } from "./Film.tsx";
import { Gate } from "./Gate.tsx";
import { After } from "./After.tsx";
import { Try } from "./Try.tsx";

export function App() {
  const [open, setOpen] = useState(() => location.hash.length > 1 || new URLSearchParams(location.search).has("skip"));
  const lenis = useRef<Lenis | null>(null);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const l = new Lenis({ autoRaf: true, lerp: 0.12, anchors: true });
    lenis.current = l;
    return () => l.destroy();
  }, []);
  useEffect(() => { document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: "instant" }); }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("locked", !open);
    if (open) lenis.current?.start(); else { lenis.current?.stop(); scrollTo(0, 0); }
  }, [open]);

  return (
    <>
      {!open && <Gate onOpen={() => setOpen(true)} />}
      <main inert={!open}>
        <Film started={open} onBack={() => { scrollTo(0, 0); setOpen(false); }} />
        <Try />
        <After />
      </main>
    </>
  );
}
