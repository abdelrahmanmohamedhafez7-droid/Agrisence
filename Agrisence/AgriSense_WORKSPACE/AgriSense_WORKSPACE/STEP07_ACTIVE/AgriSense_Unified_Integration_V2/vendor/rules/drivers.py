"""Device driver interface between the software and the ESP32 (plan page 9).

The real driver (serial / MQTT / HTTP to the ESP32) must implement
`DeviceDriver`. `FakeDriver` is for tests and dry runs; it does not prove
anything about real hardware.
The ESP32 firmware must ALSO enforce, locally and without the link:
a hard maximum run time for pump / fan / vent / lamp, and fail-safe on link
loss. Software here only sends the limits and checks them again.
"""


class DeviceDriver:
    def link_ok(self):                       # -> bool
        raise NotImplementedError

    def readback(self):          # -> {"fan":{"on":bool},"vent":{"pos":0..1},"lamp":{"on":bool}}
        raise NotImplementedError   # "lamp" only if the greenhouse has a lamp

    def set_climate(self, fan=None, vent=None):
        raise NotImplementedError

    def set_lamp(self, on):                  # firmware must also cap the lamp run time
        raise NotImplementedError

    def pump_start(self, run_s, hard_cap_s):  # firmware stops itself at hard_cap_s
        raise NotImplementedError

    def pump_stop(self):
        raise NotImplementedError


class FakeDriver(DeviceDriver):
    def __init__(self):
        self.link = True
        self.fan_on = False
        self.vent_pos = 0.0
        self.lamp_on = False
        self.lamp_calls = []
        self.has_lamp = False                # set True to report the lamp in readback
        self.stuck = set()                   # devices that ignore commands
        self.pump_calls, self.pump_stops, self.climate_calls = [], 0, []

    def link_ok(self):
        return self.link

    def readback(self):
        out = {"fan": {"on": self.fan_on}, "vent": {"pos": self.vent_pos}}
        if self.has_lamp:
            out["lamp"] = {"on": self.lamp_on}
        return out

    def set_lamp(self, on):
        self.lamp_calls.append(bool(on))
        if "lamp" not in self.stuck:
            self.lamp_on = bool(on)

    def set_climate(self, fan=None, vent=None):
        self.climate_calls.append((fan, vent))
        if fan is not None and "fan" not in self.stuck:
            self.fan_on = bool(fan)
        if vent is not None and "vent" not in self.stuck:
            self.vent_pos = 1.0 if vent else 0.0

    def pump_start(self, run_s, hard_cap_s):
        self.pump_calls.append((run_s, hard_cap_s))

    def pump_stop(self):
        self.pump_stops += 1
