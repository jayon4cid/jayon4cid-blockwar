"""
8BitDo / XInput gamepad support for VICE BLOCKS 3D.

Ursina has no built-in gamepad layer, so this module polls Panda3D's InputDeviceManager
directly (base.devices). 8BitDo controllers in XInput / Switch / DInput mode enumerate as
standard gamepads; the mapping below follows the Xbox layout 8BitDo defaults to
(start mode + XInput on most models: 2.4G/USB dongle, SN30 Pro+, Pro 2, Ultimate C).

Layout:
    Left stick          move            Right stick        aim/look
    RT (right trigger)  fire            LT                 sprint (also L3)
    A                   enter/exit car  B                  reload
    X                   handbrake       Y                  swap weapon (quick)
    LB / RB             cycle weapon    D-pad              weapon slot 1-6
"""

import math

AXIS_EPS = 0.16          # stick deadzone (8BitDo sticks idle slightly off-centre)
TRIGGER_ON = 0.30


class Gamepad:
    """Polls the first connected gamepad; degrades to 'not connected' headlessly."""

    def __init__(self):
        self.connected = False
        self.move_x = 0.0
        self.move_y = 0.0
        self.look_x = 0.0
        self.look_y = 0.0
        self.fire = False
        self.sprint = False
        self.handbrake = False
        self._was = {}          # previous frame button states for edge detection

    # ------------------------------------------------------------- polling

    def _get_devices(self):
        """Query Panda3D's device manager; overridable in tests."""
        from panda3d.core import InputDevice
        try:
            return base.devices.get_devices(InputDevice.DC_gamepad)
        except Exception:
            return []

    def poll(self):
        """Read hardware state. Safe with no window / no devices."""
        try:
            devices = self._get_devices()
        except Exception:
            self.connected = False
            return
        if not len(devices):
            self.connected = False
            self._release_all()
            return
        self.connected = True
        dev = devices[0]

        def axis(name, default=0.0):
            try:
                a = dev.find_axis(name)
                return a.value if a is not None else default
            except Exception:
                return default

        def button(name):
            try:
                return dev.has_button(name) and dev.get_button(name).pressed
            except Exception:
                return False

        lx, ly = axis("left_x"), axis("left_y")
        rx, ry = axis("right_x"), axis("right_y")
        self.move_x = self._dead(lx)
        self.move_y = self._dead(-ly)          # push up = forward
        self.look_x = self._dead(rx, AXIS_EPS * 0.7)
        self.look_y = self._dead(-ry, AXIS_EPS * 0.7)
        rt = axis("right_trigger")
        lt = axis("left_trigger")
        self.fire = (rt if rt is not None else 0.0) > TRIGGER_ON or button("gamepad_x")
        self.sprint = (lt if lt is not None else 0.0) > TRIGGER_ON or button("gamepad_lstick")
        self.handbrake = button("gamepad_b")   # B = brake/drift (B is also under thumb)
        self._now = {
            "a": button("gamepad_a"),
            "x_reload": button("gamepad_y"),
            "lb": button("gamepad_lshoulder"),
            "rb": button("gamepad_rshoulder"),
            "dpad_1": button("dpad_up"),
            "dpad_2": button("dpad_right"),
            "dpad_3": button("dpad_down"),
            "dpad_4": button("dpad_left"),
        }

    def _release_all(self):
        self.move_x = self.move_y = self.look_x = self.look_y = 0.0
        self.fire = self.sprint = self.handbrake = False
        self._now = {}

    @staticmethod
    def _dead(v, eps=AXIS_EPS):
        if abs(v) < eps:
            return 0.0
        return (v - math.copysign(eps, v)) / (1.0 - eps)

    # ---------------------------------------------------------- edge events

    def pressed(self, name):
        """True only on the frame the button goes down."""
        now = getattr(self, "_now", {})
        was = self._was
        hit = now.get(name, False) and not was.get(name, False)
        return hit

    def end_frame(self):
        self._was = dict(getattr(self, "_now", {}))


class FakeDeviceButton:
    def __init__(self, value=False):
        self.value = value
        self.pressed = bool(value)


class FakeDevice:
    """Test double mirroring the Panda3D gamepad interface."""

    def __init__(self, axes=None, buttons=None):
        self._axes = axes or {}
        self._buttons = buttons or {}

    def find_axis(self, name):
        return FakeDeviceButton(self._axes.get(name, 0.0)) if name in self._axes else None

    def has_button(self, name):
        return name in self._buttons

    def get_button(self, name):
        return FakeDeviceButton(self._buttons[name])


def map_state(axes, buttons):
    """Pure mapping used by tests: (axes dict, buttons dict) -> state dict."""
    lx, ly = axes.get("left_x", 0.0), axes.get("left_y", 0.0)
    rx, ry = axes.get("right_x", 0.0), axes.get("right_y", 0.0)
    rt = axes.get("right_trigger", 0.0)
    lt = axes.get("left_trigger", 0.0)

    def dead(v, eps=AXIS_EPS):
        if abs(v) < eps:
            return 0.0
        return (v - math.copysign(eps, v)) / (1.0 - eps)

    return {
        "move": (dead(lx), dead(-ly)),
        "look": (dead(rx, AXIS_EPS * 0.7), dead(-ry, AXIS_EPS * 0.7)),
        "fire": rt > TRIGGER_ON or buttons.get("gamepad_x", False),
        "sprint": lt > TRIGGER_ON or buttons.get("gamepad_lstick", False),
        "handbrake": buttons.get("gamepad_b", False),
        "enter": buttons.get("gamepad_a", False),
        "reload": buttons.get("gamepad_y", False),
        "cycle": (buttons.get("gamepad_rshoulder", False), buttons.get("gamepad_lshoulder", False)),
        "slots": (buttons.get("dpad_up", False), buttons.get("dpad_right", False),
                  buttons.get("dpad_down", False), buttons.get("dpad_left", False)),
    }
