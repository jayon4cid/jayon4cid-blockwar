"""
VICE BLOCKS 3D - Level 1: "Docks Hit"
Ursina front-end for the engine-free simulation core in game_core.py.

Rendering approach: retained-mode scene graph (Panda3D via Ursina), unlit flat-color
materials for a clean neon-night look, billboard glow sprites instead of real lights
(cheap + stable), exponential fog for depth. All simulation runs in game_core; this
file only feeds input in, mirrors state onto entities, and plays VFX events.

Run:  python3 main.py          (needs a display + OpenGL)
      VICE_HEADLESS=1 python3 main.py   (window_type='none', scene-graph QA only)
"""

import math
import os

from ursina import *
import game_core as core
import gamepad as gp

# ------------------------------------------------------------------ palette

SKY = color.Color(0.016, 0.016, 0.055, 1)
GROUND = color.Color(0.045, 0.05, 0.085, 1)
ROAD = color.Color(0.075, 0.08, 0.115, 1)
DASH = color.Color(0.95, 0.8, 0.25, 1)
SIDEWALK = color.Color(0.13, 0.13, 0.17, 1)
BUILDING_BASE = (0.10, 0.10, 0.16)
WINDOW_GLOW = color.Color(1.0, 0.85, 0.45, 0.85)
LAMP_GLOW = color.Color(1.0, 0.9, 0.55, 0.5)
TRACER = color.Color(1.0, 0.95, 0.6, 0.9)
MUZZLE = color.Color(1.0, 0.85, 0.3, 0.9)
BLOOD = color.Color(0.55, 0.02, 0.05, 0.85)
SCORCH = color.Color(0.05, 0.05, 0.05, 0.8)
SKID = color.Color(0.02, 0.02, 0.03, 0.55)
FIRE = color.Color(1.0, 0.45, 0.1, 0.85)
EXPLOSION = color.Color(1.0, 0.6, 0.15, 0.9)
SAFE_PINK = color.Color(1.0, 0.37, 0.64, 0.35)
STINGER_GOLD = color.Color(1.0, 0.85, 0.2, 1)

CAR_COLORS = {
    "IDAHO": color.Color(0.45, 0.2, 0.6, 1),
    "SABRE1": color.Color(0.75, 0.1, 0.15, 1),
    "WASHING": color.Color(0.1, 0.5, 0.5, 1),
    "BANSHEE": color.Color(0.9, 0.75, 0.1, 1),
    "MULE": color.Color(0.5, 0.5, 0.52, 1),
    "COACH": color.Color(0.35, 0.4, 0.45, 1),
    "BFINJECT": color.Color(0.9, 0.45, 0.1, 1),
    "RHINO": color.Color(0.2, 0.3, 0.2, 1),
    "POLICE": color.Color(0.85, 0.85, 0.9, 1),
    "STINGER": color.Color(0.95, 0.8, 0.15, 1),
}

PED_COLORS = {
    "CIVMALE": [color.Color(0.4, 0.5, 0.7, 1), color.Color(0.5, 0.45, 0.35, 1),
                color.Color(0.35, 0.55, 0.45, 1), color.Color(0.6, 0.5, 0.6, 1)],
    "CIVFEMALE": [color.Color(0.8, 0.4, 0.5, 1), color.Color(0.7, 0.5, 0.75, 1),
                  color.Color(0.85, 0.6, 0.4, 1)],
    "PROSTITUTE": [color.Color(0.95, 0.2, 0.55, 1)],
    "GANG1": [color.Color(0.15, 0.55, 0.25, 1)],
    "GANG2": [color.Color(0.05, 0.75, 0.85, 1)],
    "COP": [color.Color(0.12, 0.18, 0.45, 1)],
}

HUD_Cyan = color.Color(0.2, 0.9, 1.0, 1)
HUD_Pink = color.Color(1.0, 0.35, 0.6, 1)
HUD_Gold = color.Color(1.0, 0.85, 0.25, 1)
HUD_Green = color.Color(0.3, 1.0, 0.5, 1)


def darken(c, f):
    return color.Color(c[0] * f, c[1] * f, c[2] * f, 1)


