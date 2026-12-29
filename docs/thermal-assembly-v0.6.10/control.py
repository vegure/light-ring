"""Replay v0.6.10's portable firmware against thermal model observations.

Use a separate Controller for each uninterrupted run. See control_notes.md
for time conventions, simulated inputs and interpretation of the outputs.
Run `python3 -B control.py` for a self-test. No ESP-IDF toolchain needed.
"""

import ctypes as ct
from functools import lru_cache
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import weakref


from prepare import LOCAL

HERE = Path(__file__).resolve().parent

FIRMWARE = LOCAL / "firmware"
_SOURCES = ("battery", "usb100", "rilim", "cc_fault", "pg_fault")
_REQUESTS = ("low", "medium", "high", "off", "dark")


class _Event(ct.Structure):
    _fields_ = [("name", ct.c_char_p), ("ms", ct.c_int)]


class _Result(ct.Structure):
    _fields_ = [
        ("ma", ct.c_double * 76),
        *(
            (k, ct.c_int)
            for k in (
                "awake led audio mic rilim high sleep level cap lit allowed en2 battery_seen "
                "warm hot dim overheat blocked usb_lock low critical fault download_idle "
                "medium_ms medium_cool_ms boost_ms cooldown_ms cool_ms idle_ms blank250 at250 below250 count"
            ).split()
        ),
        ("events", _Event * 32),
    ]


@lru_cache(maxsize=None)
def _load(firmware):
    core = firmware / "components/core"
    sources = sorted((core / "src").glob("*.c"))
    if not sources:
        raise FileNotFoundError(f"No firmware source under {core}")
    with tempfile.TemporaryDirectory(prefix="lr-control-") as tmp:
        path = Path(tmp) / "control.so"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-O3",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fPIC",
                "-dynamiclib" if sys.platform == "darwin" else "-shared",
                "-I",
                core / "include",
                HERE / "control_bridge.c",
                *sources,
                "-lm",
                "-o",
                path,
            ],
            check=True,
        )
        lib = ct.CDLL(str(path))
    lib.control_new.restype = ct.c_void_p
    lib.control_free.argtypes = [ct.c_void_p]
    lib.control_free.restype = None
    lib.control_result_size.restype = ct.c_size_t
    if lib.control_result_size() != ct.sizeof(_Result):
        raise RuntimeError("C/Python result layout mismatch")
    lib.control_step.argtypes = [
        ct.c_void_p,
        ct.c_int,
        ct.c_float,
        ct.c_float,
        *([ct.c_int] * 6),
        ct.POINTER(_Result),
    ]
    lib.control_step.restype = ct.c_int
    return lib


