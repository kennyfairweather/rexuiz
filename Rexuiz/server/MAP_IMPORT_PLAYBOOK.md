# Rexuiz Map Import Playbook (Coop & CTS)

Reference guide for importing **Quake 1 / Arcane Dimensions** maps into Rexuiz **Coop** and **Quake 3 / DeFRaG** maps into Rexuiz **CTS**.

---

## 1. Environment & Safety Rules

- **Server Host:** `ubuntu@140.238.76.40`
  - **Coop data dir:** `/home/ubuntu/rexuiz-server/data/` (`rexuiz-coop.service`, port `26000`)
  - **CTS data dir:** `/home/ubuntu/rexuiz-cts/data/` (`rexuiz-cts.service`, port `26001`)
  - **Server restart rule:** Only restart `rexuiz-coop.service` or `rexuiz-cts.service` when **no other players** are connected (safe to restart automatically if empty or if only Kenny — `BustyC|aymore` / `Claymore` — is connected). If other players are online, do **not** restart without explicit permission; apply map/pk3 changes live via RCON (`rcon exec server.cfg; rcon fs_rescan`).
  - **NEVER commit `server.cfg` or `cts_server.cfg`** (contain private RCON/server passwords).
  - **Avoid macOS AppleDouble (`._*.pk3`) files** when copying from macOS (`COPYFILE_DISABLE=1` or copy individual files).
- **Local Quake 1 Baseline Engine (macOS Apple Silicon):**
  - Binary: `/Users/kenny/Games/quake/quakespasm` (OpenGL 2.1, supports BSP29 & BSP2, `honey`, and `ad_sepulcher`). Note: Ironwail requires OpenGL 4.3 and does not run on macOS.
  - Game data: `/Users/kenny/Games/quake/` (`id1/`, `honey/`, `ad_sepulcher/`).

---

## 2. Quake 1 / Arcane Dimensions → Rexuiz Coop Import Checklist

### Step 1: Inspect the Source Archive & BSP
Check the BSP version (`29` = standard Q1 BSP29, `b"BSP2"` = extended BSP2), companion files (`.lit`, `.ent`, `sound/`, `music/`, `progs/`), and all entity classnames inside the BSP entity lump (lump 0):

```python
import struct, re
with open("mapname.bsp", "rb") as f:
    data = f.read()
ofs, length = struct.unpack_from("<II", data, 4)
ents = data[ofs:ofs+length].decode("latin1", "ignore")
classes = sorted(set(re.findall(r'"classname"\s+"([^"]+)"', ents)))
print(classes)
```

### Step 2: Check for `PRVM_ED_ParseEdict: parse error` Triggers (`.ent` Sanitization)
Vanilla Quake 1 maps sometimes include QuakeC progs-hacks like `"use" "func_name"` on `info_notnull` or other entities (observed on `drain` and `rgfire`), which crash DarkPlacesRM with:
`Host_Error: PRVM_ED_ParseEdict: parse error`

- Check the entity lump for `"use"` keys or malformed key/value pairs.
- If present, extract lump 0 to `maps/<map>.ent`, remove the offending `"use"` lines, and pack `maps/<map>.ent` into `<map>.pk3` (DarkPlaces automatically loads `maps/<map>.ent` instead of the embedded BSP entity lump).

### Step 3: Write `maps/<map>.mapinfo`
Every imported Q1/AD Coop map needs a `maps/<map>.mapinfo` with:

```text
title <Map Title>
description <Short Description>
author <Author>
has weapons
type single
type coop
size <minx> <miny> <minz> <maxx> <maxy> <maxz>

# Quake 1 player hull scaling (Q1 height 56 vs Rexuiz 69 — fixes low doorways)
settemp_for_type all g_player_maxsz 32
settemp_for_type all g_player_crouch_maxsz 16
settemp_for_type all g_adjust_view_offset 1
```

#### Arcane Dimensions Entity Remaps (add as needed per BSP classname audit)
Rexuiz ignores mod `progs.dat`, so custom AD brush/monster classnames must be mapped via `g_spawnreplace_<classname>`:

