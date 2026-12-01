# VICE BLOCKS — Level 1: "Docks Hit"

A single-file, top-down GTA-style level (HTML5 canvas, no dependencies) whose gameplay values are
taken directly from the supplied GTA-VC-style config data.

**Run:** open `index.html` in any browser (double-click, or `python3 -m http.server` and visit
`http://localhost:8000`).

## Mission
1. Eliminate the 8 **Sharks** (GANG2, Uzi-armed, 120 HP) holding the docks in the south-east.
2. Steal the getaway **STINGER** (yellow marker).
3. Survive the 3-star heat, then reach the **SAFEHOUSE** (pink marker) once the wanted level hits zero.

## Controls
| Input | Action |
|---|---|
| `WASD` | Walk / drive (accelerate–brake–steer) |
| Mouse | Aim, hold left button to fire |
| `1`–`9` / mouse wheel | Select weapon by slot |
| `E` | Enter / exit vehicle |
| `R` | Reload |
| `Shift` | Sprint |
| `Space` | Handbrake (drift) |

## How the pasted data drives the game

### PED.DAT → `PED_STATS`, `PED_THREAT`, `PED_AVOID`
- The five numeric columns (e.g. `2.0 6.0 6.0 17.0 7.5`) are used as view / hearing / decision /
  attack range (metres) and a speed factor. Cops keep their unique `2.0 2.0 2.0 20.0 7.5` row.
- `Threat GUN EXPLOSION DEADPEDS` — civilians panic and flee when the player fires within their
  hearing radius, when explosions go off, and when corpses are nearby.
- `Avoid` tables decide who runs from whom; gang rows (`Threat ... GANG1..9 ...` / `Avoid GANGx`)
  make GANG1 and GANG2 shoot each other on sight but never their own members, exactly like the file.

### WEAPONS.DAT → `WEAPONS`
- Fire types honoured: `MELEE`, `INSTANT_HIT`, `PROJECTILE` (grenade/molotov fuse + molotov fire
  patch, rocket with impact detonation).
- Real values used: range × 30 px/m, fire rate (ms), reload (ms), damage, hex-derived spread `K`,
  magazine size from ammo column `F` (Colt45 17, Uzi 30, Shotgun 1, etc.), shotgun pellet bursts.

### HANDLING.CFG → `CARS`
- `fMass`, `fMaxVelocity` (km/h, converted via px/m), `fEngineAcceleration`, `fBrakeDeceleration`
  drive the vehicle physics; mass ratio resolves car-vs-car pushes; collisions damage by impact speed.
- Spawned rides: IDAHO, SABRE1, WASHING, BANSHEE, MULE, COACH, BFINJECT, RHINO, POLICE ×3, and the
  mission STINGER.

## Systems
- 6-star wanted level (crimes: gunfire near peds, kills, cop kills, explosions) with foot-cop and
  chase-car reinforcements scaling with stars, and decay after ~22 s without crime.
- Explosions chain-react on damaged cars; burning cars explode; drivers die inside.
- Weapon + health pickups scattered across the map; sprint; reload; drive-by-free melee.

## Visuals (v2)
- **Pre-rendered neon-night city**: the whole 3200×2400 world is painted once to offscreen
  canvases — gradient buildings with glowing windows and neon roof trims, neon storefront signs,
  palm trees, lane markings, crosswalks, manholes, puddles, lamp pools, and the dock crane — then
  blitted per frame, so the heavy detail is free at runtime.
- **Persistent decals**: blood splatter, explosion scorch marks, and tire skids from handbrake
  drifts are stamped onto a decal layer and stay on the street for the rest of the run.
- **Dynamic light pass**: an additive `lighter`-composite pass renders street-lamp flicker, head
  light cones, brake glows, muzzle flashes, and fire/explosion glow on top of the night city.
- **Juice**: screen shake on impacts and explosions, hurt vignette, explosion flash + shock rings,
  smoke particles, animated ped feet / wheels, flashing police lightbars, STINGER neon underglow.
- **HUD & minimap**: neon health bar, glowing wanted stars, objective ticker, and a live minimap
  showing player, cops, mission targets, the getaway car, and the safehouse.
