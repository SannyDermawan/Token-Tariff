import film from "./film.json";

// Draws the camera at any point between two rendered frames. Every frame comes with a depth map, so each pixel is
// moved by the parallax it really has. That keeps the walk backwards steady: no wobble, no double edges.

const VERT = `#version 300 es
in vec2 p; out vec2 at;
void main() { at = p * .5 + .5; at.y = 1. - at.y; gl_Position = vec4(p, 0., 1.); }`;

const FRAG = `#version 300 es
precision highp float;
in vec2 at; out vec4 color;
uniform sampler2D picA, picB, depA, depB;
uniform vec4 rect;              // the picture on the canvas: x, y, width, height as fractions of the canvas
uniform vec3 cam, camA, camB;   // distance from the cloth, camera height, horizon (fraction from the top)
uniform float mixB, fade, flatB; // flatB: only a far away frame has arrived, so show it as one plane, without depth
const float F = 35. / 36.;      // lens over sensor width
const vec3 RED = vec3(1., 0., .0196);

float depth(sampler2D d, vec2 q) { return exp(texture(d, q).r * 4.60517); }

// Where does the point seen at q now appear in a stored frame, and how sure are we?
vec3 walk(sampler2D dep, vec3 c, vec2 v, float back, float z) {
  vec2 s; float zi;
  for (int k = 0; k < 7; k++) {
    zi = z + back;
    s = vec2(.5 + v.x * z / zi, c.z + (F * (c.y - cam.y) + v.y * z) / zi / .5625);
    z = max(mix(z, depth(dep, clamp(s, 0., 1.)) - back, k < 5 ? .85 : .5), .3);
  }
  return vec3(s, abs(log(depth(dep, clamp(s, 0., 1.)) / zi)));
}
vec3 find(sampler2D dep, vec3 c, vec2 q) {
  float back = c.x - cam.x;
  vec2 v = vec2(q.x - .5, (q.y - cam.z) * .5625);
  // start once from the nearest surface around this pixel, so thin things in front keep their outline
  vec2 far = vec2(.5 + v.x * .9, c.z + v.y * .9 / .5625) - q; // direction the picture moves in
  far *= clamp(abs(back) / max(depth(dep, q), .5), 0., .12) * 10.;
  float here = depth(dep, clamp(q, 0., 1.)), nearest = here;
  for (int k = -3; k <= 3; k++) nearest = min(nearest, depth(dep, clamp(q + far * float(k) * .5, 0., 1.)));
  vec3 a = walk(dep, c, v, back, max(nearest - back, .3));
  if (a.z > .02) { vec3 b = walk(dep, c, v, back, max(here - back, .3)); if (b.z < a.z) a = b; }
  vec2 o = max(max(-a.xy, a.xy - 1.), 0.);
  return vec3(a.xy, exp(-a.z * 60.) * step(max(o.x, o.y), .0008) + .0001);
}

void main() {
  vec2 q = (at - rect.xy) / rect.zw;
  if (q.y < 0.) { color = vec4(RED, 1.); return; }
  if (flatB > .5) {
    float k = cam.x / camB.x;
    vec2 s = vec2(.5 + (q.x - .5) * k, camB.z + (F * (camB.y - cam.y) / camB.x + (q.y - cam.z) * .5625 * k) / .5625);
    vec3 far = texture(picB, clamp(s, 0., 1.)).rgb;
    color = vec4(mix(far, RED, fade * (1. - smoothstep(0., .25, q.y))), 1.);
    return;
  }
  vec3 a = find(depA, camA, q), b = find(depB, camB, q);
  float wa = a.z * (1. - mixB), wb = b.z * mixB;
  vec3 c = (texture(picA, clamp(a.xy, 0., 1.)).rgb * wa + texture(picB, clamp(b.xy, 0., 1.)).rgb * wb) / (wa + wb);
  color = vec4(mix(c, RED, fade * (1. - smoothstep(0., .25, q.y))), 1.);
}`;