```text
settemp_for_type all g_spawnreplace_func_breakable_wall func_breakable
settemp_for_type all g_spawnreplace_func_rotate_door func_door
settemp_for_type all g_spawnreplace_trigger_ladder func_ladder
settemp_for_type all g_spawnreplace_trigger_void trigger_hurt

settemp_for_type all g_spawnreplace_monster_boglord monster_walker_spawn
settemp_for_type all g_spawnreplace_monster_boil monster_spider_spawn
settemp_for_type all g_spawnreplace_monster_dcrossbow monster_rlgirl_spawn
settemp_for_type all g_spawnreplace_monster_dfury monster_butcher_spawn
settemp_for_type all g_spawnreplace_monster_dguard monster_spearguy_spawn
settemp_for_type all g_spawnreplace_monster_dknight monster_butcher_spawn
settemp_for_type all g_spawnreplace_monster_dsergeant monster_heavysoldier_spawn
settemp_for_type all g_spawnreplace_monster_hogre monster_fireguy_spawn
settemp_for_type all g_spawnreplace_monster_hogreham monster_fireguy_spawn
settemp_for_type all g_spawnreplace_monster_hogremac monster_fireguy_spawn
settemp_for_type all g_spawnreplace_monster_mummy monster_marine_spawn
settemp_for_type all g_spawnreplace_monster_ogre_fishing monster_fireguy_spawn
settemp_for_type all g_spawnreplace_monster_swampling monster_flyingthing_spawn
settemp_for_type all g_spawnreplace_monster_zombiek monster_marine_spawn
```

> **Note:** Do **not** use `g_spawnreplace_info_player_deathmatch info_null` — `entity.qc` runs `g_spawnreplace_` a second time after `sv_spawnreplace_info_player_start`, which would delete your valid starts too. DM jail boxes are already handled in QuakeC (see Section 3).

