/* Light Ring v0.6.7. A pair contains two independently timed series. */
(function () {
  "use strict";
  const layers = Object.freeze("front front_in upper baffle L1 L2 L3 L4 skinA core skinB pcm rear_in rear".split(" "));
  const plane = 84 * 84;
  function check(ok) {
    if (!ok) throw Error("热场文件损坏或版本不匹配");
  }

  function unpack(bytes, id, pose) {
    const cut = bytes.indexOf(10);
    check(cut > 0 && cut < 16384);
    const m = JSON.parse(new TextDecoder().decode(bytes.subarray(0, cut)));
    check(m.format === "LR67" && m.id === id && m.pose === pose && m.layers.join() === layers.join());
    const n = m.nodes, seconds = m.times[0].at(-1);
    check(n === 47330 && [1800,3600].includes(seconds) && m.columns.length === 38);
    let cursor = cut + 1;
    function take(size) {
      const start = cursor;
      cursor += size;
      check(Number.isInteger(size) && size >= 0 && cursor <= bytes.length);
      return bytes.subarray(start, cursor);
    }

    // Compact node index to row-major cell. Row zero is at the bottom.
    const mask = take(plane * layers.length / 8);
    const cell = new Uint16Array(n), offsets = [0];
    let count = 0;
    for (let p = 0; p < mask.length * 8; ++p) {
      if ((mask[p >> 3] >> (p & 7)) & 1) cell[count++] = p % plane;
      if ((p + 1) % plane === 0) offsets.push(count);
    }
    check(count === n);

    function history(scale) {
      const length = seconds + 1, src = take(length * 8);
      const raw = new DataView(new ArrayBuffer(length * 8)), out = new Float64Array(length);
      for (let k = 0; k < 8; ++k)
        for (let i = 0; i < length; ++i) raw.setUint8(8*i + k, src[k*length + i]);
      let d = 0, y = 0;
      for (let i = 0; i < length; ++i) {
        if (scale) {
          d += raw.getInt32(8*i + 4, true) * 4294967296 + raw.getUint32(8*i, true);
          y += d;
          out[i] = y / scale;
        } else out[i] = raw.getFloat64(8*i, true);
        check(Number.isFinite(out[i]));
      }
      return out;
    }

    function record(side, base) {
      const times = Object.freeze(m.times[side]), t = times.length;
      check(t >= 2 && t <= 256 && times[0] === 0 && times[t-1] === seconds &&
        times.every((s, j) => Number.isInteger(s) && (!j || s > times[j-1])));
      const trace = Object.create(null);
      m.columns.forEach((name, k) => { trace[name] = history(m.scales[side][k]); });
      check(trace.t_s.every((s, i) => s === i));
      const code = take(Math.ceil(t*n/4)), lo = take(m.escapes[side]), hi = take(lo.length);
      const data = new Int16Array(n*t);
      // Pair compression uses the nearest vent frame only as a predictor.
      // The residual restores the exact closed frame even at unequal times.
      const v = m.times[0], stride = v.length;
      const nearest = times.map(s => v.reduce((j,x,i) => Math.abs(s-x) < Math.abs(s-v[j]) ? i : j, 0));
      let run = 0, escape = 0;
      for (let node = 0; node < n; ++node) {
        let acc = 0;
        for (let j = 0; j < t; ++j, ++run) {
          let z = (code[run >> 2] >> (2 * (run & 3))) & 3;
          if (z === 3) {
            z = lo[escape] | (hi[escape] << 8);
            ++escape;
          }
          acc += (z >>> 1) ^ -(z & 1);
          data[run] = acc + (base ? base[node*stride + nearest[j]] : node ? data[run-t] : 0);
        }
      }
      check(escape === lo.length);
      function at(layer, index) {
        const l = typeof layer === "string" ? layers.indexOf(layer) : layer;
        if (!Number.isInteger(l) || l < 0 || l >= layers.length ||
            !Number.isInteger(index) || index < 0 || index >= t)
          throw RangeError("热场层名或快照索引超出范围");
        const out = new Float32Array(plane).fill(NaN);
        for (let i = offsets[l]; i < offsets[l+1]; ++i) out[cell[i]] = data[i*t + index] / 100;
        return out;
      }
      return [{times, at, trace, seconds}, data];
    }

    const [vent, values] = record(0);
    const [closed] = record(1, values);
    check(cursor === bytes.length);
    return {vent, closed, common: vent.times.filter(s => closed.times.includes(s))};
  }

  async function load(id, pose, signal) {
    if (typeof id !== "string" || !/^[a-z0-9_]+$/.test(id) || !["flat","standing"].includes(pose))
      throw Error("未知工况或姿态");
    if (typeof DecompressionStream !== "function") throw Error("请使用支持 gzip 解压的新版本浏览器");
    const response = await fetch("fields/" + pose + "/" + id + ".bin", {signal});
    if (!response.ok || !response.body) throw Error("热场请求失败 HTTP " + response.status);
    const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
    return unpack(new Uint8Array(await new Response(stream).arrayBuffer()), id, pose);
  }
  window.LRField = Object.freeze({layers, load});
})();
