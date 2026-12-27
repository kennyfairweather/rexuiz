#!/usr/bin/env python3
"""
Batch-convert Rexuiz Classic Campaign Episode 1, 2, and 3 maps (e1m1..e3m6)
into Star Wars: The Empire Strikes Back Coop maps (e*m*_esb.pk3).

Each output .pk3 is lightweight (~1-2 MB) because all shared textures/skyboxes
live in zzz-esb-textures-*.pk3 and all 3D Star Wars Stormtrooper/Droid models
live in zzz-esb-skins-*.pk3 (both served via sv_curl_serverpackages).
"""

import glob
import hashlib
import os
import re
import struct
import zipfile
from PIL import Image, ImageEnhance, ImageOps

SRC = "/Users/kenny/.gemini/antigravity/brain/940139aa-416d-4640-a280-1aaf1baa6474/scratch/esb/esb_all_src"
TEX_DIR = "/Users/kenny/.gemini/antigravity/brain/940139aa-416d-4640-a280-1aaf1baa6474/scratch/esb/shared_tex_pkg/textures/esb"
OUT_DIR = "/Users/kenny/.gemini/antigravity/brain/940139aa-416d-4640-a280-1aaf1baa6474/scratch/esb/out_pk3s"
E1M1_SHOT = "/Users/kenny/.rexuiz/data/screenshots/rexuiz20261227161606-00.jpg"

EP_TITLES = {
    1: ("Star Destroyer & Cloud City", "Bespin"),
    2: ("Hoth Echo Base", "Hoth"),
    3: ("Carbon-Freezing Chamber", "Carbonite"),
    4: ("Death Star Imperial Citadel", "Death Star"),
}

MONSTER_MAP = {
    "monster_army": "monster_soldier_spawn",
    "monster_soldier_spawn": "monster_soldier_spawn",
    "monster_zombie": "monster_soldier_spawn",
    "monster_enforcer": "monster_heavysoldier_spawn",
    "monster_ogre": "monster_heavysoldier_spawn",
    "monster_heavysoldier_spawn": "monster_heavysoldier_spawn",
    "monster_rlgirl_spawn": "monster_heavysoldier_spawn",
    "monster_hell_knight": "monster_fireguy_spawn",
    "monster_knight": "monster_fireguy_spawn",
    "monster_fireguy_spawn": "monster_fireguy_spawn",
    "monster_spearguy_spawn": "monster_fireguy_spawn",
    "monster_demon1": "monster_fireguy_spawn",
    "monster_shambler": "monster_fireguy_spawn",
    "monster_shalrath": "monster_fireguy_spawn",
    "monster_dog": "monster_spider_spawn",
    "monster_spider_spawn": "monster_spider_spawn",
    "monster_wizard": "monster_flyingthing_spawn",
    "monster_flyingthing_spawn": "monster_flyingthing_spawn",
}

KEEP_COMMON = (
    "noshader", "textures/common/", "common/", "clip", "caulk",
    "nodraw", "trigger", "hint", "skip", "origin", "cushion",
)


def pick_hash(name: str, pool: list[str]) -> str:
    h = int(hashlib.md5(name.encode("latin1")).hexdigest()[:8], 16)
    return pool[h % len(pool)]


