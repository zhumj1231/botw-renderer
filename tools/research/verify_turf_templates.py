"""Regenerate the two JP v208 DrawTurf templates and verify their capture digests."""

import hashlib
import json

import numpy as np


TRIANGLES = 6400
CANDIDATES = 20000
DRAWS_PER_CANDIDATE = 9
DRAW_SEED = 0x01234567
CLUSTER_SEED = 0x98765432
CLUSTERS = 5
MASK = 0xFFFFFFFF
CORNERS = [[129, 0], [127, 0], [0, 127]]
CAPTURE_DIGESTS = (
    "b5c3897f1b53991d9687ec3f29626c2070e583e8359eb359cabc744240e2bbb6",
    "e4c92dcdd8ab5db3c9f539b846675c1c0ad53ef8397aee2f6500a3a71f688ebf",
)


def random_words(seed, count):
    state = []
    for index in range(1, 5):
        seed = ((seed ^ (seed >> 30)) * 0x6C078965 + index) & MASK
        state.append(seed)
    for _ in range(count):
        x, y, z, w = state
        t = (x ^ (x << 11)) & MASK
        value = w ^ (w >> 19) ^ t ^ (t >> 8)
        state[:] = y, z, w, value
        yield value


def unit(words):
    return (words >> 9).astype(np.float32) / np.float32(1 << 23)


def normal(radius, angle):
    return np.sqrt(-2 * np.log(radius)) * np.sin(np.float32(2 * np.pi) * angle)


def pack_roots(xz):
    return (255 * np.clip(xz * np.float32(1 / 6) + 0.5, 0, 1)).astype(np.uint8)


def unique_roots(roots):
    seen = set()
    accepted = []
    for index, (x, z) in enumerate(roots):
        key = (int(x) & 127, int(z) & 127)
        if key in seen:
            continue
        seen.add(key)
        accepted.append(index)
        if len(accepted) == TRIANGLES:
            return np.array(accepted)
    raise ValueError("insufficient unique root candidates")


def pack_template(roots, angles, lengths, lean, selected):
    payload = np.column_stack((roots, angles, lengths, lean))
    packed = np.empty((TRIANGLES, 3, 8), np.uint8)
    packed[:, :, :6] = payload[selected, None, :]
    packed[:, :, 6:] = CORNERS
    return packed


def generate():
    words = np.fromiter(random_words(DRAW_SEED, CANDIDATES * DRAWS_PER_CANDIDATE), np.uint32)
    words = words.reshape(-1, DRAWS_PER_CANDIDATE)
    random = unit(words)
    gaussian = normal(random[:, [1, 3]], random[:, [2, 4]])
    angles = (words[:, 7] >> 24).astype(np.uint8)
    lean = random[:, 5:7] - 0.5
    lean /= np.sqrt(1 + (lean * lean).sum(1)[:, None])
    packed_lean = (127 * lean).astype(np.int8).view(np.uint8)
    length_variation = random[:, 8] * np.float32(0.2)

    roots = pack_roots(gaussian)
    selected = unique_roots(roots)
    lengths = (255 * (np.float32(0.8) + length_variation)).astype(np.uint8)
    first = pack_template(roots, angles, lengths, packed_lean, selected)
    first_end = int(selected[-1]) + 1

    cluster_words = np.fromiter(random_words(CLUSTER_SEED, CLUSTERS * 4), np.uint32)
    cluster_random = unit(cluster_words.reshape(CLUSTERS, 4))
    centres = np.float32(0.8) * normal(cluster_random[:, [0, 2]], cluster_random[:, [1, 3]])
    selector = (words[:, 0].astype(np.uint64) * CLUSTERS >> 32).astype(int)
    roots = pack_roots(gaussian * np.float32(0.5) + centres[selector])
    selected = unique_roots(roots[first_end:]) + first_end
    attenuation = np.clip(1 - np.sqrt((gaussian * gaussian).sum(1)) * np.float32(0.5), 0.2, 1)
    lengths = (255 * (np.float32(0.8) * attenuation + length_variation)).astype(np.uint8)
    second = pack_template(roots, angles, lengths, packed_lean, selected)
    second_end = int(selected[-1]) + 1
    return (first, second), (first_end, second_end - first_end)


def verify():
    templates, counts = generate()
    digests = tuple(hashlib.sha256(template.tobytes()).hexdigest() for template in templates)
    if digests != CAPTURE_DIGESTS:
        raise AssertionError(f"DrawTurf template digests differ: {digests}")
    return {"sha256": digests, "candidates_consumed": counts}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
