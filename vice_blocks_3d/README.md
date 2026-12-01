# VICE BLOCKS 3D — Level 1: Docks Hit (Ursina)

A 3D neon-noir, top-down-chase GTA/Vice-City-style level built with the
[Ursina](https://www.ursinaengine.org/) engine (Python / Panda3D). Every gameplay
number is derived from real GTA Vice City config data (PED.DAT stats + Threat/Avoid
tables, WEAPONS.DAT, and HANDLING.CFG by Bill Henderson).

## Run it

```bash
pip install ursina          # pulls panda3d
python3 main.py
```

Click the title screen to start. `VICE_HEADLESS=1 python3 main.py` builds the full
scene graph without a window (used for automated QA).

## Mission — "Docks Hit"

1. **Stage 1** — 8 GANG2 targets hold the docks block. Take them out.
2. **Stage 2** — Steal the glowing **STINGER** at the docks.
3. **Stage 3** — Carjacking it jumps you to 3 stars. Lose the heat, then reach the
   safehouse beacon (cyan pillar) to win.

6-star wanted system: foot cops spawn at your star level, patrol cars at stars-1.
Heat decays when you stop committing crimes.

## Controls

### Keyboard + mouse
| Input | Action |
|---|---|
| `W A S D` | move / drive |
| Mouse | aim / look (click to lock) |
| Left mouse | fire |
| `Shift` | sprint |
| `Space` | handbrake (in car) |
| `E` | enter / exit vehicle |
| `R` | reload |
| `1`–`6`, `8` | weapon slots |
| Mouse wheel / `Q`… | cycle weapon |
| `Esc` | release mouse |

### 8BitDo / XInput gamepad
Works with 8BitDo controllers in XInput / Switch / DInput mode (SN30 Pro+, Pro 2,
Ultimate C, …) and standard Xbox-layout pads. Polling goes straight through
Panda3D's `InputDeviceManager`; sticks have a 0.16 deadzone tuned for 8BitDo idle
drift.

| Pad | Action |
|---|---|
| Left stick | move / drive |
| Right stick | aim / look |
| **RT** | fire |
| **LT** / L3 | sprint |
| **A** | enter / exit vehicle |
| **B** | handbrake (in car) |
| **Y** | reload |
| **LB / RB** | cycle weapon |
| D-pad ↑ → ↓ ← | weapon slots 1 / 3 / 4 / 5 |
| X | fire (alt) |

## Data → gameplay mapping

- **PED.DAT stats** `(view, hearing, decision, attackRange, speed)`:
  sight range = `view × 6` m, hearing radius = `hearing × 4` m,
  engagement range = `min(attackRange, 24)` m, walk/run speed from the speed column.
  The Threat/Avoid tables drive gang-vs-gang hostility (GANG2 hates everyone,
  civilians flee from all armed peds) exactly as listed in the file.
- **WEAPONS.DAT**: fire type (MELEE / INSTANT_HIT / PROJECTILE / AREA_EFFECT),
  range in metres, rate + reload in ms, damage, magazine from the ammo column,
  pellets for shotguns; spread (column K) scaled ×0.3 player / ×0.5 peds for
  playability. Grenades/molotovs use gravity + fuse from the flags.
- **HANDLING.CFG**: mass, dimensions, km/h top speed (÷3.6 → m/s), engine
  acceleration, brake deceleration; collisions resolve by mass ratio
  (the RHINO at 18,000 kg wins every argument).

## Files

| File | Role |
|---|---|
| `game_core.py` | Engine-free simulation (math/random only): city, peds, cars, weapons, wanted system, mission |
| `main.py` | Ursina front-end: scene graph, neon visuals, chase camera, HUD, VFX |
| `gamepad.py` | 8BitDo/XInput polling, edge detection, pure `map_state()` |
| `test_core.py` | 26 pure-simulation tests (mission, weapons, cars, wanted, determinism) |
| `test_scene.py` | Headless scene-graph + gamepad QA (`SCENE_QA_ALL_OK`) |

## QA honesty

This build was verified **headlessly**: the sandbox has no GPU or X server, so no
pixel was ever rendered. Verification = 26/26 core simulation tests plus a full
Ursina scene-graph build (`window_type='none'`, 725 entities) driven through the
real update loop, including the entire gamepad flow (RT fire → weapon cycle →
enter STINGER → stick driving → handbrake → mission win path). Visual quality is
therefore unreviewed by machine — run it locally and judge the neon for yourself.
