"""Headless smoke test for the engine-free core (no Ursina needed)."""
import math
import sys

sys.path.insert(0, "/workspace/game3d")
from game_core import Game, WEAPONS, CARS, City, SEED

ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + ("  " + str(extra) if extra else ""))
    ok = ok and cond

g = Game()
check("population", len(g.peds) == 1 + 8 + 5 + 26 + 4, len(g.peds))
check("cars spawned", len(g.cars) == 7 + 2 + 1 + 1, len(g.cars))
check("getaway stinger", any(c.is_getaway and c.spec == "STINGER" for c in g.cars))
check("city obstacles", len(g.city.obstacles) > 10, len(g.city.obstacles))
check("safe point walkable", g.city.walkable(36.0 + 4, 36.0 + 4))

# --- simulate 10 s of idle life
for _ in range(600):
    g.update(1 / 60)
check("idle sim stable", not g.lost and not g.won, f"peds alive={sum(p.alive for p in g.peds)}")

# --- hitscan: put a target right in front of the player and fire
p = g.player
target = next(q for q in g.peds if q.mission_target)
from game_core import ray_aabb
for _try in range(40):
    px_, pz_ = g.city.rand_point(g.rng)
    tx_, tz_ = px_ + 6.0, pz_
    if not g.city.walkable(tx_, tz_, 0.6):
        continue
    blocked = any(ray_aabb(px_, 1.0, pz_, 1.0, 0.0, 0.0, box) is not None and
                  ray_aabb(px_, 1.0, pz_, 1.0, 0.0, 0.0, box) < 6.5
                  for box in g.city.obstacles)
    if blocked:
        continue
    p.x, p.z, _ = g.city.resolve(px_, pz_, 0.5)
    target.x, target.z = tx_, tz_
    break
p.facing = 0.0
target.state = "guard"
p.cur = "Uzi"
p.weapons["Uzi"] = [30, 90]
p.cool = 0.0
hp0 = target.hp
shots = 0
for _ in range(60):
    before = target.hp
    dx, dz = target.x - p.x, target.z - p.z
    dd = math.hypot(dx, dz) or 1.0
    aim = (dx / dd, 0.0, dz / dd)
    g.player_fire((p.x, 1.0, p.z), aim)
    if target.hp != before:
        shots += 1
    g.update(1 / 60)
    if not target.alive:
        break
    p.cool = 0.0
check("uzi damaged target", target.hp < hp0 or not target.alive, f"hp {hp0}->{target.hp} hits~{shots}")

# force-finish stage 1 deterministically
for q in [x for x in g.peds if x.mission_target]:
    q.alive = False
g.stage = 1
q = next(x for x in g.peds if x.mission_target)
g._kill_ped(q, g.player)
check("stage advanced to 2", g.stage == 2, g.stage)

# --- stage 2: enter the stinger
st = next(c for c in g.cars if c.is_getaway)
p.in_car = None
p.x, p.z = st.x + 1.0, st.z
g.try_enter_exit_vehicle()
check("entered stinger", p.in_car is st)
check("stage 3 + 3 stars", g.stage == 3 and g.stars == 3, (g.stage, g.heat))

# --- drive: throttle forward for 3 s
car = p.in_car
cx0, cz0 = car.x, car.z
for _ in range(180):
    g._step_car(car, 1.0, 0.0, False, 1 / 60)
    g.update(1 / 60)
moved = math.hypot(car.x - cx0, car.z - cz0)
check("stinger moved under throttle", moved > 10.0, moved)
check("speed under handling max", car.speed() <= car.maxv * 1.01, car.speed())

# --- handbrake stop
for _ in range(120):
    g._step_car(car, 0.0, 0.0, True, 1 / 60)
check("handbrake stops car", car.speed() < 2.0, car.speed())

# exit
g.try_enter_exit_vehicle()
check("exited car", p.in_car is None)

# --- grenade pipeline
p.in_car = None
p.cur = "Grenade"
p.weapons["Grenade"] = [1, 2]
p.cool = 0.0
g.player_fire((p.x, 1.4, p.z), (1.0, 0.2, 0.0))
check("grenade in flight", len(g.bullets) == 1, len(g.bullets))
for _ in range(180):
    g.update(1 / 60)
check("grenade resolved (exploded)", len(g.bullets) == 0 and any(e["t"] == "explosion" for e in g.events), len(g.bullets))

# --- cop escalation: raise heat, cops should spawn
g.heat = 3.2
g.last_crime_t = g.time
for i in range(600):
    g.heat = max(3.05, g.heat)  # hold at 3 stars without refreshing crime timer
    g.update(1 / 60)
cops = sum(1 for q in g.peds if q.kind == "COP")
cop_cars = sum(1 for c in g.cars if c.spec == "POLICE" and c.driver not in (None, "player"))
check("cops spawn at 3 stars", cops >= 2, cops)
check("police cars spawn", cop_cars >= 1, cop_cars)

# --- decay (no crime for 10s -> heat drains)
g.last_crime_t = g.time - 11.0
g.heat = 3.0
for _ in range(120):
    g.update(1 / 60)
check("heat decays", g.heat < 2.95, g.heat)

# --- mission win path
g.heat = 0.0
p.x, p.z = g.city.safe_point
g.stage = 3
g.update(1 / 60)
check("win at safehouse", g.won)

# --- loss path
g2 = Game()
g2._hurt_player(150.0)
check("wasted on lethal damage", g2.lost and g2.player.hp == 0.0)

# --- determinism
a, b = Game(), Game()
for _ in range(300):
    a.update(1 / 60)
    b.update(1 / 60)
same = all(abs(pa.x - pb.x) < 1e-9 and abs(pa.z - pb.z) < 1e-9 for pa, pb in zip(a.peds, b.peds))
check("deterministic sim", same)

# --- weapon data sanity straight from WEAPONS.DAT columns
check("colt45 mag 17", WEAPONS["Colt45"]["mag"] == 17)
check("colt45 damage 25", WEAPONS["Colt45"]["dmg"] == 25)
check("stinger max 200kmh", abs(CARS["STINGER"]["maxv" if False else "kmh"] - 200.0) < 1e-9)
c = City()
check("city deterministic", len(c.obstacles) == len(City().obstacles))

print("ALL_OK" if ok else "FAILURES_PRESENT")
sys.exit(0 if ok else 1)
