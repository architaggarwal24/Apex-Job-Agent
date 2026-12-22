// src/film/world.js - the night the page flies through, drawn live (no video, no images).
//
// One valley of contour lines under one peak: the Apex mark at full size, with its amber
// lamp at the foot. Job listings are paper slips. The same slips are the wind, the storm,
// the wall behind the board, the air that hangs still while Apex waits for you, the stream
// over the summit once you say yes, and the mark at the end.
//
// The page drives it with set({ s, clock, ... }) (film.js). Everything per slip happens in
// the vertex shader, so a frame costs the same however many are flying.
import {
  WebGLRenderer, Scene, PerspectiveCamera, ShaderMaterial, BufferGeometry, BufferAttribute, PlaneGeometry,
  InstancedBufferGeometry, InstancedBufferAttribute, Mesh, Points, Color, Vector3, Vector4, Vector2, DoubleSide,
  ColorManagement, LinearSRGBColorSpace, CatmullRomCurve3,
} from 'three'

ColorManagement.enabled = false

const PEAK = new Vector3(0, 0, -140), PEAK_H = 62, PEAK_R = 50
export const LAMP = new Vector3(0, 7, -88)

// ── the ground ─────────────────────────────────────────────────────
const hash = (x, y) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s) }
function noise(x, y) {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf)
  const a = hash(xi, yi), b = hash(xi + 1, yi), c = hash(xi, yi + 1), d = hash(xi + 1, yi + 1)
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v
}
const fbm = (x, y) => noise(x, y) * 0.55 + noise(x * 2.1 + 9, y * 2.1) * 0.28 + noise(x * 4.3, y * 4.3 + 4) * 0.17
const step01 = (x, a, b) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t) }
function ground(x, z) {
  const d = Math.hypot(x, z - PEAK.z) / PEAK_R
  // the peak keeps straight sides, so from the valley it reads as the mark
  const peak = Math.max(0, 1 - d) * PEAK_H * (0.93 + 0.14 * fbm(x * 0.09, z * 0.09))
  const walls = step01(Math.abs(x), 16, 95) * (10 + 40 * fbm(x * 0.022 + 3, z * 0.022))
  const floor = fbm(x * 0.05, z * 0.05) * 4.5
  return floor + walls * step01(d, 0.75, 1.7) + peak
}

const GROUND_V = `
  uniform float uRise; varying vec3 vP; varying float vD;
  void main() {
    vec3 p = position;
    float near = 1.0 - smoothstep(0.0, 1.0, (distance(p.xz, vec2(0.0, 30.0)) / 340.0));
    p.y *= smoothstep(0.0, 1.0, clamp(uRise * 1.7 - (1.0 - near) * 0.7, 0.0, 1.0));
    vP = p; vec4 mv = modelViewMatrix * vec4(p, 1.0); vD = -mv.z; gl_Position = projectionMatrix * mv;
  }`
const CLEAR = `
  uniform vec4 uClear; uniform float uClearK; uniform vec2 uRes;
  float clearAt() {                      // 1 where words sit: the world dims itself there
    vec2 q = abs(gl_FragCoord.xy / uRes - uClear.xy) - uClear.zw;
    return uClearK * (1.0 - smoothstep(-0.02, 0.16, max(q.x, q.y)));
  }`
