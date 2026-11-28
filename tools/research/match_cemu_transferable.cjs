// Read Cemu FileCache v3 transferables and match native pixel-shader bytes
// against Wii U archive .code files. Emits metadata only.
// node match_cemu_transferable.cjs CACHE ShaderSerializer.cpp ARCHIVE_DIRECTORY...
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

function pixelShader(data, dictionary) {
    assert.equal(data[18], 1, 'Unsupported register serializer version');
    // The register payload precedes the shader bytes. Its contents do not
    // affect the native code comparison and can be skipped with its length.
    const at = 21 + data.readUInt16BE(19);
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
assert(cachePath && serializerPath && archives.length,
    'Usage: node match_cemu_transferable.cjs CACHE ShaderSerializer.cpp ARCHIVE_DIRECTORY...');
const dictionary = dictionaryFromSource(fs.readFileSync(serializerPath, 'utf8'));
const candidates = new Map();
for (const dir of archives) {
    for (const name of fs.readdirSync(dir)) {
        if (!/^\d+-stage1\.code$/.test(name)) continue;
        const binary = fs.readFileSync(path.join(dir, name));
        const hash = sha(binary);
        if (!candidates.has(hash)) candidates.set(hash, []);
        candidates.get(hash).push({ archive: path.basename(dir), name, binary });
    }
}
assert(candidates.size > 0, 'No extracted pixel shader code files found');

const entryTypes = {};
const matches = [];
for (const data of entries(fs.readFileSync(cachePath))) {
    const type = data[0].toString(16);
    entryTypes[type] = (entryTypes[type] || 0) + 1;
    if (data[0] !== 0x21) continue; // v1 separable pixel shader
    const { binary, cacheShaderHash } = pixelShader(data, dictionary);
    const binarySha256 = sha(binary);
    const exact = (candidates.get(binarySha256) || []).filter(item => binary.equals(item.binary));
    if (exact.length) {
        matches.push({ cacheShaderHash, binarySha256, codeBytes: binary.length,
            archiveCandidates: exact.map(({ archive, name }) => ({ archive, name })) });
    }
}
console.log(JSON.stringify({ entryTypes, archivePixelHashes: candidates.size, matches }, null, 2));
