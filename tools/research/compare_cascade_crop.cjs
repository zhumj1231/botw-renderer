// Compare apparent native cascade coverage of two camera-frustum candidates.
// Usage: node compare_cascade_crop.cjs STAGES_JSON FOV_Y_DEG ASPECT NEAR_M [BUILDER_JSON|--native-projection]
const assert = require('node:assert/strict');
const fs = require('node:fs');

const [filename, fovArg, aspectArg, nearArg, candidateFile] = process.argv.slice(2);
const [fov, aspect, cameraNear] = [fovArg, aspectArg, nearArg].map(Number);
assert(filename && fov > 0 && fov < 180 && aspect > 0 && cameraNear > 0,
    'Usage: node compare_cascade_crop.cjs STAGES_JSON FOV_Y_DEG ASPECT NEAR_M [BUILDER_JSON|--native-projection]');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
const data = read(filename);
const checkNative = candidateFile === '--native-projection';
const candidate = candidateFile && !checkNative ? read(candidateFile) : null;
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

function lightAxes(light) {
    const unit = v => v.map(x => x / Math.hypot(...v));
    const cross = (a, b) => [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ];
    const z = unit(light.map(x => -x));
    const x = unit(cross(light, [0, 0, -1]));
    return [x, cross(z, x), z];
}

function nearBox(light, far) {
    const axes = lightAxes(light);
    const points = frustumCorners(cameraNear, far + 0.5);
    return [
        ...axes.map((axis, index) => {
            const distances = points.map(point => project([axis], point)[0]);
            const low = Math.min(...distances);
            const high = Math.max(...distances);
            // Output GX2 texture UV and forward depth for the comparison.
            const positive = index === 0;
            const scale = (positive ? 1 : -1) / (high - low);
            return [...axis.map(v => scale * v), -scale * (positive ? low : high)];
        }),
        [0, 0, 0, 1],
    ];
}

function outerBox(light, near, far) {
    const [x, y, z] = lightAxes(light);
    const corners = frustumCorners(near, far);
    const minY = Math.min(...corners.map(point => project([y], point)[0]));
    const maxY = Math.max(...corners.map(point => project([y], point)[0]));
    const forwardY = -y[2];
    const forwardZ = -z[2];
    const zOrigin = (near - forwardY * minY) / forwardZ;
    const eyeFar = Math.min(far, near + forwardY * (maxY - minY));
    const wOffset = (near + Math.sqrt(near * eyeFar)) / forwardY - minY;
    const warp = [[...x, 0], [0, 0, 0, 1], [...z, -zOrigin], [...y, wOffset]];
    const warped = corners.map(point => {
        const [u, v, d, w] = project(warp, point);
        return [u / w, v / w, d / w];
    });
    // Each GX2 sampling axis decreases with its corresponding warped axis.
    return [
        ...warp.slice(0, 3).map((row, i) => {
            const projected = warped.map(point => point[i]);
            const low = Math.min(...projected);
            const high = Math.max(...projected);
            return row.map((x, j) => (high * warp[3][j] - x) / (high - low));
        }),
        warp[3],
    ];
}

const result = {};
for (const [frame, value] of Object.entries(data)) {
    const { projection, split_m: splits, light_direction_view: light } = value.native_shadow_projection;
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
        if (checkNative) {
            const built = index === 0
                ? nearBox(light, far)
                : outerBox(light, Math.max(cameraNear, previous - index), far + (index === 1 ? 1 : 0));
            row.native_builder = compareProjection(previous, far, rows, built);
        }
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
