#!/usr/bin/env python3
"""
Generate top-down Rexuiz on-screen radar minimaps (gfx/<map>_radar.png)
from Quake 1 BSP29 and BSP2 files, matching 1vs1/qcsrc/client/radar.qc's
exact coordinate system, and print the .mapinfo `size` line.

Usage:
    python3 gen_q1_radar.py <map.bsp> <out_radar.png> [--size 512]
"""

import argparse
import os
import struct
from PIL import Image, ImageDraw

LUMP_PLANES = 1
LUMP_TEXTURES = 2
LUMP_VERTICES = 3
LUMP_TEXINFO = 6
LUMP_FACES = 7
LUMP_EDGES = 12
LUMP_SURFEDGES = 13
LUMP_MODELS = 14


def parse_bsp(path: str):
    with open(path, "rb") as f:
        data = f.read()

    magic = data[:4]
    is_bsp2 = (magic == b"BSP2")
    if not is_bsp2:
        ver = struct.unpack_from("<I", data, 0)[0]
        if ver != 29:
            raise ValueError(f"Unsupported BSP version: {ver} (expected 29 or BSP2)")

    lumps = [struct.unpack_from("<II", data, 4 + i * 8) for i in range(15)]

    m_ofs, _ = lumps[LUMP_MODELS]
    mins = struct.unpack_from("<3f", data, m_ofs)
    maxs = struct.unpack_from("<3f", data, m_ofs + 12)

    p_ofs, p_len = lumps[LUMP_PLANES]
    planes = [struct.unpack_from("<3f", data, off) for off in range(p_ofs, p_ofs + p_len, 20)]

    t_ofs, t_len = lumps[LUMP_TEXTURES]
    tex_names = []
    if t_len >= 4:
        numtex = struct.unpack_from("<I", data, t_ofs)[0]
        for i in range(numtex):
            rel = struct.unpack_from("<i", data, t_ofs + 4 + i * 4)[0]
            if rel < 0 or t_ofs + rel + 16 > len(data):
                tex_names.append("")
            else:
                raw_name = data[t_ofs + rel : t_ofs + rel + 16]
                tex_names.append(raw_name.split(b"\x00", 1)[0].decode("ascii", "ignore").lower())

    ti_ofs, ti_len = lumps[LUMP_TEXINFO]
    texinfos = []
    for off in range(ti_ofs, ti_ofs + ti_len, 40):
        miptex = struct.unpack_from("<i", data, off + 32)[0]
        texinfos.append(tex_names[miptex] if 0 <= miptex < len(tex_names) else "")

    v_ofs, v_len = lumps[LUMP_VERTICES]
    verts = [struct.unpack_from("<3f", data, off) for off in range(v_ofs, v_ofs + v_len, 12)]

    e_ofs, e_len = lumps[LUMP_EDGES]
    if is_bsp2:
        edges = [struct.unpack_from("<2I", data, off) for off in range(e_ofs, e_ofs + e_len, 8)]
    else:
        edges = [struct.unpack_from("<2H", data, off) for off in range(e_ofs, e_ofs + e_len, 4)]

    se_ofs, se_len = lumps[LUMP_SURFEDGES]
    surfedges = struct.unpack_from(f"<{se_len // 4}i", data, se_ofs)

    f_ofs, f_len = lumps[LUMP_FACES]
    stride = 28 if is_bsp2 else 20
    fmt = "<5I" if is_bsp2 else "<HHIHH"
    faces = []

    for fi in range(f_len // stride):
        off = f_ofs + fi * stride
        planenum, side, firstedge, numedges, texinfo_idx = struct.unpack_from(fmt, data, off)
        tname = texinfos[texinfo_idx] if 0 <= texinfo_idx < len(texinfos) else ""
        if tname.startswith(("sky", "trigger", "clip", "skip", "hint", "nodraw")):
            continue
        nx, ny, nz = planes[planenum]
        if side:
            nx, ny, nz = -nx, -ny, -nz

        poly = []
        for ei in range(firstedge, firstedge + numedges):
            se = surfedges[ei]
            v_idx = edges[se][0] if se >= 0 else edges[-se][1]
            poly.append(verts[v_idx])
        if len(poly) >= 3:
            faces.append((poly, (nx, ny, nz), tname))

    return mins, maxs, faces


def render_radar(bsp_path: str, out_png: str, size: int = 512):
    mins, maxs, faces = parse_bsp(bsp_path)

    # Exact radar.qc coordinate system
    picmin = list(mins)
    picmax = list(maxs)
    ext_x = picmax[0] - picmin[0]
    ext_y = picmax[1] - picmin[1]
    if ext_y > ext_x:
        d = (ext_y - ext_x) * 0.5
        picmin[0] -= d
        picmax[0] += d
    else:
        d = (ext_x - ext_y) * 0.5
        picmin[1] -= d
        picmax[1] += d

    margin_x = (picmax[0] - picmin[0]) / 64.0
    margin_y = (picmax[1] - picmin[1]) / 64.0
    picmin[0] -= margin_x
    picmax[0] += margin_x
    picmin[1] -= margin_y
    picmax[1] += margin_y

    span_x = picmax[0] - picmin[0]
    span_y = picmax[1] - picmin[1]
    z_min, z_max = mins[2], maxs[2]
    z_span = max(z_max - z_min, 1.0)

    hi = size * 2
    img = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def to_px(v):
        tx = (v[0] - picmin[0]) / span_x
        ty = (v[1] - picmin[1]) / span_y
        return (tx * (hi - 1), (1.0 - ty) * (hi - 1))

    floors = []
    walls = []
    for poly, (nx, ny, nz), tname in faces:
        avg_z = sum(v[2] for v in poly) / len(poly)
        if nz > 0.35:
            floors.append((avg_z, poly, tname))
        elif abs(nz) <= 0.35:
            walls.append((avg_z, poly, tname))

    floors.sort(key=lambda item: item[0])
    for avg_z, poly, tname in floors:
        t = max(0.0, min(1.0, (avg_z - z_min) / z_span))
        pts = [to_px(v) for v in poly]
        if "lava" in tname:
            col = (210, 85, 35, 225)
        elif "slime" in tname:
            col = (70, 170, 75, 225)
        elif tname.startswith("*") or "water" in tname:
            col = (55, 120, 190, 215)
        else:
            r = int(70 + 135 * t)
            g = int(82 + 138 * t)
            b = int(98 + 132 * t)
            col = (r, g, b, 215)
        draw.polygon(pts, fill=col)

    walls.sort(key=lambda item: item[0])
    for avg_z, poly, tname in walls:
        pts = [to_px(v) for v in poly]
        if len(pts) >= 2:
            p0 = pts[0]
            p1 = max(pts, key=lambda p: (p[0] - p0[0]) ** 2 + (p[1] - p0[1]) ** 2)
            p2 = max(pts, key=lambda p: (p[0] - p1[0]) ** 2 + (p[1] - p1[1]) ** 2)
            draw.line([p1, p2], fill=(215, 228, 242, 130), width=1)

    out = img.resize((size, size), Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    out.save(out_png, "PNG", optimize=True)
    return mins, maxs


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate Rexuiz radar PNG from Q1 BSP29/BSP2.")
    ap.add_argument("bsp", help="Path to input .bsp file")
    ap.add_argument("out_png", help="Path to output gfx/<map>_radar.png")
    ap.add_argument("--size", type=int, default=512, help="Output width/height (square)")
    args = ap.parse_args()
    mins, maxs = render_radar(args.bsp, args.out_png, args.size)
    print(
        f"size {int(mins[0])} {int(mins[1])} {int(mins[2])} "
        f"{int(maxs[0])} {int(maxs[1])} {int(maxs[2])}"
    )


if __name__ == "__main__":
    main()