class V3DWorld:
    """Owns every entity; mirrors game_core.Game state each frame."""

    def __init__(self):
        self.has_window = application.window_type != "none"
        self.core = core.Game()
        self.pad = gp.Gamepad()
        self.root = Entity()
        self.shake = 0.0
        self.hurt_flash = 0.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.started = False
        self.restart_hint_t = 0.0
        self.time = 0.0
        self.ped_visuals = {}     # ped.id -> dict(entity, body, head, ...)
        self.car_visuals = {}     # car.id -> dict(entity, lightbar_r, lightbar_b)
        self.tracer_pool = []
        self.decals = []          # (entity, ttl)
        self.sparks = []          # (entity, vx, vy, vz, ttl)
        self.booms = []           # (entity, ttl, r)
        self.flashes = []         # (entity, ttl)
        self.fire_sprites = []    # (entity, ttl)
        self.proj_visuals = {}

        self._build_static()
        self._build_dynamic()
        if self.has_window:
            self._build_hud()
        window.color = SKY
        scene.fog_color = SKY
        scene.fog_density = 0.0075
        camera.fov = 80
        camera.rotation = (0, 0, 0)
        if self.has_window and not application.window_type == "none":
            mouse.locked = True

    # ------------------------------------------------------------ static city

    def _build_static(self):
        city = self.core.city
        Entity(parent=self.root, model="plane", scale=(core.WORLD_W, 1, core.WORLD_H),
               color=GROUND, position=(core.WORLD_W / 2, 0, core.WORLD_H / 2))

        # roads: full-length strips on each grid line
        for i in range(5):
            x = i * core.BLOCK
            if x <= core.WORLD_W:
                Entity(parent=self.root, model="plane",
                       scale=(core.ROAD_W, 1, core.WORLD_H), color=ROAD,
                       position=(x, 0.01, core.WORLD_H / 2))
        for j in range(4):
            z = j * core.BLOCK
            Entity(parent=self.root, model="plane",
                   scale=(core.WORLD_W, 1, core.ROAD_W), color=ROAD,
                   position=(core.WORLD_W / 2, 0.012, z))
        # lane dashes + sidewalk borders
        for i in range(5):
            x = i * core.BLOCK
            for z in range(4, int(core.WORLD_H), 6):
                if z < core.WORLD_H:
                    Entity(parent=self.root, model="cube", scale=(0.25, 0.01, 2.4),
                           color=DASH, position=(x, 0.02, z))
        for j in range(4):
            z = j * core.BLOCK
            for x in range(4, int(core.WORLD_W), 6):
                Entity(parent=self.root, model="cube", scale=(2.4, 0.01, 0.25),
                       color=DASH, position=(x, 0.02, z))
        for bx in range(4):
            for by in range(3):
                cx, cz = bx * core.BLOCK + core.BLOCK / 2, by * core.BLOCK + core.BLOCK / 2
                Entity(parent=self.root, model="cube", scale=(46, 0.04, 3),
                       color=SIDEWALK, position=(cx, 0.015, by * core.BLOCK + core.BLOCK / 2 - 24 + 1.5))
                Entity(parent=self.root, model="cube", scale=(46, 0.04, 3),
                       color=SIDEWALK, position=(cx, 0.015, by * core.BLOCK + core.BLOCK / 2 + 24 - 1.5))
                Entity(parent=self.root, model="cube", scale=(3, 0.04, 46),
                       color=SIDEWALK, position=(bx * core.BLOCK + core.BLOCK / 2 - 24 + 1.5, 0.015, cz))
                Entity(parent=self.root, model="cube", scale=(3, 0.04, 46),
                       color=SIDEWALK, position=(bx * core.BLOCK + core.BLOCK / 2 + 24 - 1.5, 0.015, cz))

        # buildings: dark body + neon roof trim + glowing window strips
        for b in city.buildings:
            body_col = color.Color(BUILDING_BASE[0] + b.neon[0] * 0.04,
                                   BUILDING_BASE[1] + b.neon[1] * 0.04,
                                   BUILDING_BASE[2] + b.neon[2] * 0.06, 1)
            Entity(parent=self.root, model="cube", scale=(b.w, b.h, b.d),
                   color=body_col, position=(b.x, b.h / 2, b.z))
            neon = color.Color(*b.neon, 1)
            Entity(parent=self.root, model="cube", scale=(b.w * 0.8, 0.25, 0.18),
                   color=neon, position=(b.x, b.h - 0.15, b.z - b.d / 2 - 0.05))
            Entity(parent=self.root, model="cube", scale=(0.18, 0.25, b.d * 0.8),
                   color=neon, position=(b.x - b.w / 2 - 0.05, b.h - 0.15, b.z))
            floors = max(2, int(b.h / 4))
            for f in range(floors):
                y = 1.6 + f * (b.h - 2.0) / floors
                if y > b.h - 0.6:
                    break
                Entity(parent=self.root, model="cube", scale=(b.w * 0.72, 0.14, 0.1),
                       color=WINDOW_GLOW, position=(b.x, y, b.z - b.d / 2 - 0.04))

        # props: containers / fountain / crane footing
        for (x, z, w, d, h, kind) in city.props:
            col = {"container": color.Color(0.5, 0.25, 0.1, 1),
                   "fountain": color.Color(0.3, 0.45, 0.6, 1),
                   "crane_base": color.Color(0.55, 0.3, 0.05, 1)}.get(kind, color.gray)
            Entity(parent=self.root, model="cube", scale=(w, h, d), color=col,
                   position=(x, h / 2, z))
        # dock crane silhouette
        cb = next(p for p in city.props if p[5] == "crane_base")
        cx, cz = cb[0], cb[1]
        for lx in (-2.4, 2.4):
            Entity(parent=self.root, model="cube", scale=(0.5, 26, 0.5), color=color.Color(0.75, 0.4, 0.06, 1),
                   position=(cx + lx, 13, cz))
        Entity(parent=self.root, model="cube", scale=(7.5, 0.5, 0.5), color=color.Color(0.8, 0.45, 0.08, 1),
               position=(cx, 25.5, cz))
        Entity(parent=self.root, model="cube", scale=(0.3, 0.3, 16), color=color.Color(0.8, 0.45, 0.08, 1),
               position=(cx, 25.0, cz + 8))
        Entity(parent=self.root, model="cube", scale=(0.8, 1.6, 0.8), color=HUD_Gold,
               position=(cx, 23.2, cz + 15.5))

        # palms
        for (x, z) in city.palms:
            if not city.walkable(x, z, 0.6):
                continue
            Entity(parent=self.root, model="cube", scale=(0.28, 5.5, 0.28),
                   color=color.Color(0.35, 0.24, 0.12, 1), position=(x, 2.75, z),
                   rotation=(0, 0, random.uniform(-4, 4)))
            for k in range(5):
                a = k / 5 * 360
                Entity(parent=self.root, model="cube", scale=(2.2, 0.06, 0.55),
                       color=color.Color(0.1, 0.45, 0.2, 1),
                       position=(x, 5.5, z), rotation=(0, a, -14))

        # lamps: pole + billboard glow
        for (x, z) in city.lamps:
            Entity(parent=self.root, model="cube", scale=(0.16, 5.2, 0.16),
                   color=color.Color(0.15, 0.16, 0.2, 1), position=(x, 2.6, z))
            Entity(parent=self.root, model="quad", billboard=True, color=LAMP_GLOW,
                   scale=3.2, position=(x, 5.4, z))
            Entity(parent=self.root, model="cube", scale=(0.35, 0.12, 0.35),
                   color=color.Color(1.0, 0.93, 0.6, 1), position=(x, 5.25, z))

        # safehouse beacon + goal marker
        sh = city.safehouse
        Entity(parent=self.root, model="cube", scale=(sh.w + 0.4, sh.h + 0.4, sh.d + 0.4),
               color=color.Color(0.14, 0.05, 0.1, 1), position=(sh.x, sh.h / 2, sh.z))
        Entity(parent=self.root, model="cube", scale=(2.4, 14, 2.4),
               color=SAFE_PINK, position=(city.safe_point[0], 7, city.safe_point[1]))
        self.safe_marker = Entity(parent=self.root, model="quad", billboard=True,
                                  color=SAFE_PINK, scale=2.0,
                                  position=(city.safe_point[0], 3.2, city.safe_point[1]))

    # ----------------------------------------------------------- dynamic cast

    def _build_dynamic(self):
        for ped in self.core.peds:
            if ped is self.core.player:
                continue
            self._make_ped_visual(ped)
        for car in self.core.cars:
            self._make_car_visual(car)
        for pu in self.core.pickups:
            self._make_pickup(pu)
        # player view-model: blocky pistol in front of the camera
        self.gun = Entity(parent=camera.ui, model="cube", color=color.Color(0.12, 0.12, 0.15, 1),
                          scale=(0.035, 0.045, 0.16), position=(0.28, -0.24), rotation=(10, -6, 0))
        self.gun_barrel = Entity(parent=camera.ui, model="cube", color=color.Color(0.05, 0.05, 0.06, 1),
                                 scale=(0.02, 0.02, 0.08), position=(0.28, -0.215, 0))

    def _make_ped_visual(self, ped):
        cols = PED_COLORS.get(ped.kind, [color.white])
        c = cols[hash(ped.id) % len(cols)]
        entity = Entity(parent=self.root, position=(ped.x, 0, ped.z))
        body = Entity(parent=entity, model="cube", scale=(0.55, 1.05, 0.32), color=c,
                      position=(0, 0.82, 0))
        head = Entity(parent=entity, model="sphere", scale=0.42,
                      color=darken(c, 1.25) if ped.kind != "COP" else color.Color(0.85, 0.75, 0.6, 1),
                      position=(0, 1.52, 0))
        hat = None
        if ped.kind == "COP":
            hat = Entity(parent=entity, model="cube", scale=(0.4, 0.12, 0.4),
                         color=color.Color(0.08, 0.12, 0.3, 1), position=(0, 1.75, 0))
        gun = None
        if ped.weapon:
            gun = Entity(parent=entity, model="cube", scale=(0.09, 0.12, 0.5),
                         color=color.Color(0.1, 0.1, 0.12, 1), position=(0.34, 1.15, 0.28))
        self.ped_visuals[ped.id] = dict(entity=entity, body=body, head=head, hat=hat,
                                        gun=gun, base_col=c, bob=random.uniform(0, 6))

    def _make_car_visual(self, car):
        c = car.color or CAR_COLORS.get(car.spec, color.gray)
        entity = Entity(parent=self.root, position=(car.x, 0, car.z))
        body = Entity(parent=entity, model="cube", scale=(car.width, 0.7, car.length),
                      color=c, position=(0, 0.55, 0))
        low_rider = car.spec in ("BFINJECT", "BANSHEE", "STINGER")
        cabin_h = 0.5 if not low_rider else 0.38
        if car.spec == "RHINO":
            Entity(parent=entity, model="cube", scale=(car.width * 0.85, 0.9, car.length * 0.55),
                   color=darken(c, 0.8), position=(0, 1.0, 0.8))
            for sx in (-1, 1):
                for sz in (-0.32, 0.32):
                    Entity(parent=entity, model="cube", scale=(0.5, 0.6, car.length * 0.9),
                           color=color.Color(0.08, 0.08, 0.08, 1), position=(sx * car.width * 0.55, 0.35, 0))
        elif car.spec in ("MULE", "COACH"):
            Entity(parent=entity, model="cube", scale=(car.width, 1.15, car.length * 0.82),
                   color=darken(c, 1.12), position=(0, 1.35, -car.length * 0.06))
        else:
            Entity(parent=entity, model="cube", scale=(car.width * 0.86, cabin_h, car.length * 0.45),
                   color=darken(c, 0.65), position=(0, 1.05, -car.length * 0.08))
            Entity(parent=entity, model="cube", scale=(car.width * 0.8, 0.22, 0.06),
                   color=color.Color(0.15, 0.2, 0.3, 0.9), position=(0, 1.05, car.length * 0.16))
        for sx in (-1, 1):
            for sz in (-1, 1):
                Entity(parent=entity, model="cube", scale=(0.18, 0.5, 0.5),
                       color=color.Color(0.06, 0.06, 0.07, 1),
                       position=(sx * car.width * 0.52, 0.26, sz * car.length * 0.32))
        Entity(parent=entity, model="cube", scale=(car.width * 0.75, 0.1, 0.05),
               color=color.Color(1.0, 0.95, 0.6, 0.9), position=(0, 0.62, car.length / 2 + 0.01))
        Entity(parent=entity, model="cube", scale=(car.width * 0.75, 0.1, 0.05),
               color=color.Color(0.9, 0.1, 0.1, 0.9), position=(0, 0.62, -car.length / 2 - 0.01))
        lr = lb = None
        if car.spec == "POLICE":
            lr = Entity(parent=entity, model="cube", scale=(0.28, 0.14, 0.3),
                        color=color.Color(1, 0.1, 0.1, 1), position=(-0.3, 1.05, 0.1))
            lb = Entity(parent=entity, model="cube", scale=(0.28, 0.14, 0.3),
                        color=color.Color(0.15, 0.3, 1, 1), position=(0.3, 1.05, 0.1))
        glow = None
        if car.is_getaway:
            glow = Entity(parent=entity, model="quad", billboard=True,
                          color=color.Color(1.0, 0.85, 0.2, 0.35), scale=6.0, position=(0, 1.4, 0))
        self.car_visuals[car.id] = dict(entity=entity, body=body, base_col=c,
                                        lightbar_r=lr, lightbar_b=lb, glow=glow)

    def _make_pickup(self, pu):
        if pu.kind == "health":
            col, s = HUD_Green, 0.5
        elif pu.kind == "ammo":
            col, s = HUD_Gold, 0.42
        else:
            col, s = HUD_Cyan, 0.5
        e = Entity(parent=self.root, position=(pu.x, 0.8, pu.z))
        Entity(parent=e, model="cube", scale=s, color=col)
        Entity(parent=e, model="quad", billboard=True,
               color=color.Color(col[0], col[1], col[2], 0.25), scale=2.2)
        self.proj_visuals[("pickup", id(pu))] = e

    # -------------------------------------------------------------------- HUD

    def _build_hud(self):
        self.hud = Entity(parent=camera.ui)
        self.crosshair = Entity(parent=self.hud, model="quad", scale=0.012,
                                color=color.Color(1, 1, 1, 0.85), position=(0, 0, -0.1))
        self.crosshair_ring = Entity(parent=self.hud, model="quad", scale=0.045,
                                     color=color.Color(1, 1, 1, 0.25), position=(0, 0, -0.1))
        self.hp_bg = Entity(parent=self.hud, model="quad", scale=(0.42, 0.035),
                            color=color.Color(0.1, 0.1, 0.14, 0.8), position=(-0.28, -0.44))
        self.hp_fg = Entity(parent=self.hud, model="quad", scale=(0.40, 0.024),
                            color=HUD_Green, position=(-0.28, -0.44), origin=(-0.5, 0))
        self.hp_fg.scale_x = 0.40
        self.ammo_text = Text(parent=self.hud, text="", position=(0.49, -0.46),
                              origin=(1, 0), scale=1.1, color=HUD_Cyan)
        self.weapon_text = Text(parent=self.hud, text="", position=(0.49, -0.40),
                                origin=(1, 0), scale=0.8, color=color.Color(0.8, 0.85, 1, 0.8))
        self.stars_text = Text(parent=self.hud, text="", position=(0.49, 0.46),
                               origin=(1, 0), scale=1.4, color=HUD_Gold)
        self.objective_text = Text(parent=self.hud, text="", position=(-0.49, 0.46),
                                   origin=(-0.5, 0), scale=0.9, color=HUD_Pink)
        self.msg_text = Text(parent=self.hud, text="", position=(0, 0.33),
                             origin=(0, 0), scale=1.3, color=color.Color(1, 1, 1, 1))
        self.hint_text = Text(parent=self.hud, text="", position=(0, -0.32),
                              origin=(0, 0), scale=0.9, color=color.Color(0.9, 0.95, 1, 0.9))
        self.overlay = Entity(parent=self.hud, model="quad", scale=(2, 1.2),
                              color=color.Color(0, 0, 0, 0), position=(0, 0, 0.05))
        self.hurt_overlay = Entity(parent=self.hud, model="quad", scale=(2, 1.2),
                                   color=color.Color(0.8, 0, 0.05, 0), position=(0, 0, 0.06))
        self.end_text = Text(parent=self.hud, text="", position=(0, 0.08),
                             origin=(0, 0), scale=3.2, color=HUD_Pink, enabled=False)
        self.end_sub = Text(parent=self.hud, text="", position=(0, -0.05),
                            origin=(0, 0), scale=1.1, color=color.Color(1, 1, 1, 0.9), enabled=False)
        self.title_text = Text(parent=self.hud,
                               text="VICE BLOCKS 3D\nDocks Hit\n\nWASD move - mouse aim - LMB fire\nE enter car - R reload - Shift sprint - Space handbrake\n8BitDo/Xbox pad: sticks move+aim - RT fire - A car - B brake - Y reload - RB/LB guns\n\nClick to start",
                               position=(0, 0.05), origin=(0, 0), scale=1.6,
                               color=color.Color(1, 1, 1, 1), enabled=True)

    # ------------------------------------------------------------------ input

    def input(self, key):
        c = self.core
        if key == "escape" and self.has_window:
            mouse.locked = not mouse.locked
        if not self.started:
            if key in ("left mouse down", "space") and self.has_window:
                self.started = True
                self.title_text.enabled = False
                mouse.locked = True
            return
        if c.lost or c.won:
            if key == "r":
                self.restart()
            return
        if key == "e":
            c.try_enter_exit_vehicle()
        elif key == "r":
            c.reload()
        elif key in "1234568" and key != "":
            c.select_slot(int(key))
        elif key == "scroll down":
            c.cycle_weapon(1)
        elif key == "scroll up":
            c.cycle_weapon(-1)

    def restart(self):
        self.root.enabled = False
        destroy(self.root)
        if self.has_window:
            destroy(self.hud)
        new_world = V3DWorld()
        global WORLD
        WORLD.__dict__.update(new_world.__dict__)

    # ----------------------------------------------------------------- update

    def update(self):
        dt = min(time.dt, 0.05)
        self.time += dt
        c = self.core
        p = c.player

        self.pad.poll()
        if self.started and not c.lost and not c.won:
            self._pad_events()
            self._read_input(dt)
        c.update(dt)

        self._sync_peds(dt)
        self._sync_cars()
        self._sync_pickups()
        self._sync_projectiles()
        self._play_events(dt)
        self._update_vfx(dt)
        if self.has_window:
            self._update_camera(dt)
            self._update_hud()

    def _pad_events(self):
        """Edge-triggered pad buttons (press-once actions)."""
        c = self.core
        pad = self.pad
        if not pad.connected:
            return
        if pad.pressed("a"):
            c.try_enter_exit_vehicle()
        if pad.pressed("x_reload"):
            c.reload()
        if pad.pressed("rb"):
            c.cycle_weapon(1)
        if pad.pressed("lb"):
            c.cycle_weapon(-1)
        for dpad, slot in (("dpad_1", 1), ("dpad_2", 3), ("dpad_3", 4), ("dpad_4", 5)):
            if pad.pressed(dpad):
                c.select_slot(slot)
        pad.end_frame()

    def _read_input(self, dt):
        c = self.core
        p = c.player
        pad = self.pad
        if p.in_car is not None:
            throttle = (1.0 if held_keys["w"] else 0.0) - (1.0 if held_keys["s"] else 0.0) + pad.move_y
            steer = (1.0 if held_keys["d"] else 0.0) - (1.0 if held_keys["a"] else 0.0) + pad.move_x
            throttle = clamp(throttle, -1.0, 1.0)
            steer = clamp(steer, -1.0, 1.0)
            handbrake = held_keys["space"] > 0 or pad.handbrake
            c._step_car(p.in_car, throttle, steer, handbrake, dt)
            p.x, p.z = p.in_car.x, p.in_car.z
            p.facing = p.in_car.heading
            return
        yaw = self.yaw
        mx = (1.0 if held_keys["d"] else 0.0) - (1.0 if held_keys["a"] else 0.0) + pad.move_x
        mz = (1.0 if held_keys["w"] else 0.0) - (1.0 if held_keys["s"] else 0.0) + pad.move_y
        if abs(mx) > 0.01 or abs(mz) > 0.01:
            l = math.hypot(mx, mz)
            mx, mz = mx / l, mz / l
            sin_y, cos_y = math.sin(yaw), math.cos(yaw)
            wx = mx * cos_y + mz * sin_y
            wz = -mx * sin_y + mz * cos_y
            speed = 7.5 if (held_keys["shift"] or pad.sprint) else 4.4
            nx, nz, _ = c.city.resolve(p.x + wx * speed * dt, p.z + wz * speed * dt, core.PLAYER_RADIUS)
            p.x, p.z = nx, nz
            p.facing = math.atan2(wx, wz)
        if self.has_window and mouse.locked:
            self.yaw += mouse.velocity[0] * 260 * dt
            self.pitch = clamp(self.pitch - mouse.velocity[1] * 190 * dt, -70, 70)
        if pad.connected and (abs(pad.look_x) > 0.01 or abs(pad.look_y) > 0.01):
            self.yaw -= pad.look_x * 210.0 * dt
            self.pitch = clamp(self.pitch + pad.look_y * 150.0 * dt, -70, 70)
        if held_keys["left mouse"] or pad.fire:
            fwd3 = (math.sin(yaw) * math.cos(math.radians(self.pitch)),
                    math.sin(math.radians(self.pitch)),
                    math.cos(yaw) * math.cos(math.radians(self.pitch)))
            c.player_fire((p.x, core.PLAYER_EYE, p.z), fwd3)

    # ------------------------------------------------------------------- sync

    def _sync_peds(self, dt):
        c = self.core
        for ped in c.peds:
            if ped is c.player:
                continue
            vis = self.ped_visuals.get(ped.id)
            if vis is None:
                vis = self._make_ped_visual(ped)
            e = vis["entity"]
            e.position = (ped.x, 0, ped.z)
            e.rotation_y = math.degrees(ped.facing)
            if not ped.alive:
                if vis.get("laid") is not True:
                    vis["body"].rotation_x = 90
                    vis["body"].y = 0.25
                    vis["head"].position = (0.0, 0.3, -0.6)
                    if vis["hat"]:
                        vis["hat"].y = 0.45
                    if vis["gun"]:
                        vis["gun"].position = (0.4, 0.1, 0.2)
                    vis["laid"] = True
                continue
            if ped.state in ("attack", "flee"):
                vis["bob"] += dt * 11.0
            else:
                vis["bob"] += dt * 5.0
            vis["body"].y = 0.82 + abs(math.sin(vis["bob"])) * 0.06
            if ped.burn_t > 0:
                vis["body"].color = FIRE
            elif ped.hp < ped.speed * 12:
                pass

    def _sync_cars(self):
        c = self.core
        for car in c.cars:
            vis = self.car_visuals.get(car.id)
            if vis is None:
                vis = self._make_car_visual(car)
            vis["entity"].position = (car.x, 0, car.z)
            vis["entity"].rotation_y = math.degrees(car.heading)
            if car.hp <= 0 and not vis.get("charred"):
                vis["body"].color = color.Color(0.08, 0.08, 0.08, 1)
                vis["charred"] = True
            elif car.burning > 0 and not vis.get("charred"):
                vis["body"].color = color.Color(1, 0.4 + random.uniform(0, 0.2), 0.1, 1)
            if vis["lightbar_r"] and c.stars > 0:
                on = int(self.time * 6) % 2 == 0
                vis["lightbar_r"].color = color.Color(1, 0.1, 0.1, 1 if on else 0.15)
                vis["lightbar_b"].color = color.Color(0.15, 0.3, 1, 0.15 if on else 1)
            if vis["glow"]:
                vis["glow"].alpha = 0.25 + abs(math.sin(self.time * 3)) * 0.2

    def _sync_pickups(self):
        c = self.core
        for pu in c.pickups:
            e = self.proj_visuals.get(("pickup", id(pu)))
            if e is None:
                continue
            if pu.taken:
                e.enabled = False
                continue
            e.y = 0.8 + math.sin(self.time * 2.5 + pu.x) * 0.15
            e.rotation_y += 1.6

    def _sync_projectiles(self):
        c = self.core
        live = set()
        for i, b in enumerate(c.bullets):
            key = ("proj", i, id(b))
            live.add(key)
            e = self.proj_visuals.get(key)
            if e is None:
                col = HUD_Gold if b["kind"] == "Grenade" else FIRE
                e = Entity(parent=self.root, model="sphere", scale=0.22, color=col,
                           position=(b["x"], b["y"], b["z"]))
                self.proj_visuals[key] = e
            e.position = (b["x"], b["y"], b["z"])
        for key in list(self.proj_visuals):
            if key[0] == "proj" and key not in live:
                destroy(self.proj_visuals.pop(key))

    # -------------------------------------------------------------------- vfx

    def _play_events(self, dt):
        c = self.core
        for ev in c.events:
            t = ev["t"]
            if t == "tracer":
                self._tracer(ev["pos"], None)
            elif t == "muzzle":
                self._flash(ev["pos"], MUZZLE, 1.4, 0.05)
            elif t == "melee":
                self._flash(ev["pos"], color.Color(1, 1, 1, 0.5), 1.0, 0.08)
            elif t == "hit":
                self._flash(ev["pos"], color.Color(1, 0.9, 0.4, 0.6), 0.8, 0.08)
            elif t == "blood":
                self._decal(ev["pos"], BLOOD, random.uniform(0.7, 1.3), 25.0)
                for _ in range(3):
                    self._spark(ev["pos"], color.Color(0.7, 0.05, 0.05, 1))
            elif t == "death":
                self._decal(ev["pos"], BLOOD, 1.6, 30.0)
            elif t == "spark":
                self._flash(ev["pos"], color.Color(1, 0.9, 0.5, 0.9), 0.5, 0.06)
                for _ in range(2):
                    self._spark(ev["pos"], color.Color(1, 0.85, 0.3, 1))
            elif t == "explosion":
                pos = ev["pos"]
                r = ev["radius"]
                boom = Entity(parent=self.root, model="sphere", color=EXPLOSION,
                              position=pos, scale=1.0)
                self.booms.append([boom, 0.45, r])
                self._flash((pos[0], pos[1] + 0.5, pos[2]), EXPLOSION, r * 2.2, 0.12)
                for _ in range(14):
                    self._spark((pos[0], pos[1] + 0.5, pos[2]), color.Color(1, 0.55, 0.1, 1))
                self._decal((pos[0], 0.03, pos[2]), SCORCH, r * 0.9, 40.0)
                self.shake = min(self.shake + 0.5 + r * 0.05, 1.2)
            elif t == "fire":
                f = Entity(parent=self.root, model="quad", billboard=True, color=FIRE,
                           scale=ev["radius"] * 1.5,
                           position=(ev["pos"][0], 0.7, ev["pos"][2]))
                self.fire_sprites.append([f, 2.5])
            elif t == "skid":
                self._decal(ev["pos"], SKID, 0.5, 18.0)
            elif t == "hurt":
                self.hurt_flash = min(self.hurt_flash + ev["amount"] * 0.012, 0.55)
                self.shake = min(self.shake + ev["amount"] * 0.004, 0.6)
            elif t == "msg":
                self.msg_queue = getattr(self, "msg_queue", [])
                self.msg_queue.append((ev["text"], ev.get("dur", 4.0)))
                if self.has_window:
                    self.msg_text.text = ev["text"]
                    self.msg_text.t = 0.0
        c.events.clear()

    def _tracer(self, pos, _unused):
        # pos is the muzzle; the real end came from core.tracers (drained below)
        pass

    def _flash(self, pos, col, size, ttl):
        e = Entity(parent=self.root, model="quad", billboard=True, color=col,
                   scale=size, position=pos)
        self.flashes.append([e, ttl])

    def _decal(self, pos, col, size, ttl):
        e = Entity(parent=self.root, model="quad", color=col, scale=size,
                   position=(pos[0], 0.03, pos[2]),
                   rotation=(90, 0, random.uniform(0, 360)))
        self.decals.append([e, ttl])

    def _spark(self, pos, col):
        e = Entity(parent=self.root, model="cube", scale=0.12, color=col, position=pos)
        a = random.uniform(0, 2 * math.pi)
        v = random.uniform(2, 7)
        self.sparks.append([e, math.cos(a) * v, random.uniform(1, 5), math.sin(a) * v,
                            random.uniform(0.4, 0.9)])

    def _update_vfx(self, dt):
        # tracers straight from the core
        for tr in self.core.tracers[:]:
            if tr[6] > 0.055:
                x1, y1, z1, x2, y2, z2, ttl = tr
                e = Entity(parent=self.root, model="cube", color=TRACER, scale=(0.03, 0.03, 1))
                e.position = ((x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2)
                e.look_at(Vec3(x2, y2, z2))
                e.scale_z = max(math.dist((x1, y1, z1), (x2, y2, z2)), 0.1)
                self.flashes.append([e, 0.07])
                tr[6] = 0.0
        for item in self.decals[:]:
            item[1] -= dt
            if item[1] < 4.0:
                item[0].alpha = max(0.0, item[1] / 4.0) * 0.85
            if item[1] <= 0:
                destroy(item[0])
                self.decals.remove(item)
        for s in self.sparks[:]:
            s[4] -= dt
            if s[4] <= 0:
                destroy(s[0])
                self.sparks.remove(s)
                continue
            s[2] -= core.GRAVITY * dt * 0.6
            s[0].position = (s[0].x + s[1] * dt, max(0.05, s[0].y + s[2] * dt), s[0].z + s[3] * dt)
            s[0].alpha = max(0.0, s[4])
        for b in self.booms[:]:
            b[1] -= dt
            f = max(0.0, b[1] / 0.45)
            b[0].scale = 0.5 + (1.0 - f) * b[2] * 0.8
            b[0].alpha = f * 0.9
            if b[1] <= 0:
                destroy(b[0])
                self.booms.remove(b)
        for fl in self.flashes[:]:
            fl[1] -= dt
            if fl[1] <= 0:
                destroy(fl[0])
                self.flashes.remove(fl)
            else:
                if hasattr(fl[0], "alpha"):
                    fl[0].alpha = min(1.0, fl[1] * 14)
        for f in self.fire_sprites[:]:
            f[1] -= dt
            if f[1] <= 0:
                destroy(f[0])
                self.fire_sprites.remove(f)
            else:
                f[0].scale = 1.0 + random.uniform(-0.15, 0.25)
                f[0].alpha = min(1.0, f[1] * 0.5)

    # ----------------------------------------------------------------- camera

    def _update_camera(self, dt):
        c = self.core
        p = c.player
        if p.in_car is not None:
            car = p.in_car
            fx, fz = core.fwd(car.heading)
            tx = car.x - fx * (6.0 + car.speed() * 0.12)
            tz = car.z - fz * (6.0 + car.speed() * 0.12)
            camera.position = camera.position.lerp(Vec3(tx, 3.6, tz), min(1.0, dt * 6.0))
            camera.look_at(Vec3(car.x, 1.2, car.z))
            self.gun.enabled = False
            self.gun_barrel.enabled = False
        else:
            camera.position = Vec3(p.x, core.PLAYER_EYE, p.z)
            shake_x = random.uniform(-1, 1) * self.shake * 0.25
            shake_y = random.uniform(-1, 1) * self.shake * 0.25
            camera.rotation = (self.pitch + shake_y, self.yaw + shake_x, 0)
            self.gun.enabled = not p.dead
            self.gun_barrel.enabled = not p.dead
        self.shake *= math.exp(-dt * 5.0)

    # -------------------------------------------------------------------- hud

    def _update_hud(self):
        c = self.core
        p = c.player
        self.hp_fg.scale_x = max(0.001, 0.40 * p.hp / 100.0)
        w = p.weapons[p.cur]
        spec = core.WEAPONS[p.cur]
        if spec["fire"] == "MELEE":
            self.ammo_text.text = "--"
        elif p.reload_t > 0:
            self.ammo_text.text = "RELOADING"
        else:
            self.ammo_text.text = f"{w[0]} / {w[1]}"
        self.weapon_text.text = p.cur
        self.stars_text.text = "*" * c.stars if c.stars else ""
        self.objective_text.text = {
            1: "STAGE 1: Kill the 8 Sharks (docks, SE)",
            2: "STAGE 2: Steal the STINGER (docks)",
            3: "STAGE 3: Lose the heat, reach the safehouse (NW)",
        }.get(c.stage, "")
        # interaction hint
        hint = ""
        if p.in_car is None:
            for car in c.cars:
                if car.hp > 0 and core.dist2(car.x, car.z, p.x, p.z) < 16.0:
                    hint = f"[E] enter {car.spec}" + (" - GETAWAY CAR" if car.is_getaway else "")
                    break
        elif p.in_car.is_getaway and c.stage == 3:
            hint = "Lose the stars, then follow the pink beacon"
        self.hint_text.text = hint
        # overlays
        self.hurt_flash = max(0.0, self.hurt_flash - time.dt * 1.4)
        self.hurt_overlay.alpha = self.hurt_flash
        if c.won or c.lost:
            self.end_text.enabled = True
            self.end_sub.enabled = True
            self.end_text.text = "LEVEL COMPLETE" if c.won else "WASTED"
            self.end_text.color = HUD_Green if c.won else HUD_Pink
            self.end_sub.text = "press R to restart" if self.restart_hint_t > 2.0 else ""
            self.restart_hint_t += time.dt
            mouse.locked = False
        self.crosshair.enabled = p.in_car is None and not c.won and not c.lost


# ------------------------------------------------------------- entry point

WORLD = None


def update():
    if WORLD is not None:
        WORLD.update()


def input(key):
    if WORLD is not None:
        WORLD.input(key)


def main():
    global WORLD
    window_type = "none" if os.environ.get("VICE_HEADLESS") else "onscreen"
    app = Ursina(title="VICE BLOCKS 3D - Docks Hit", borderless=False,
                 size=(1280, 720), window_type=window_type)
    WORLD = V3DWorld()
    app.run()


if __name__ == "__main__":
    main()
