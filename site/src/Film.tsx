import { useEffect, useMemo, useRef, useState } from "react";
import film from "./film.json";
import { makeFilm } from "./filmgl.ts";
import { LINKS } from "./links.ts";
import { n0, sec, signed, summary, v1, v1Done } from "./data.ts";
import { useFit } from "./useFit.ts";

// The captions follow the finished result. While v1 is still running they claim nothing.
const all = v1Done ? v1!.overall : null, low = all?.tariff.tokens_pct_ci95?.[0] ?? 0;
const dearer = !!all && low > 0, wronger = !!all && all.id.wrong > all.en.wrong;
const quiet = !!all && (all.id.silent_wrong + all.en.silent_wrong) * 2 > all.id.wrong + all.en.wrong;
const ending = dearer ? "The second one cost more." : wronger ? `The second one came back wrong ${(all!.tariff.sign_test_p ?? 1) < 0.05 ? "more" : "a little more"} often.` : "What does the second one cost?";
const CHAPTERS = [
  { a: "The Language", b: "Tax", text: `Same question, asked twice. Once in English, once in Indonesian. ${ending}` },
  { a: "The", b: "Question", text: "Thirty questions about passports, IDs and fees. Each one written twice, meaning for meaning." },
  { a: "The", b: "Watcher", text: "Sentry recorded every model call, every tool call, every token." },
  { a: "The", b: "Sixty", text: "Two languages, three models. Same tools, same answers expected." },
  { a: "The", b: "Receipt", text: dearer ? "Every run left a receipt. The Indonesian ones were longer."
    : quiet ? "Every run left a receipt. Most of the wrong ones looked perfectly fine." : "Every run leaves a receipt. One for each language." },
  { a: "The", b: "Tariff", text: "Here is the bill, the mistakes behind it, and the fix." },
];

// Points on the first frame, as fractions of the 16:9 picture, and what each box measures there.
const o = v1?.overall;
const BOXES: { u: number; v: number; s: number; label: string }[] = [
  { u: 0.082, v: 0.425, s: 1.0, label: o ? `EN ${n0(o.en.tokens_per_run)}` : "EN" },
  { u: 0.176, v: 0.315, s: 0.85, label: o ? `${o.pairs} pairs` : "30" },
  { u: 0.27, v: 0.515, s: 1.1, label: o ? `ID ${n0(o.id.tokens_per_run)}` : "ID" },
  { u: 0.165, v: 0.655, s: 0.9, label: o ? `EN ${o.en.wrong} wrong` : "tool" },
  { u: 0.395, v: 0.525, s: 1.15, label: o ? signed(o.tariff.tokens_pct) : "token" },
  { u: 0.575, v: 0.635, s: 0.95, label: o ? sec(o.en.median_model_latency_s) : "time" },
  { u: 0.855, v: 0.47, s: 1.2, label: o ? sec(o.id.median_model_latency_s) : "time" },
  { u: 0.81, v: 0.665, s: 1.0, label: o ? `${o.id.silent_wrong} silent` : "tool" },
  { u: 0.925, v: 0.60, s: 0.85, label: o ? `ID ${o.id.wrong} wrong` : "answer" },
];
const LINES: [number, number][] = [[0, 2], [1, 4], [2, 5], [3, 4], [4, 6], [5, 7], [6, 8]];

declare const __FRAMES__: number[]; // the rendered frames that exist, listed at build time
const src = (i: number, dir = "film") => `/${dir}/${String(i).padStart(4, "0")}.webp`;
const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));

function Title({ a, b, on }: { a: string; b: string; on: boolean }) {
  const ref = useFit();
  return (
    <h2 className={on ? "giant on" : "giant"} aria-hidden={!on}>
      <span ref={ref as never}>{a} <em>{b}</em></span>
    </h2>
  );
}