### Step 4: Generate On-Screen Radar Minimap (`gfx/<map>_radar.png`)
Run `Rexuiz/server/gen_q1_radar.py` on the `.bsp` (supports both BSP29 and BSP2, matching `1vs1/qcsrc/client/radar.qc`'s exact squared + `1/64` margin + Y-inverted coordinates):

```bash
python3 Rexuiz/server/gen_q1_radar.py /path/to/<map>.bsp /tmp/<map>_radar.png
```

- Copy the printed `size <minx> <miny> <minz> <maxx> <maxy> <maxz>` line into `maps/<map>.mapinfo`.
- Pack `/tmp/<map>_radar.png` into the `.pk3` as `gfx/<map>_radar.png`.

### Step 5: Capture 4:3 In-Engine Thumbnail (`maps/<map>.jpg`)
Use local `quakespasm` with a short `cap.cfg` (do **not** pass 20 `+wait` flags on the CLI — QuakeSpasm truncates past `MAX_NUM_ARGVS` ~32):

```cfg
# Save as /Users/kenny/Games/quake/<gamedir>/cap.cfg
scr_conspeed 99999
con_notifytime 0
viewsize 120
crosshair 0
r_drawviewmodel 0
wait; wait; wait; wait; wait; wait; wait; wait; wait; wait; wait; wait; wait; wait; wait
screenshot jpg 90
wait
quit
```

Run:
```bash
/Users/kenny/Games/quake/quakespasm -basedir /Users/kenny/Games/quake \
  -window -width 640 -height 480 -nosound +map <map> +exec cap.cfg
```
- If the spawn view is dark or facing a wall (like `saint`), inspect `info_intermission` entities in the BSP and add `noclip` + `setpos <x> <y> <z> <pitch> <yaw> 0` before `screenshot`.
- If a mod map errors on missing mod sprites (like `ad_sepulcher` without full AD base), symlink `<map>.bsp` (+ `.lit`) into `id1/maps/` and capture under `id1`.
- Resize `spasm0000.jpg` to **384×288** (4:3 JPEG, quality 85) and pack into `<map>.pk3` as `maps/<map>.jpg`.
- Always visually inspect the resulting `.jpg` to verify the console is gone and the shot is well-lit.

### Step 6: Package `.pk3`, Upload, and Rebuild Thumbnail Pack
Required layout inside `<map>.pk3`:
```text
maps/<map>.bsp
maps/<map>.lit          # if present
maps/<map>.ent          # if sanitized
maps/<map>.mapinfo      # with `size` + Q1 hull + AD remaps
maps/<map>.jpg          # 384x288 4:3 thumbnail
gfx/<map>_radar.png     # 512x512 top-down radar minimap
```

Upload and rebuild the server-wide thumbnail pack:
```bash
scp <map>.pk3 ubuntu@140.238.76.40:/home/ubuntu/rexuiz-server/data/
ssh ubuntu@140.238.76.40 "/home/ubuntu/rexuiz-server/rebuild_coop_thumbs.py"
```
Then apply live in-game via RCON:
```text
rcon exec server.cfg
rcon fs_rescan
```

---

## 3. Quake 1 / AD Engine & QuakeC Fixes Already in `1vs1` (`myfork/current`)

Future agents do **not** need to work around these per-map — they are already fixed in `1vs1/qcsrc/`:

1. **Infinite monster respawning (`decrepit` etc.):** Q1 `spawnflags & 1` (`AMBUSH`/`CRUCIFIED`) collided with Rexuiz's `MONSTER_SPAWN_AUTORESPAWN`. Fixed in `1vs1/qcsrc/server/monster.qc` (`be1c433f`, `2702263b`) for Coop/Single when `cnt <= 0`.
2. **Monsters stuck in floors:** Rexuiz monster hulls are deeper than Q1 hulls. `monster_spawn_think()` in `monster.qc` (`b0b8786e`) now runs a `trace_box` upward nudge (`4..24` units) if `trace_startsolid`.
3. **DM jail boxes (`ad_sepulcher` `"DM gameplay not supported!?!"`):** Native `info_player_deathmatch` spawns now remove themselves at `INITPRIO_LAST` in Coop/Single whenever `info_player_start` or `info_player_coop` spawns exist (`spawn.qh`, `entity.qc`, `info.qc`, commit `3b1d447e`).
4. **Permanently invincible shielded enemies (`ad_sepulcher` `"Enemy protected by shield!"`):** Q1/AD `spawnflags & 8` collided with Rexuiz's `MONSTER_SPAWN_SHIELDED`. `monster.qc` (`1e91c816`) now strips `MONSTER_SPAWN_SHIELDED` unless the map has an entity targeting `"monster_shield_destroy"`.
5. **Stretched map thumbnails in Coop Maps 4×4 grid:** `dialog_coopmaps.qc` (`6ae44a62`) uses `drawgetimagesize()` to preserve native thumbnail aspect ratios.
6. **Pit-fall rescue (`saint` `trigger_deathpit`):** `trigger.qc` implements `spawnfunc_trigger_deathpit` — tracks each player's last safe on-ground ledge and, on pit touch, deals 20 HP damage and teleports them back with zero velocity (and kills monsters that fall in).

---

## 4. Quake 3 / DeFRaG / Xonotic → Rexuiz CTS Import Checklist & Pitfalls

- **MANDATORY — Tag new CTS maps as `New` (`cts_maptypes.txt` bit 4):** Whenever **any** new `.pk3` maps are added to `/home/ubuntu/rexuiz-cts/data/`, you **MUST** run `backup_records.py` **before** restarting (or changing map on) `rexuiz-cts.service`:
  ```bash
  ssh ubuntu@140.238.76.40 'python3 /home/ubuntu/rexuiz-cts/backup_records.py'
  ```
  This indexes the new `.pk3`s into SQLite, sets bit `4` (`New`, active for 14 days) in `/home/ubuntu/rexuiz-cts/data/cts_maptypes.txt`, and generates any missing `.mapinfo` files. Because `race_maptypes_load()` caches `cts_maptypes.txt` in memory until map change/restart, restarting `rexuiz-cts.service` *before* running `backup_records.py` leaves the new maps untagged until the next map load/restart.
- **Never use `pk3bsp` single-file zips** (e.g. `dl.defrag.racing/pk3bsp/`): they strip all textures/shaders and render as missing-texture checkerboards. Always use full `.pk3` packages (e.g. from `ws.q3df.org` or `dl.xonotic.fps.gratis`).
- **Checkpoints / start / finish triggers not registering:** Custom Q3 trigger shaders sometimes omit `CONTENTS_SOLID (0x1)`, failing `g_trigger_collisions_exact 1`. Fix by adding to `maps/<map>.mapinfo`:
  ```text
  settemp_for_type all g_trigger_collisions_exact 0
  ```
  (`backup_records.py` also auto-detects this for new CTS maps.)
- **Map list aborting on unanalyzed BSPs:** Fixed in `world.qc` & `race_records.qc` (`pAbortOnGenerate = 0`).

---

## 5. Rebuilding & Deploying QuakeC (`progs.dat` / `csprogs.dat`)

Compile locally with the bundled `gmqcc`:
```bash
make -C /Users/kenny/git/rexuiz/1vs1 QCC=/Users/kenny/git/rexuiz/gmqcc/gmqcc SV_PROGNAME=progs.dat progs.dat
make -C /Users/kenny/git/rexuiz/1vs1 QCC=/Users/kenny/git/rexuiz/gmqcc/gmqcc CL_PROGNAME=csprogs.dat csprogs.dat
```

Atomically update `progs.dat` or `csprogs.dat` inside `/home/ubuntu/rexuiz-server/data/rexuiz.pk3` on the server (then `rcon fs_rescan` + map change to load live).
