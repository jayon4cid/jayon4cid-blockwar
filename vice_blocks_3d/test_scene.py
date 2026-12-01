"""Headless scene-graph + gameplay QA: builds the full Ursina world with
window_type='none' (no GPU in this sandbox - no pixels, by design) and drives
the update loop including gamepad integration."""
import math
import os
import sys

os.environ["VICE_HEADLESS"] = "1"
sys.path.insert(0, "/workspace/game3d")

from ursina import Ursina, time
import main as m
import game_core as core
import gamepad as gp

app = Ursina(title="QA", window_type="none", size=(1280, 720))
w = m.V3DWorld()
print("PASS world built")

# entity census
n_entities = len([e for e in w.root.children])
print(f"INFO world entities: {n_entities}, ped visuals: {len(w.ped_visuals)}, car visuals: {len(w.car_visuals)}")
assert len(w.ped_visuals) == 43, len(w.ped_visuals)
assert len(w.car_visuals) == 11
print("PASS dynamic visuals populated")

# HUD skipped headless
assert not w.has_window
print("PASS headless mode detected (no HUD build)")

# --- drive 5 s of sim through the real update loop
for _ in range(300):
    time.dt = 1.0 / 60.0
    w.update()
assert not w.core.lost and not w.core.won
print("PASS 5 s update loop stable")

# --- gamepad: fake XInput device drives the player
pad = w.pad
fake = gp.FakeDevice(
    axes={"left_x": 0.0, "left_y": -1.0, "right_x": 0.5, "right_y": 0.0,
          "right_trigger": 1.0, "left_trigger": 0.0},
    buttons={"gamepad_a": False, "gamepad_b": False, "gamepad_y": False,
             "gamepad_x": False, "gamepad_lshoulder": False, "gamepad_rshoulder": True,
             "dpad_up": False, "dpad_right": False, "dpad_down": False, "dpad_left": False},
)

pad._get_devices = lambda: [fake]
pad.poll()
assert pad.connected, "fake pad should connect"
assert pad.fire is True
assert pad.move_y > 0.9, pad.move_y
assert pad.look_x > 0.3
assert pad.pressed("rb") is True
assert pad.pressed("a") is False
print("PASS gamepad poll: RT fire, left stick forward, RB edge")

# run frames: pad fire should shoot the uzi, RB cycles weapon
w.started = True
w.core.player.cur = "Uzi"
fake._buttons["gamepad_rshoulder"] = False
pad.poll()
w.update()
x0, z0 = w.core.player.x, w.core.player.z
shots = 0
for _ in range(150):          # 2.5 s of simulated time at 60 fps
    time.dt = 1.0 / 60.0
    ammo_before = w.core.player.weapons["Uzi"][0]
    w.update()
    if w.core.player.weapons["Uzi"][0] < ammo_before:
        shots += 1
    fake._buttons["gamepad_rshoulder"] = False
assert shots >= 6, shots
print(f"PASS pad RT fired uzi ({shots} shots in 2.5 s)")

# fresh RB press cycles off the uzi
fake._buttons["gamepad_rshoulder"] = True
pad.poll()
w.update()
weapon_changed = w.core.player.cur != "Uzi"
assert weapon_changed, w.core.player.cur
print("PASS pad RB cycled weapon ->", w.core.player.cur)
fake._buttons["gamepad_rshoulder"] = False
pad.poll()
w.update()

# A enters nearest car: teleport player onto the stinger first
st = next(c for c in w.core.cars if c.is_getaway)
w.core.player.x, w.core.player.z = st.x + 1.0, st.z
fake._buttons["gamepad_a"] = True
pad.poll()
w.update()
assert w.core.player.in_car is st
print("PASS pad A entered the STINGER")
fake._buttons["gamepad_a"] = False
pad.poll()
w.update()

# left stick steers the car
fake._axes["left_x"] = 0.0
fake._axes["left_y"] = -1.0
h0 = w.core.player.in_car.heading
cx0, cz0 = w.core.player.in_car.x, w.core.player.in_car.z
for _ in range(240):
    time.dt = 1.0 / 60.0
    w.update()
moved = math.hypot(w.core.player.in_car.x - cx0, w.core.player.in_car.z - cz0)
assert moved > 8.0, moved
print(f"PASS pad stick drives car ({moved:.1f} m in 4 s)")

# handbrake via B stops it
fake._axes["left_y"] = 0.0
fake._buttons["gamepad_b"] = True
pad.poll()
for _ in range(240):
    time.dt = 1.0 / 60.0
    w.update()
assert w.core.player.in_car.speed() < 2.0, w.core.player.in_car.speed()
print("PASS pad B handbrake stops car")

# map_state purity check
st_map = gp.map_state({"left_x": 0.0, "left_y": -1.0, "right_trigger": 0.9},
                      {"gamepad_x": False, "gamepad_a": True})
assert st_map["move"] == (0.0, 1.0) and st_map["fire"] and st_map["enter"]
assert gp.map_state({}, {})["move"] == (0.0, 0.0)
print("PASS map_state pure mapping")

# --- full mission reachability: force stage 3 and reach the safehouse
w2 = m.V3DWorld()
c2 = w2.core
for q in [x for x in c2.peds if x.mission_target]:
    q.alive = False
c2._kill_ped(next(x for x in c2.peds if x.mission_target), c2.player)
assert c2.stage == 2
st2 = next(x for x in c2.cars if x.is_getaway)
c2.player.x, c2.player.z = st2.x + 1.0, st2.z
c2.try_enter_exit_vehicle()
assert c2.stage == 3 and c2.stars == 3
c2.heat = 0.0
c2.player.in_car = None
c2.player.x, c2.player.z = c2.city.safe_point
for _ in range(3):
    w2.update()
assert c2.won
print("PASS mission win path through renderer")

print("SCENE_QA_ALL_OK")