def map_texture(raw: str, ep: int) -> str | None:
    rl = raw.lower().strip()
    if not rl or any(rl == k or rl.startswith(k) for k in KEEP_COMMON):
        return None
    if any(w in rl for w in ("common/", "caulk", "nodraw", "clip", "trigger", "hint", "skip")):
        return None

    # Skyboxes
    if "sky" in rl or "skies/" in rl:
        return {1: "textures/esb/sky_bespin", 2: "textures/esb/sky_hoth", 3: "textures/esb/sky_carbon", 4: "textures/esb/sky_carbon"}[ep]

    # Teleporters & liquids
    if "tele" in rl or "portal" in rl:
        return "textures/esb/holo_tele"
    if any(w in rl for w in ("lava", "magma", "slime", "acid", "fire")):
        return "textures/esb/carbonite_pool"
    if any(w in rl for w in ("water", "pool", "liquid")):
        return "textures/esb/coolant_pool"

    # Lights & consoles & screens
    if any(w in rl for w in ("screen", "monitor", "radar", "comp")):
        return "textures/esb/imp_screen"
    if any(w in rl for w in ("mpanel", "console", "switch", "button", "ctrl")):
        return "textures/esb/imp_console"
    if any(w in rl for w in ("light", "lamp", "glow", "lit", "lum", "neon")):
        if ep == 2:
            return pick_hash(rl, ["textures/esb/hoth_light_cyan", "textures/esb/imp_light_strip"])
        return pick_hash(rl, ["textures/esb/imp_lightpanel", "textures/esb/imp_light_strip", "textures/esb/reactor_vent"])

    # Crates
    if "crate" in rl or "box" in rl:
        return pick_hash(rl, [
            "textures/esb/crate_imp_grey",
            "textures/esb/crate_bespin",
            "textures/esb/crate_carbon",
            "textures/esb/crate_hoth",
        ])

    # Doors & gates
    if "door" in rl or "gate" in rl or "exit" in rl:
        return {1: "textures/esb/imp_corridor1", 2: "textures/esb/hoth_door", 3: "textures/esb/carbon_door", 4: "textures/esb/carbon_door"}[ep]

    # Grates
    if "grate" in rl or "mesh" in rl or "grill" in rl:
        return {
            1: pick_hash(rl, ["textures/esb/carbon_grate", "textures/esb/carbon_grate_amber"]),
            2: pick_hash(rl, ["textures/esb/carbon_grate_cyan", "textures/esb/carbon_grate"]),
            3: pick_hash(rl, ["textures/esb/carbon_grate_amber", "textures/esb/carbon_grate"]),
            4: pick_hash(rl, ["textures/esb/carbon_grate_cyan", "textures/esb/carbon_grate_amber"]),
        }[ep]

    # Floors & ground
    if any(w in rl for w in ("floor", "tile", "ground", "dirt", "sand", "mud", "deck", "path", "ceil", "roof")):
        if ep == 1:
            return pick_hash(rl, ["textures/esb/bespin_floor", "textures/esb/sd_deck", "textures/esb/carbon_grate"])
        if ep == 2:
            return pick_hash(rl, ["textures/esb/hoth_snow_floor", "textures/esb/hoth_floor", "textures/esb/sd_deck"])
        if ep == 4:
            return pick_hash(rl, ["textures/esb/sd_deck", "textures/esb/carbon_grate_cyan", "textures/esb/carbon_grate"])
        return pick_hash(rl, ["textures/esb/sd_deck", "textures/esb/carbon_grate_amber", "textures/esb/carbon_grate"])

    # Beams / pillars / trims / steps
    if any(w in rl for w in ("trim", "beam", "pillar", "col", "step", "stair", "pipe", "rail", "arch")):
        if ep in (3, 4):
            return pick_hash(rl, ["textures/esb/carbon_pillar", "textures/esb/imp_beam"])
        return pick_hash(rl, ["textures/esb/imp_beam", "textures/esb/bespin_trim"])

    # General walls by Episode theme
    pools = {
        1: [
            "textures/esb/sd_wall_dark",
            "textures/esb/imp_wall_grey1",
            "textures/esb/imp_wall_grey2",
            "textures/esb/bespin_wall",
            "textures/esb/imp_corridor1",
            "textures/esb/imp_corridor2",
            "textures/esb/bespin_trim",
            "textures/esb/carbon_wall1",
        ],
        2: [
            "textures/esb/hoth_bunker_wall",
            "textures/esb/hoth_ice_wall",
            "textures/esb/hoth_bulkhead",
            "textures/esb/imp_wall_grey1",
            "textures/esb/imp_wall_grey2",
            "textures/esb/sd_wall_dark",
            "textures/esb/imp_corridor1",
        ],
        3: [
            "textures/esb/carbon_wall1",
            "textures/esb/carbon_wall2",
            "textures/esb/sd_wall_dark",
            "textures/esb/carbon_pillar",
            "textures/esb/imp_corridor2",
            "textures/esb/imp_wall_grey2",
            "textures/esb/imp_beam",
        ],
        4: [
            "textures/esb/sd_wall_dark",
            "textures/esb/imp_lightpanel",
            "textures/esb/imp_console",
            "textures/esb/carbon_wall2",
            "textures/esb/imp_corridor1",
            "textures/esb/imp_wall_grey2",
            "textures/esb/carbon_pillar",
        ],
    }
    return pick_hash(rl, pools[ep])


