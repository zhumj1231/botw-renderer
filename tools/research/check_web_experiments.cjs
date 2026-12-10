const assert = require("assert").strict;
const m = require("../../docs/demos/lib/math.js");
const shadows = require("../../docs/demos/field-shadows/shadow.js");
const close = (x,y,eps=1e-9) => assert.ok(Math.abs(x-y) < eps, x + " vs " + y);

// Geometry & terrain morph + native program9 MaterialCmb.b height-modulated splat
close(m.morphWeight(.5,.5,128),0);
close(m.morphWeight(1,.5,128),1);
close(m.terrainHeight(2,1,1,.5,128),1);
close(m.terrainHeight(2,1,.5,.5,128),2);
close(m.overlapWeight(.1,0,1.66666662693,0),.166666662693);
close(m.overlapWeight(0,0,1.66666662693,2),1);
close(m.materialSplatWeight(0,.2,.8),0);
close(m.materialSplatWeight(1,.2,.8),1);
close(m.materialSplatWeight(.37,.4,.4),.37);
close(m.materialSplatWeight(.5,0,1),1/1.05);

// Real-Time Shadows (field-shadows/shadow.js)
close(shadows.bakedAt(12.5),0.31640625);
close(shadows.bakedAt(16.0),0.586181640625);
for (const c of shadows.CASES) {
  const got = shadows.evaluate(c.x, c.z, {
    baked: shadows.bakedAt(12.5),
    scale: c.scale,
    previousEnabled: true,
    bakedEnabled: true,
  });
  close(got.final, c.expected, 1e-6);
}

// Terrain SSAO
close(m.terrainAo(20,1,120,[20,20,20,20]),1);
assert.equal(Math.round(m.terrainAo(20,1,120,[19.1,19.1,19.1,19.1])*255),183);
close(m.terrainAo(120,1,120,[119,119,119,119]),1);

// Cubemap history & LightAnalyzer reduction
const faces = Array.from({length:6},()=>[.2,.4,.8]), input=faces.map(()=>[1,0,0]);
const updated=m.updateCube(faces,input,1);
updated[2].forEach((x,i)=>close(x,[.359375,.31640625,.625][i]));
assert.deepEqual(updated[0],faces[0]);
const source=new Float64Array(640*360).fill(.5);
const r=m.reduceVisibility(source,640,360,.6,.5);
assert.deepEqual(r.levels.map(l=>[l.width,l.height]),[[64,45],[32,23],[16,12],[8,6],[4,3],[2,2]]);
close(r.exposure,.300048828125); close(r.control,(.300048828125 * .5) ** 3);

// Multi-layer fog & PS 24 single-fog water composition
const fog=m.fogLayers(.2,0,0,0,[[.5,.25,.125],[0,0,0],[0,0,0],[0,0,0]]);
close(fog.transmission,.8);
m.composeFog([1,.5,.25],fog).forEach((x,i)=>close(x,[.9,.45,.225][i]));
const multiFog=m.fogLayers(.2,.1,.1,.5,[[.4,.5,.6],[.2,.3,.4],[.1,.1,.2],[0,0,0]]);
assert.ok(multiFog.transmission > 0 && multiFog.transmission < 1);
const wf=[.18,.24,.36], ws=.72, wSurf=[.12,.20,.25], wL=[.45,.38,.22];
for (const opacity of [0, 0.4, 1]) {
  const tw = 1 - opacity;
  const behind = wf.map((f,i)=>f + ws * wL[i]);
  const got = m.waterCompose(wf, ws, wSurf, behind.map(v=>v*tw), tw);
  const native = wf.map((f,i)=>f + ws * wSurf[i] + ws * ws * tw * wL[i]);
  got.forEach((v,i)=>close(v, native[i], 1e-6));
}

// Weather wetness & wetSurface (including indoor mask and wet > 0.5 tilt)
close(m.wetness(.8,0,0,200,1),0);
close(m.wetness(.8,1,0,25,1),0);
close(m.wetness(.8,0,1,25,1),0);
close(m.wetness(.8,0,0,80,1),.8);
close(m.wetSurface(.2,[0,1,0],[0,0,1],.8,.5,1).gloss,.75);
close(m.wetSurface(.2,[0,1,0],[0,0,1],.8,.5,1).weight,0);
assert.ok(m.wetSurface(.2,[0,1,0],[0,0,1],.8,.9,1).weight > 0);

// PBR direct lighting (metallic & dielectric), display mapping, guided upsampling
const lit=m.fieldDirect([0,1,0],[0,1,0],[0,1,0],[.3,.5,.7],1,.2,[1,1,1],1,1,1);
assert.deepEqual(lit.diffuse,[0,0,0]);
lit.f0.forEach((c,i)=>close(c,[.3,.5,.7][i]));
const diel=m.fieldDirect([0,1,0],[0,1,0],[0,1,0],[.3,.5,.7],0,.2,[1,1,1],1,1,1);
diel.f0.forEach(c=>close(c,.04));
assert.ok(diel.diffuse[0] > 0 && diel.specular[0] > 0);
assert.deepEqual(m.displayMap([0,0,0],[0,0,0],.99,.18),[0,0,0]);
const mapped=m.displayMap([.6,.3,.1],[.05,.05,.05],.99,.18);
assert.ok(mapped[0] > mapped[1] && mapped[1] > mapped[2] && mapped[0] <= 1);
const w=m.guideWeights(.5,.5,4,.5,[[4,.5],[8,.5],[4,.5],[8,.5]],true,.5);
close(w[1]+w[3],0);close(w.reduce((a,b)=>a+b,0),1);
console.log("Verified numerical fixtures across terrain morph/splat, field shadows, SSAO, environment reduction, fog/water, wetness and material rendering.");
