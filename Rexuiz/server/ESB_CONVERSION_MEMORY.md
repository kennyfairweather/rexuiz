# Empire Strikes Back (ESB) Map & Monster Conversion Memory

Reference memory for converting Rexuiz Classic Campaign (`e1m*`, `e2m*`, `e3m*`) maps into **Star Wars: The Empire Strikes Back** themed Coop maps (`*_esb`), preserving all original maps untouched.

---

## 1. Key Technical Lessons & Architecture

### A. Shared Asset Packs (Serverpackages)
All shared ESB models, skins, and textures are distributed via `sv_curl_serverpackages` in `/home/ubuntu/rexuiz-server/data/server.cfg` so clients download them **once** at connect time (keeping each map `.pk3` tiny and preventing DarkPlaces model-cache skin clamping):

1. **Star Wars 3D Monster Models & Skins (`zzz-esb-skins-<hash>.pk3`):**
   - **Full 3-part Jedi Outcast Stormtrooper `.md3`** (`models/monsters/stormtrooper/{lower,upper,head}.md3`, extracted from `q3mdl-stormtrooper.zip`):
     - `skin 0` (`_0.skin`): **White Imperial Stormtrooper** (`monster_soldier`)
     - `skin 1` (`_1.skin`): **Red Imperial Shock / Crimson Trooper** (`monster_heavysoldier`, grenade launcher)
     - `skin 2` (`_2.skin`): **Black Imperial Shadow Trooper** (`monster_fireguy`)
     - Exact `animation.cfg` frames mapped in `1vs1/qcsrc/server/monster/common.qc`:
       - `BOTH_DEATH1`: `'0 29 25'`
       - `LEGS_RUN`: `'90 8 15'`, `LEGS_IDLE`: `'134 11 8'`
       - `TORSO_STAND`: `'93 1 15'`, `TORSO_ATTACK`: `'93 6 20'`
   - **3D MSE-6 Mouse Droid** (`models/esb/mousedroid.md3` — `monster_spider`, `scale = 1.0`, weapon attachment hidden)
   - **3D Imperial Viper Probe Droid** (`models/esb/probedroid.md3` — `monster_flyingthing`, 4 antennas, glowing red photoreceptor, 5 dangling legs, neutral `colormod = '1 1 1'`)
2. **Shared ESB Map Texture Pack (`zzz-esb-textures-<hash>.pk3`):**
   - Houses all `textures/esb/*`, `env/esb_*` skyboxes (Episode 1: Bespin Sunset; Episode 2: Hoth Blizzard; Episode 3: Bespin Carbonite Night), and `scripts/esb.shader` so individual `e*m*_esb.pk3` files stay lightweight (~1–2 MB each).

### B. DarkPlaces Gotchas Already Solved
1. **Sequential `.skin` loading (`DarkPlacesRM/model_shared.c:2796`):** DarkPlaces stops scanning `<model>_<N>.skin` at the first missing integer. Always provide contiguous `_0.skin`, `_1.skin`, `_2.skin` with zero gaps.
2. **Client model cache clamping:** If a model is loaded on an earlier map before extra `.skin` files are mounted, DarkPlaces caches `numskins = 1` and clamps higher skin numbers to `0`. Always ship monster `.skin`/`.md3` assets in a `sv_curl_serverpackages` pack so they mount at connect time.
3. **Precache on `rcon chmap`:** `rcon chmap` skips `.mapinfo` `settemp_for_type` cvars (`g_monster_skin_override 2`). Always embed `"skin" "2"` directly on every monster entity in `maps/<map>_esb.ent` AND check `cvar("g_monster_skin_override") == 2 || self.skin == 2` in `precache_model` (`common.qc`, `spider.qc`, `flyingthing.qc`).
4. **Zero-Recompile Q3 `IBSP` Texture Remapping:** Classic campaign maps (`e1m*`–`e3m*`) are Q3 `IBSP` files. Patching the 64-byte null-padded texture strings in lump 1 (`textures/...` → `textures/esb/...`) preserves all BSP geometry, lightmaps, and vis data 100% intact with zero recompile.

---

## 2. Episode Visual Themes
- **Episode 1 (`e1m*_esb`):** Star Destroyer & Cloud City Outpost (dark glossy Imperial bulkheads, iconic vertical light-slit panels, Bespin ivory/gold corridors, golden Bespin sunset skybox).
- **Episode 2 (`e2m*_esb`):** Hoth Echo Base & Ice Caverns (white/frost insulated bulkheads, glacier ice/snow stone walls, frosted floors, blue-white Hoth blizzard skybox, glowing cyan shield-generator cores).
- **Episode 3 (`e3m*_esb`):** Bespin Carbon-Freezing Chamber & Imperial Reactor Core (dark ribbed industrial steel, molten orange-amber grates, glowing magma/carbonite pits, crimson-amber storm skybox).

---

## 3. QuakeC Commits (`1vs1`, `myfork/current`)
- `8e2f7419`: Added `g_monster_skin_override` in `monster.qc`
- `911ab2af`: Honor entity `.skin` on monster spawns alongside `g_monster_skin_override`
- `cf88c423` / `976e4f78`: Per-map 3D `.md3` swaps + precache fix (`common.qc`, `spider.qc`, `flyingthing.qc`)
- `9e4368bf`: Full 3-part Jedi Outcast Stormtrooper `.md3` (white/red/black) + `animation.cfg` frame mapping
