"""Electrothermal driver. Positive Ibat means charging. Power in W.

Input power does not all become heat. Vbat is at BAT relative to board ground.
Cell/PCM, Q1, charger power path and LED feed losses are disjoint.
"""

import math
from bisect import bisect_right
import numpy as np
from control import Controller


def table(t, x, y):
    i = min(max(0, bisect_right(x, t) - 1), len(x) - 2)
    return y[i] + (y[i + 1] - y[i]) * min(1.0, max(0.0, (t - x[i]) / (x[i + 1] - x[i])))


def rt2_A(temp):
    # 3.3 V / (R43+R28+NTC). Proxy 25/85 beta for parasitic current only.
    return 3.3 / (28000 + 100000 * math.exp(4267 * (1 / (273.15 + temp) - 1 / 298.15)))


class Driver:
    def __init__(self, mesh, soc):
        self.mesh = mesh
        self.p = mesh.p["pack"]
        self.d = mesh.p["drive"]
        self.policy = Controller()
        self.soc = soc
        if not 0 <= soc <= 100:
            raise ValueError("SoC must be 0–100%")
        self.full = soc >= 100.0
        self.sense_v = self.emf()
        self.ce = self.ts = "init"
        self.usb_time = 0.0
        self.elapsed = 0.0
        self.events = []
        self.last = None
        self.phase = None
        self.last_charge = None
        self.gates = None

    def emf(self):
        return table(self.soc, self.p["ocv_SoC_pct"], self.p["ocv_V"])

    def window(self, tce, tts):
        d = self.d

        def permit(old, t, low, loreset, high, hireset):
            if t >= high or (old == "hot" and t > hireset):
                return "hot"
            if t <= low or (old == "cold" and t < loreset):
                return "cold"
            return "ok"

        self.ce = permit(
            self.ce, tce, d["ce_lo"], d["ce_lo_resume"], d["ce_hi"], d["ce_hi_resume"]
        )
        self.ts = permit(
            self.ts,
            tts,
            d["ts_lo"],
            d["ts_lo"] + d["ts_hyst"],
            d["ts_hi"],
            d["ts_hi"] - d["ts_hyst"],
        )
        return self.ce == "ok" and self.ts == "ok"

    def step(self, T, ambient, dt, phase):
        # Average *outputs*, not current limits. Never transfer an unused
        # RILIM current budget to a USB100 interval. The state machine itself
        # runs on 10 ms ticks. Resolve all USB state transitions at that cadence.
        if phase["usb"] == "battery" or dt <= 0.010001:
            return self._substep(T, ambient, dt, phase)
        ticks = left = round(dt * 100)
        total = None
        # Substep durations are already expressed in seconds. Integrate every
        # 10 ms slot, while power and current remain time-weighted means.
        duration = {
            k: 0.0
            for k in ("blank250_s", "at250_s", "below250_s", "dark_s", "charging_s")
        }
        while left:
            span = 1
            P, row = self._substep(T, ambient, span / 100, phase)
            left -= span
            for key in duration:
                duration[key] += row[key]
            share = span / ticks
            if total is None:
                total = P * share
                mean = {
                    k: share * v
                    for k, v in row.items()
                    if k.endswith(("_W", "_mA", "_V"))
                    or k in ("awake", "high", "audio", "rilim")
                }
                mean.pop("cap_mA")
            else:
                total += P * share
                for k in mean:
                    mean[k] += row[k] * share
        row.update(mean)
        row.update({k: round(v, 6) for k, v in duration.items()})
        return total, row

    def _substep(self, T, ambient, dt, phase):
        mesh = self.mesh
        b = self.p
        d = self.d
        rt, rt2, ts, ce = [float(T[i]) + ambient for i in mesh.control]
        core = float(mesh.cweights @ T[mesh.cells]) + ambient
        cmd = {
            k: phase[k]
            for k in ("usb", "request", "active", "audio", "repeat_high")
            if k in phase
        }
        plugged = cmd["usb"] != "battery"
        if cmd.get("audio") and not mesh.speaker:
            raise ValueError("Audio heat requires speaker housing")
        if self.phase != cmd and self.phase is not None:
            self.events.append((self.elapsed, "phase"))
        self.phase = cmd
        ctl = self.policy.step(
            dt,
            rt + d["rt1_offset_K"],
            rt2 + d["rt2_offset_K"],
            vbat_mv=self.sense_v * 1000 + d["vbat_offset_mV"],
            **cmd,
        )
        self.events.extend((v, k) for k, v in ctl["event_at_s"].items())
        window = self.window(ce, ts)
        if plugged and self.gates != (self.ce, self.ts):
            for i, (name, now) in enumerate((("ce", self.ce), ("ts", self.ts))):
                if self.gates is None or self.gates[i] != now:
                    self.events.append((self.elapsed, "gate_" + name + "_" + now))
        self.gates = (self.ce, self.ts) if plugged else None
        # Startup delay proxy for U14 + Q5. Later rising-edge RC delays are
        # sub-step. A subsequent inhibited state never forces OUT off.
        ready = max(0.0, min(1.0, (self.usb_time + dt - 0.315) / dt))
        self.usb_time = self.usb_time + dt if plugged else 0.0
        E = self.emf()
        if self.full and E <= d["cv_V"] - 0.10:
            self.full = False
        rr = b["cell_DC_ohm"] + b["pcm_and_leads_ohm"] + d["q1_R"]
        awake = ctl["awake_duty"]
        logic = d["logic_each_mA"] * 0.001 * ctl["led_duty"]
        rgb = np.asarray(ctl["led_ma"]) * 0.001
        led = rgb.sum() + 76 * logic
        mcu = (
            awake * d["system_mA"] + (1.0 - awake) * d["standby_mA"]
        ) * 0.001 + rt2_A(rt2)
        speaker = d["amp_audio_W"] * ctl["audio_duty"]
        amp = speaker / d["amp_efficiency"]
        rilim = ctl["rilim_duty"]
        ilim = (
            (d["usb100_A"] * (1.0 - rilim) + d["rilim_A"] * rilim) if plugged else 0.0
        )
        vin = d["usb_V"] if plugged else 0.0
        charge = 0.0
        initial = "unplugged"
        if plugged:
            initial = (
                "ce_" + self.ce
                if self.ce != "ok"
                else "ts_" + self.ts
                if self.ts != "ok"
                else "full"
                if self.full
                else "cc"
            )
            if window and not self.full:
                cv = max(0.0, (d["cv_V"] - E) / rr)
                if E < d["precharge_V"]:
                    initial = "pre"
                    charge = d["precharge_A"]
                else:
                    charge = min(d["cc_A"], cv)
                    if charge < d["cc_A"]:
                        initial = "cv"
                charge = min(charge, (100.0 - self.soc) * 36.0 * b["capacity_Ah"] / dt)
        # U2 first supplies system current, limits charging, then supplements
        # the load from BAT. Small-signal LED and LDO loads use their step
        # mean currents. The optional amplifier uses constant power.
        rail = d["out_V"] if plugged else E
        for it in range(8 if amp else 1):
            load = led + mcu + amp / rail
            ib = min(charge, ilim - load)
            mode = initial
            if plugged and ib < charge - 1e-10:
                mode = "supplement" if ib < 0 else "input_limit" if charge else initial
            if ib > 0 and ready < 1:
                ib *= ready
                mode = "start"
            if (
                mode == "cv"
                and ib <= d["termination_A"] * (0.33 + 0.67 * rilim)
                and ready == 1
            ):
                ib = 0.0
                self.full = True
                mode = "full"
            vb = E + ib * rr
            rail = (
                vb + ib * d["u2_R"]
                if ib < 0
                else d["out_V"] - (0.1 if mode == "input_limit" else 0.0)
            )
        iusb = load + ib if plugged else 0.0
        rail33 = min(3.3, rail)
        u2 = vin * iusb - rail * load - vb * ib
        if u2 < -1e-8 or min(rail, rail - led * d["led_R"]) <= 0:
            raise ValueError(("Invalid assumed input headroom", u2, rail, ib))
        self.soc = min(100.0, self.soc + ib * dt / (36 * b["capacity_Ah"]))
        if self.soc < 0:
            raise ValueError("Battery exhausted, shorten run or model pack cutout.")
        self.sense_v = vb
        rev = ib * (core + 273.15) * b["dUdT_mV_K"] * 0.001
        irr = ib * ib * b["cell_DC_ohm"]
        vled = rail - led * d["led_R"]
        photons = rgb * vled
        escaped = photons.sum() * d["external_light"]
        absorbed = photons * d["absorbed_front"]
        heat_led = (
            photons * (1 - d["external_light"] - d["absorbed_front"]) + vled * logic
        )
        acoustic = speaker * d["radiated_sound"]
        # All device/circuit sources are attached exactly once.
        P = np.zeros(len(mesh.keys))
        P[mesh.diodes] = heat_led
        P[mesh.photons] = absorbed
        power = dict(
            U2=u2,
            U6=rail33 * mcu,
            U4=(rail - rail33) * mcu,
            U15=amp - speaker,
            Q1=d["q1_R"] * ib * ib,
            Q2=led**2 * d["led_R"] * 0.8,
            R15=led**2 * d["led_R"] * 0.2,
            pcm=b["pcm_and_leads_ohm"] * ib * ib,
            cell=irr + rev,
        )
        if mesh.speaker:
            power["speaker"] = speaker - acoustic
        for k, v in power.items():
            P[mesh.indices[k]] = v
        chem = ib * E - rev
        balance = iusb * vin - chem - escaped - acoustic - P.sum()
        if abs(balance) > 1e-7 or iusb > ilim + 1e-9 or iusb < 0:
            raise ArithmeticError(("unbalanced power", balance, iusb, ilim))
        if self.last_charge != mode and plugged:
            self.events.append((self.elapsed, "charge_" + mode))
        self.last_charge = mode
        self.elapsed = round(self.elapsed + dt, 4)
        row = dict(
            soc_pct=self.soc,
            vbat_V=vb,
            vsys_V=rail,
            usb_mA=iusb * 1000,
            ibat_mA=ib * 1000,
            rgb_mA=ctl["rgb_ma"],
            cap_mA=ctl["cap_ma"],
            high=ctl["high_duty"],
            awake=awake,
            audio=ctl["audio_duty"],
            rilim=rilim,
            input_mode=ctl["input_mode"],
            level=ctl["level"],
            charge=mode,
            ce_gate=self.ce if plugged else "n/a",
            ts_gate=self.ts if plugged else "n/a",
            blank250_s=ctl["blank250_s"],
            at250_s=ctl["at250_s"],
            below250_s=ctl["below250_s"],
            dark_s=ctl["dark_s"],
            charging_s=dt if ib > 0 else 0.0,
            medium_s=ctl["medium_s"],
            medium_cool_s=ctl["medium_cool_s"],
            warm=int(ctl["warm"]),
            hot=int(ctl["hot"]),
            dim=int(ctl["dim"]),
            rilim_blocked=int(ctl["rilim_blocked"]),
            usb_heat_lock=int(ctl["usb_heat_lock"]),
            battery_seen=int(ctl["battery_seen"]),
            overheat=int(ctl["overheat"]),
            sleep=ctl["sleep_kind"],
            usb_W=iusb * vin,
            chemical_W=chem,
            escape_W=escaped + acoustic,
            heat_W=P.sum(),
            led_W=heat_led.sum(),
            absorbed_W=absorbed.sum(),
            u2_W=u2,
            system_W=rail * mcu,
            u4_W=power["U4"],
            u6_W=power["U6"],
            u15_W=power["U15"],
            speaker_W=speaker - acoustic,
            path_W=power["Q1"] + power["Q2"] + power["R15"],
            pcm_W=power["pcm"],
            irreversible_W=irr,
            reversible_W=rev,
            cell_W=irr + rev,
            power_error_W=balance,
        )
        self.last = ctl
        return P, row
