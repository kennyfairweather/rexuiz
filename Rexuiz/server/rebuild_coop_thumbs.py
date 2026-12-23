#!/usr/bin/env python3
"""
Rebuild zzz-coop-thumbs-<hash>.pk3 from all Coop map .pk3 files in ~/rexuiz-server/data/
and update sv_curl_serverpackages in ~/rexuiz-server/data/server.cfg.

Run on the server after adding new Coop map .pk3 files:
    ~/rexuiz-server/rebuild_coop_thumbs.py
Then in-game (via RCON):
    rcon exec server.cfg; rcon fs_rescan
"""

import argparse
import glob
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

DEFAULT_DATA_DIR = os.path.expanduser("~/rexuiz-server/data")


def rebuild_thumbs(data_dir: str) -> None:
    tmp = tempfile.mkdtemp(prefix="coop_thumbs_")
    maps_out = os.path.join(tmp, "maps")
    os.makedirs(maps_out, exist_ok=True)

    count = 0
    try:
        for p in sorted(glob.glob(os.path.join(data_dir, "*.pk3"))):
            bn = os.path.basename(p)
            if bn.lower().startswith(("rexuiz", "common-", "zzz-")):
                continue
            try:
                with zipfile.ZipFile(p) as z:
                    names = z.namelist()
                    nl_map = {n.lower(): n for n in names}
                    bsps = [
                        n for n in names
                        if n.lower().startswith("maps/") and n.lower().endswith(".bsp")
                    ]
                    for b in bsps:
                        m = os.path.basename(b)[:-4]
                        ml = m.lower()
                        dst = os.path.join(maps_out, f"{m}.jpg")
                        if os.path.exists(dst):
                            continue
                        for pref in ("maps/", "levelshots/", "gfx/"):
                            for ext in (".jpg", ".tga", ".png", "_mini.jpg", "_mini.tga", "_mini.png"):
                                k = f"{pref}{ml}{ext}"
                                if k in nl_map:
                                    raw = z.read(nl_map[k])
                                    if ext.endswith(".jpg"):
                                        with open(dst, "wb") as f:
                                            f.write(raw)
                                    else:
                                        src_tmp = os.path.join(tmp, f"in_{count}{ext}")
                                        with open(src_tmp, "wb") as f:
                                            f.write(raw)
                                        subprocess.run(
                                            [
                                                "ffmpeg", "-y", "-loglevel", "error",
                                                "-i", src_tmp, "-vf", "scale=384:-1", "-q:v", "5", dst,
                                            ],
                                            check=True,
                                        )
                                        os.remove(src_tmp)
                                    count += 1
                                    break
                            else:
                                continue
                            break
            except Exception as e:
                print(f"[coop-thumbs] WARN: {bn}: {e}")

        h = hashlib.md5()
        for fn in sorted(os.listdir(maps_out)):
            h.update(fn.encode())
            with open(os.path.join(maps_out, fn), "rb") as f:
                h.update(f.read())
        short_hash = h.hexdigest()[:8]

        marker = f"ukcoop_thumbs_{short_hash}.serverpackage"
        pk3_name = f"zzz-coop-thumbs-{short_hash}.pk3"
        pk3_path = os.path.join(data_dir, pk3_name)

        for old in glob.glob(os.path.join(data_dir, "zzz-coop-thumbs-*.pk3")):
            if old != pk3_path:
                os.remove(old)

        with zipfile.ZipFile(pk3_path + ".new", "w", zipfile.ZIP_DEFLATED) as oz:
            oz.writestr(marker, f"coop thumbnails {short_hash}\n")
            for fn in sorted(os.listdir(maps_out)):
                oz.write(os.path.join(maps_out, fn), f"maps/{fn}")
        os.replace(pk3_path + ".new", pk3_path)

        cfg_path = os.path.join(data_dir, "server.cfg")
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            new_lines = []
            updated_cfg = False
            for line in lines:
                if line.strip().startswith("sv_curl_serverpackages"):
                    val = re.search(r'"([^"]*)"', line)
                    toks = [
                        t for t in (val.group(1).split() if val else [])
                        if not t.startswith("ukcoop_thumbs_")
                    ]
                    toks.append(marker)
                    joined = " ".join(toks)
                    new_lines.append(f'sv_curl_serverpackages "{joined}"\n')
                    updated_cfg = True
                else:
                    new_lines.append(line)
            if not updated_cfg:
                new_lines.append(f'sv_curl_serverpackages "{marker}"\n')
            with open(cfg_path, "w", encoding="utf-8") as f:
                f.writelines(new_lines)

        print(f"[coop-thumbs] Built {pk3_name} ({os.path.getsize(pk3_path) / 1024:.1f} KB, {count} thumbnails)")
        print("[coop-thumbs] Apply live via RCON: rcon exec server.cfg; rcon fs_rescan")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Rebuild Coop map thumbnail pack.")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="Path to Coop server data directory")
    args = ap.parse_args()
    rebuild_thumbs(args.data_dir)


if __name__ == "__main__":
    main()
