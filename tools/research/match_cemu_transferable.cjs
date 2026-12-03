// Read Cemu FileCache v3 transferables and match native shader bytes
// against Wii U archive .code files. Emits metadata unless asked to extract a local target.
// node match_cemu_transferable.cjs CACHE ShaderSerializer.cpp ARCHIVE_DIRECTORY... [--shader-key KEY]
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');

function dictionaryFromSource(source) {
    const initializer = /const uint8 s_shaderDict\[0x[0-9a-f]+\][^{}]*\{([^{}]+)\}/i.exec(source);
    assert(initializer, 'Cemu shader dictionary initializer is missing');
    const compressed = Buffer.from(Array.from(
        initializer[1].matchAll(/0x([0-9a-f]{2})\b/gi), match => parseInt(match[1], 16)));
    return zlib.zstdDecompressSync(compressed);
}

function* entries(cache) {
    assert.equal(cache.readUInt32LE(0), 0x8371b696, 'Expected FileCache v3');
    const base = Number(cache.readBigUInt64LE(8));
    const start = base + Number(cache.readBigUInt64LE(16));
    const size = cache.readUInt32LE(24);
    assert(Number.isSafeInteger(start) && start >= 28 && size >= 32
        && size % 32 === 0 && start + size <= cache.length, 'Invalid cache table');
    assert.equal(cache.readBigUInt64LE(start), 0xefefefefefefefefn, 'Missing table entry');
    assert.equal(cache.readBigUInt64LE(start + 8), 0xfefefefefefefefen, 'Missing table entry');
    for (let at = start + 32; at < start + size; at += 32) {
        const length = cache.readUInt32LE(at + 24);
        if (!length) continue;
        const offset = base + Number(cache.readBigUInt64LE(at + 16));
        assert(Number.isSafeInteger(offset) && offset >= base && offset + length <= cache.length,
            'Invalid cache entry');
        const raw = cache.subarray(offset, offset + length);
        let data = raw;
        if (cache[at + 28] & 1) {
            const expected = raw.readUInt32BE(0);
            data = zlib.inflateSync(raw.subarray(4), { maxOutputLength: expected });
            assert.equal(data.length, expected, 'FileCache entry length mismatch');
        }
        yield data;
    }
}

function shaderProgram(data, dictionary, vertex) {
    assert.equal(data[18], 1, 'Unsupported register serializer version');
    // The register payload precedes the shader bytes. Its contents do not
    // affect the native code comparison and can be skipped with its length.
    let at = 21 + data.readUInt16BE(19);
    if (vertex) {
        assert.equal(data[at], 1, 'Unsupported fetch shader serializer version');
        at += 9 + data.readUInt32BE(at + 5);
    }
    assert.equal(data[at], 1, 'Unsupported shader serializer version');
    const size = data.readUInt32BE(at + 1);
    const packedSize = data.readUInt32BE(at + 5);
    assert(size > 0 && size < 128 * 1024 * 1024 && at + 9 + packedSize === data.length,
        'Invalid shader payload');
    const binary = zlib.zstdDecompressSync(data.subarray(at + 9), {
        dictionary,
        maxOutputLength: size,
    });
    assert.equal(binary.length, size, 'GX2 code length mismatch');
    return { binary, cacheShaderHash: data.subarray(1, 17).toString('hex') };
}

function sha(bytes) {
    return createHash('sha256').update(bytes).digest('hex');
}

const [cachePath, serializerPath, ...archives] = process.argv.slice(2);
const extractIndex = archives.indexOf('--extract-target');
const extractPath = extractIndex === -1 ? undefined : archives.splice(extractIndex, 2)[1];
if (extractIndex !== -1) assert(extractPath, 'Expected a local output path for --extract-target');
const stageIndex = archives.indexOf('--stage');
const stage = stageIndex === -1 ? 'pixel' : archives.splice(stageIndex, 2)[1];
assert(['pixel', 'vertex'].includes(stage), 'Expected --stage pixel or --stage vertex');
const vertex = stage === 'vertex';
const fileStage = vertex ? 0 : 1;
const cacheStage = vertex ? 0x01 : 0x21;
const keyIndex = archives.indexOf('--shader-key');
let targetKey;
if (keyIndex !== -1) {
    const supplied = archives.splice(keyIndex, 2)[1];
    assert(supplied, 'Expected a value for --shader-key');
    targetKey = supplied.toLowerCase().replace(/^shader_/, '').replace('_', '');
    assert(/^[0-9a-f]{32}$/.test(targetKey), 'Expected Cemu base and auxiliary shader hashes');
}
assert(!extractPath || targetKey, '--extract-target requires a full --shader-key');
assert(cachePath && serializerPath && (archives.length || extractPath),
    'Supply archive directories for matching or --shader-key and --extract-target for extraction');
const dictionary = dictionaryFromSource(fs.readFileSync(serializerPath, 'utf8'));
const candidates = new Map();
for (const dir of archives) {
    for (const name of fs.readdirSync(dir)) {
        if (!name.endsWith(`-stage${fileStage}.code`)) continue;
        const binary = fs.readFileSync(path.join(dir, name));
        const hash = sha(binary);
        if (!candidates.has(hash)) candidates.set(hash, []);
        candidates.get(hash).push({ archive: path.basename(dir), name, binary });
    }
}
if (archives.length) {
    assert(candidates.size > 0, 'No extracted shader code files found for the selected stage');
}

const entryTypes = {};
const matches = [];
const targetEntries = [];
const exactTargetCode = [];
for (const data of entries(fs.readFileSync(cachePath))) {
    const type = data[0].toString(16);
    entryTypes[type] = (entryTypes[type] || 0) + 1;
    if (data[0] !== cacheStage) continue; // selected v1 separable stage
    const { binary, cacheShaderHash } = shaderProgram(data, dictionary, vertex);
    const binarySha256 = sha(binary);
    const exact = (candidates.get(binarySha256) || []).filter(item => binary.equals(item.binary));
    const row = { cacheShaderHash, binarySha256, codeBytes: binary.length,
        archiveCandidates: exact.map(({ archive, name }) => ({ archive, name })) };
    if (exact.length) matches.push(row);
    if (targetKey && cacheShaderHash.startsWith(targetKey.slice(0, 16))) targetEntries.push(row);
    if (extractPath && cacheShaderHash === targetKey) exactTargetCode.push(binary);
}
if (extractPath) {
    assert.equal(exactTargetCode.length, 1, 'Expected one exact same-stage cache record');
    fs.writeFileSync(extractPath, exactTargetCode[0], { flag: 'wx' });
}
console.log(JSON.stringify({ stage, entryTypes, archiveShaderHashes: candidates.size,
    matches, targetKey, targetEntries }, null, 2));