export function Film({ started, onBack }: { started: boolean; onBack: () => void }) {
  const track = useRef<HTMLDivElement>(null), stage = useRef<HTMLCanvasElement>(null), marks = useRef<HTMLCanvasElement>(null);
  const [chapter, setChapter] = useState(0);
  const last = film.frames - 1;

  useEffect(() => {
    const c = stage.current!, m = marks.current!, gl = makeFilm(c), ctx = gl ? null : c.getContext("2d")!, mx = m.getContext("2d")!;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const img: (HTMLImageElement | null)[] = Array(film.frames).fill(null), dep: (HTMLImageElement | null)[] = Array(film.frames).fill(null);
    let W = 0, H = 0, d = 1, now = 0, drawn = -1, raf = 0, dead = false, t0 = 0, lastMark = "";

    // Coarse frames first, then the gaps, so any scroll position has something close to show.
    const order = [0, ...[24, 8, 4, 2, 1].flatMap((s) => Array.from({ length: Math.floor(last / s) + 1 }, (_, i) => i * s))]
      .filter((x, i, a) => a.indexOf(x) === i && __FRAMES__.includes(x));
    let next = 0;
    const load = () => {
      if (dead || next >= order.length) return;
      const i = order[next++], im = new Image(), z = new Image();
      let left = gl ? 2 : 1;
      const one = () => { if (--left) return; img[i] = im; dep[i] = z; drawn = -1; load(); };
      im.decoding = z.decoding = "async";
      im.onload = z.onload = one;
      im.onerror = load;
      im.src = src(i);
      if (gl) z.src = src(i, "film-depth");
    };
    load();
    const more = setTimeout(() => { for (let k = 0; k < 5; k++) load(); }, 300);

    const near = (i: number) => {
      for (let k = 0; k <= last; k++) { if (img[i + k]) return i + k; if (img[i - k]) return i - k; }
      return -1;
    };
    // Portrait opens on a smaller picture, set on the laptop and the phone, and grows to full bleed while
    // everything above it is still plain red.
    const grow = (f: number) => { const u = W / H < 1 ? clamp(f / 14) : 1; return u * u * (3 - 2 * u); };
    const focus = (f: number) => 0.5 + 0.18 * (1 - grow(f));
    const at = (f: number, a: number[]) => { const i = Math.min(last - 1, Math.floor(f)); return a[i] + (a[i + 1] - a[i]) * (f - i); };
    const cover = (f: number) => {
      const s = Math.max(W / 16, (H * (0.52 + 0.48 * grow(f))) / 9), w = 16 * s, h = 9 * s;
      return { w, h, x: clamp(W / 2 - focus(f) * w, W - w, 0), y: H - h };
    };
    // ---- with WebGL: pictures are decoded off the main thread, a few at a time, around where the camera is
    const busy = new Set<number>(), ready: { i: number; pic: ImageBitmap; dep: ImageBitmap }[] = [];
    const fetchNear = (f: number) => {
      if (busy.size > 3) return;
      const want = order.filter((i) => img[i] && !gl!.has(i) && !busy.has(i) && (i % 24 === 0 || Math.abs(i - f) < 6))
        .sort((a, b) => Math.abs(a - f) - Math.abs(b - f)).slice(0, 4 - busy.size);
      for (const i of want) {
        busy.add(i);
        Promise.all([createImageBitmap(img[i]!), createImageBitmap(dep[i]!)])
          .then(([pic, dep]) => ready.push({ i, pic, dep })).catch(() => busy.delete(i));
      }
    };
    const paint = (f: number) => {
      const on = order.filter((i) => gl!.has(i));
      if (!on.length) return false;
      const j = Math.min(...on.filter((i) => i >= f), Infinity), i = Math.max(...on.filter((i) => i <= f), -Infinity);
      // Depth only bridges a short gap. While the pictures in between are still loading, a wider one stands in
      // as a flat plane, and with none ahead the camera waits where it is.
      const ahead = Number.isFinite(j), hi = ahead ? j : i, lo = Number.isFinite(i) ? i : j, pos = ahead ? f : i, r = cover(pos);
      return gl!.draw(pos, lo, hi, r, W, H, r.y > 0.5, ahead && hi - lo > 8);
    };

    // ---- without WebGL: one stored picture at a time, scaled about the vanishing point
    const put = (i: number, f: number, alpha: number) => {
      const im = img[i];
      if (!im || !ctx) return;
      const D = at(f, film.dist), k = film.dist[i] / D, r = cover(f), cx = r.x + r.w / 2;
      const hz = r.y + r.h * at(f, film.horizon) + (r.w * 35 / 36) * (at(f, film.height) - film.height[i]) / D;
      ctx.globalAlpha = alpha;
      ctx.drawImage(im, cx - (r.w * k) / 2, hz - r.h * k * film.horizon[i], r.w * k, r.h * k);
    };
    const drawFlat = (f: number) => {
      if (!ctx) return;
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#FF0005";
      ctx.fillRect(0, 0, W, H);
      let k = Math.ceil(f);
      while (k <= last && !img[k]) k++;
      if (k > last) k = near(Math.floor(f));
      if (k >= 0) put(k, f, 1);
      ctx.globalAlpha = 1;
    };
    const draw = (f: number) => (gl ? paint(f) : (drawFlat(f), true));

    const drawMarks = (f: number, t: number) => {
      const fade = clamp(1 - (f - 1) / 6);
      m.style.opacity = String(fade);
      if (!fade || !img[0]) return;
      const key = `${W}x${H}:${Math.min(t, 2000).toFixed(0)}`;
      if (key === lastMark) return;
      lastMark = key;
      mx.clearRect(0, 0, W, H);
      const r = cover(0), side = clamp(W * 0.047, 42, 74), pad = 10;
      const pos = BOXES.map((b) => {
        const s = Math.max(side * b.s, mx.measureText(b.label).width + 12);
        const raw = r.x + b.u * r.w;
        return { ...b, s, seen: raw > -s * 0.2 && raw < W + s * 0.2, x: clamp(r.x + b.u * r.w, pad + s / 2, W - pad - s / 2), y: r.y + b.v * r.h };
      });
      if (W < H) { // on a phone, keep only boxes that do not cover each other, the answers first
        const kept: typeof pos = [];
        for (const b of [8, 5, 3, 7, 6, 4, 2, 0, 1].map((i) => pos[i])) {
          b.seen &&= kept.every((k) => Math.max(Math.abs(k.x - b.x), Math.abs(k.y - b.y)) > (k.s + b.s) / 2 + 4);
          if (b.seen) kept.push(b);
        }
      }
      const shown = (i: number) => (!pos[i].seen ? 0 : calm ? 1 : clamp((t - i * 60) / 260));
      mx.strokeStyle = "rgba(255,255,255,.75)";
      mx.lineWidth = 1.2;
      for (const [a, b] of LINES) {
        const k = Math.min(shown(a), shown(b));
        if (!k) continue;
        mx.beginPath();
        mx.moveTo(pos[a].x, pos[a].y);
        mx.lineTo(pos[a].x + (pos[b].x - pos[a].x) * k, pos[a].y + (pos[b].y - pos[a].y) * k);
        mx.stroke();
      }
      const small = document.createElement("canvas");
      small.width = small.height = 5;
      const sc = small.getContext("2d")!;
      sc.imageSmoothingQuality = "high";
      const im = img[0]!, px = im.naturalWidth / r.w;
      pos.forEach((b, i) => {
        const k = shown(i);
        if (!k) return;
        mx.globalAlpha = k;
        sc.drawImage(im, (b.x - b.s / 2 - r.x) * px, (b.y - b.s / 2 - r.y) * px, b.s * px, b.s * px, 0, 0, 5, 5);
        mx.imageSmoothingEnabled = false;
        mx.drawImage(small, b.x - b.s / 2, b.y - b.s / 2, b.s, b.s);
        mx.fillStyle = "rgba(255,255,255,.1)";
        mx.fillRect(b.x - b.s / 2, b.y - b.s / 2, b.s, b.s);
        mx.strokeStyle = "rgba(255,255,255,.92)";
        mx.lineWidth = 1.2;
        mx.strokeRect(b.x - b.s / 2, b.y - b.s / 2, b.s, b.s);
        // numbers count up to the measured value
        const label = b.label.replace(/[\d,]*\.?\d+/, (s) => {
          const v = Number(s.replace(/,/g, "")), p = s.split(".")[1]?.length ?? 0, e = calm ? 1 : clamp((t - i * 60) / 900);
          const out = v * (1 - (1 - e) ** 3);
          return p ? out.toFixed(p) : n0(out);
        });
        mx.fillStyle = "#fff";
        mx.shadowColor = "rgba(0,0,0,.55)";
        mx.shadowBlur = 5;
        mx.fillText(label, b.x, b.y + 1);
        mx.shadowBlur = 0;
        mx.globalAlpha = 1;
      });
    };

    let sharp = 1.5, slow = 0; // on a weak graphics chip the picture gets softer instead of stuttering
    const size = () => {
      // the box, not the window: on phones the window grows and shrinks with the address bar while you scroll
      const box = c.parentElement!.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, sharp);
      if (Math.abs(box.width - W) < 1 && Math.abs(box.height - H) < 1 && dpr === d) return;
      W = box.width; H = box.height; d = dpr;
      for (const x of [c, m]) { x.width = Math.round(W * d); x.height = Math.round(H * d); }
      gl?.size();
      if (ctx) { ctx.setTransform(d, 0, 0, d, 0, 0); ctx.imageSmoothingQuality = "high"; }
      mx.setTransform(d, 0, 0, d, 0, 0);
      mx.font = `700 ${clamp(W * 0.0088, 10, 13)}px "JetBrains Mono Variable", monospace`;
      mx.textAlign = "center";
      mx.textBaseline = "middle";
      drawn = -1; lastMark = "";
    };
    size();
    document.fonts?.load('700 12px "JetBrains Mono Variable"').then(() => { lastMark = ""; });
    addEventListener("resize", size);

    let before = 0;
    const tick = (time: number) => {
      raf = requestAnimationFrame(tick);
      const r = track.current!.getBoundingClientRect();
      if (r.bottom < 0) return;
      const run = r.height - H, hold = H * 0.7; // the last picture stays a little before the page moves on
      const want = clamp(-r.top / (run - hold)) * last;
      const gap = time - before, dt = Math.min(50, gap);
      before = time;
      now = calm ? want : now + (want - now) * (1 - Math.exp(-dt / 110)); // the same glide on 60 and 120 Hz screens
      if (Math.abs(want - now) < 0.01) now = want;
      if (started && !t0) t0 = time;
      if (gl) {
        const next = ready.shift(); // at most one upload per screen refresh
        if (next) { gl.put(next.i, next.pic, next.dep); next.pic.close(); next.dep.close(); busy.delete(next.i); drawn = -1; }
        fetchNear(now);
      }
      if (Math.abs(now - drawn) > 0.0005 && draw(now)) {
        drawn = now;
        if (gl && gap < 150) slow = slow * 0.95 + gap * 0.05; // about 17 at 60 pictures a second
        if (slow > 26 && sharp > 0.75) { sharp = sharp > 1 ? 1 : 0.75; slow = 0; size(); }
        c.dataset.frame = now.toFixed(2);
        setChapter(clamp(Math.floor(now / 24 + 0.5), 0, 5));
      }
      drawMarks(now, t0 ? time - t0 - 350 : 0);
    };
    raf = requestAnimationFrame(tick);
    return () => { dead = true; cancelAnimationFrame(raf); clearTimeout(more); removeEventListener("resize", size); };
  }, [started]);

  const list = useMemo(() => BOXES.map((b) => b.label).join(", "), []);
  return (
    <section className="track" ref={track} id="film">
      <div className="screen">
        <img className="first" src={src(0)} alt="" fetchPriority="high" />
        <canvas className="stage" ref={stage} role="img" aria-label="A desk with a laptop and a phone in front of a red cloth. As you scroll the camera backs away through a hall of sixty desks, a doorway and a gallery." />
        <canvas className="marks" ref={marks} aria-hidden="true" />
        {o && <p className="sr">Measured on this frame: {list}</p>}
        <header className="bar">
          <div className="home">
            <button className="back" onClick={onBack} aria-label="Back to the ticket">
              <svg viewBox="0 0 24 24" width="20" height="20"><path d="M20 12H5m6-6-6 6 6 6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </button>
            <a className="mark" href="#film">TT</a>
          </div>
          <div className="ways"><a className="pill ask" href="#try"><span>Try the agent</span></a>
          <a className="pill" href={LINKS.github} target="_blank" rel="noreferrer">
            <span>GitHub</span>
            <i><svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M2 10 10 2M4 2h6v6" fill="none" stroke="currentColor" strokeWidth="1.4" /></svg></i>
          </a></div>
        </header>
        {CHAPTERS.map((ch, i) => <p key={ch.b} className={i === chapter ? "lede on" : "lede"} aria-hidden={i !== chapter}>{ch.text}</p>)}
        {o && !v1Done && <p className={chapter === 0 ? "early on" : "early"}>Preliminary: {o.pairs} of {summary.tasks * summary.plan.models.length * summary.plan.repeats} pairs measured</p>}
        <div className={chapter === 0 ? "cue on" : "cue"} aria-hidden="true">scroll<i /></div>
        <div className="foot">{CHAPTERS.map((ch, i) => <Title key={ch.b} a={ch.a} b={ch.b} on={started && i === chapter} />)}</div>
      </div>
    </section>
  );
}
