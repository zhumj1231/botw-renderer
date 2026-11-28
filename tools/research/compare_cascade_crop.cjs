// Compare apparent native cascade coverage of two camera-frustum candidates.
// Usage: node compare_cascade_crop.cjs STAGES_JSON FOV_Y_DEG ASPECT NEAR_M
const assert = require('node:assert/strict');
const fs = require('node:fs');

const [filename, fovArg, aspectArg, nearArg] = process.argv.slice(2);
const [fov, aspect, cameraNear] = [fovArg, aspectArg, nearArg].map(Number);
assert(filename && fov > 0 && fov < 180 && aspect > 0 && cameraNear > 0,
    'Usage: node compare_cascade_crop.cjs STAGES_JSON FOV_Y_DEG ASPECT NEAR_M');
const data = JSON.parse(fs.readFileSync(filename, 'utf8').replace(/^\uFEFF/, ''));
const slope = Math.tan(fov * Math.PI / 360);
const tolerance = 1e-5;

function corners(near, far, rows) {
    const projected = [];
    for (const depth of [near, far]) {
        for (const y of [-1, 1]) {
            for (const x of [-1, 1]) {
                const p = [x * aspect * depth * slope, y * depth * slope, -depth, 1];
                const [u, v, , w] = rows.map(row => row.reduce((sum, value, index) => sum + value * p[index], 0));
                assert(w > 0, 'Frustum corner is behind the cascade projection');
                projected.push([u / w, v / w, w]);
            }
        }
    }
    return {
        bounds: ['u', 'v', 'w'].map((_, axis) => {
            const values = projected.map(p => p[axis]);
            return [Math.min(...values), Math.max(...values)];
        }),
        outside: projected.filter(([u, v]) => Math.min(u, v) < -tolerance
            || Math.max(u, v) > 1 + tolerance).length,
    };
}

const result = {};
for (const [frame, value] of Object.entries(data)) {
    const { projection, split_m: splits } = value.native_shadow_projection;
    assert.equal(projection.length, splits.length, 'Projection and split counts differ');
    result[frame] = projection.map((cascade, index) => {
        const rows = cascade.gx2_uv_forward_depth_rows;
        assert(rows && rows.length === 4 && rows.every(row => row.length === 4),
            'Expected four raw GX2 UV/depth rows');
        const previous = index === 0 ? cameraNear : splits[index - 1];
        const far = splits[index];
        assert(far > previous, 'Invalid cascade split');
        return {
            range_m: [previous, far],
            disjoint: corners(previous, far, rows),
            cumulative: corners(cameraNear, far, rows),
        };
    });
}
console.log(JSON.stringify(result, null, 2));
