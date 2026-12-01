"""
VICE BLOCKS 3D - Level 1: "Docks Hit" - simulation core.

Engine-free, deterministic gameplay core for the Ursina renderer in main.py.
Every gameplay number is derived from the supplied GTA-VC-style config data:

  PED.DAT     -> PED_STATS (view, hearing, decision, attack range m, speed) + Threat/Avoid tables
  WEAPONS.DAT -> WEAPONS (fire type, range m, rate/reload ms, damage, spread, mag, pellets)
  HANDLING.CFG-> CARS (mass kg, max velocity km/h, engine acceleration, brake deceleration)

Coordinate system: x east, z south, y up. 1 world unit = 1 metre.
"""

import math
import random

# ------------------------------------------------------------------ constants

WORLD_W = 240.0          # east-west extent (m)
WORLD_H = 180.0          # north-south extent (m)
BLOCK = 60.0             # road grid pitch (m)
ROAD_W = 12.0            # road width (m)
SEED = 424242            # deterministic city + population

GRAVITY = 22.0           # m/s^2 for grenades/molotovs (gamey, snappier than 9.8)
PLAYER_RADIUS = 0.5
PLAYER_EYE = 1.7
PED_RADIUS = 0.45
CAR_RADIUS = 2.4         # cars resolve as circles against buildings/each other

# ------------------------------------------------------- PED.DAT -> PED_STATS
# name: (view, hearing, decision, attack_range_m, speed)
# sight range in game = view * 6, hearing radius = hearing * 4.
PED_STATS = {
    "PLAYER1":    (2.0, 6.0, 6.0, 0.0, 15.0),
    "CIVMALE":    (2.0, 6.0, 6.0, 17.0, 7.5),
    "CIVFEMALE":  (2.0, 6.0, 6.0, 17.0, 7.5),
    "SPECIAL":    (2.0, 6.0, 6.0, 17.0, 7.5),
    "COP":        (2.0, 2.0, 2.0, 20.0, 7.5),
    "GANG1":      (2.0, 6.0, 6.0, 17.0, 7.5),
    "GANG2":      (2.0, 6.0, 6.0, 17.0, 7.5),
    "PROSTITUTE": (2.0, 6.0, 6.0, 17.0, 7.5),
}

# Threat / Avoid tables straight from the file (what each kind reacts to).
PED_THREAT = {
    "CIVMALE":    {"GUN", "EXPLOSION", "DEADPEDS"},
    "CIVFEMALE":  {"GUN", "EXPLOSION", "DEADPEDS"},
    "PROSTITUTE": {"GUN", "EXPLOSION", "DEADPEDS"},
    "COP":        {"GUN", "EXPLOSION", "DEADPEDS"},
    "GANG1":      {"GUN", "GANG2", "GANG3", "GANG4", "GANG5", "GANG6", "GANG7", "GANG8", "GANG9", "EXPLOSION"},
    "GANG2":      {"GUN", "GANG1", "GANG3", "GANG4", "GANG5", "GANG6", "GANG7", "GANG8", "GANG9", "EXPLOSION"},
}
PED_AVOID = {
    "CIVMALE":    {"COP", "GANG1", "GANG2", "CRIMINAL"},
    "CIVFEMALE":  {"COP", "GANG1", "GANG2", "CRIMINAL"},
    "PROSTITUTE": {"COP", "GANG1", "GANG2", "GANG3", "GANG4", "GANG5", "GANG6", "GANG7", "GANG8", "GANG9"},
    "GANG1":      {"GANG1"},
    "GANG2":      {"GANG2"},
}

# ---------------------------------------------------- WEAPONS.DAT -> WEAPONS
# fire type, range m, rate ms, reload ms, damage, spread rad, mag, pellets, slot
WEAPONS = {
    "Unarmed":      dict(fire="MELEE",        rng=2.4,  rate=250,  reload=100,  dmg=8,   spread=0.0,  mag=1,   pellets=1, slot=1),
    "BrassKnuckle": dict(fire="MELEE",        rng=2.0,  rate=250,  reload=100,  dmg=16,  spread=0.0,  mag=1,   pellets=1, slot=1),
    "NightStick":   dict(fire="MELEE",        rng=1.5,  rate=250,  reload=100,  dmg=21,  spread=0.0,  mag=1,   pellets=1, slot=1),
    "Knife":        dict(fire="MELEE",        rng=1.8,  rate=250,  reload=100,  dmg=21,  spread=0.0,  mag=1,   pellets=1, slot=1),
    "BaseballBat":  dict(fire="MELEE",        rng=2.0,  rate=250,  reload=100,  dmg=21,  spread=0.0,  mag=1,   pellets=1, slot=1),
    "Grenade":      dict(fire="PROJECTILE",   rng=30.0, rate=100,  reload=1,    dmg=75,  spread=0.0,  mag=1,   pellets=1, slot=2, speed=17.0, fuse=1.1, radius=6.0),
    "Molotov":      dict(fire="PROJECTILE",   rng=25.0, rate=100,  reload=1,    dmg=75,  spread=0.0,  mag=1,   pellets=1, slot=2, speed=15.0, fuse=3.0, radius=4.0),
    "Colt45":       dict(fire="INSTANT_HIT",  rng=30.0, rate=250,  reload=450,  dmg=25,  spread=0.30, mag=17,  pellets=1, slot=3),
    "Python":       dict(fire="INSTANT_HIT",  rng=30.0, rate=250,  reload=1000, dmg=135, spread=0.41, mag=6,   pellets=1, slot=3),
    "Shotgun":      dict(fire="INSTANT_HIT",  rng=40.0, rate=250,  reload=450,  dmg=80,  spread=0.86, mag=1,   pellets=5, slot=4),
    "StubbyShotgun":dict(fire="INSTANT_HIT",  rng=15.0, rate=250,  reload=750,  dmg=120, spread=0.55, mag=1,   pellets=5, slot=4),
    "Tec9":         dict(fire="INSTANT_HIT",  rng=30.0, rate=250,  reload=500,  dmg=20,  spread=0.45, mag=50,  pellets=1, slot=5),
    "Uzi":          dict(fire="INSTANT_HIT",  rng=45.0, rate=250,  reload=500,  dmg=20,  spread=0.45, mag=30,  pellets=1, slot=5),
    "Mp5":          dict(fire="INSTANT_HIT",  rng=45.0, rate=250,  reload=500,  dmg=35,  spread=0.51, mag=30,  pellets=1, slot=5),
    "m4":           dict(fire="INSTANT_HIT",  rng=90.0, rate=250,  reload=1000, dmg=40,  spread=0.88, mag=30,  pellets=1, slot=6),
    "SniperRifle":  dict(fire="INSTANT_HIT",  rng=100.0, rate=500, reload=1401, dmg=125, spread=0.0,  mag=1,   pellets=1, slot=8),
}