const GROUND_F = `
  uniform vec3 uBg, uInk, uCall; uniform float uTime, uLamp, uPulse, uFog, uLine; uniform vec3 uLampAt;
  varying vec3 vP; varying float vD; ${CLEAR}
  void main() {
    float rise = 1.55;
    float h = vP.y / rise - uTime * 0.16;                       // the lines climb, always, towards the top
    float w = fwidth(h);
    float major = 1.0 - smoothstep(0.0, 1.0, abs(fract(h - 0.5) - 0.5) / max(w * 1.15, 1e-4));
    major *= 1.0 - smoothstep(0.35, 0.95, w);
    float fog = 1.0 - smoothstep(uFog * 0.25, uFog, vD);
    float d = distance(vP, uLampAt);
    float lit = uLamp * exp(-d * 0.055);
    float ring = uPulse > 0.0 ? smoothstep(9.0, 0.0, abs(d - uPulse * 210.0)) * (1.0 - uPulse) : 0.0;
    vec3 col = uBg * (1.0 - 0.10 * fog);
    vec3 line = mix(uInk, uCall, clamp(lit * 1.7 + ring, 0.0, 1.0));
    float a = major * (uLine * fog + lit * 0.9 + ring);
    a = clamp(a, 0.0, 1.0) * (1.0 - 0.72 * clearAt());
    gl_FragColor = vec4(mix(col, line, a), 1.0);
  }`

// ── the slips ──────────────────────────────────────────────────────
// modes: 0 wind, 1 storm, 2 wall, 3 stream over the summit, 4 the mark
const SLIP_V = `
  attribute vec4 aSeed; attribute vec4 aMark; attribute vec2 aCell;
  uniform float uTime, uMix, uCamZ, uSize, uOpen, uGust; uniform int uFrom, uTo; uniform vec3 uPeak, uEye;
  varying vec2 vUv; varying vec3 vN; varying float vD, vTone, vMark; varying vec4 vSeed;
  mat3 rot(vec3 a, float t) { a = normalize(a); float c = cos(t), s = sin(t), k = 1.0 - c;
    return mat3(k*a.x*a.x+c, k*a.x*a.y-s*a.z, k*a.x*a.z+s*a.y, k*a.x*a.y+s*a.z, k*a.y*a.y+c, k*a.y*a.z-s*a.x, k*a.x*a.z-s*a.y, k*a.y*a.z+s*a.x, k*a.z*a.z+c); }
  vec4 place(int m) {                                          // xyz, and w = how loose it tumbles
    vec4 r = aSeed; float t = uTime;
    if (m == 0) {
      float L = 190.0, sp = 9.0 + r.w * 11.0;
      float z = uCamZ + 16.0 - mod(r.z * L - t * sp, L);
      float x = (r.x - 0.5) * 120.0 + sin(t * 0.45 + r.w * 30.0 + z * 0.05) * 5.0 + uGust * (r.y - 0.3) * 16.0;
      x += sign(x) * 3.5;
      float y = 5.0 + pow(r.y, 1.4) * 46.0 + sin(t * 0.8 + r.x * 40.0) * 1.6;
      return vec4(x, y, z, 1.0);
    }
    if (m == 1) {
      float h = fract(r.y + t * 0.035), a = r.x * 6.2832 + t * (0.9 - h * 0.45) + h * 7.0;
      float rad = 5.0 + h * 30.0 + r.z * 7.0;
      return vec4(cos(a) * rad, 2.0 + h * 42.0, -46.0 + sin(a) * rad * 0.8, 1.0);
    }
    if (m == 2) return vec4((aCell.x) * 3.1, 15.0 + aCell.y * 4.1, -44.0, 0.0);
    if (m == 3) {
      float u = fract(r.x + t * (0.045 + r.w * 0.03));
      float up = smoothstep(0.0, 0.42, u);
      float z = mix(-88.0, -330.0, u);
      float y = mix(7.0, 70.0, up) + sin(u * 9.0 + r.w * 6.0) * 3.0 + (r.y - 0.5) * (4.0 + u * 34.0) - max(0.0, u - 0.45) * 46.0;
      float x = (r.z - 0.5) * (4.0 + u * 90.0) + sin(u * 6.2832 + r.w * 6.2832) * (2.0 + u * 12.0);
      return vec4(x, y, z, 1.0);
    }
    return vec4(aMark.xyz + vec3(sin(t * 0.7 + r.x * 20.0), cos(t * 0.6 + r.y * 20.0), sin(t * 0.5 + r.z * 9.0)) * 0.35, 0.12);
  }
  void main() {
    float d = aSeed.w * 0.45, k = smoothstep(d, d + 0.55, uMix);
    vec4 a = place(uFrom), b = place(uTo), p = mix(a, b, k);
    p.y += sin(k * 3.1416) * 7.0 * (aSeed.y - 0.2);
    vec3 q = position; q.z += sin((uv.y + aSeed.x * 3.0) * 3.0 + uTime * 3.0) * 0.09 * p.w;
    float isWall = (uFrom == 2 ? 1.0 - k : 0.0) + (uTo == 2 ? k : 0.0);
    // the wall is a flap board: rows of cards turn over in waves
    float wave = fract(uTime * 0.16 - aCell.x * 0.012 - aCell.y * 0.045 + step(0.8, aSeed.z) * aSeed.w);
    float flip = smoothstep(0.0, 0.10, wave) * 6.2832 * isWall;
    mat3 R = rot(aSeed.yzx - 0.5 + 0.01, (uTime * (0.6 + aSeed.w * 1.5) + aSeed.x * 40.0) * p.w);
    mat3 F = rot(vec3(1.0, 0.0, 0.0), flip);
    q = R * F * q; vN = R * F * normal;
    float isMark = (uFrom == 4 ? 1.0 - k : 0.0) + (uTo == 4 ? k : 0.0);
    float size = uSize * mix(mix(0.72 + aSeed.w * 0.6, 1.0, isWall), 0.62, isMark) * uOpen;
    vec3 w = p.xyz + q * size;
    vec4 mv = viewMatrix * vec4(w, 1.0);
    vUv = uv; vD = -mv.z; vSeed = aSeed; vTone = aMark.w; vMark = isMark; gl_Position = projectionMatrix * mv;
  }`
