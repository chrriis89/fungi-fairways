// Fungi Fairways golfer builder: a realistic, rigged human made from the MakeHuman base body (CC0),
// baked by tools/build_avatar.py. Everything the player customises (body shape, face shape, skin, hair,
// eyes and clothes) is built here at runtime on top of that one body, so all golfers share one skeleton.
//
//   const data = await FFAvatar.load('assets/avatar/');
//   const g = FFAvatar.build(data, opts);  // -> { group, bones, mesh, dispose() }; group is in metres, feet at y = 0, facing +z
//
// opts: sex 0 (male) .. 1 (female); weight, muscle, height -1 .. 1; face [african, asian, caucasian] (sums to 1);
//       skin, hair, eyes, shirt, pants, shoes, hat: '#rrggbb' colours; hairStyle 'bald' | 'buzz' | 'short' | 'medium' | 'long' | 'ponytail' | 'bun';
//       beard 'none' | 'stubble' | 'full'; hatOn true/false
(function () {
  const T = THREE;
  const lin = h => new T.Color(h).convertSRGBToLinear();

  async function load(dir) {
    const [meta, bin] = await Promise.all([fetch(dir + 'body.json').then(r => r.json()), fetch(dir + 'body.bin').then(r => r.arrayBuffer())]);
    const view = {}, ctor = { int16: Int16Array, uint16: Uint16Array, uint8: Uint8Array, float32: Float32Array };
    for (const [k, [o, n, t]] of Object.entries(meta.buf)) view[k] = new ctor[t](bin, o, n / ctor[t].BYTES_PER_ELEMENT);
    const eyeTex = await new Promise((res, rej) => new T.TextureLoader().load(dir + 'eye.png', res, undefined, rej));
    eyeTex.encoding = T.sRGBEncoding;
    return { meta, view, eyeTex };
  }

  // ---------- shape ----------
  function morphWeights(o) {
    const f = o.face || [1 / 3, 1 / 3, 1 / 3], w = o.weight || 0, m = o.muscle || 0, h = o.height || 0;
    return { female: o.sex || 0, heavy: Math.max(0, w), thin: Math.max(0, -w), muscle: Math.max(0, m), soft: Math.max(0, -m), tall: Math.max(0, h), short: Math.max(0, -h), african: f[0], asian: f[1], caucasian: f[2] };
  }
  function shape(data, o) {
    const { meta, view } = data, n = meta.count, Q = meta.Q, W = morphWeights(o);
    const pos = new Float32Array(n * 3), b = view.base;
    for (let i = 0; i < n * 3; i++) pos[i] = b[i] * Q;
    for (const k of meta.morphs) { const w = W[k], d = view['m_' + k]; if (w) for (let i = 0; i < n * 3; i++) pos[i] += d[i] * Q * w; }
    const jb = meta.joints.base, J = Float32Array.from(jb);
    for (const k of meta.morphs) { const w = W[k], d = meta.joints[k]; if (w) for (let i = 0; i < J.length; i++) J[i] += d[i] * w; }
    const eb = view.eyeBase, E = Float32Array.from(eb);
    for (const k of meta.morphs) { const w = W[k], d = view['eyeM_' + k]; if (w) for (let i = 0; i < E.length; i++) E[i] += d[i] * w; }
    // keep the soles on the ground whatever the shape
    let lo = 1e9; for (let i = 1; i < n * 3; i += 3) lo = Math.min(lo, pos[i]);
    for (let i = 1; i < n * 3; i += 3) pos[i] -= lo; for (let i = 1; i < J.length; i += 3) J[i] -= lo; for (let i = 1; i < E.length; i += 3) E[i] -= lo;
    return { pos, J, E };
  }

  // ---------- skeleton ----------
  function skeleton(meta, J) {
    const bones = [], byName = {};
    meta.bones.forEach((b, i) => {
      const bone = new T.Bone(); bone.name = b.name;
      const hx = J[i * 6], hy = J[i * 6 + 1], hz = J[i * 6 + 2];
      if (b.parent >= 0) { const p = b.parent; bone.position.set(hx - J[p * 6], hy - J[p * 6 + 1], hz - J[p * 6 + 2]); bones[p].add(bone); }
      else bone.position.set(hx, hy, hz);
      bone.userData.tail = new T.Vector3(J[i * 6 + 3] - hx, J[i * 6 + 4] - hy, J[i * 6 + 5] - hz);   // head -> tail in the rest pose
      bones.push(bone); byName[b.name] = bone;
    });
    return { bones, byName, skel: new T.Skeleton(bones) };
  }

  // ---------- skin ----------
  function skinGeometry(data, pos, idx, extra) {
    const { view } = data, g = new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(pos, 3));
    g.setIndex(new T.BufferAttribute(idx, 1));
    g.setAttribute('skinIndex', new T.Uint16BufferAttribute(Uint16Array.from(view.skinI), 4));
    const sw = new Float32Array(view.skinW.length); for (let i = 0; i < sw.length; i++) sw[i] = view.skinW[i] / 255;
    g.setAttribute('skinWeight', new T.BufferAttribute(sw, 4));
    for (const [k, a] of Object.entries(extra || {})) g.setAttribute(k, a);
    g.computeVertexNormals();
    return g;
  }
  const mask = (data, k) => { const m = data.view['k_' + k], f = new Float32Array(m.length); for (let i = 0; i < m.length; i++) f[i] = m[i] / 255; return new T.BufferAttribute(f, 1); };

  // skin: a warm wrap term stands in for light scattering under the skin; lips, brows, the hairline and stubble
  // are painted from the baked region masks; a fine procedural noise breaks up the surface
  function skinMaterial(o) {
    const m = new T.MeshPhysicalMaterial({ color: lin(o.skin), roughness: .52, clearcoat: .08, clearcoatRoughness: .5, sheen: lin('#3a2a24'), envMapIntensity: .75 });
    const U = { uLip: { value: lin(o.lips || '#9a5a55') }, uHair: { value: lin(o.hair) }, uScalp: { value: { bald: 0, buzz: .85, short: .6, medium: .6, long: .6, ponytail: .6, bun: .6 }[o.hairStyle] ?? .6 },
      uBrow: { value: lin(o.brows || o.hair) }, uBeard: { value: { none: 0, stubble: .45, full: .9 }[o.beard] || 0 } };
    m.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, U);
      sh.vertexShader = 'attribute float aLips, aBrows, aScalp, aHead; varying float vLips, vBrows, vScalp, vHead; varying vec3 vObj;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vLips = aLips; vBrows = aBrows; vScalp = aScalp; vHead = aHead; vObj = position;');
      sh.fragmentShader = 'uniform vec3 uLip, uHair, uBrow; uniform float uScalp, uBeard; varying float vLips, vBrows, vScalp, vHead; varying vec3 vObj;\n' +
        'float hsh(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }\n' +
        'float vn(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(mix(hsh(i), hsh(i + vec3(1,0,0)), f.x), mix(hsh(i + vec3(0,1,0)), hsh(i + vec3(1,1,0)), f.x), f.y), mix(mix(hsh(i + vec3(0,0,1)), hsh(i + vec3(1,0,1)), f.x), mix(hsh(i + vec3(0,1,1)), hsh(i + vec3(1,1,1)), f.x), f.y), f.z); }\n' +
        sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
          float n1 = vn(vObj * 260.0), n2 = vn(vObj * 38.0);
          diffuseColor.rgb *= .94 + .08 * n1 + .06 * n2;
          diffuseColor.rgb = mix(diffuseColor.rgb, uLip, smoothstep(.25, .7, vLips) * .75);
          float lash = smoothstep(1.0, 1.5, vBrows), brow = min(1.0, smoothstep(.15, .75, vBrows) * (.75 + .25 * vn(vObj * vec3(1400.0, 260.0, 1400.0))));
          diffuseColor.rgb = mix(diffuseColor.rgb, uBrow * .5, brow * .9);
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.015, .01, .008), lash * .85);
          diffuseColor.rgb = mix(diffuseColor.rgb, uHair * (.75 + .3 * n1), vScalp * uScalp);
          float bd = vHead * uBeard * (.55 + .45 * vn(vObj * 900.0));
          diffuseColor.rgb = mix(diffuseColor.rgb, uHair * .6, clamp(bd, 0.0, 1.0) * .85);
          `)
          .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor = clamp(roughnessFactor + .12 * (vn(vObj * 140.0) - .5) - .1 * smoothstep(.3, .8, vLips), .3, .9);')
          .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
          reflectedLight.indirectDiffuse += diffuseColor.rgb * vec3(.10, .035, .02);
          reflectedLight.directDiffuse *= vec3(1.04, .98, .96);`);
    };
    m.userData.U = U;
    return m;
  }

  // ---------- eyes ----------
  function eyeMesh(data, E, skel) {
    const ey = data.meta.eyes, n = ey.refs.length, pos = new Float32Array(n * 3), P = i => [E[i * 3], E[i * 3 + 1], E[i * 3 + 2]];
    const sc = {}; for (const [ax, [a, b, s]] of Object.entries(ey.scale)) { const k = { x: 0, y: 1, z: 2 }[ax]; sc[ax] = Math.abs(P(a)[k] - P(b)[k]) / s; }
    const si = new Uint16Array(n * 4), sw = new Float32Array(n * 4), L = skel.bones.indexOf(skel.byName['eye.L']), R = skel.bones.indexOf(skel.byName['eye.R']);
    ey.refs.forEach(([a, b, c, w1, w2, w3, dx, dy, dz], i) => {
      const A = P(a), B = P(b), C = P(c);
      for (let k = 0; k < 3; k++) pos[i * 3 + k] = A[k] * w1 + B[k] * w2 + C[k] * w3 + [dx * sc.x, dy * sc.y, dz * sc.z][k];
      si[i * 4] = pos[i * 3] > 0 ? L : R; sw[i * 4] = 1;
    });
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(pos, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(ey.uv, 2));
    g.setIndex(ey.idx); g.setAttribute('skinIndex', new T.Uint16BufferAttribute(si, 4)); g.setAttribute('skinWeight', new T.BufferAttribute(sw, 4));
    g.computeVertexNormals();
    return g;
  }
  function eyeMaterial(data, o) {
    const m = new T.MeshPhysicalMaterial({ map: data.eyeTex, alphaTest: .5, roughness: .25, clearcoat: 1, clearcoatRoughness: .05, envMapIntensity: .9 });
    const U = { uIris: { value: lin(o.eyes || '#5a3a22') } };
    m.onBeforeCompile = sh => {   // recolour the brown iris: the saturated part of the texture
      Object.assign(sh.uniforms, U);
      sh.fragmentShader = 'uniform vec3 uIris;\n' + sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
        float sat = clamp((diffuseColor.r - diffuseColor.b) * 5.0, 0.0, 1.0), lum = dot(diffuseColor.rgb, vec3(.3, .59, .11));
        diffuseColor.rgb = mix(diffuseColor.rgb, uIris * (.35 + lum * 2.6), sat);`);
    };
    m.userData.U = U; return m;
  }

  // ---------- clothes and hair: shells cut from the skin and pushed out along its normals ----------
  function subset(data, pos, nrm, keepFace, push) {
    const tri = data.view.tris, n = data.meta.count, used = new Int32Array(n).fill(-1), idx = [];
    let k = 0;
    for (let f = 0; f < tri.length; f += 3) {
      const a = tri[f], b = tri[f + 1], c = tri[f + 2];
      if (!keepFace(a, b, c)) continue;
      for (const v of [a, b, c]) { if (used[v] < 0) used[v] = k++; idx.push(used[v]); }
    }
    const P = new Float32Array(k * 3), si = new Uint16Array(k * 4), sw = new Float32Array(k * 4), src = new Uint32Array(k);
    for (let v = 0; v < n; v++) {
      const j = used[v]; if (j < 0) continue; src[j] = v;
      const d = push(v);
      for (let q = 0; q < 3; q++) P[j * 3 + q] = pos[v * 3 + q] + nrm[v * 3 + q] * d;
      for (let q = 0; q < 4; q++) { si[j * 4 + q] = data.view.skinI[v * 4 + q]; sw[j * 4 + q] = data.view.skinW[v * 4 + q] / 255; }
    }
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(P, 3)); g.setIndex(idx);
    g.setAttribute('skinIndex', new T.Uint16BufferAttribute(si, 4)); g.setAttribute('skinWeight', new T.BufferAttribute(sw, 4));
    g.computeVertexNormals(); g.userData.src = src;
    return g;
  }
  // fabric: a fine weave in the normals, soft sheen, slightly darker in creases (where the skin curves inward)
  function clothMaterial(col, weave = 900, sheen = '#222222', rough = .85) {
    const m = new T.MeshPhysicalMaterial({ color: lin(col), roughness: rough, sheen: lin(sheen), envMapIntensity: .6, side: T.DoubleSide });
    m.onBeforeCompile = sh => {
      sh.vertexShader = 'varying vec3 vObj2;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vObj2 = position;');
      sh.fragmentShader = 'varying vec3 vObj2;\n' + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
        float wv = sin(vObj2.x * ${weave}.0 + vObj2.y * ${weave}.0) * sin(vObj2.y * ${weave}.0 - vObj2.z * ${weave}.0);
        diffuseColor.rgb *= .93 + .07 * wv;`);
    };
    return m;
  }

  // a shell cut along a smooth line: f(v) > 0 inside. Faces with any vertex inside are kept, and each outside
  // vertex slides along its edges to where f crosses zero, so hems, sleeves and hairlines are clean curves
  function cutShell(data, pos, nrm, f, push) {
    const tri = data.view.tris, n = data.meta.count, used = new Int32Array(n).fill(-1), idx = [], acc = new Float32Array(n * 4);
    let k = 0;
    for (let q = 0; q < tri.length; q += 3) {
      const t = [tri[q], tri[q + 1], tri[q + 2]], fv = t.map(f);
      if (Math.max(...fv) <= 0) continue;
      for (let a = 0; a < 3; a++) {
        const v = t[a]; if (used[v] < 0) used[v] = k++; idx.push(used[v]);
        if (fv[a] > 0) continue;
        for (let b = 0; b < 3; b++) if (fv[b] > 0) {   // where the cut crosses edge v -> t[b]
          const u = fv[a] / (fv[a] - fv[b]), w = t[b];
          for (let c = 0; c < 3; c++) acc[v * 4 + c] += pos[w * 3 + c] * u + pos[v * 3 + c] * (1 - u);
          acc[v * 4 + 3]++;
        }
      }
    }
    const P = new Float32Array(k * 3), si = new Uint16Array(k * 4), sw = new Float32Array(k * 4);
    for (let v = 0; v < n; v++) {
      const j = used[v]; if (j < 0) continue;
      const d = push(v), m = acc[v * 4 + 3];
      for (let c = 0; c < 3; c++) P[j * 3 + c] = (m ? acc[v * 4 + c] / m : pos[v * 3 + c]) + nrm[v * 3 + c] * d;
      for (let c = 0; c < 4; c++) { si[j * 4 + c] = data.view.skinI[v * 4 + c]; sw[j * 4 + c] = data.view.skinW[v * 4 + c] / 255; }
    }
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(P, 3)); g.setIndex(idx);
    g.setAttribute('skinIndex', new T.Uint16BufferAttribute(si, 4)); g.setAttribute('skinWeight', new T.BufferAttribute(sw, 4));
    g.computeVertexNormals();
    return g;
  }
  const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

  function build(data, o) {
    o = Object.assign({ sex: 0, weight: 0, muscle: 0, height: 0, skin: '#c58c6a', hair: '#2a1d14', eyes: '#4a3424', shirt: '#f2f2ee', pants: '#2c3440', shoes: '#f4f4f2', hat: '#1d2a44', hairStyle: 'short', shirtStyle: 'short', trim: '#f4f3ef', beard: 'none', hatOn: false, sleeve: 0 }, o || {});
    const { meta, view } = data, { pos, J, E } = shape(data, o), sk = skeleton(meta, J), n = meta.count;
    const group = new T.Group(); group.add(sk.bones[0]); group.updateMatrixWorld(true);
    const X = v => pos[v * 3], Y = v => pos[v * 3 + 1], Z = v => pos[v * 3 + 2];
    const bi = name => meta.bones.findIndex(b => b.name === name), jh = (name, c) => J[bi(name) * 6 + c];
    const R = (k, v) => view['k_r_' + k][v] / 255, K = (k, v) => view['k_' + k][v] / 255;

    // ---- landmarks ----
    let browY = 0, bw = 0, earF = -1, earB = 1, earTop = 0, chinY = 9;
    for (let v = 0; v < n; v++) {
      const b = K('brows', v); if (b > .8) { browY += Y(v) * b; bw += b; }
      if (K('ears', v) > .3) { earF = Math.max(earF, Z(v)); earB = Math.min(earB, Z(v)); earTop = Math.max(earTop, Y(v)); }
      if (K('lips', v) > .5) chinY = Math.min(chinY, Y(v));
    }
    browY /= bw; chinY -= .045;
    const waist = (jh('spine05', 1) + jh('pelvis.L', 1)) / 2 + .02, ankle = jh('foot.L', 1) + .05, neckY = jh('neck01', 1);

    // ---- cut fields (metres; > 0 inside) ----
    const armT = (v, side) => {   // 0 at the shoulder joint, 1 at the elbow
      const a = bi('upperarm01' + side) * 6, e = bi('lowerarm01' + side) * 6, ax = J[e] - J[a], ay = J[e + 1] - J[a + 1], az = J[e + 2] - J[a + 2], L2 = ax * ax + ay * ay + az * az;
      return ((X(v) - J[a]) * ax + (Y(v) - J[a + 1]) * ay + (Z(v) - J[a + 2]) * az) / L2;
    };
    const armW = v => R('upperarm', v) + R('lowerarm', v) + R('hand', v);
    const foreT = (v, side) => {   // 0 at the elbow, 1 at the wrist
      const a = bi('lowerarm01' + side) * 6, e = bi('wrist' + side) * 6, ax = J[e] - J[a], ay = J[e + 1] - J[a + 1], az = J[e + 2] - J[a + 2], L2 = ax * ax + ay * ay + az * az;
      return ((X(v) - J[a]) * ax + (Y(v) - J[a + 1]) * ay + (Z(v) - J[a + 2]) * az) / L2;
    };
    // shirt styles: short sleeves, long sleeves to the wrist, or a sleeveless jersey with a scooped neck
    const shX = Math.abs(jh('upperarm01.L', 0));
    const sStyle = o.shirtStyle || 'short', jersey = sStyle === 'jersey';
    const fShirt = v => {
      const nz = Z(v) - jh('neck01', 2), scoop = jersey ? .07 * sstep(0, .05, nz) * sstep(.075, 0, Math.abs(X(v))) + .018 : 0;
      let f = Math.min(Y(v) - (waist - .035), (neckY + .012 + .03 * sstep(.02, .07, Math.abs(X(v))) - .02 * sstep(0, .06, nz) - scoop) - Y(v));
      if (jersey) f = Math.min(f, Math.max(shX - .04 - Math.abs(X(v)), (neckY - .19) - Y(v)));   // deep armholes
      if (armW(v) > .5) {
        const sd = X(v) > 0 ? '.L' : '.R';
        if (jersey) f = Math.min(f, (-.02 - armT(v, sd)) * .3);
        else if (sStyle === 'long') f = R('hand', v) > .5 ? Math.min(f, -.02) : Math.min(f, armT(v, sd) < 1 ? .1 : (.93 - foreT(v, sd)) * .25);
        else f = Math.min(f, (.62 - armT(v, sd)) * .3);
      }
      return f;
    };
    const fPants = v => Math.min((waist + .005) - Y(v), Y(v) - ankle);
    const fBelt = v => Math.min(Y(v) - (waist - .03), (waist + .002) - Y(v), .5 - armW(v));
    const fShoe = v => (ankle + .015) - Y(v);
    // hairline: forehead in front, above the ears at the sides, down to the nape behind
    const frontY = browY + .058, napeY = chinY + .02, headTop = Math.max(...Array.from({ length: n }, (_, v) => Y(v)));
    const hairline = v => { const z = Z(v), t1 = sstep(earF - .005, earF + .025, z), t2 = sstep(earB - .02, earB + .01, z); return t1 ? earTop + (frontY + .02 * Math.min(1, (X(v) / .06) ** 2) - earTop) * t1 : napeY + (earTop + .01 - napeY) * t2; };
    const fHair = v => (K('head', v) + K('neck', v) < .5 || Y(v) < chinY - .02) ? -1 : Math.min(Y(v) - hairline(v), .2 - K('ears', v) * 2);

    // ---- body (skin hidden where clothes fully cover it) ----
    const hidden = v => fShirt(v) > .02 || fPants(v) > .02 || fShoe(v) > .02;
    const T0 = view.tris, keepIdx = [];
    for (let q = 0; q < T0.length; q += 3) if (!(hidden(T0[q]) && hidden(T0[q + 1]) && hidden(T0[q + 2]))) keepIdx.push(T0[q], T0[q + 1], T0[q + 2]);
    // eyebrows: an arched band above each eye, thick at the inner end and tapering outward
    const eyeG = eyeMesh(data, E, sk), ep = eyeG.attributes.position; let ex = 0, ey = 0, ez = 0, en = 0;
    for (let i = 0; i < ep.count; i++) if (ep.getX(i) > 0) { ex += ep.getX(i); ey += ep.getY(i); ez += ep.getZ(i); en++; }
    ex /= en; ey /= en; ez /= en;
    const browAmt = new Float32Array(n), bTh = { thin: .7, normal: 1, thick: 1.35 }[o.browStyle] || 1;
    for (let v = 0; v < n; v++) {
      if (Z(v) < ez - .01) continue;
      const u = (Math.abs(X(v)) - ex + .024) / .056; if (u < 0 || u > 1) continue;
      const yb = ey + .02 + .005 * Math.sin(u * Math.PI) - .003 * u, h = .0052 * (1.1 - .55 * u) * bTh;
      browAmt[v] = sstep(h, h * .35, Math.abs(Y(v) - yb)) * sstep(0, .12, u) * sstep(1, .8, u);
    }
    // lash line: the lid margin hugging each eyeball, darker along the upper lid
    for (let v = 0; v < n; v++) {
      const r = Math.hypot(Math.abs(X(v)) - ex, Y(v) - ey, Z(v) - ez);
      if (r < .0165 && Z(v) > ez) browAmt[v] = Math.max(browAmt[v], sstep(.0165, .0128, r) * (Y(v) > ey ? 1.6 : .3));
    }
    // beard and moustache region: lower face in front of the ears, around (not on) the lips
    const beardAmt = new Float32Array(n), noseY = ey - .042;
    for (let v = 0; v < n; v++) {
      if (Z(v) < earB + .01 || Y(v) > noseY + .006 || Y(v) < chinY - .035) continue;
      const side = sstep(.07, .055, Math.abs(X(v))) + sstep(earF - .01, earF + .03, Z(v)) * 0;
      beardAmt[v] = sstep(noseY + .006, noseY - .006, Y(v)) * sstep(chinY - .035, chinY - .015, Y(v)) * (1 - sstep(.3, .7, K('lips', v))) * Math.max(side, sstep(earB + .01, earF, Z(v)) * sstep(ey - .02, ey - .035, Y(v)));
    }
    const hairAmt = new Float32Array(n), style = o.hairStyle;
    for (let v = 0; v < n; v++) hairAmt[v] = style === 'bald' ? 0 : sstep(-.004, .012, fHair(v));
    const body = skinGeometry(data, pos, view.tris, { aLips: mask(data, 'lips'), aBrows: new T.BufferAttribute(browAmt, 1), aScalp: new T.BufferAttribute(hairAmt, 1), aHead: new T.BufferAttribute(beardAmt, 1) });
    const nrm = body.attributes.normal.array;
    body.setIndex(keepIdx);
    const meshes = [];
    const add = (geo, mat, shadow = true) => { mat.skinning = true; const m = new T.SkinnedMesh(geo, mat); m.bind(sk.skel); m.castShadow = shadow; m.receiveShadow = true; m.frustumCulled = false; group.add(m); meshes.push(m); return m; };
    const bodyMesh = add(body, skinMaterial(o));
    add(eyeG, eyeMaterial(data, o), false);

    // ---- clothes ----
    const shirtPush = v => .005 + .007 * sstep(waist, waist + .25, Y(v)) * (1 - armW(v));
    add(cutShell(data, pos, nrm, fShirt, shirtPush), jersey ? clothMaterial(o.shirt, 520, '#555555', .6) : clothMaterial(o.shirt, 1400, '#333333', .82));
    if (jersey) add(cutShell(data, pos, nrm, v => { const f = fShirt(v); return Math.min(f, .016 - f); }, v => shirtPush(v) + .0025), clothMaterial(o.trim || '#f4f3ef', 900, '#333333', .7), false);   // trim at the neck and armholes
    add(cutShell(data, pos, nrm, fPants, v => .008 + .006 * sstep(waist - .1, ankle, Y(v))), clothMaterial(o.pants, 700, '#111111', .9));
    add(cutShell(data, pos, nrm, fBelt, () => .014), new T.MeshStandardMaterial({ color: lin(o.belt || '#1b1714'), roughness: .45 }));
    const shoe = cutShell(data, pos, nrm, fShoe, v => .011 + .006 * sstep(.04, 0, Y(v)));
    { const p = shoe.attributes.position; for (let i = 0; i < p.count; i++) if (p.getY(i) < .014) p.setY(i, 0); shoe.computeVertexNormals(); }
    add(shoe, new T.MeshPhysicalMaterial({ color: lin(o.shoes), roughness: .35, clearcoat: .5, clearcoatRoughness: .3, envMapIntensity: .8 }));

    // ---- hair ----
    const thick = { short: .012, medium: .017, long: .014, bun: .01 }[style] || 0;
    if (thick) {
      const hm = new T.MeshPhysicalMaterial({ color: lin(o.hair), roughness: .55, sheen: lin('#555555'), envMapIntensity: .7 });
      hm.onBeforeCompile = sh => {   // strands: fine streaks running front to back with a little clumping
        sh.vertexShader = 'varying vec3 vObj3;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vObj3 = position;');
        sh.fragmentShader = 'varying vec3 vObj3;\n' + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
          float st = sin(vObj3.x * 2200.0 + sin(vObj3.z * 60.0) * 3.0) * .5 + .5, cl = sin(vObj3.x * 260.0 + vObj3.z * 40.0) * .5 + .5;
          diffuseColor.rgb *= .72 + .22 * st + .14 * cl;`)
          .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor = .45 + .25 * (sin(vObj3.x * 2200.0) * .5 + .5);');
      };
      add(cutShell(data, pos, nrm, fHair, v => thick * sstep(0, .03, fHair(v)) * (1 + (style === 'short' ? .8 : .3) * sstep(headTop - .08, headTop, Y(v)))), hm);
      if (style === 'long') add(longHair(), hm);
      if (style === 'bun') { const bun = new T.Mesh(new T.SphereGeometry(.045, 24, 16), hm.clone()); bun.material.skinning = false; bun.scale.set(1, .85, .8); bun.position.set(0, headTop - .06 - jh('head', 1), jh('head', 2) - .11 - jh('head', 2) * 0); sk.byName.head.add(bun); bun.castShadow = true; }
    }
    // long hair: a curtain around the back and sides of the head that hugs it, then falls to the shoulders
    function longHair() {
      const cz = jh('head', 2) - .01, A = 40, Rw = 30, a0 = -1.95, a1 = 1.95, y0 = headTop - .03, y1 = neckY - .11, rad = new Float32Array(A * Rw);
      const colA = i => a0 + (a1 - a0) * i / (A - 1), rowY = (j, i) => { const yEnd = y1 + (chinY + .01 - y1) * sstep(1.2, 1.95, Math.abs(colA(i))); return y0 + (yEnd - y0) * j / (Rw - 1); };
      for (let v = 0; v < n; v++) {   // how far the head and neck reach out at each angle and height
        if (Y(v) < y1 - .02 || Y(v) > y0 + .03 || K('head', v) + K('neck', v) < .3 || K('ears', v) > .2) continue;
        const a = Math.atan2(X(v), -(Z(v) - cz)), i = Math.round((a - a0) / (a1 - a0) * (A - 1)); if (i < 0 || i >= A) continue; const yE = rowY(Rw - 1, i), j = Math.round((Y(v) - y0) / (yE - y0) * (Rw - 1));
        if (i < 0 || i >= A || j < 0 || j >= Rw) continue;
        rad[j * A + i] = Math.max(rad[j * A + i], Math.hypot(X(v), Z(v) - cz));
      }
      for (let i = 0; i < A; i++) for (let j = 1; j < Rw; j++) rad[j * A + i] = Math.max(rad[j * A + i], rad[(j - 1) * A + i] * .985);   // falls, never tucks in
      const P = [], idx = [], si = [], sw = [], hb = sk.bones.indexOf(sk.byName.head);
      for (let j = 0; j < Rw; j++) for (let i = 0; i < A; i++) {
        const a = colA(i), edge = sstep(1.55, 1.95, Math.abs(a)), r = rad[j * A + i] + (.012 + .006 * j / Rw) * (1 - .6 * edge), ragged = j === Rw - 1 ? (Math.sin(i * 2.7) * .012) : 0;
        P.push(Math.sin(a) * r, rowY(j, i) + ragged, cz - Math.cos(a) * r); si.push(hb, 0, 0, 0); sw.push(1, 0, 0, 0);
      }
      for (let j = 0; j < Rw - 1; j++) for (let i = 0; i < A - 1; i++) { const q = j * A + i; idx.push(q, q + 1, q + A, q + 1, q + A + 1, q + A); }
      const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(P, 3)); g.setIndex(idx);
      g.setAttribute('skinIndex', new T.Uint16BufferAttribute(si, 4)); g.setAttribute('skinWeight', new T.Float32BufferAttribute(sw, 4)); g.computeVertexNormals();
      return g;
    }
    // ---- cap ----
    if (o.hatOn) {
      const head = sk.byName.head, cap = new T.Group(), hy = jh('head', 1), hz = jh('head', 2);
      const cm = new T.MeshPhysicalMaterial({ color: lin(o.hat), roughness: .8, sheen: lin('#333333') });
      const crown = new T.Mesh(new T.SphereGeometry(.1, 32, 16, 0, Math.PI * 2, 0, Math.PI * .5), cm); crown.scale.set(1, .78, 1.12);
      const brim = new T.Mesh(new T.CylinderGeometry(.088, .092, .007, 32, 1, false, -Math.PI * .5, Math.PI), cm); brim.scale.set(1, 1, 1.2); brim.position.set(0, .002, .075); brim.rotation.x = .1;
      cap.add(crown, brim); cap.position.set(0, frontY + .004 - hy, -.012); cap.rotation.x = -.1;
      cap.traverse(m => { if (m.isMesh) { m.castShadow = true; } });
      head.add(cap);
    }
    return { group, bones: sk.byName, skeleton: sk.skel, mesh: bodyMesh, meshes, opts: o, landmarks: { browY, waist, ankle },
      dispose() { meshes.forEach(m => { m.geometry.dispose(); m.material.dispose(); }); } };
  }

  window.FFAvatar = { load, build };
})();
