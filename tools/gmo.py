"""gmo.py: which parts of a texture the 3D models show (GMO, `OMG.00.1PSP`, inside FRP containers).

    python -X utf8 tools/gmo.py FILE            every texture (GIM offset) and the texture rectangles its meshes show

Chunks: u16 type, u16 header size, u32 size; types without bit 15 go on with u32 child offset, u32 data offset and hold
chunks. Used here: 3 model, 5 part, 6 mesh (0x8061 = its material, 0x8066 = strips of vertex indices), 7 vertex arrays
(32 bytes a vertex: u, v, normal, position), 8 material > 9 layer (0x8091 = its texture), 0xA texture (holds a GIM).
Motions that move the texture over the mesh are not followed."""
import struct
import sys
from pathlib import Path

MAGIC = b"OMG.00.1PSP"


def chunks(d, p, end):
    while p + 8 <= end:
        kind, head, size = struct.unpack_from("<HHI", d, p)
        if size < 8 or p + size > end:
            return
        child = 0 if kind & 0x8000 else struct.unpack_from("<I", d, p + 8)[0]
        yield p, kind, head, size, (p + child, p + size) if 0 < child < size else (0, 0)
        p += size


def deep(d, p, end):
    for c in chunks(d, p, end):
        yield c
        yield from deep(d, *c[4])


def vertices(d, p, head, size):
    """[(u, v)] of a vertex array chunk."""
    data = struct.unpack_from("<I", d, p + 12)[0]
    count = struct.unpack_from("<I", d, p + head + 4)[0]
    room = (size - data) // 32
    count = count if 0 < count <= room else room
    return [struct.unpack_from("<2f", d, p + data + 32 * i) for i in range(count)]


def sprites(d):
    """{GIM offset: [(u0, v0, u1, v1)]}: the box around each strip of `strips`."""
    return {at: [(min(u for u, _ in s), min(v for _, v in s), max(u for u, _ in s), max(v for _, v in s)) for s in found]
            for at, found in strips(d).items()}


def strips(d):
    """{GIM offset: [((u, v), ...)]}, triangle strips in texture units (0..1) over the whole file.

    A model may name a texture whose picture another model of the file holds, or a loose GIM behind it, and the same
    picture may be embedded several times with other meshes on each: every copy gets the strips of all of them."""
    out, names = by_reference(d)
    held = {at for places in names.values() for at in places}
    loose = [at for at in find_all(d, b"MIG.00.1PSP") if at not in held]
    result = {}
    for (name, at, model), rects in out.items():
        if at >= 0:
            picture = d[at:at + struct.unpack_from("<I", d, at + 20)[0] + 16]
            places = [x for x in names[name] if d.startswith(picture, x)]
        else:
            places = names.get(name) or [x for x in loose if x > model][:1]
        for x in places:
            result.setdefault(x, []).extend(rects)
    return result


def find_all(d, what):
    i = d.find(what)
    while i >= 0:
        yield i
        i = d.find(what, i + 1)


def by_reference(d):
    """({(texture name, offset of its picture or -1, offset of the model): strips}, {name: offsets of pictures})."""
    out, names, i = {}, {}, d.find(MAGIC)
    while i >= 0:
        end = d.find(MAGIC, i + 16)
        everything = list(deep(d, i + 16, end if end > 0 else len(d)))
        for m, kind, _, _, inside in everything:
            if kind != 3:
                continue
            textures, materials, parts = [], [], []
            for p, k, head, size, inner in chunks(d, *inside):
                if k == 0xA:
                    name, at = d[p + 16:p + head].rstrip(b"\0"), d.find(b"MIG.00.1PSP", p, p + size)
                    textures.append((name, at, m))
                    if at >= 0:
                        names.setdefault(name, []).append(at)
                elif k == 8:
                    refs = [struct.unpack_from("<I", d, q + 8)[0] & 0xFFF for q, t, *_ in deep(d, *inner) if t == 0x8091]
                    materials.append(refs)
                elif k == 5:
                    parts.append(inner)
            for inner in parts:
                arrays, meshes = [], []
                for p, k, head, size, sub in chunks(d, *inner):
                    if k == 7:
                        arrays.append(vertices(d, p, head, size))
                    elif k == 6:
                        meshes.append(list(chunks(d, *sub)))
                for mesh in meshes:
                    refs = [struct.unpack_from("<I", d, p + 8)[0] & 0xFFF for p, t, *_ in mesh if t == 0x8061]
                    looks = [x for r in refs if r < len(materials) for x in materials[r] if x < len(textures)]
                    for p, t, _, size, _ in mesh:
                        if t != 0x8066 or not looks:
                            continue
                        array, _, count, prims = struct.unpack_from("<4I", d, p + 8)
                        points = arrays[array & 0xFFF] if array & 0xFFF < len(arrays) else []
                        for n in range(prims):
                            at = p + 24 + 2 * n * count
                            if at + 2 * count > p + size:
                                break
                            uv = [points[x] for x in struct.unpack_from(f"<{count}H", d, at) if x < len(points)]
                            if uv:
                                for look in looks:
                                    out.setdefault(textures[look], []).append(tuple(uv))
        i = end
    return out, names


def main():
    d = Path(sys.argv[1]).read_bytes()
    for at, rects in sorted(sprites(d).items()):
        print(f"{at:X}: " + " ".join("%.3f,%.3f-%.3f,%.3f" % r for r in sorted(set(rects))))


if __name__ == "__main__":
    main()
