// Compare apparent native cascade coverage of two camera-frustum candidates.
// Usage: node compare_cascade_crop.cjs STAGES_JSON FOV_Y_DEG ASPECT NEAR_M [BUILDER_JSON]
const assert = require('node:assert/strict');
const fs = require('node:fs');

const [filename, fovArg, aspectArg, nearArg, candidateFile] = process.argv.slice(2);
const [fov, aspect, cameraNear] = [fovArg, aspectArg, nearArg].map(Number);
assert(filename && fov > 0 && fov < 180 && aspect > 0 && cameraNear > 0,
    'Usage: node compare_cascade_crop.cjs STAGES_JSON FOV_Y_DEG ASPECT NEAR_M [BUILDER_JSON]');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
const data = read(filename);
const candidate = candidateFile ? read(candidateFile) : null;
const slope = Math.tan(fov * Math.PI / 360);
const tolerance = 1e-5;

function frustumCorners(near, far) {
    const points = [];
    for (const depth of [near, far]) {
        for (const y of [-1, 1]) {
            for (const x of [-1, 1]) {
                points.push([x * aspect * depth * slope, y * depth * slope, -depth, 1]);
            }
        }
    }
    return points;
}

function project(rows, point) {
    return rows.map(row => row.reduce((sum, value, index) => sum + value * point[index], 0));
}

function corners(near, far, rows) {
    const projected = frustumCorners(near, far).map(point => {
        const [u, v, , w] = project(rows, point);
        assert(w > 0, 'Frustum corner is behind the cascade projection');
        return [u / w, v / w, w];
    });
    return {
        bounds: ['u', 'v', 'w'].map((_, axis) => {
            const values = projected.map(p => p[axis]);
            return [Math.min(...values), Math.max(...values)];
        }),
        outside: projected.filter(([u, v]) => Math.min(u, v) < -tolerance
            || Math.max(u, v) > 1 + tolerance).length,
    };
}

function compareProjection(near, far, reference, built) {
    const points = frustumCorners(near, far);
    for (const [x, y, fraction] of [[0.35, -0.2, 0.25], [-0.25, 0.4, 0.75]]) {
        const depth = near + (far - near) * fraction;
        points.push([x * aspect * depth * slope, y * depth * slope, -depth, 1]);
    }
    const maximum = [0, 0, 0];
    let invalid = 0;
    for (const point of points) {
        const a = project(reference, point);
        const b = project(built, point);
        const minW = 1e-7 * Math.hypot(...built[3]) * Math.hypot(...point);
        if (!(b[3] > minW)) {
            invalid += 1;
            continue;
        }
        for (let lane = 0; lane < maximum.length; lane++) {
            maximum[lane] = Math.max(maximum[lane], Math.abs(a[lane] / a[3] - b[lane] / b[3]));
        }
    }
    return { samples: points.length, invalid_divide: invalid,
        max_abs_uv_depth: invalid === points.length ? null : maximum };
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
        const row = {
            range_m: [previous, far],
            disjoint: corners(previous, far, rows),
            cumulative: corners(cameraNear, far, rows),
        };
        if (candidate) {
            const built = candidate[frame].native_shadow_projection;
            const rowsBuilt = built.projection[index].gx2_uv_forward_depth_rows;
            assert(rowsBuilt.length === 4 && rowsBuilt.every(r => r.length === 4 && r.every(Number.isFinite)),
                'Expected finite candidate GX2 projection rows');
            row.builder = compareProjection(previous, far, rows, rowsBuilt);
            row.builder.split_error_m = built.split_m[index] - far;
        }
        return row;
    });
}
console.log(JSON.stringify(result, null, 2));