SLOT_WEAPONS = {}
for _n, _w in WEAPONS.items():
    SLOT_WEAPONS.setdefault(_w["slot"], []).append(_n)
SLOT_ORDER = [1, 2, 3, 4, 5, 6, 8]

# ------------------------------------------------------- HANDLING.CFG -> CARS
# name: mass kg, max speed km/h, engine accel m/s^2, brake m/s^2, length, width
CARS = {
    "IDAHO":    dict(mass=1600.0,  kmh=160.0, accel=16.0, brake=6.2,  length=5.0, width=1.9),
    "SABRE1":   dict(mass=1700.0,  kmh=160.0, accel=24.0, brake=8.17, length=5.0, width=2.1),
    "WASHING":  dict(mass=1850.0,  kmh=180.0, accel=21.0, brake=7.5,  length=4.9, width=2.0),
    "BANSHEE":  dict(mass=1400.0,  kmh=200.0, accel=33.0, brake=11.1, length=4.5, width=2.3),
    "MULE":     dict(mass=3500.0,  kmh=140.0, accel=12.0, brake=4.5,  length=6.5, width=2.3),
    "COACH":    dict(mass=9500.0,  kmh=150.0, accel=13.0, brake=5.7,  length=8.0, width=2.9),
    "BFINJECT": dict(mass=800.0,   kmh=170.0, accel=35.0, brake=6.1,  length=3.5, width=2.0),
    "RHINO":    dict(mass=18000.0, kmh=80.0,  accel=8.0,  brake=8.17, length=8.0, width=3.5),
    "POLICE":   dict(mass=1600.0,  kmh=200.0, accel=28.0, brake=11.1, length=5.0, width=2.1),
    "STINGER":  dict(mass=1400.0,  kmh=200.0, accel=28.0, brake=11.0, length=4.7, width=1.9),
}
KMH2MS = 1.0 / 3.6

# ------------------------------------------------------------------- helpers