class Controller:
    """One simulated device, starting after the cold-boot divider check."""

    def __init__(self, firmware=FIRMWARE):
        self._lib = _load(Path(firmware).resolve())
        self._state = self._lib.control_new()
        if not self._state:
            raise MemoryError("Unable to allocate control state")
        weakref.finalize(self, self._lib.control_free, self._state)
        self._ms = 0

    def step(
        self,
        dt=1,
        rt1=25.0,
        rt2=25.0,
        usb="battery",
        vbat_mv=3900,
        request="medium",
        active=True,
        audio=False,
        repeat_high=False,
    ):
        """Hold inputs fixed for dt seconds. Return step means and end state.

        usb: battery/usb100/rilim/cc_fault/pg_fault. request: low/medium/
        high/off/dark. audio: False, True (effect) or 'voice' (reply).
        Temperature inputs are post-calibration Celsius, or None on failure.
        """
        ms = round(dt * 1000)
        if (
            ms % 10
            or not 10 <= ms <= 600000
            or not math.isclose(ms, dt * 1000, abs_tol=1e-6)
        ):
            raise ValueError("dt must be 0.01 to 600 s in multiples of 10 ms")
        if audio not in (False, True, "voice"):
            raise ValueError("audio must be False, True, or 'voice'")
        mv = -1 if vbat_mv is None or not math.isfinite(vbat_mv) else round(vbat_mv)
        r = _Result()
        rc = self._lib.control_step(
            self._state,
            ms,
            math.nan if rt1 is None else rt1,
            math.nan if rt2 is None else rt2,
            _SOURCES.index(usb),
            mv if 0 <= mv <= 10000 else -1,
            _REQUESTS.index(request),
            int(bool(active)),
            2 if audio == "voice" else int(audio),
            int(bool(repeat_high)),
            ct.byref(r),
        )
        if rc:
            raise RuntimeError(f"Firmware output violated bridge invariant {rc}")
        events = {
            e.name.decode(): (self._ms + e.ms) / 1000 for e in r.events[: r.count]
        }
        self._ms += ms
        px = list(r.ma)
        ticks = ms // 10
        sleep = ("none", "standby", "off")[r.sleep]
        return dict(
            time_s=self._ms / 1000,
            rgb_ma=sum(px),
            led_ma=px,
            outer_ma=sum(px[:36]),
            middle_ma=sum(px[36:60]),
            inner_ma=sum(px[60:]),
            led_duty=r.led / ticks,
            awake_duty=r.awake / ticks,
            blank250_s=r.blank250 * 0.01,
            at250_s=r.at250 * 0.01,
            below250_s=r.below250 * 0.01,
            dark_s=(ticks - r.led) * 0.01,
            audio_duty=r.audio / ticks,
            mic_duty=r.mic / ticks,
            rilim_duty=r.rilim / ticks,
            high_duty=r.high / ticks,
            level="off" if r.sleep else _REQUESTS[r.level],
            cap_ma=r.cap,
            sleep=bool(r.sleep),
            sleep_kind=sleep,
            led_on=bool(r.lit),
            input_mode="battery"
            if usb == "battery"
            else "rilim"
            if r.en2
            else "usb100",
            audio_allowed=bool(r.allowed),
            battery_seen=bool(r.battery_seen),
            medium_s=r.medium_ms / 1000,
            medium_cool_s=r.medium_cool_ms / 1000,
            warm=bool(r.warm),
            hot=bool(r.hot),
            dim=bool(r.dim),
            overheat=bool(r.overheat),
            rilim_blocked=bool(r.blocked),
            usb_heat_lock=bool(r.usb_lock),
            low_voltage=bool(r.low),
            critical=bool(r.critical),
            sensor_fault=bool(r.fault),
            download_idle=bool(r.download_idle),
            boost_s=r.boost_ms / 1000,
            cooldown_s=r.cooldown_ms / 1000,
            rilim_cool_s=r.cool_ms / 1000,
            idle_s=r.idle_ms / 1000,
            events=list(events),
            event_at_s=events,
        )


