"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path");
const {createHash} = require("node:crypto");
const site = path.resolve(process.argv[2]);
const test = JSON.parse(fs.readFileSync(0, "utf8"));
global.window = global;
let requests = 0, expected, fault;
global.fetch = async function(url) {
  ++requests;
  assert.equal(url, expected);
  const bytes = fs.readFileSync(path.join(site, url));
  if (fault === 404) return new Response(null,{status:404});
  if (fault === "crc") bytes[bytes.length-6] ^= 1;
  if (fault === "swap") return new Response(fs.readFileSync(path.join(site,"fields/flat/idle.bin")));
  return new Response(bytes);
};
require(path.join(site, "field.js"));
const {layers, load} = window.LRField;
assert.deepEqual(layers, test.layers);
let frames=0, values=0, peaks=0, differing=0;
function compare(id, got, ref) {
  assert.deepEqual(got.times, ref.times);
  assert.equal(got.seconds,ref.seconds);
  assert.deepEqual(Object.keys(got.trace).sort(), Object.keys(ref.histories).sort());
  for (const [k, digest] of Object.entries(ref.histories)) {
    const y = got.trace[k];
    assert.ok(y instanceof Float64Array && y.length === got.seconds+1);
    for(let j=0;j<y.length;++j) if(y[j]===0)y[j]=0;
    assert.equal(createHash("sha256").update(y).digest("hex"),digest,id+" "+k);
    values+=y.length;
  }
  const hash=createHash("sha256"), packed=new Int16Array(84*84);
  for(const [li, layer] of layers.entries()){
    assert.deepEqual(got.at(li,0), got.at(layer,0));
    for(let t=0;t<got.times.length;t++){
      const z=got.at(layer,t);
      assert.ok(z instanceof Float32Array && z.length===84*84);
      for(let i=0;i<z.length;i++){
        const v=z[i];
        if(Number.isNaN(v)) packed[i]=-32768;
        else {
          const q=Math.round(v*100);
          if(!Number.isFinite(v) || Math.fround(q/100)!==v) throw Error("not exact centi_C "+v);
          packed[i]=q;
        }
      }
      hash.update(packed);
    }
  }
  assert.equal(hash.digest("hex"),ref.grid,id);
  frames+=got.times.length; peaks+=ref.peaks;
  assert.throws(()=>got.at('not_a_field',0),RangeError);
  assert.throws(()=>got.at(14,0),RangeError);
  assert.throws(()=>got.at(0,got.times.length),RangeError);
  assert.throws(()=>got.at(0,1.5),RangeError);
}
(async function (){
  for(const ref of test.pairs) {
    expected="fields/"+ref.pose+"/"+ref.id+".bin";
    const p=await load(ref.id,ref.pose);
    for(const name of ["vent","closed"])compare(expected+" "+name,p[name],ref[name]);
    assert.deepEqual(p.common,ref.vent.times.filter(x=>ref.closed.times.includes(x)));
    if (p.common.length!==ref.vent.times.length || p.common.length!==ref.closed.times.length) ++differing;
  }
  assert.equal(differing, 0, "Time axes must match");
  assert.equal(requests,test.pairs.length);
  await assert.rejects(load("../escape","standing"));
  await assert.rejects(load("medium","invalid"));
  assert.equal(requests,test.pairs.length);
  for(fault of [404,"crc","swap"])await assert.rejects(load("long","standing"));
  console.log({pairs:test.pairs.length,frames,planes:frames*14,totalCells:84*84*14*frames,values,peaks,differing});
  console.log("All cells, masks, histories and timestamps agree. Invalid index, request, CRC and identity tests passed.");
})().catch(e=>{console.error(e);process.exitCode=1});