const SLIP_F = `
  uniform vec3 uBg, uInk, uPaper, uRule, uCall, uAcc, uTalk, uGrn, uSun; uniform float uFog, uDim, uDawn;
  varying vec2 vUv; varying vec3 vN; varying float vD, vTone, vMark; varying vec4 vSeed; ${CLEAR}
  float bar(vec2 u, float x0, float x1, float y, float h) { return step(x0, u.x) * step(u.x, x1) * step(y, u.y) * step(u.y, y + h); }
  void main() {
    vec3 n = normalize(vN);
    float lightK = 0.46 + 0.54 * abs(dot(n, normalize(vec3(0.25, 0.55, 0.8))));
    vec3 col = uPaper * lightK;
    float near = 1.0 - smoothstep(10.0, 62.0, vD);
    vec2 u = vUv;
    float ink = bar(u, 0.10, 0.45 + vSeed.x * 0.35, 0.80, 0.075);
    float soft = bar(u, 0.10, 0.90, 0.60, 0.03) + bar(u, 0.10, 0.82, 0.50, 0.03) + bar(u, 0.10, 0.55 + vSeed.y * 0.3, 0.40, 0.03);
    float tag = bar(u, 0.10, 0.24, 0.12, 0.09);
    vec3 stage = vSeed.z < 0.45 ? uAcc : vSeed.z < 0.7 ? uCall : vSeed.z < 0.87 ? uTalk : uGrn;
    col = mix(col, uRule, clamp(ink + soft * 0.45, 0.0, 1.0) * near);
    col = mix(col, stage, tag * near);
    col = mix(col, uCall, step(0.5, vTone) * vMark);
    col = mix(col, uSun * lightK, uDawn * 0.35 * (1.0 - step(0.5, vTone) * vMark));
    float fog = smoothstep(uFog * 0.3, uFog, vD);
    float keep = (1.0 - fog) * uDim * (1.0 - 0.94 * clearAt()) * smoothstep(1.5, 7.0, vD);
    if (keep < 0.02) discard;
    gl_FragColor = vec4(col, keep);
  }`