def _check():
    # The same complete display slots as docs/power-v0.6.10/frames.csv.
    for req, duration, expected in (
        ("low", 180, 95.902107),
        ("medium", 180, 245.849929),
        ("high", 60, 496.995733),
    ):
        c = Controller()
        c.step(0.3 if req == "high" else 0.02, request=req)
        r = c.step(duration, request=req)
        assert abs(r["rgb_ma"] - expected) < 0.001, r["rgb_ma"]
        assert (
            abs(sum(r[k] for k in ("outer_ma", "middle_ma", "inner_ma")) - r["rgb_ma"])
            < 1e-8
        )
        print(req, round(r["rgb_ma"], 6), "mA")
    assert r["event_at_s"]["boost_ended"] == 60.3 and r["cooldown_s"] == 60
    assert c.step(61, request="high")["level"] == "medium"
    assert c.step(1, request="high", repeat_high=True)["level"] == "high"
    assert c.step(0.5, rt2=39.5, request="high")["level"] == "medium"
    assert "high_denied" in Controller().step(rt1=39, request="high")["events"]

    c = Controller()
    assert c.step(usb="rilim")["event_at_s"]["rilim_on"] == 0.21
    r = c.step(usb="rilim", rt2=42, audio=True)
    assert r["rilim_blocked"] and not r["audio_allowed"] and r["cap_ma"] == 0
    assert c.step(60, usb="rilim", rt2=37)["rilim_blocked"]
    assert c.step(0.29, usb="rilim", rt2=37)["input_mode"] == "usb100"
    assert c.step(0.01, usb="rilim", rt2=37)["usb_heat_lock"]
    for _ in range(6):
        r = c.step(600, usb="rilim", rt2=37)
        assert r["usb_heat_lock"] and r["cap_ma"] == 0 and r["rilim_duty"] == 0
    # With no confirmed battery, 300 s of dark service put the MCU to sleep.
    assert r["sleep_kind"] == "off"
    c = Controller()
    c.step(usb="rilim")
    c.step(usb="rilim", rt2=42)
    assert c.step(65, usb="rilim", rt2=37)["usb_heat_lock"]
    assert c.step(0.5, usb="battery")["usb_heat_lock"]
    assert c.step(0.1, usb="pg_fault")["usb_heat_lock"]
    assert c.step(1, usb="rilim")["input_mode"] == "usb100"
    assert not c.step(0.61, usb="battery")["rilim_blocked"]
    assert c.step(0.2, usb="rilim")["input_mode"] == "usb100"
    assert c.step(0.01, usb="rilim")["input_mode"] == "rilim"
    c = Controller()
    c.step(usb="battery")
    assert c.step(usb="rilim", rt1=40)["cap_ma"] == 15
    assert c.step(65, usb="rilim", rt1=30)["cap_ma"] == 15
    assert not c.step(1, usb="battery")["usb_heat_lock"]
    assert c.step(1, usb="rilim")["input_mode"] == "rilim"
    c = Controller()
    c.step(usb="rilim")
    # One-second debounce plus any fraction of the 20 ms display period.
    assert not c.step(1.02, usb="rilim", request="dark")["led_on"]
    r = c.step(usb="rilim", request="dark")
    assert r["rgb_ma"] == 0 and r["rilim_duty"] == 1
    assert c.step(2, usb="rilim", request="off")["input_mode"] == "usb100"

    c = Controller()
    assert c.step(rt2=39.5)["cap_ma"] == 250
    assert c.step(rt2=40)["cap_ma"] == 100
    assert c.step(rt2=40.5)["cap_ma"] == 30
    assert c.step(rt2=41)["cap_ma"] == 0
    assert c.step(rt2=45)["sleep_kind"] == "off"
    c = Controller()
    c.step(600)
    a = c.step(299.99)
    assert a["level"] == "medium" and a["medium_s"] == 0.01
    a = c.step(0.01)
    assert a["level"] == "low" and a["event_at_s"]["medium_timeout"] == 900
    assert c.step(180)["rgb_ma"] < 100
    c = Controller()
    assert c.step(vbat_mv=3649)["cap_ma"] == 100
    assert c.step(5, vbat_mv=3750)["low_voltage"]
    assert not c.step(5, vbat_mv=3751)["low_voltage"]
    assert c.step(2, vbat_mv=3549)["sleep_kind"] == "off"
    c = Controller()
    assert c.step(audio=True)["audio_allowed"]
    assert c.step(usb="usb100", audio=True)["cap_ma"] == 30
    assert c.step(usb="cc_fault")["cap_ma"] == 0
    assert c.step(usb="pg_fault")["cap_ma"] == 0
    assert c.step(rt1=None)["sensor_fault"]
    assert c.step(0.5)["sensor_fault"]
    assert c.step(0.1)["cap_ma"] == 500
    c = Controller()
    assert c.step(usb="rilim", audio="voice")["rgb_ma"] < 30
    assert c.step(2, usb="rilim", request="off", audio="voice")["sleep"]
    assert c.step(usb="rilim")["awake_duty"] == 0
    r = Controller().step(usb="rilim", request="off")
    assert r["input_mode"] == "usb100" and not r["awake_duty"]
    assert Controller().step(301, active=False)["sleep_kind"] == "standby"
    assert Controller().step(301, usb="usb100", active=False)["download_idle"]
    c = Controller()
    c.step(usb="rilim")
    assert c.step(301, usb="rilim", rt1=45)["sleep_kind"] == "off"

    # Integrating the same piecewise constant input with any supported outer
    # time step must not shift thermal decisions or change energy.
    def replay(dt):
        c = Controller()
        charge, stamps = 0.0, []
        for seconds, temp in ((2, 25), (2, 40), (2, 41), (2, 40.5), (62, 37)):
            for _ in range(int(seconds / dt)):
                r = c.step(dt, rt2=temp, usb="rilim", audio=True)
                charge += r["rgb_ma"] * dt
                stamps.extend(r["event_at_s"].items())
        return round(charge, 6), stamps

    assert replay(0.5) == replay(1) == replay(2)
    for probe in ("rt1", "rt2"):
        c = Controller()
        a = c.step(179.99, **{probe: 40.6})
        assert a["cap_ma"] == 30 and a["level"] == "low"
        a = c.step(0.01, **{probe: 40.6})
        assert "dim_timeout" in a["events"] and a["cap_ma"] == 0, a
        assert c.step(1, **{probe: 40.0})["rgb_ma"] == 0
    assert Controller().step(rt2=45)["awake_duty"] == 0
    assert Controller().step(rt1=45)["event_at_s"]["off"] == 0
    c = Controller()
    c.step(300, request="medium")
    c.step(300, request="medium", usb="rilim")
    a = c.step(300, request="medium")
    assert a["event_at_s"]["medium_timeout"] == 900
    assert c.step(60.1)["level"] == "low"
    print("control checks passed")


if __name__ == "__main__":
    _check()