def convert_map(bsp_path: str, valid_tex: set[str]):
    base = os.path.basename(bsp_path)[:-4]  # e.g. e1m2
    ep = int(base[1])
    new_name = f"{base}_esb"

    data = bytearray(open(bsp_path, "rb").read())
    assert data[:4] == b"IBSP", f"{base} is not IBSP!"

    e_ofs, e_len = struct.unpack_from("<II", data, 8 + 0 * 8)
    t_ofs, t_len = struct.unpack_from("<II", data, 8 + 1 * 8)
    m_ofs, _ = struct.unpack_from("<II", data, 8 + 7 * 8)
    mins = struct.unpack_from("<3f", data, m_ofs)
    maxs = struct.unpack_from("<3f", data, m_ofs + 12)

    patched = 0
    for off in range(t_ofs, t_ofs + t_len, 72):
        raw = bytes(data[off : off + 64]).split(b"\x00", 1)[0].decode("latin1", "ignore")
        dst = map_texture(raw, ep)
        if dst:
            short = dst.split("/")[-1]
            assert short in valid_tex or short.startswith("sky_"), f"Missing tex {dst}"
            nb = dst.encode("ascii")
            data[off : off + 64] = nb + b"\x00" * (64 - len(nb))
            patched += 1

    # Rewrite entities (.ent)
    ents_raw = bytes(data[e_ofs : e_ofs + e_len]).rstrip(b"\x00").decode("latin1", "ignore")
    blocks = re.findall(r"\{[^}]*\}", ents_raw)
    new_blocks = []
    extra_drones = []
    mon_idx = 0
    counts = {}

    for blk in blocks:
        m_cls = re.search(r'"classname"\s+"([^"]+)"', blk)
        cls = m_cls.group(1) if m_cls else ""

        # Chain level exits to *_esb
        if cls in ("trigger_changelevel", "target_changelevel"):
            blk = re.sub(r'("map"\s+")(e[1234]m\d+[a-z]?)(")', r"\1\2_esb\3", blk, flags=re.I)
            new_blocks.append(blk)
            continue

        if cls in MONSTER_MAP:
            mon_idx += 1
            new_cls = MONSTER_MAP[cls]
            # On soldier-heavy maps (like e1m1, e2m1), diversify into White/Red/Black Stormtroopers
            if cls in ("monster_soldier_spawn", "monster_army") and mon_idx % 7 == 0:
                new_cls = "monster_fireguy_spawn"
            elif cls in ("monster_soldier_spawn", "monster_army") and mon_idx % 3 == 0:
                new_cls = "monster_heavysoldier_spawn"

            blk2 = re.sub(r'"classname"\s+"[^"]+"', f'"classname" "{new_cls}"', blk, count=1)
            if '"skin"' not in blk2:
                blk2 = blk2[:-1] + '"skin" "2"\n}'
            new_blocks.append(blk2)
            counts[new_cls] = counts.get(new_cls, 0) + 1

            # Sprinkle an occasional Probe Drone above every 9th ground trooper if map has few flyers
            if new_cls == "monster_soldier_spawn" and mon_idx % 9 == 4:
                mo = re.search(r'"origin"\s+"([^"]+)"', blk)
                if mo:
                    ox, oy, oz = [float(v) for v in mo.group(1).split()]
                    extra_drones.append(
                        '{\n"classname" "monster_flyingthing_spawn"\n'
                        f'"origin" "{int(ox)} {int(oy)} {int(oz + 56)}"\n'
                        '"angle" "0"\n"skin" "2"\n}'
                    )
                    counts["monster_flyingthing_spawn"] = counts.get("monster_flyingthing_spawn", 0) + 1
        else:
            new_blocks.append(blk)

    new_blocks.extend(extra_drones)
    ent_str = "\n".join(new_blocks) + "\n"

    # Build .mapinfo
    ep_desc, ep_tag = EP_TITLES[ep]
    orig_title = base.upper()
    orig_mi = os.path.join(SRC, "maps", f"{base}.mapinfo")
    if os.path.exists(orig_mi):
        for line in open(orig_mi, "r", encoding="utf-8", errors="ignore"):
            if line.strip().startswith("title "):
                orig_title = line.strip()[6:].strip()
                break

    mapinfo = f"""title {orig_title} (ESB - {ep_tag})
description Empire Strikes Back ({ep_desc}) conversion of {base} with 3D Stormtroopers & Imperial Droids
author Reskinned from {base}
has weapons
type single
type coop
size {int(mins[0])} {int(mins[1])} {int(mins[2])} {int(maxs[0])} {int(maxs[1])} {int(maxs[2])}
settemp_for_type all g_monster_skin_override 2
"""

    os.makedirs(OUT_DIR, exist_ok=True)
    out_pk3 = os.path.join(OUT_DIR, f"{new_name}.pk3")
    with zipfile.ZipFile(out_pk3, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"maps/{new_name}.bsp", bytes(data))
        z.writestr(f"maps/{new_name}.ent", ent_str.encode("utf-8"))
        z.writestr(f"maps/{new_name}.mapinfo", mapinfo.encode("utf-8"))

        wp = os.path.join(SRC, "maps", f"{base}.waypoints")
        if os.path.exists(wp):
            z.write(wp, f"maps/{new_name}.waypoints")

        # Radar minimap tinted by Episode theme
        mini = os.path.join(SRC, "gfx", f"{base}_mini.jpg")
        if os.path.exists(mini):
            rad = ImageOps.grayscale(Image.open(mini))
            rad = ImageEnhance.Contrast(rad).enhance(1.3)
            pal = {
                1: ((8, 16, 28), (42, 118, 185), (225, 242, 255)),
                2: ((10, 22, 36), (92, 168, 220), (240, 250, 255)),
                3: ((20, 10, 8), (195, 86, 26), (255, 224, 175)),
                4: ((12, 10, 18), (145, 38, 48), (235, 225, 245)),
            }[ep]
            rad_col = ImageOps.colorize(rad, black=pal[0], mid=pal[1], white=pal[2])
            tmp_rad = f"/tmp/{new_name}_radar.jpg"
            rad_col.save(tmp_rad, "JPEG", quality=90)
            z.write(tmp_rad, f"gfx/{new_name}_radar.jpg")
            os.remove(tmp_rad)

        # 4:3 thumbnail (real in-engine shot for e1m1_esb; Episode-graded 4:3 preview for others)
        tmp_th = f"/tmp/{new_name}_thumb.jpg"
        if base == "e1m1" and os.path.exists(E1M1_SHOT):
            Image.open(E1M1_SHOT).resize((384, 288), Image.LANCZOS).save(tmp_th, "JPEG", quality=88)
            z.write(tmp_th, f"maps/{new_name}.jpg")
            os.remove(tmp_th)
        else:
            orig_th = os.path.join(SRC, "maps", f"{base}.jpg")
            if os.path.exists(orig_th):
                im = Image.open(orig_th).convert("RGB").resize((384, 288), Image.LANCZOS)
                # Subtle Episode color grade so ESB thumbs are visually distinct from vanilla maps
                r, g, b = im.split()
                if ep == 1:
                    b = b.point(lambda v: min(255, int(v * 1.12)))
                elif ep == 2:
                    b = b.point(lambda v: min(255, int(v * 1.25 + 14)))
                    g = g.point(lambda v: min(255, int(v * 1.10 + 8)))
                else:
                    r = r.point(lambda v: min(255, int(v * 1.22 + 12)))
                    g = g.point(lambda v: min(255, int(v * 0.92)))
                    b = b.point(lambda v: int(v * 0.78))
                Image.merge("RGB", (r, g, b)).save(tmp_th, "JPEG", quality=88)
                z.write(tmp_th, f"maps/{new_name}.jpg")
                os.remove(tmp_th)

    sz_kb = os.path.getsize(out_pk3) / 1024
    print(f"  {new_name}.pk3 ({sz_kb:.0f} KB): patched={patched} tex, monsters={sum(counts.values())} {counts}")


def main():
    valid_tex = {fn[:-4] for fn in os.listdir(TEX_DIR) if fn.endswith(".jpg")}
    bsps = sorted(glob.glob(os.path.join(SRC, "maps", "e[1234]m*.bsp")))
    print(f"Converting {len(bsps)} Episode 1-4 maps to ESB...")
    for b in bsps:
        convert_map(b, valid_tex)
    print(f"All {len(bsps)} Episode 1-4 ESB maps converted cleanly!")


if __name__ == "__main__":
    main()
