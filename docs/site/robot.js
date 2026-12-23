// The robot of the first screen: the drawing in robot.svg becomes thousands of lit points in 3D (WebGL, no library).
// Data runs along the cables, from the AIs to the head. Without WebGL the drawing itself stays.
(() => {
  const box = document.getElementById("robot"), calm = matchMedia("(prefers-reduced-motion:reduce)");
  const LEFT = ["Claude", "DeepSeek", "Gemini", "Qwen"], RIGHT = ["ChatGPT", "Kimi", "Grok", "Ollama"];
  const HEIGHTS = [-78, -22, 34, 90], FAR = 146;
  const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl", {alpha: true, antialias: false, premultipliedAlpha: true});
  if (!gl) return;

  const COMMON = `precision highp float; uniform vec2 view, turn; uniform vec3 place; uniform float t, px;
    vec4 project(vec3 p, bool turned) {
      if (turned) {
        float a = cos(turn.x), b = sin(turn.x), c = cos(turn.y), d = sin(turn.y);
        p = vec3(p.x*a + p.z*b, p.y, p.z*a - p.x*b); p = vec3(p.x, p.y*c - p.z*d, p.z*c + p.y*d);
      }
      float near = 620. / (620. - p.z);
      vec2 s = place.xy + p.xy * place.z * near;
      return vec4(s.x/view.x*2. - 1., 1. - s.y/view.y*2., -p.z/400., 1.);
    }`;
  const FRAGMENT = `precision mediump float; varying vec4 color; varying float soft;
    void main() {
      float r = length(gl_PointCoord - .5) * 2.;
      float a = soft > .5 ? pow(max(0., 1. - r), 2.) : 1. - smoothstep(.75, 1., r);
      if (a < .02) discard;
      gl_FragColor = vec4(color.rgb * color.a * a, soft > .5 ? 0. : color.a * a);
    }`;
  const HEAD = COMMON + `attribute vec3 pos, normal, tint; attribute vec2 kind; uniform vec3 light; uniform float born;
    varying vec4 color; varying float soft;
    void main() {
      float k = clamp(born * 1.7 - kind.y * .7, 0., 1.); k = 1. - pow(1. - k, 3.);
      float side = kind.y < .5 ? -1. : 1.;
      vec3 from = vec3(side * (150. + 60. * kind.y), pos.y * 2.2, 60. * side);
      vec3 p = pos;
      if (kind.x > .5) p.xy += turn.yx * vec2(-14., 0.) + vec2(turn.x * 12., 0.);
      gl_Position = project(mix(from, p, k), true);
      float scan = mod(t * 55., 420.) - 150., band = exp(-pow((pos.y - scan) / 3.5, 2.));
      vec3 l = normalize(light - pos);
      float lit = max(0., dot(normal, l)), shine = pow(max(0., dot(normal, normalize(l + vec3(0., 0., 1.)))), 26.);
      float glow = exp(-length(pos.xy - vec2(sign(pos.x) * 42., -7.)) / 26.);
      vec3 c = tint * (.16 + 1.05 * lit) + shine * vec3(.75, .8, .85) + glow * vec3(.75, .05, .05) * (.35 + tint) + band * vec3(.8, .16, .13);
      float beat = .82 + .18 * sin(t * 2.);
      if (kind.x > .5) c = tint * beat * 1.15;
      soft = kind.x > 1.5 ? 1. : 0.;
      color = vec4(c, soft > .5 ? .55 * beat * k : 1.);
      gl_PointSize = soft > .5 ? place.z * 95. * px : place.z * px * 1.25;
    }`;
  const CABLES = COMMON + `attribute vec4 lane; varying vec4 color; varying float soft;
    void main() {
      float moving = step(.5, lane.w), s = moving > .5 ? fract(lane.z + t * (.12 + .1 * fract(lane.z * 7.))) : lane.z;
      vec2 a = vec2(lane.x * ${FAR}., lane.y), d = vec2(lane.x * 90., -4. + lane.y * .16);
      vec2 b = vec2(lane.x * 112., lane.y), c = vec2(lane.x * 122., d.y);
      float r = 1. - s;
      vec2 p = r*r*r*a + 3.*r*r*s*b + 3.*r*s*s*c + s*s*s*d;
      gl_Position = project(vec3(p, -14.), false);
      color = moving > .5 ? vec4(mix(vec3(1., .75, .7), vec3(1., .2, .16), s), .95) : vec4(.75, .22, .22, .55);
      soft = 0.;
      gl_PointSize = (moving > .5 ? 1.5 : .65) * place.z * px;
    }`;

  function program(vertex) {
    const p = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, source); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    return p;
  }
  function mesh(vertex, data, parts) {
    const p = program(vertex), buffer = gl.createBuffer(), size = parts.reduce((n, x) => n + x[1], 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    const at = {};
    return (values, from = 0, count = data.length / size - from) => {
      gl.useProgram(p); gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      let offset = 0;
      for (const [name, n] of parts) {
        const i = gl.getAttribLocation(p, name);
        gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, size * 4, offset * 4); offset += n;
      }
      for (const name in values) {
        const v = [].concat(values[name]);
        gl["uniform" + v.length + "f"](at[name] = at[name] || gl.getUniformLocation(p, name), ...v);
      }
      gl.drawArrays(gl.POINTS, from, count);
    };
  }

  // Depth comes from the drawing: a dome for the skull, hollows where it is dark, and small relief for each plate.
  function headPoints(image) {
    const N = 480, c = document.createElement("canvas"); c.width = c.height = N;
    const x = c.getContext("2d", {willReadFrequently: true}); x.drawImage(image, 0, 0, N, N);
    const px = x.getImageData(0, 0, N, N).data;
    // Some browsers hide or change what a page reads from a canvas to protect privacy: then the drawing stays.
    const at = (i, j) => { const k = (j * N + i) * 4; return [px[k], px[k+3]]; };
    const [plate, nose] = [at(240, 160), at(240, 280)];
    if (at(5, 5)[1] || at(474, 474)[1] || plate[0] < 60 || plate[1] < 200 || nose[0] > 60 || nose[1] < 200) throw Error("canvas not readable");
    // The sockets stay dark under the glow of the eyes, which the drawing paints over them.
    const hollow = k => (px[k*4] + px[k*4+1] + px[k*4+2]) / 3 < 34 || px[k*4] > px[k*4+1] * 1.45 + 6;
    let h = new Float32Array(N * N);
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
      const k = j * N + i, u = i / 2 - 120, v = j / 2 - 120;
      if (px[k*4+3] < 200) { h[k] = -20; continue; }
      const dome = 1 - (u / 86) ** 2 - ((v + 12) / (v < -12 ? 100 : 118)) ** 2;
      h[k] = v > 71 ? 26 * Math.sqrt(Math.max(0, 1 - (u / 46) ** 2)) - 8 : Math.abs(u) > 80 ? 4 : 74 * Math.sqrt(Math.max(0, dome));
      if (hollow(k)) h[k] -= 11;
    }
    for (let pass = 0; pass < 3; pass++) {
      const s = h.slice();
      for (let j = 1; j < N - 1; j++) for (let i = 1; i < N - 1; i++) {
        const k = j * N + i;
        s[k] = (h[k] * 2 + h[k-1] + h[k+1] + h[k-N] + h[k+N]) / 6;
      }
      h = s;
    }
    const data = [], step = innerWidth < 820 ? 3 : 2;
    for (let j = 2; j < N - 2; j += step) for (let i = 2; i < N - 2; i += step) {
      const k = j * N + i;
      if (px[k*4+3] < 200) continue;
      const u = i / 2 - 120, v = j / 2 - 120, gx = h[k-1] - h[k+1], gy = h[k-N] - h[k+N], n = Math.hypot(gx, gy, 1);
      if (Math.hypot(Math.abs(u) - 42, v + 7) < 12) continue;
      const lum = (px[k*4] + px[k*4+1] + px[k*4+2]) / 765, base = hollow(k) ? .05 : .42 + lum * .4;
      data.push(u, v, h[k], gx / n, gy / n, 1 / n, base * .93, base * .98, base * 1.04, 0, Math.random());
    }
    const eyes = [];
    for (const s of [-42, 42]) {
      for (let j = -12; j <= 12; j += step / 2) for (let i = -12; i <= 12; i += step / 2) {
        const r = Math.hypot(i, j) / 12;
        if (r > 1) continue;
        const hot = Math.max(0, 1 - r * 2.1);
        data.push(s + i, j - 7, 56 + 8 * Math.sqrt(1 - r * r), 0, 0, 1, 1 - r * .45, .08 + hot, .07 + hot * .9, 1, Math.random());
      }
      eyes.push(s, -7, 66, 0, 0, 1, 1, .1, .08, 2, .5);
    }
    return {data: data.concat(eyes), solid: data.length / 11};
  }

  function start(image) {
    const {data, solid} = headPoints(image);
    const head = mesh(HEAD, data, [["pos", 3], ["normal", 3], ["tint", 3], ["kind", 2]]);
    const lanes = [];
    for (const side of [-1, 1]) for (const y of HEIGHTS) {
      for (let i = 0; i <= 150; i++) lanes.push(side, y, i / 150, 0);
      for (let i = 0; i < 9; i++) lanes.push(side, y, Math.random(), 1);
    }
    const cables = mesh(CABLES, lanes, [["lane", 4]]);
    const labels = [LEFT, RIGHT].map(names => names.map(name => {
      const e = document.createElement("span"); e.textContent = name; box.append(e); return e;
    }));
    box.append(canvas); box.classList.add("on");

    let off = false;
    canvas.addEventListener("webglcontextlost", () => {
      off = true; canvas.remove(); labels.flat().forEach(e => e.remove()); box.classList.remove("on");
    });

    let w, h, px, place, visible = true, frame = 0, seen = 0, clock = 0;
    const aim = [0, 0], turn = [0, 0];
    function draw(now) {
      frame = 0;
      clock += Math.min(50, now - seen || 0) / 1000; seen = now;
      const t = calm.matches ? 2 : clock, idle = calm.matches ? 0 : Math.sin(t * .5) * .1;
      turn[0] += (aim[0] + idle - turn[0]) * .07; turn[1] += (aim[1] - turn[1]) * .07;
      const same = {view: [w, h], turn, place, t, px};
      gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.enable(gl.DEPTH_TEST); gl.depthMask(true);
      cables(same);
      const all = {...same, light: [-150 + turn[0] * 420, -190 + turn[1] * 300, 230], born: calm.matches ? 1 : Math.min(1, t / 1.6)};
      head(all, 0, solid);
      gl.disable(gl.DEPTH_TEST);
      head(all, solid);
      if (visible && !document.hidden && !calm.matches) next();
    }
    const next = () => { if (!off) frame = frame || requestAnimationFrame(draw); };
    function size() {
      w = box.clientWidth; h = box.clientHeight; px = Math.min(devicePixelRatio || 1, 2);
      canvas.width = w * px; canvas.height = h * px;
      const small = innerWidth <= 820, scale = small ? Math.min(w / 310, h / 255) : Math.min(h / 262, w * .57 / 310);
      place = [w * (small ? .5 : .71), h * .5, scale];
      const near = 620 / 634;
      labels.forEach((side, s) => side.forEach((e, i) => {
        const x = place[0] + (s ? FAR : -FAR) * scale * near;
        e.style.top = place[1] + HEIGHTS[i] * scale * near + (i < 2 ? -25 : 5) + "px";
        e.style[s ? "right" : "left"] = (s ? w - x : x) + "px";
      }));
      next();
    }
    new ResizeObserver(size).observe(box);
    new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) next(); }).observe(box);
    document.addEventListener("visibilitychange", next);
    addEventListener("pointermove", e => {
      if (calm.matches || !visible || !place) return;
      const r = box.getBoundingClientRect();
      aim[0] = Math.max(-1, Math.min(1, (e.clientX - r.left - place[0]) / w)) * .75;
      aim[1] = Math.max(-1, Math.min(1, (e.clientY - r.top - place[1]) / h)) * -.4;
    }, {passive: true});
  }

  const image = new Image(480, 480);
  image.onload = () => { try { start(image); } catch (e) { console.warn("The robot stays as a drawing:", e); } };
  image.src = "site/robot.svg";
})();