type Slot = { pic: WebGLTexture; dep: WebGLTexture; used: number };
export type Rect = { x: number; y: number; w: number; h: number };

export function makeFilm(canvas: HTMLCanvasElement) {
  // Without a graphics chip this drawing is too slow, so the caller falls back to flat pictures. "?gl" forces it, for tests.
  // Asked on a spare canvas, because a canvas that has handed out WebGL cannot draw flat pictures any more.
  if (!new URLSearchParams(location.search).has("gl")) {
    const spare = document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
    const info = spare?.getExtension("WEBGL_debug_renderer_info");
    const chip = spare && info ? String(spare.getParameter(info.UNMASKED_RENDERER_WEBGL)) : "";
    spare?.getExtension("WEBGL_lose_context")?.loseContext();
    if (!spare || /swiftshader|llvmpipe|software|basic render/i.test(chip)) return null;
  }
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance" });
  if (!gl) return null;
  const prog = gl.createProgram()!;
  for (const [type, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]] as const) {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, src);
    gl.compileShader(s);
    gl.attachShader(prog, s);
  }
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(gl.getAttribLocation(prog, "p"));
  gl.vertexAttribPointer(gl.getAttribLocation(prog, "p"), 2, gl.FLOAT, false, 0, 0);
  const u = (n: string) => gl.getUniformLocation(prog, n);
  const loc = { rect: u("rect"), cam: u("cam"), camA: u("camA"), camB: u("camB"), mixB: u("mixB"), fade: u("fade"), flat: u("flatB") };
  ["picA", "picB", "depA", "depB"].forEach((n, i) => gl.uniform1i(u(n), i));

  const slots = new Map<number, Slot>();
  let clock = 0;
  const texture = (im: TexImageSource) => {
    const t = gl.createTexture()!;
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return t;
  };
  const cams = film.dist.map((d, i) => [d, film.height[i], film.horizon[i]] as const);

  return {
    has: (i: number) => slots.has(i),
    /** Upload one frame. Keeps the 14 most recently used ones on the graphics card. */
    put(i: number, pic: TexImageSource, dep: TexImageSource) {
      gl.activeTexture(gl.TEXTURE4);
      slots.set(i, { pic: texture(pic), dep: texture(dep), used: ++clock });
      if (slots.size > 14) {
        const [old, s] = [...slots].sort((a, b) => a[1].used - b[1].used)[0];
        gl.deleteTexture(s.pic);
        gl.deleteTexture(s.dep);
        slots.delete(old);
      }
    },
    size() { gl.viewport(0, 0, canvas.width, canvas.height); },
    /** Show camera position f from stored frames i and j (they may be the same). */
    draw(f: number, i: number, j: number, r: Rect, W: number, H: number, fade: boolean, flat: boolean) {
      const a = slots.get(i), b = slots.get(j);
      if (!a || !b) return false;
      a.used = b.used = ++clock;
      [a.pic, b.pic, a.dep, b.dep].forEach((t, k) => { gl.activeTexture(gl.TEXTURE0 + k); gl.bindTexture(gl.TEXTURE_2D, t); });
      const lo = Math.min(cams.length - 2, Math.floor(f)), m = f - lo, c = cams[lo].map((v, k) => v + (cams[lo + 1][k] - v) * m);
      gl.uniform4f(loc.rect, r.x / W, r.y / H, r.w / W, r.h / H);
      gl.uniform3f(loc.cam, c[0], c[1], c[2]);
      gl.uniform3f(loc.camA, ...cams[i]);
      gl.uniform3f(loc.camB, ...cams[j]);
      gl.uniform1f(loc.mixB, i === j ? 0 : Math.min(1, Math.max(0, (f - i) / (j - i))));
      gl.uniform1f(loc.fade, fade ? 1 : 0);
      gl.uniform1f(loc.flat, flat ? 1 : 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      return true;
    },
  };
}