const SKY_V = `varying vec3 vW; void main() { vW = position; vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0); gl_Position = p.xyww; }`
const SKY_F = `
  uniform vec3 uBg, uSky, uSun; uniform float uDawn; varying vec3 vW;
  void main() {
    vec3 d = normalize(vW); float h = clamp(d.y, 0.0, 1.0);
    vec3 c = mix(uBg, uSky, smoothstep(0.02, 0.75, h));
    float band = exp(-h * 5.2) * uDawn;
    gl_FragColor = vec4(mix(c, uSun, band * 0.72), 1.0);
  }`
const STAR_V = `attribute float aS; uniform float uTime, uPx; varying float vA;
  void main() { vA = 0.35 + 0.65 * abs(sin(uTime * (0.3 + aS) + aS * 60.0)); vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0); gl_Position = p.xyww; gl_PointSize = uPx * (1.0 + aS * 1.6); }`
const STAR_F = `uniform vec3 uInk; uniform float uStars; varying float vA; ${CLEAR}
  void main() { if (length(gl_PointCoord - 0.5) > 0.5) discard; gl_FragColor = vec4(uInk, vA * uStars * (1.0 - 0.9 * clearAt())); }`
const LAMP_V = `uniform float uPx; void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv; gl_PointSize = uPx * 3400.0 / max(6.0, -mv.z); }`
const LAMP_F = `uniform vec3 uCall; uniform float uLamp; void main() { float r = length(gl_PointCoord - 0.5) * 2.0;
  float core = 1.0 - smoothstep(0.17, 0.20, r), fall = pow(max(0.0, 1.0 - r), 3.0) * 0.45; gl_FragColor = vec4(uCall, clamp(core + fall, 0.0, 1.0) * uLamp); }`

const LOOKS = {
  dark: { bg: '#111517', sky: '#070a0c', ink: '#c3ccc4', paper: '#e8ece6', rule: '#39434a', call: '#f0ae2e', acc: '#5b86ea', talk: '#3aa3af', grn: '#48a878', sun: '#e8a23a', line: 0.42, stars: 0.75 },
  light: { bg: '#e9ece7', sky: '#cfd8d6', ink: '#14181a', paper: '#ffffff', rule: '#5a655f', call: '#e9a21a', acc: '#234fb8', talk: '#0b626c', grn: '#17633f', sun: '#f3bd62', line: 0.34, stars: 0 },
}

// ── the flight: where the camera is at each point of the page (s) ──
const PATH = [
  // s, position, looks at
  [0, [14, 8, 44], [-74, 12, -140]],
  [0.5, [5, 11, 22], [-24, 17, -110]],
  [1.0, [0, 15, 4], [0, 16, -44]],
  [1.8, [0, 15, -2], [0, 15, -44]],
  [2.12, [0, 13, -34], [0, 14, -90]],
  [2.6, [-7, 11, -40], [3, 17, -130]],
  [2.93, [0, 13, -12], [0, 32, -140]],
  [3.15, [0, 15, 12], [0, 38, -140]],
  [3.8, [0, 15, 8], [0, 38, -140]],
  [4.15, [-46, 30, -74], [4, 42, -142]],
  [4.8, [-78, 44, -128], [6, 44, -160]],
  [5.2, [-70, 48, -196], [0, 38, -170]],
  [5.9, [-48, 40, -238], [0, 36, -150]],
  [6.5, [-26, 34, -262], [0, 36, -140]],
  [7.5, [-10, 27, -276], [0, 38, -140]],
  [8.0, [0, 25, -288], [0, 34, -140]],
  [9.0, [0, 26, -294], [0, 26, -140]],
]
const SMS = [[0, 1, 0.62, 1.02], [1, 2, 1.02, 1.32], [2, 0, 1.98, 2.35], [0, 3, 3.92, 4.4], [3, 0, 5.0, 5.5], [0, 4, 7.55, 8.3]]