def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def ang_norm(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


def fwd(heading):
    return (math.sin(heading), math.cos(heading))


def dist2(ax, az, bx, bz):
    return (ax - bx) ** 2 + (az - bz) ** 2


def ray_aabb(ox, oy, oz, dx, dy, dz, box):
    """Slab test. box = (x0, z0, x1, z1, h). Returns entry distance or None."""
    x0, z0, x1, z1, h = box
    tmin, tmax = 0.0, 1e9
    for o, d, lo, hi in ((ox, dx, x0, x1), (oz, dz, z0, z1), (oy, dy, 0.0, h)):
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return None
        else:
            t1 = (lo - o) / d
            t2 = (hi - o) / d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin


def circle_aabb_push(px, pz, r, box):
    """Push circle out of AABB; returns (x, z, hit)."""
    x0, z0, x1, z1 = box[0], box[1], box[2], box[3]
    cx = clamp(px, x0, x1)
    cz = clamp(pz, z0, z1)
    dx, dz = px - cx, pz - cz
    d2 = dx * dx + dz * dz
    if d2 > r * r:
        return px, pz, False
    if d2 > 1e-9:
        d = math.sqrt(d2)
        push = r - d
        return px + dx / d * push, pz + dz / d * push, True
    left, right = px - x0 + r, x1 - px + r
    up, down = pz - z0 + r, z1 - pz + r
    m = min(left, right, up, down)
    if m == left:
        return x0 - r, pz, True
    if m == right:
        return x1 + r, pz, True
    if m == up:
        return px, z0 - r, True
    return px, z1 + r, True


# -------------------------------------------------------------------- city

class Building:
    __slots__ = ("x", "z", "w", "d", "h", "neon")

    def __init__(self, x, z, w, d, h, neon):
        self.x, self.z, self.w, self.d, self.h, self.neon = x, z, w, d, h, neon

    def aabb(self):
        return (self.x - self.w / 2, self.z - self.d / 2, self.x + self.w / 2, self.z + self.d / 2, self.h)


class City:
    """Seeded, data-driven city layout shared by core collision and renderer."""

    def __init__(self, seed=SEED):
        rng = random.Random(seed + 1)
        self.buildings = []
        self.props = []          # (x, z, w, d, h, kind) low obstacles: containers, fountain
        self.lamps = []          # (x, z)
        self.palms = []          # (x, z)
        self.park = (1, 1)
        self.dock_block = (3, 2)
        self.police_block = (0, 2)
        self.safe_point = (36.0, 36.0)
        self.safehouse = Building(24.0, 24.0, 16.0, 12.0, 9.0, (1.0, 0.37, 0.64))
        self.buildings.append(self.safehouse)

        neon_palette = (
            (0.55, 0.18, 0.95), (0.0, 0.75, 1.0), (1.0, 0.25, 0.55),
            (1.0, 0.62, 0.1), (0.2, 0.95, 0.75), (0.45, 0.35, 1.0),
        )
        for bx in range(4):
            for by in range(3):
                if (bx, by) in (self.dock_block, self.park):
                    continue
                ox, oz = bx * BLOCK + 10.0, by * BLOCK + 10.0   # 40x40 build zone
                for cx in range(2):
                    for cz in range(2):
                        if rng.random() < 0.28:
                            continue                            # alley gap
                        gx, gz = ox + cx * 20.0, oz + cz * 20.0
                        w = rng.uniform(12.0, 17.0)
                        d = rng.uniform(12.0, 17.0)
                        h = rng.uniform(8.0, 22.0) + (8.0 if rng.random() < 0.15 else 0.0)
                        px = gx + 10.0 + rng.uniform(-2.0, 2.0)
                        pz = gz + 10.0 + rng.uniform(-2.0, 2.0)
                        col = neon_palette[rng.randrange(len(neon_palette))]
                        self.buildings.append(Building(px, pz, w, d, h, col))

        # docks: container maze + crane footing
        dx0, dz0 = self.dock_block[0] * BLOCK + 10.0, self.dock_block[1] * BLOCK + 10.0
        for i in range(7):
            self.props.append((dx0 + rng.uniform(4, 36), dz0 + rng.uniform(4, 36),
                               rng.uniform(5, 7), 3.0, 2.6, "container"))
        self.props.append((dx0 + 34.0, dz0 + 34.0, 6.0, 6.0, 1.2, "crane_base"))

        # park: fountain + palms
        fx, fz = self.park[0] * BLOCK + 30.0, self.park[1] * BLOCK + 30.0
        self.props.append((fx, fz, 8.0, 8.0, 1.0, "fountain"))
        for i in range(6):
            a = i / 6 * 2 * math.pi
            self.palms.append((fx + math.cos(a) * 14.0, fz + math.sin(a) * 14.0))
        for i in range(8):
            self.palms.append((rng.uniform(8, WORLD_W - 8), rng.uniform(8, WORLD_H - 8)))

        # street lamps at sidewalk corners
        for bx in range(5):
            for by in range(4):
                x, z = bx * BLOCK, by * BLOCK
                if 2 < x < WORLD_W - 2 and 2 < z < WORLD_H - 2:
                    self.lamps.append((x + 6.6, z + 6.6))

        self.obstacles = [b.aabb() for b in self.buildings]
        self.obstacles += [(x - w / 2, z - d / 2, x + w / 2, z + d / 2, h)
                           for (x, z, w, d, h, _k) in self.props]

    def walkable(self, x, z, r=PED_RADIUS):
        if not (r < x < WORLD_W - r and r < z < WORLD_H - r):
            return False
        for box in self.obstacles:
            x0, z0, x1, z1, _h = box
            if x0 - r < x < x1 + r and z0 - r < z < z1 + r:
                return False
        return True

    def rand_point(self, rng, r=PED_RADIUS, tries=12):
        for _ in range(tries):
            x = rng.uniform(6, WORLD_W - 6)
            z = rng.uniform(6, WORLD_H - 6)
            if self.walkable(x, z, r):
                return (x, z)
        return (WORLD_W / 2, WORLD_H / 2)

    def resolve(self, x, z, r):
        hit = False
        for _ in range(2):
            for box in self.obstacles:
                x, z, h = circle_aabb_push(x, z, r, box)
                hit = hit or h
        x = clamp(x, r, WORLD_W - r)
        z = clamp(z, r, WORLD_H - r)
        return x, z, hit


# ----------------------------------------------------------------- entities

class Ped:
    _next_id = 0

    def __init__(self, kind, pos, weapon=None, hp=100, mission_target=False):
        Ped._next_id += 1
        self.id = Ped._next_id
        self.kind = kind
        st = PED_STATS[kind]
        self.view, self.hearing, self.decision, self.attack_range, self.speed = st
        self.x, self.z = pos
        self.y = 0.0
        self.facing = random.uniform(0, 2 * math.pi)
        self.hp = hp
        self.alive = True
        self.state = "wander"                 # wander / flee / attack / guard / dead
        self.weapon = weapon
        self.cool = 0.0
        self.mission_target = mission_target
        self.wander_target = None
        self.threat_pos = None
        self.threat_kind = None
        self.state_t = 0.0
        self.death_t = 0.0
        self.burn_t = 0.0

    @property
    def sight(self):
        return self.view * 6.0

    def hear_radius(self):
        return self.hearing * 4.0


class Car:
    _next_id = 0

    def __init__(self, spec, pos, heading, color=None):
        Car._next_id += 1
        self.id = Car._next_id
        self.spec = spec
        s = CARS[spec]
        self.mass = s["mass"]
        self.maxv = s["kmh"] * KMH2MS
        self.accel = s["accel"]
        self.brake = s["brake"]
        self.length, self.width = s["length"], s["width"]
        self.x, self.z = pos
        self.heading = heading
        self.vx = 0.0
        self.vz = 0.0
        self.hp = 60.0 + s["mass"] / 100.0
        self.max_hp = self.hp
        self.burning = 0.0
        self.driver = None        # Ped instance | "player" | None
        self.is_getaway = False
        self.color = color

    def speed(self):
        return math.hypot(self.vx, self.vz)


class Pickup:
    def __init__(self, kind, pos):
        self.kind = kind          # 'health' | 'ammo' | weapon name
        self.x, self.z = pos
        self.taken = False


# -------------------------------------------------------------------- game

class Game:
    def __init__(self, seed=SEED):
        self.rng = random.Random(seed)
        self.city = City(seed)
        self.events = []          # renderer VFX/UX events, drained each frame
        self.time = 0.0
        self.stage = 1
        self.won = False
        self.lost = False
        self.heat = 0.0
        self.last_crime_t = -99.0
        self.cop_spawn_t = 0.0

        self.peds = []
        self.cars = []
        self.pickups = []
        self.bullets = []         # projectiles only (hitscan resolves instantly)
        self.fires = []           # [x, z, ttl, radius]
        self.tracers = []         # [x1,y1,z1, x2,y2,z2, ttl]

        self.player = Ped("PLAYER1", (20.0, 20.0))
        self.player.hp = 100.0
        self.player.dead = False
        self.player.weapons = {"Unarmed": [1, 0], "Colt45": [17, 51], "Uzi": [30, 90]}
        self.player.cur = "Colt45"
        self.player.cool = 0.0
        self.player.reload_t = 0.0
        self.player.in_car = None
        self.player.pitch = 0.0
        self.peds.append(self.player)

        self._populate()
        self._msg("STAGE 1 - Kill the 8 Sharks holding the docks (south-east).", 6.0)

    # ------------------------------------------------------------ population

    def _msg(self, text, dur=4.0):
        self.events.append(dict(t="msg", text=text, dur=dur))

    def _populate(self):
        rng = self.rng
        dock = self.city.dock_block
        dox, doz = dock[0] * BLOCK + 30.0, dock[1] * BLOCK + 30.0
        for i in range(8):                                   # mission targets: Sharks
            a = i / 8 * 2 * math.pi
            p = self.city.resolve(dox + math.cos(a) * rng.uniform(4, 16),
                                  doz + math.sin(a) * rng.uniform(4, 16), PED_RADIUS)[:2]
            self.peds.append(Ped("GANG2", p, weapon="Uzi", hp=120, mission_target=True))
        for i in range(5):                                   # rival crew near the park
            park = self.city.park
            p = self.city.resolve(park[0] * BLOCK + 30 + rng.uniform(-12, 12),
                                  park[1] * BLOCK + 30 + rng.uniform(-12, 12), PED_RADIUS)[:2]
            g = Ped("GANG1", p, weapon="BaseballBat", hp=100)
            g.state = "guard"
            self.peds.append(g)
        for i in range(26):                                  # civilians
            kind = "CIVFEMALE" if rng.random() < 0.5 else "CIVMALE"
            self.peds.append(Ped(kind, self.city.rand_point(rng)))
        for i in range(4):
            self.peds.append(Ped("PROSTITUTE", self.city.rand_point(rng)))

        specs = ["IDAHO", "SABRE1", "WASHING", "BANSHEE", "MULE", "COACH", "BFINJECT"]
        for i, spec in enumerate(specs):
            x = 66.0 + i * 22.0
            z = 54.0 if i % 2 == 0 else 126.0
            if not self.city.walkable(x, z, CAR_RADIUS):
                x, z = self.city.rand_point(rng, CAR_RADIUS)
            self.cars.append(Car(spec, (x, z), 0.0 if i % 2 == 0 else math.pi))
        pb = self.city.police_block
        for i in range(2):
            self.cars.append(Car("POLICE", (pb[0] * BLOCK + 30 + i * 8, pb[1] * BLOCK + 40), 0.0))
        def dock_spot(ox, oz):
            for r in (0.0, 4.0, 8.0, 12.0, 16.0):
                for a in range(8):
                    x = dock[0] * BLOCK + ox + math.cos(a) * r
                    z = dock[1] * BLOCK + oz + math.sin(a) * r
                    if self.city.walkable(x, z, CAR_RADIUS):
                        return (x, z)
            return self.city.rand_point(rng, CAR_RADIUS)
        sx, sz = dock_spot(18.0, 44.0)
        stinger = Car("STINGER", (sx, sz), math.pi / 2)
        stinger.is_getaway = True
        self.cars.append(stinger)
        rx, rz = dock_spot(44.0, 16.0)
        self.cars.append(Car("RHINO", (rx, rz), 0.0))

        self.pickups.append(Pickup("health", (30.0, 90.0)))
        self.pickups.append(Pickup("health", (150.0, 66.0)))
        self.pickups.append(Pickup("health", (210.0, 150.0)))
        self.pickups.append(Pickup("Shotgun", (dock[0] * BLOCK + 12.0, dock[1] * BLOCK + 30.0)))
        self.pickups.append(Pickup("m4", (dock[0] * BLOCK + 44.0, dock[1] * BLOCK + 40.0)))
        self.pickups.append(Pickup("SniperRifle", (self.city.park[0] * BLOCK + 44.0, self.city.park[1] * BLOCK + 16.0)))
        self.pickups.append(Pickup("ammo", (90.0, 30.0)))
        self.pickups.append(Pickup("ammo", (126.0, 150.0)))
        self.pickups.append(Pickup("ammo", (dock[0] * BLOCK + 30.0, dock[1] * BLOCK + 12.0)))

    # --------------------------------------------------------------- crimes

    def crime(self, amount):
        self.heat = clamp(self.heat + amount, 0.0, 6.99)
        self.last_crime_t = self.time

    @property
    def stars(self):
        return int(self.heat)

    # ----------------------------------------------------------- player input

    def select_slot(self, slot):
        if self.player.in_car or self.player.dead:
            return
        for name in SLOT_WEAPONS.get(slot, []):
            if name in self.player.weapons:
                self.player.cur = name
                self.player.reload_t = 0.0
                return

    def cycle_weapon(self, direction=1):
        if self.player.in_car or self.player.dead:
            return
        names = [n for n in WEAPONS if n in self.player.weapons]
        names.sort(key=lambda n: (WEAPONS[n]["slot"], n))
        i = names.index(self.player.cur)
        self.player.cur = names[(i + direction) % len(names)]
        self.player.reload_t = 0.0

    def reload(self):
        p = self.player
        if p.in_car or p.dead:
            return
        w = p.weapons.get(p.cur)
        spec = WEAPONS[p.cur]
        if w is None or spec["fire"] == "MELEE" or p.reload_t > 0:
            return
        if w[0] >= spec["mag"] or w[1] <= 0:
            return
        p.reload_t = spec["reload"] / 1000.0

    def _finish_reload(self):
        p = self.player
        w = p.weapons[p.cur]
        spec = WEAPONS[p.cur]
        take = min(spec["mag"] - w[0], w[1])
        w[0] += take
        w[1] -= take
        self.events.append(dict(t="reload"))

    def player_fire(self, origin, direction, first_press=True):
        """Hitscan/projectile attack from the player. origin=(x,y,z), direction=unit vector."""
        p = self.player
        if p.dead or p.in_car is not None:
            return
        name = p.cur
        spec = WEAPONS[name]
        if p.cool > 0 or p.reload_t > 0:
            return
        w = p.weapons[name]
        if spec["fire"] != "MELEE" and w[0] <= 0:
            if w[1] > 0:
                self.reload()
            elif name != "Unarmed":
                p.cur = "Unarmed"
            return
        p.cool = spec["rate"] / 1000.0
        muzzle = (origin[0] + direction[0] * 0.6, origin[1] + direction[1] * 0.6, origin[2] + direction[2] * 0.6)
        if spec["fire"] == "MELEE":
            self.events.append(dict(t="melee", pos=muzzle))
            self._melee_attack(p, name)
            return
        w[0] -= 1
        self.events.append(dict(t="muzzle", pos=muzzle))
        self.crime(0.05)
        self._panic_gunfire(p.x, p.z)
        if spec["fire"] == "PROJECTILE":
            self._throw(p, muzzle, direction, name)
            return
        for _ in range(spec["pellets"]):
            d = _spread_dir(direction, spec["spread"] * 0.3, self.rng)
            self._hitscan(p, origin, d, spec, muzzle)

    def _melee_attack(self, p, name):
        spec = WEAPONS[name]
        fx, fz = fwd(p.facing)
        best, best_d = None, spec["rng"] + 0.4
        for ped in self.peds:
            if ped is p or not ped.alive:
                continue
            dx, dz = ped.x - p.x, ped.z - p.z
            d = math.hypot(dx, dz)
            if d > best_d:
                continue
            if (dx * fx + dz * fz) / max(d, 0.01) < 0.35:
                continue
            best, best_d = ped, d
        if best:
            self._damage_ped(best, spec["dmg"], p)
            self.events.append(dict(t="hit", pos=(best.x, 1.2, best.z)))

    def _throw(self, p, origin, direction, name):
        spec = WEAPONS[name]
        speed = spec["speed"]
        self.bullets.append({
            "kind": name, "owner": p,
            "x": origin[0], "y": origin[1], "z": origin[2],
            "vx": direction[0] * speed, "vy": direction[1] * speed + 3.0, "vz": direction[2] * speed,
            "fuse": spec["fuse"], "radius": spec["radius"], "dmg": spec["dmg"],
        })

    def _hitscan(self, shooter, origin, direction, spec, muzzle):
        """Nearest hit among buildings / peds / cars inside weapon range."""
        ox, oy, oz = origin
        dx, dy, dz = direction
        best_t = spec["rng"]
        hit_ped = hit_car = None
        for box in self.city.obstacles:
            t = ray_aabb(ox, oy, oz, dx, dy, dz, box)
            if t is not None and t < best_t:
                best_t, hit_ped, hit_car = t, None, None
        for ped in self.peds:
            if ped is shooter or not ped.alive:
                continue
            t = _ray_sphere(ox, oy, oz, dx, dy, dz, ped.x, 1.0, ped.z, 0.7 if ped.mission_target else 0.62)
            if t is not None and t < best_t:
                best_t, hit_ped, hit_car = t, ped, None
        for car in self.cars:
            t = _ray_sphere(ox, oy, oz, dx, dy, dz, car.x, 0.8, car.z, car.width * 0.75)
            if t is not None and t < best_t:
                best_t, hit_ped, hit_car = t, None, car
        end = (ox + dx * best_t, oy + dy * best_t, oz + dz * best_t)
        self.tracers.append([muzzle[0], muzzle[1], muzzle[2], end[0], end[1], end[2], 0.07])
        if hit_ped is not None:
            self._damage_ped(hit_ped, spec["dmg"], shooter)
            self.events.append(dict(t="blood", pos=(hit_ped.x, 1.1, hit_ped.z)))
        elif hit_car is not None:
            hit_car.hp -= spec["dmg"] * 0.6
            self.events.append(dict(t="spark", pos=end))

    def _damage_ped(self, ped, dmg, attacker):
        if not ped.alive:
            return
        ped.hp -= dmg
        if ped.kind in ("CIVMALE", "CIVFEMALE", "PROSTITUTE"):
            ped.state = "flee"
            ped.threat_pos = (attacker.x, attacker.z) if attacker is not None else (ped.x, ped.z)
        elif ped.kind in ("GANG1", "GANG2", "COP"):
            if attacker is self.player:
                ped.state = "attack"
                ped.threat_pos = (self.player.x, self.player.z)
                ped.threat_kind = "PLAYER1"
        if ped.hp <= 0:
            self._kill_ped(ped, attacker)

    def _kill_ped(self, ped, attacker):
        ped.alive = False
        ped.state = "dead"
        ped.death_t = self.time
        self.events.append(dict(t="death", pos=(ped.x, 0.4, ped.z), kind=ped.kind))
        if attacker is self.player:
            if ped.kind == "COP":
                self.crime(1.2)
                self._msg("Cop down. Heat rising.")
            elif ped.kind in ("CIVMALE", "CIVFEMALE", "PROSTITUTE"):
                self.crime(0.7)
            elif ped.mission_target:
                self.crime(0.35)
            else:
                self.crime(0.3)
        for other in self.peds:
            if other.alive and "DEADPEDS" in PED_THREAT.get(other.kind, ()) and \
               dist2(other.x, other.z, ped.x, ped.z) < 20.0 ** 2:
                other.state = "flee"
                other.threat_pos = (ped.x, ped.z)
        if self.stage == 1 and ped.mission_target:
            left = sum(1 for q in self.peds if q.mission_target and q.alive)
            if left:
                self._msg(f"Sharks left: {left}")
            else:
                self.stage = 2
                self._msg("STAGE 2 - Steal the STINGER at the docks.", 5.0)

    def _panic_gunfire(self, x, z):
        for ped in self.peds:
            if not ped.alive or ped is self.player:
                continue
            if "GUN" in PED_THREAT.get(ped.kind, ()) and \
               dist2(ped.x, ped.z, x, z) < ped.hear_radius() ** 2:
                ped.state = "flee"
                ped.threat_pos = (x, z)

    def _explosion(self, x, z, radius, dmg):
        self.events.append(dict(t="explosion", pos=(x, 0.6, z), radius=radius))
        self.crime(0.8)
        for ped in self.peds:
            if not ped.alive or ped is self.player:
                continue
            d = math.hypot(ped.x - x, ped.z - z)
            if d < radius:
                self._damage_ped(ped, dmg * (1.0 - 0.6 * d / radius), self.player)
                if ped.alive:
                    ped.state = "flee"
                    ped.threat_pos = (x, z)
        for car in self.cars:
            d = math.hypot(car.x - x, car.z - z)
            if d < radius + 1.5:
                car.hp -= dmg * (1.0 - 0.5 * d / (radius + 1.5))
        d = math.hypot(self.player.x - x, self.player.z - z)
        if d < radius and not self.player.dead:
            self._hurt_player(dmg * (1.0 - 0.6 * d / radius))
        self._panic_gunfire(x, z)

    def _hurt_player(self, dmg):
        p = self.player
        if p.dead or dmg <= 0:
            return
        p.hp -= dmg
        self.events.append(dict(t="hurt", amount=dmg))
        if p.hp <= 0:
            p.hp = 0.0
            p.dead = True
            self.lost = True
            self._msg("WASTED", 99.0)


    # ------------------------------------------------------------- vehicle

    def try_enter_exit_vehicle(self):
        p = self.player
        if p.dead:
            return
        if p.in_car is not None:
            car = p.in_car
            side = car.heading + math.pi / 2
            ex = car.x + math.cos(side) * (car.width / 2 + 0.9)
            ez = car.z - math.sin(side) * (car.width / 2 + 0.9)
            ex, ez, _ = self.city.resolve(ex, ez, PLAYER_RADIUS)
            p.x, p.z = ex, ez
            p.in_car = None
            car.driver = None
            self.events.append(dict(t="exit_car"))
            return
        best, best_d = None, 4.0 ** 2
        for car in self.cars:
            if car.burning > 0 or car.hp <= 0:
                continue
            d = dist2(car.x, car.z, p.x, p.z)
            if d < best_d:
                best, best_d = car, d
        if best is None:
            return
        if best.driver is not None:
            best.driver.state = "flee"
            best.driver.threat_pos = (p.x, p.z)
            self.crime(0.4)
            self._msg("Carjacked!")
        best.driver = "player"
        p.in_car = best
        if best.is_getaway and self.stage == 2:
            self.stage = 3
            self.heat = 3.05
            self.last_crime_t = self.time
            self._msg("STAGE 3 - Lose the heat (3 stars), then reach the safehouse.", 6.0)

    def _step_car(self, car, throttle, steer, handbrake, dt):
        fx, fz = fwd(car.heading)
        speed = car.vx * fx + car.vz * fz
        if throttle > 0:
            speed += car.accel * throttle * dt * (1.0 - max(0.0, speed) / car.maxv)
        elif throttle < 0:
            if speed > 0.5:
                speed = max(0.0, speed - car.brake * dt)
            else:
                speed = max(-car.maxv * 0.4, speed - car.accel * 0.5 * dt)
        speed *= math.exp(-dt * (2.2 if handbrake else 0.25))
        speed = clamp(speed, -car.maxv * 0.4, car.maxv)
        steer_rate = 2.3 * clamp(abs(speed) / 9.0, 0.0, 1.0) / (1.0 + abs(speed) * 0.02)
        car.heading += steer * steer_rate * dt * (1.0 if speed >= 0 else -1.0)
        fx, fz = fwd(car.heading)
        grip = 1.6 if handbrake else 9.0
        lat_damp = math.exp(-dt * grip)
        latx = (car.vx - fx * speed) * lat_damp
        latz = (car.vz - fz * speed) * lat_damp
        car.vx = fx * speed + latx
        car.vz = fz * speed + latz
        nx, nz = car.x + car.vx * dt, car.z + car.vz * dt
        nx, nz, hit = self.city.resolve(nx, nz, CAR_RADIUS * 0.8)
        if hit:
            impact = car.speed()
            if impact > 5.0:
                car.hp -= (impact - 4.0) * 1.1
                self.events.append(dict(t="spark", pos=(nx, 0.8, nz)))
            car.vx *= 0.25
            car.vz *= 0.25
        car.x = clamp(nx, 3.0, WORLD_W - 3.0)
        car.z = clamp(nz, 3.0, WORLD_H - 3.0)

        if handbrake and abs(speed) > 8.0 and self.rng.random() < dt * 12.0:
            self.events.append(dict(t="skid", pos=(car.x, 0.05, car.z)))
        if car.speed() > 6.0:
            for ped in self.peds:
                if not ped.alive or ped is self.player:
                    continue
                if dist2(ped.x, ped.z, car.x, car.z) < (CAR_RADIUS + 0.6) ** 2:
                    by_player = car.driver == "player"
                    self._kill_ped(ped, self.player if by_player else None)
                    self.events.append(dict(t="blood", pos=(ped.x, 0.8, ped.z)))
                    if by_player:
                        self.crime(0.7)

    def _car_collisions(self):
        for i, a in enumerate(self.cars):
            for b in self.cars[i + 1:]:
                dx, dz = b.x - a.x, b.z - a.z
                d = math.hypot(dx, dz)
                min_d = (a.width + b.width) / 2 + 1.2
                if d >= min_d or d < 1e-4:
                    continue
                nx, nz = dx / d, dz / d
                overlap = min_d - d
                ma, mb = a.mass, b.mass
                a.x -= nx * overlap * (mb / (ma + mb))
                a.z -= nz * overlap * (mb / (ma + mb))
                b.x += nx * overlap * (ma / (ma + mb))
                b.z += nz * overlap * (ma / (ma + mb))
                rel = abs((a.vx - b.vx) * nx + (a.vz - b.vz) * nz)
                if rel > 5.0:
                    a.hp -= (rel - 4.0) * (mb / (ma + mb)) * 2.0
                    b.hp -= (rel - 4.0) * (ma / (ma + mb)) * 2.0
                    self.events.append(dict(t="spark", pos=(a.x + nx * d / 2, 0.8, a.z + nz * d / 2)))
                    a.vx *= 0.5
                    a.vz *= 0.5
                    b.vx *= 0.5
                    b.vz *= 0.5

    def _update_cars(self, dt):
        for car in self.cars[:]:
            if car.hp <= 0 and car.burning == 0:
                car.burning = -1.0
                self._explode_car(car)
            elif car.burning > 0:
                car.burning -= dt
                if self.rng.random() < dt * 8.0:
                    self.events.append(dict(t="fire", pos=(car.x, 0.5, car.z), radius=1.2))
                if car.burning <= 0 and car.hp <= 0:
                    car.burning = -1.0
                    self._explode_car(car)
            if car.driver == "player":
                continue
            if car.driver is None:
                self._step_car(car, 0.0, 0.0, True, dt)
                continue
            target = self.player.in_car if self.player.in_car else self.player
            dx, dz = target.x - car.x, target.z - car.z
            want = math.atan2(dx, dz)
            diff = ang_norm(want - car.heading)
            self._step_car(car, 1.0 if car.speed() < 28.0 else 0.0, clamp(diff * 2.0, -1, 1), False, dt)

    def _explode_car(self, car):
        car.burning = -1.0
        self.events.append(dict(t="explosion", pos=(car.x, 0.8, car.z), radius=7.0))
        self.crime(0.8)
        for ped in self.peds:
            if not ped.alive or ped is self.player:
                continue
            d = math.hypot(ped.x - car.x, ped.z - car.z)
            if d < 7.0:
                self._damage_ped(ped, 120.0 * (1.0 - d / 8.0), self.player)
        for other in self.cars:
            if other is car or other.hp <= 0:
                continue
            d = math.hypot(other.x - car.x, other.z - car.z)
            if d < 8.0:
                other.hp -= 80.0 * (1.0 - d / 9.0)
                if other.hp <= 0 and other.burning == 0:
                    other.burning = self.rng.uniform(0.4, 1.4)
        pd = math.hypot(self.player.x - car.x, self.player.z - car.z)
        if self.player.in_car is car:
            self.player.in_car = None
            self._hurt_player(35.0)
        elif pd < 7.5 and not self.player.dead:
            self._hurt_player(60.0 * (1.0 - pd / 8.0))

    # --------------------------------------------------------------- peds AI

    def _update_peds(self, dt):
        for ped in self.peds:
            if ped is self.player or not ped.alive:
                continue
            ped.cool = max(0.0, ped.cool - dt)
            if ped.burn_t > 0:
                ped.burn_t -= dt
                ped.hp -= 18.0 * dt
                if ped.hp <= 0:
                    self._kill_ped(ped, self.player)
                    continue
            act = self._ped_perceive(ped)
            if act == "attack":
                self._ped_attack(ped, dt)
            elif ped.state == "flee":
                ped.state_t += dt
                if ped.threat_pos:
                    dx, dz = ped.x - ped.threat_pos[0], ped.z - ped.threat_pos[1]
                    d = math.hypot(dx, dz) or 1.0
                    self._ped_move(ped, dx / d, dz / d, ped.speed * 0.95, dt)
                if ped.state_t > 6.0:
                    ped.state = "wander"
                    ped.state_t = 0.0
            else:
                self._ped_wander(ped, dt)

    def _ped_perceive(self, ped):
        """Decide per Threat/Avoid tables. Returns 'attack' or None."""
        p = self.player
        enemies = []
        if ped.kind == "GANG1":
            for other in self.peds:
                if other.alive and other.kind == "GANG2" and \
                   dist2(other.x, other.z, ped.x, ped.z) < ped.sight ** 2:
                    enemies.append(other)
        elif ped.kind == "GANG2":
            for other in self.peds:
                if other.alive and other.kind == "GANG1" and \
                   dist2(other.x, other.z, ped.x, ped.z) < ped.sight ** 2:
                    enemies.append(other)
        elif ped.kind == "COP" and self.stars > 0 and p.alive:
            enemies.append(p)
        if enemies:
            nearest = min(enemies, key=lambda e: dist2(e.x, e.z, ped.x, ped.z))
            if dist2(nearest.x, nearest.z, ped.x, ped.z) < max(ped.attack_range, ped.sight) ** 2:
                ped.state = "attack"
                ped.threat_pos = (nearest.x, nearest.z)
                ped.threat_kind = "PLAYER1" if nearest is p else nearest.kind
                return "attack"
        return None

    def _ped_attack(self, ped, dt):
        tx, tz = ped.threat_pos if ped.threat_pos else (self.player.x, self.player.z)
        dx, dz = tx - ped.x, tz - ped.z
        d = math.hypot(dx, dz) or 1.0
        ped.facing = math.atan2(dx, dz)
        engage = min(ped.attack_range, 24.0)
        if ped.weapon and WEAPONS[ped.weapon]["fire"] == "MELEE":
            if d > 2.0:
                self._ped_move(ped, dx / d, dz / d, ped.speed, dt)
            elif ped.cool <= 0:
                ped.cool = WEAPONS[ped.weapon]["rate"] / 1000.0
                if ped.threat_kind == "PLAYER1" and not self.player.dead:
                    self._hurt_player(WEAPONS[ped.weapon]["dmg"])
                target = self._nearest_ped(ped, 2.4)
                if target is not None:
                    self._damage_ped(target, WEAPONS[ped.weapon]["dmg"], ped)
                self.events.append(dict(t="melee", pos=(tx, 1.2, tz)))
        elif ped.weapon:
            if d > engage * 0.85:
                self._ped_move(ped, dx / d, dz / d, ped.speed * 0.9, dt)
            elif d < engage * 0.4:
                self._ped_move(ped, -dx / d, -dz / d, ped.speed * 0.7, dt)
            if ped.cool <= 0 and not self.player.dead:
                spec = WEAPONS[ped.weapon]
                ped.cool = spec["rate"] / 1000.0 * self.rng.uniform(1.0, 2.2)
                origin = (ped.x, 1.3, ped.z)
                target = self.player if ped.threat_kind == "PLAYER1" else self._nearest_ped(ped, engage)
                if target is None:
                    return
                ty = PLAYER_EYE if target is self.player else 1.2
                aim = (target.x - origin[0], ty - origin[1], target.z - origin[2])
                aim_d = math.sqrt(aim[0] ** 2 + aim[1] ** 2 + aim[2] ** 2) or 1.0
                aim = (aim[0] / aim_d, aim[1] / aim_d, aim[2] / aim_d)
                self.events.append(dict(t="muzzle", pos=(origin[0] + aim[0] * 0.6, origin[1] + aim[1] * 0.6, origin[2] + aim[2] * 0.6)))
                for _ in range(spec["pellets"]):
                    d2 = _spread_dir(aim, spec["spread"] * 0.5, self.rng)
                    self._ped_hitscan(ped, origin, d2, spec)
        else:
            if d > 1.8:
                self._ped_move(ped, dx / d, dz / d, ped.speed, dt)

    def _ped_hitscan(self, ped, origin, direction, spec):
        ox, oy, oz = origin
        dx, dy, dz = direction
        best_t = spec["rng"]
        hit_ped = hit_car = None
        for box in self.city.obstacles:
            t = ray_aabb(ox, oy, oz, dx, dy, dz, box)
            if t is not None and t < best_t:
                best_t, hit_ped, hit_car = t, None, None
        for other in self.peds:
            if other is ped or not other.alive:
                continue
            t = _ray_sphere(ox, oy, oz, dx, dy, dz, other.x, 1.0, other.z, 0.62)
            if t is not None and t < best_t:
                best_t, hit_ped, hit_car = t, other, None
        for car in self.cars:
            t = _ray_sphere(ox, oy, oz, dx, dy, dz, car.x, 0.8, car.z, car.width * 0.75)
            if t is not None and t < best_t:
                best_t, hit_ped, hit_car = t, None, car
        end = (ox + dx * best_t, oy + dy * best_t, oz + dz * best_t)
        self.tracers.append([origin[0], origin[1], origin[2], end[0], end[1], end[2], 0.06])
        if hit_ped is not None:
            if hit_ped is self.player:
                self._hurt_player(spec["dmg"] * 0.55)
                self.events.append(dict(t="blood", pos=(hit_ped.x, 1.2, hit_ped.z)))
            elif hit_ped.kind != ped.kind:
                self._damage_ped(hit_ped, spec["dmg"], ped)
        elif hit_car is not None:
            hit_car.hp -= spec["dmg"] * 0.4

    def _nearest_ped(self, ped, max_d):
        best, bd = None, max_d * max_d
        for other in self.peds:
            if other is ped or not other.alive or other is self.player:
                continue
            if other.kind == ped.kind:
                continue
            d2 = dist2(other.x, other.z, ped.x, ped.z)
            if d2 < bd:
                best, bd = other, d2
        return best

    def _ped_move(self, ped, dx, dz, speed, dt):
        ped.facing = math.atan2(dx, dz)
        nx, nz = ped.x + dx * speed * dt, ped.z + dz * speed * dt
        nx, nz, hit = self.city.resolve(nx, nz, PED_RADIUS)
        if hit:
            slide = math.atan2(dx, dz) + (math.pi / 2) * (1 if ped.id % 2 else -1)
            nx, nz = ped.x + math.sin(slide) * speed * dt, ped.z + math.cos(slide) * speed * dt
            nx, nz, _ = self.city.resolve(nx, nz, PED_RADIUS)
        ped.x, ped.z = nx, nz

    def _ped_wander(self, ped, dt):
        if ped.state == "guard":
            return
        if ped.wander_target is None or dist2(ped.x, ped.z, *ped.wander_target) < 4.0:
            ped.wander_target = self.city.rand_point(self.rng)
        tx, tz = ped.wander_target
        dx, dz = tx - ped.x, tz - ped.z
        d = math.hypot(dx, dz) or 1.0
        self._ped_move(ped, dx / d, dz / d, ped.speed * 0.35, dt)
        for other in self.peds:
            if other.alive and other.kind in PED_AVOID.get(ped.kind, ()) and \
               dist2(other.x, other.z, ped.x, ped.z) < 36.0:
                ax, az = ped.x - other.x, ped.z - other.z
                ad = math.hypot(ax, az) or 1.0
                self._ped_move(ped, ax / ad, az / ad, ped.speed * 0.6, dt)
                break

    # ------------------------------------------------------------ projectiles

    def _update_bullets(self, dt):
        for b in self.bullets[:]:
            b["vy"] -= GRAVITY * dt
            b["x"] += b["vx"] * dt
            b["y"] += b["vy"] * dt
            b["z"] += b["vz"] * dt
            b["fuse"] -= dt
            _nx, _nz, hit_wall = self.city.resolve(b["x"], b["z"], 0.1)
            landed = b["y"] <= 0.12 or hit_wall
            if b["kind"] == "Molotov" and landed:
                self.bullets.remove(b)
                self.fires.append([b["x"], b["z"], 4.0, b["radius"]])
                self.events.append(dict(t="fire", pos=(b["x"], 0.2, b["z"]), radius=b["radius"]))
                self.crime(0.5)
                continue
            if b["kind"] == "Grenade":
                if b["fuse"] <= 0:
                    self.bullets.remove(b)
                    self._explosion(b["x"], b["z"], b["radius"], b["dmg"])
                    continue
                if landed:
                    b["y"] = 0.3
                    b["vy"] = abs(b["vy"]) * 0.35
                    b["vx"] *= 0.5
                    b["vz"] *= 0.5
            if b["x"] < 0 or b["x"] > WORLD_W or b["z"] < 0 or b["z"] > WORLD_H:
                self.bullets.remove(b)

    def _update_fires(self, dt):
        for f in self.fires[:]:
            f[2] -= dt
            if f[2] <= 0:
                self.fires.remove(f)
                continue
            x, z, _ttl, r = f
            for ped in self.peds:
                if ped.alive and ped is not self.player and dist2(ped.x, ped.z, x, z) < r * r:
                    ped.burn_t = max(ped.burn_t, 1.5)
            if not self.player.dead and dist2(self.player.x, self.player.z, x, z) < r * r:
                self._hurt_player(18.0 * dt)

    # ----------------------------------------------------------------- cops

    def _update_wanted(self, dt):
        if self.time - self.last_crime_t > 10.0:
            self.heat = max(0.0, self.heat - dt * 0.045)
        if self.stars <= 0:
            return
        self.cop_spawn_t -= dt
        if self.cop_spawn_t > 0:
            return
        self.cop_spawn_t = 4.0
        foot = sum(1 for q in self.peds if q.kind == "COP" and q.alive and getattr(q, "in_vehicle", None) is None)
        if foot < self.stars:
            edge = self.rng.choice([
                (2.0, self.rng.uniform(10, WORLD_H - 10)),
                (WORLD_W - 2.0, self.rng.uniform(10, WORLD_H - 10)),
                (self.rng.uniform(10, WORLD_W - 10), 2.0),
                (self.rng.uniform(10, WORLD_W - 10), WORLD_H - 2.0),
            ])
            cop = Ped("COP", self.city.resolve(edge[0], edge[1], PED_RADIUS)[:2], weapon="Colt45")
            cop.state = "attack"
            cop.threat_pos = (self.player.x, self.player.z)
            cop.threat_kind = "PLAYER1"
            self.peds.append(cop)
            self.events.append(dict(t="spawn", kind="COP", pos=(cop.x, 0.0, cop.z)))
        cars_count = sum(1 for c in self.cars if c.spec == "POLICE" and c.hp > 0 and c.driver != "player" and c.driver is not None)
        if cars_count < max(0, self.stars - 1):
            edge = self.rng.choice([
                (2.0, self.rng.uniform(10, WORLD_H - 10)),
                (WORLD_W - 2.0, self.rng.uniform(10, WORLD_H - 10)),
                (self.rng.uniform(10, WORLD_W - 10), 2.0),
                (self.rng.uniform(10, WORLD_W - 10), WORLD_H - 2.0),
            ])
            car = Car("POLICE", (clamp(edge[0], 5, WORLD_W - 5), clamp(edge[1], 5, WORLD_H - 5)), 0.0)
            driver = Ped("COP", (car.x, car.z), weapon="Colt45")
            driver.in_vehicle = car
            driver.state = "guard"
            self.peds.append(driver)
            car.driver = driver
            self.cars.append(car)
            self.events.append(dict(t="spawn", kind="POLICE", pos=(car.x, 0.0, car.z)))

    # ------------------------------------------------------------- main step

    def update(self, dt):
        dt = min(dt, 0.05)
        self.time += dt
        p = self.player

        if not self.lost and not self.won:
            if p.cool > 0:
                p.cool -= dt
            if p.reload_t > 0:
                p.reload_t -= dt
                if p.reload_t <= 0:
                    self._finish_reload()

            self._update_peds(dt)
            self._update_cars(dt)
            self._car_collisions()
            self._update_bullets(dt)
            self._update_fires(dt)
            self._update_wanted(dt)

            for pu in self.pickups:
                if not pu.taken and dist2(pu.x, pu.z, p.x, p.z) < 2.2 ** 2:
                    self._take_pickup(pu)

            if self.stage == 3 and self.stars == 0 and \
               dist2(p.x, p.z, *self.city.safe_point) < 6.0 ** 2:
                self.won = True
                self._msg("LEVEL COMPLETE - You made it clean.", 99.0)

        for tr in self.tracers[:]:
            tr[6] -= dt
            if tr[6] <= 0:
                self.tracers.remove(tr)

    def _take_pickup(self, pu):
        p = self.player
        pu.taken = True
        self.events.append(dict(t="pickup", pos=(pu.x, 0.6, pu.z), kind=pu.kind))
        if pu.kind == "health":
            p.hp = min(100.0, p.hp + 50.0)
            self._msg("Health +50")
        elif pu.kind == "ammo":
            for name in p.weapons:
                if WEAPONS[name]["fire"] == "INSTANT_HIT":
                    p.weapons[name][1] += WEAPONS[name]["mag"] * 2
            self._msg("Ammo resupply")
        else:
            spec = WEAPONS[pu.kind]
            if pu.kind in p.weapons:
                p.weapons[pu.kind][1] += spec["mag"] * 3
            else:
                p.weapons[pu.kind] = [spec["mag"], spec["mag"] * 3]
            p.cur = pu.kind
            self._msg(f"Picked up {pu.kind}")


# ------------------------------------------------------------- vector utils

def _spread_dir(d, spread, rng):
    if spread <= 0:
        return d
    a = rng.uniform(-spread, spread) * 0.5
    b = rng.uniform(-spread, spread) * 0.5
    dx, dy, dz = d
    ux, uz = -dz, dx
    ul = math.hypot(ux, uz) or 1.0
    ux, uz = ux / ul, uz / ul
    s, c = math.sin(a), math.cos(a)
    r1 = (dx * c + ux * s, dy * c, dz * c + uz * s)
    s2 = math.sin(b)
    r2 = (r1[0], r1[1] * math.cos(b) + dx * s2, r1[2])
    l = math.sqrt(r2[0] * r2[0] + r2[1] * r2[1] + r2[2] * r2[2]) or 1.0
    return (r2[0] / l, r2[1] / l, r2[2] / l)


def _ray_sphere(ox, oy, oz, dx, dy, dz, cx, cy, cz, r):
    lx, ly, lz = cx - ox, cy - oy, cz - oz
    tca = lx * dx + ly * dy + lz * dz
    if tca < 0:
        return None
    d2 = lx * lx + ly * ly + lz * lz - tca * tca
    if d2 > r * r:
        return None
    thc = math.sqrt(max(r * r - d2, 0.0))
    t = tca - thc
    return t if t > 0 else tca + thc
