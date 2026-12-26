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
    """{GIM offset: [(u0, v0, u1, v1)]} in texture units (0..1) over the whole file."""
    out, i = {}, d.find(MAGIC)
    while i >= 0:
        end = d.find(MAGIC, i + 16)
        everything = list(deep(d, i + 16, end if end > 0 else len(d)))
        for m, kind, _, _, inside in everything:
            if kind != 3:
                continue
            textures, materials, parts = [], [], []
            for p, k, head, size, inner in chunks(d, *inside):
                if k == 0xA:
                    textures.append(d.find(b"MIG.00.1PSP", p, p + size))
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
                                us, vs = zip(*uv)
                                for look in looks:
                                    out.setdefault(textures[look], []).append((min(us), min(vs), max(us), max(vs)))
        i = end
    return out


def main():
    d = Path(sys.argv[1]).read_bytes()
    for at, rects in sorted(sprites(d).items()):
        print(f"{at:X}: " + " ".join("%.3f,%.3f-%.3f,%.3f" % r for r in sorted(set(rects))))


if __name__ == "__main__":
    main()