export function createWorld(canvas, { small = false } = {}) {
  const gl = new WebGLRenderer({ canvas, antialias: !small, powerPreference: 'high-performance', alpha: false })
  gl.outputColorSpace = LinearSRGBColorSpace
  const scene = new Scene()
  const cam = new PerspectiveCamera(50, 1, 0.5, 700)
  const U = {
    uTime: { value: 0 }, uRise: { value: 0 }, uLamp: { value: 0 }, uPulse: { value: 0 }, uFog: { value: 260 }, uLine: { value: 0.4 }, uStars: { value: 1 },
    uMix: { value: 0 }, uFrom: { value: 0 }, uTo: { value: 0 }, uCamZ: { value: 0 }, uSize: { value: 1 }, uOpen: { value: 0 }, uGust: { value: 0 }, uDim: { value: 1 },
    uDawn: { value: 0 }, uPeak: { value: PEAK }, uEye: { value: cam.position }, uLampAt: { value: LAMP }, uPx: { value: 1 },
    uClear: { value: new Vector4(0.5, 0.5, 0.2, 0.2) }, uClearK: { value: 0 }, uRes: { value: new Vector2(1, 1) },
  }
  const names = { uBg: 'bg', uSky: 'sky', uInk: 'ink', uPaper: 'paper', uRule: 'rule', uCall: 'call', uAcc: 'acc', uTalk: 'talk', uGrn: 'grn', uSun: 'sun' }
  for (const k in names) U[k] = { value: new Color(LOOKS.dark[names[k]]) }
  const mat = (vertexShader, fragmentShader, more = {}) => new ShaderMaterial({ uniforms: U, vertexShader, fragmentShader, ...more })
  const add = (g, m, order) => { const o = new (g.isPts ? Points : Mesh)(g, m); o.frustumCulled = false; o.renderOrder = order; scene.add(o); return o }

  const sky = new PlaneGeometry(2, 2)                          // rebuilt below as a dome of 6 faces' worth of rays
  sky.dispose()
  const dome = new BufferGeometry(), dv = []
  for (let i = 0; i < 24; i++) for (let j = 0; j < 12; j++) {
    const P = (a, b) => { const t = (a / 24) * Math.PI * 2, f = (b / 12) * Math.PI - Math.PI / 2; return [Math.cos(f) * Math.cos(t) * 10, Math.sin(f) * 10, Math.cos(f) * Math.sin(t) * 10] }
    dv.push(...P(i, j), ...P(i + 1, j), ...P(i, j + 1), ...P(i + 1, j), ...P(i + 1, j + 1), ...P(i, j + 1))
  }
  dome.setAttribute('position', new BufferAttribute(new Float32Array(dv), 3))
  add(dome, mat(SKY_V, SKY_F, { side: DoubleSide, depthWrite: false, depthTest: false }), 0)

  const stars = new BufferGeometry(), sp = [], ss = []
  for (let i = 0; i < (small ? 260 : 620); i++) {
    const a = hash(i, 1) * Math.PI * 2, y = 0.06 + hash(i, 2) ** 1.3 * 0.9, r = Math.sqrt(1 - Math.min(0.98, y * y))
    sp.push(Math.cos(a) * r * 10, y * 10, Math.sin(a) * r * 10); ss.push(hash(i, 3))
  }
  stars.setAttribute('position', new BufferAttribute(new Float32Array(sp), 3)); stars.setAttribute('aS', new BufferAttribute(new Float32Array(ss), 1)); stars.isPts = true
  const starObj = add(stars, mat(STAR_V, STAR_F, { transparent: true, depthWrite: false, depthTest: false }), 1)

  const nx = small ? 150 : 240, nz = small ? 220 : 340
  const land = new PlaneGeometry(300, 440, nx, nz); land.rotateX(-Math.PI / 2); land.translate(0, 0, -130)
  const lp = land.attributes.position
  for (let i = 0; i < lp.count; i++) lp.setY(i, ground(lp.getX(i), lp.getZ(i)))
  land.deleteAttribute('normal'); land.deleteAttribute('uv')
  add(land, mat(GROUND_V, GROUND_F, { side: DoubleSide }), 2)

  const N = small ? 1000 : 2600
  const slip = new InstancedBufferGeometry(), card = new PlaneGeometry(1, 1.32, 1, small ? 3 : 5)
  slip.index = card.index; slip.attributes.position = card.attributes.position; slip.attributes.normal = card.attributes.normal; slip.attributes.uv = card.attributes.uv
  slip.instanceCount = N
  const seed = new Float32Array(N * 4), mark = new Float32Array(N * 4), cell = new Float32Array(N * 2)
  const cols = small ? 25 : 52, rows = Math.ceil(N / cols)
  const dots = Math.floor(N * 0.13)
  for (let i = 0; i < N; i++) {
    for (let c = 0; c < 4; c++) seed[i * 4 + c] = hash(i * 1.37 + 3, c * 17.3 + 5)
    cell[i * 2] = (i % cols) - (cols - 1) / 2; cell[i * 2 + 1] = Math.floor(i / cols) - (rows - 1) / 2
    // the mark at its own proportions (LogoMark: 18 wide, 16.5 tall, stroke 3, lamp r 2.75), standing in the dawn
    const a = hash(i, 8), b = hash(i, 9), c = hash(i, 10) - 0.5, K = 1.62, top = 55
    if (i < dots) { const r = Math.sqrt(a) * 2.75 * K, t = b * 6.2832; mark.set([Math.cos(t) * r, top - 13.75 * K + Math.sin(t) * r, -204 + c, 1], i * 4) }
    else { const side = b < 0.5 ? -1 : 1; mark.set([side * (a * 9 + c * 2.6) * K, top - (a * 16.5 - c * 1.4) * K, -204 + (hash(i, 11) - 0.5) * 2, 0], i * 4) }
  }
  slip.setAttribute('aSeed', new InstancedBufferAttribute(seed, 4)); slip.setAttribute('aMark', new InstancedBufferAttribute(mark, 4)); slip.setAttribute('aCell', new InstancedBufferAttribute(cell, 2))
  add(slip, mat(SLIP_V, SLIP_F, { side: DoubleSide, transparent: true }), 4)

  const lamp = new BufferGeometry(); lamp.setAttribute('position', new BufferAttribute(new Float32Array([LAMP.x, LAMP.y, LAMP.z]), 3)); lamp.isPts = true
  const lampObj = add(lamp, mat(LAMP_V, LAMP_F, { transparent: true, depthWrite: false }), 3)

  // the flight, as one smooth curve; time along it is remapped so each stop lands on its s
  const pos = new CatmullRomCurve3(PATH.map(k => new Vector3(...k[1])), false, 'centripetal')
  const look = new CatmullRomCurve3(PATH.map(k => new Vector3(...k[2])), false, 'centripetal')
  const tOf = s => { const n = PATH.length - 1; if (s <= 0) return 0; if (s >= PATH[n][0]) return 1; let i = 0; while (s > PATH[i + 1][0]) i++; return (i + (s - PATH[i][0]) / (PATH[i + 1][0] - PATH[i][0])) / n }

  let w = 1, h = 1, look0 = 'dark', fade = 1
  const from = {}, to = {}
  for (const k in names) { from[k] = new Color(LOOKS.dark[names[k]]); to[k] = from[k].clone() }
  const at = new Vector3(), eye = new Vector3(), proj = new Vector3()

  return {
    resize(cw, ch, dpr) {
      w = cw; h = ch
      gl.setPixelRatio(dpr); gl.setSize(cw, ch, false)
      cam.aspect = cw / ch; cam.fov = cw < ch ? 66 : 50; cam.updateProjectionMatrix()
      U.uRes.value.set(cw * dpr, ch * dpr); U.uPx.value = dpr * (ch / 900)
      U.uSize.value = cw < ch ? 1.15 : 1.25
    },
    look(name, now) { look0 = name; for (const k in names) { from[k].copy(U[k].value); to[k].set(LOOKS[name][names[k]]) } fade = now ? 1 : 0; if (now) for (const k in names) U[k].value.copy(to[k]) },
    // o: s, dt, time, intro 0..1, clear {x,y,w,h,k}, px/py pointer -1..1, gust, sent 0..1, pulse 0..1
    draw(o) {
      const L = LOOKS[look0], s = o.s
      if (fade < 1) { fade = Math.min(1, fade + o.dt * 1.6); for (const k in names) U[k].value.lerpColors(from[k], to[k], fade) }
      U.uLine.value += (L.line * (1 + 0.7 * step01(s, 2.7, 3.1) * (1 - step01(s, 3.9, 4.2))) - U.uLine.value) * 0.1; U.uStars.value += (L.stars - U.uStars.value) * 0.1
      const t = tOf(s)
      pos.getPoint(t, eye); look.getPoint(t, at)
      const lift = 1 - o.intro
      eye.y += lift * 34; eye.z += lift * 30; at.y -= lift * 6
      const sway = 1 - o.still
      eye.x += Math.sin(o.time * 0.21) * 1.3 * sway + o.px * 2.4 * sway; eye.y += Math.sin(o.time * 0.27) * 0.6 * sway - o.py * 1.2 * sway
      if (w < h) { at.x *= 0.25; eye.x *= 0.7 }                 // a tall screen looks straight at the peak
      cam.position.copy(eye); cam.lookAt(at)
      cam.rotateZ(Math.sin(o.time * 0.17) * 0.008 * sway + o.bank)
      let a = SMS[0][0], b = a, k = 0
      for (const m of SMS) if (s >= m[2]) { a = m[0]; b = m[1]; k = Math.min(1, (s - m[2]) / (m[3] - m[2])) }
      if (o.sent > 0 && s < 4.4) { const k2 = Math.max(o.sent, a === 0 && b === 3 ? k : 0); a = 0; b = 3; k = k2 }
      if (s > 2.6 && s < 3.95 && o.sent === 0) { a = 0; b = 0; k = 0 }
      U.uFrom.value = a; U.uTo.value = b; U.uMix.value = k
      U.uTime.value = o.time; U.uCamZ.value = eye.z + (s > 4.9 ? 150 : 0)
      U.uRise.value = o.intro; U.uOpen.value = Math.min(1, o.intro * 1.4)
      U.uGust.value = o.gust
      U.uDim.value = (1 - 0.35 * step01(s, 2.8, 3.1) * (1 - step01(s, 3.95, 4.3)) * (1 - o.sent)) * (s > 1 && s < 2.1 ? 1 - 0.55 * Math.min(1, Math.max(0, (s - 1) * 4)) * (1 - Math.min(1, Math.max(0, (s - 1.95) * 7))) : 1)
      U.uDawn.value = step01(s, 6.6, 8.4)
      starObj.visible = U.uStars.value > 0.02
      const waiting = step01(s, 2.7, 3.15) * (1 - step01(s, 4, 4.3))
      U.uLamp.value = o.intro * (0.75 + 0.25 * waiting) * (o.still > 0.9 ? 1 : 0.86 + 0.14 * Math.sin(o.time * 2.2))
      U.uPulse.value = o.pulse
      lampObj.visible = s < 7
      U.uClear.value.set(o.clear.x, 1 - o.clear.y, o.clear.w / 2, o.clear.h / 2); U.uClearK.value = o.clear.k
      gl.render(scene, cam)
    },
    lampOnScreen() { proj.copy(LAMP).project(cam); return { x: (proj.x + 1) / 2, y: (1 - proj.y) / 2 } },
    dispose() { scene.traverse(x => { x.geometry?.dispose(); x.material?.dispose() }); gl.dispose() },
  }
}
