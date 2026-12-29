#!/usr/bin/env python3
"""Offline C replay and conditional scheduling model for Light Ring v0.6.10."""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from probes import HERE, CORE, CATEGORIES, validated_plan
from xtensa import metrics as xtensa_metrics
from memory import verify as verify_memory
from replay import MODES, replay, windows, src, number

LABELS = ("氛围灯", "音乐律动", "水平仪", "旋转光迹", "指南针", "语音采集", "等待回复", "语音播放")
VERSION = "v0.6.10"
PERIOD = 10_000
MHZ = 160
IO = {"cc_busy_us": 1600, "led_us": 2280, "reset_us": 300}
SCL = 400_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    return json.loads((HERE / name).read_text("utf-8"))


def mean(values):
    v = list(values)
    return round(sum(v) / len(v), 5)


def time_terms(r):
    # I2C 7-bit address and ACK per byte, a register read uses two addresses.
    clocks = 9 * ((3 + 12) * r["imu"] + 3 * r["trigger"] + (3 + 1 + 3 + 9) * r["mag"])
    parts = dict(cc_us=r["cc"], i2c_us=clocks * 1e6 / SCL, rmt_us=r["led"] * IO["led_us"],
                 reset_us=r["led"] * IO["reset_us"], settle_us=r["settle"])
    floor = sum(parts.values())
    return dict(**parts, floor_us=floor, budget_us=PERIOD-floor,
                cycles=int((PERIOD-floor) * MHZ), adc_reads=r["adc"])


def weighted(values, scenario):
    return sum(v * scenario["cycles"][k] for k, v in zip(CATEGORIES, values, strict=True)) / MHZ


def charge(r, mode, scenario):
    # One reservation includes conversion/calibration overhead. Only wait/play
    # invoke Wi-Fi. The worker share is the unhidden, same-core part.
    t = time_terms(r)
    algorithm = weighted(r["main"], scenario)
    full = weighted(r["worker"], scenario)
    radio = scenario["radio_us"] if mode in ("wait", "play") else 0
    worker = full * scenario["worker_share"]
    other = r["adc"] * scenario["adc_us"] + scenario["background_us"] + radio
    used = t["floor_us"] + algorithm + worker + other
    return dict(peak_us=used, slack_us=PERIOD-used, floor_us=t["floor_us"], algorithm_us=algorithm,
                worker_us=worker, worker_full_us=full, other_us=other)


def evaluate(rows, mode, scenario):
    costs = [charge(r, mode, scenario) for r in rows]
    worst = max(range(len(rows)), key=lambda i: costs[i]["peak_us"])
    lag = late = carry = 0
    for c in costs:
        carry = max(0, carry + c["peak_us"] - PERIOD)
        late += int(carry > 0)
        lag = max(lag, carry)
    return dict(id=scenario["id"], peak_tick=worst+1, ticks=len(rows),
                queue_misses=late, max_lag_us=round(lag,6),
                max_worker_us=worker_limits(rows, scenario),
                misses=sum(c["slack_us"] < 0 for c in costs),
                mean_us=mean(c["peak_us"] for c in costs),
                **{k: round(v, 6) for k, v in costs[worst].items()})


def operations(rows, base):
    main, worker = [[sum(r[k]) for r in rows] for k in ("main", "worker")]
    profile = {k: {cat: mean(r[k][i] for r in rows) for i, cat in enumerate(CATEGORIES)}
               for k in ("main", "worker")}

    def count(*names):
        return round(sum(side[k] for side in profile.values() for k in names), 5)

    total = mean(a+b for a,b in zip(main, worker))
    return dict(main_ops=mean(main), worker_ops=mean(worker), total_ops=total,
                relative=round(total/base, 5), peak_main_ops=max(main), peak_worker_ops=max(worker),
                float_ops=count("float", "double", "fdiv", "ddiv"),
                double_ops=count("double", "ddiv"),
                math_calls=count("simple", "mod", "sqrtf", "sqrt", "transcend"),
                categories=profile)


def budget_for(rows):
    times = [time_terms(r) for r in rows]

    def boundary(keys):
        return round(min(t["cycles"]/sum(sum(r[k]) for k in keys)
                         for t,r in zip(times, rows, strict=True)), 4)

    return dict(main_cycles_per_op=boundary(("main",)),
                serial_cycles_per_op=boundary(("main","worker")),
                available_cycles=min(t["cycles"] for t in times))


def summarize(mode, rows, whole, baseline, cases):
    times = [time_terms(r) for r in rows]
    peak = max(range(len(rows)), key=lambda i:(times[i]["floor_us"], rows[i]["adc"]))
    seconds = len(rows) * PERIOD / 1e6
    hz = lambda key: sum(r[key] for r in rows) / seconds
    is_voice = mode in ("record", "wait", "play")
    startup = [r for r in whole if r["settle"] and r["ms"] < rows[0]["ms"] and not is_voice]

    budget = budget_for(rows)
    return dict(id=mode, label=LABELS[MODES.index(mode)], profile="voice" if is_voice else "stock",
                ticks=len(rows), seconds=seconds, led_hz=hz("led"), bursts=sum(r["led"] for r in rows),
                mic_hz=hz("rx"), speaker_hz=hz("tx"), mag_hz=hz("mag"), imu_hz=hz("imu"),
                peak={**times[peak], "tick":peak+1}, mean_floor_us=mean(t["floor_us"] for t in times),
                startup_us=max([time_terms(r)["floor_us"] for r in startup] or [0]),
                algorithm=operations(rows, baseline), budget=budget,
                scenarios=[evaluate(rows, mode, c) for c in cases],
                increment=increment(rows, mode, cases[1]), start_ms=rows[0]["ms"],
                mean_busy_delay_us=mean(t["cc_us"]+t["reset_us"] for t in times),
                mean_io_wait_us=mean(t["i2c_us"]+t["rmt_us"] for t in times))


def ring_layout():
    fmt = (r"\.first = (\d+), \.count = (\d+), \.radius_mm = ([\d.]+)f, "
           r"\.start_deg = ([\d.]+)f, \.direction = (-?\d+)")
    defs = re.findall(fmt, (CORE / "src/ring.c").read_text("utf-8"))
    return [dict(first=int(i), count=int(n), radius_mm=float(r), angle_deg=float(a),
                 step_deg=int(d)*360/int(n)) for i,n,r,a,d in defs]


def pixels(r):
    values = bytes.fromhex(r["pixels"])
    return [list(values[i:i+3]) for i in range(0,len(values),3)]


def audio_facts(log):
    record, send = [r for r in log[5] if r["action"] > 0]
    return dict(rx_hz=32000, rx_blocks_hz=62.5, rx_bytes_s=128000, rx_block_ms=16,
                rms_warmup_ms=96, discard_ms=112, record_bytes_s=8000,
                recorded_bytes=send["recorded"], received_ms=send["recorded"]/8,
                record_start_ms=record["ms"], send_ms=send["ms"],
                playback_ms=next(r["ms"] for r in log[5] if r["state"]==4),
                replay_end_ms=log[5][-1]["ms"], playing_at_end=(log[5][-1]["state"]==4),
                record_buffer_bytes=64000, minimum_bytes=2000, hold_limit_ms=8000,
                reply_pcm_bytes_s=48000, reply_bytes_limit=960000, reply_chunk_bytes=960,
                reply_chunk_ms=20, tx_bytes_s=192000, tx_dma_ms=20, tx_block_ms=5)


def verify_parameters(memory):
    # memory.verify also authenticates the released firmware source manifest.
    verify_memory(memory)
    h = memory["hardware"]
    require(h["cpu_mhz"] == MHZ and h["cores"] == 2 and h["tick_hz"] == 1000 and
            h["main_core"] == 0 and h["wifi_core"] == 0 and not h["psram_enabled"], "CPU setup")
    require(PERIOD == number(src("main.c"), "TICK_MS") * 1000, "tick")
    require(number(src("main.c"), "MAG_PERIOD_MS") == 20 and
            number(src("main.c"), "SLOW_PERIOD_MS") == 100, "polling cadence")
    require(SCL == int(re.search(r"\.scl_speed_hz\s*=\s*(\d+)",src("i2c_bus.c"))[1]), "I2C")
    leds = src("leds.c")
    ticks = [sum(map(int, pair)) for pair in re.findall(
        r"\.duration0 = (\d+).*?\.duration1 = (\d+)", leds)]
    require(ticks == [25, 25] and number(leds, "RESET_US") == IO["reset_us"], "RMT timings")
    total = sum(ring["count"] for ring in ring_layout())
    require(total == 76 and total * 24 * ticks[0] * 1e6 / number(leds, "RESOLUTION_HZ") ==
            IO["led_us"], "LED payload timing")
    require(2 * number(src("adc.c"), "SAMPLES") * 200 == IO["cc_busy_us"] and
            "esp_rom_delay_us(200)" in src("adc.c"), "CC samples")
    require(number(src("mic.c"), "BLOCK") == 512 and
            number(src("mic.c"), "SAMPLE_RATE") == 32000, "microphone timing")
    cases = read("inputs/sensitivity.json")["scenarios"]
    require([v["id"] for v in cases] == ["gentle","loaded","stress"], "sensitivity presets")
    for row in cases:
        require(set(row["cycles"]) == set(CATEGORIES) and
                all(n > 0 for n in row["cycles"].values()) and 0 <= row["worker_share"] <= 1,
                "sensitivity coefficients")
    return cases


def increment(rows, mode, case):
    costs = [charge(r, mode, case)["peak_us"] for r in rows]
    return [{"extra_us":us, "extra_cycles":us * MHZ,
             "misses":sum(t+us > PERIOD for t in costs),
             "slack_us":round(PERIOD - max(costs) - us, 6)}
            for us in (0, 250, 500, 1000, 2000, 3000, 4000, 5000)]


def playback_offset(rows, cases):
    """Counterfactual shift of the playback worker only, holding main C inputs fixed."""
    require(all(r["tx"] == 4*r["led"] for r in rows), "unexpected audio phase")
    # A periodic steady-state window. Keep all four conversions per 20 ms chunk
    # together and charge them one tick later, wrapping the last to the first.
    shifted = [dict(r, worker=rows[i-1]["worker"], tx=rows[i-1]["tx"])
               for i, r in enumerate(rows)]
    costs = {s["id"]: [round(charge(r, "play", s)["peak_us"], 6) for r in shifted]
             for s in cases}
    return dict(phase_ms=PERIOD//1000, ticks_us=costs, budget=budget_for(shifted),
                scenarios=[evaluate(shifted, "play", s) for s in cases],
                increment=increment(shifted, "play", cases[1]))


def stress_cases(modes):
    def event(name, label, us, note, deadline=PERIOD):
        return dict(id=name, label=label, us=us, limit_us=deadline,
                    slack_us=deadline-us, note=note)

    rmt_wait = int(re.search(r"rmt_tx_wait_all_done\(channel, (\d+)\)", src("leds.c"))[1])
    return [
        event("enable", "灯链首次使能所在拍", modes[0]["startup_us"],
              "本拍含 5 个调度节拍、清零帧和目标帧，未计冷启动初始化。"),
        event("mag_enable", "指南针灯链首次使能所在拍", modes[4]["startup_us"],
              "该拍还读取磁力计状态及三轴数据。"),
        event("i2c_timeout", "一次 I²C 等待用满", IO["cc_busy_us"] +
              number(src("i2c_bus.c"), "TIMEOUT_MS") * 1000,
              "只叠加 CC 恢复与一次 IMU 超时等待，其他处理另计。"),
        event("rmt_timeout", "一次 RMT 完成等待用满", IO["cc_busy_us"] + 337.5 +
              1000 * rmt_wait + IO["reset_us"],
              "替换正常发送线时，超时将停用该通道直至重启。"),
        event("pcm_gap", "播放连续 30 ms 未续写", 30000,
              "假设此前 TX DMA 已填满且没有额外排队数据。负值表示有断音风险。", 20000),
    ]


def log_table(items, cases):
    keys = ("ms", "adc", "cal", "imu", "trigger", "mag", "rx", "tx", "rms", "led",
            "cc", "settle", "recorded")
    fields = ["mode","tick",*keys,"floor_us","available_cycles"]
    fields += [f"{side}_{key}" for side in ("main","worker") for key in CATEGORIES]
    fields += [s["id"]+"_us" for s in cases]
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(fields)
    for mode, rows, _ in items:
        for i, r in enumerate(rows, 1):
            timing = time_terms(r)
            w.writerow([mode,i,*[r[k] for k in keys],timing["floor_us"],timing["cycles"],
                        *r["main"], *r["worker"],
                        *[round(charge(r,mode,s)["peak_us"],6) for s in cases]])
    return buf.getvalue().encode("utf-8")


def evidence(log):
    sites = validated_plan()["files"]
    return dict(ticks=sum(len(rows) for rows in log.values()), windows=8, ticks_per_window=200,
                plain_and_probed_match=True,
                ast_sites=sum(len(v["sites"]) for v in sites.values()),
                source_files=sum(bool(v["sites"]) for v in sites.values()),
                instrumented_categories=list(CATEGORIES),
                workload_scope="selected dynamic C operations and calls in components/core",
                cpu_measured=False, heap_measured=False, network_measured=False)


def worker_limits(rows, scenario):
    worker = max(weighted(r["worker"], scenario) for r in rows)
    return round(worker, 6)


def validate_windows(log):
    for mode, rows, _ in windows(log):
        sums = {k: sum(r[k] for r in rows) for k in
                ("adc", "cal", "led", "trigger", "mag", "imu", "rx", "tx", "rms", "settle")}
        require(sums["adc"] == 2300 and sums["cal"] == 1840, "ADC counts")
        require(sums["imu"] == len(rows) and sums["led"] == 100 and not sums["settle"],
                "unstable LED or IMU cadence")
        require(sums["mag"] == sums["trigger"] == (100 if mode == "compass" else 0), "compass")
        require(sums["rms"] == sums["rx"] == (125 if mode in ("record", "sound") else 0),
                "microphone cadence")
        require(sums["tx"] == (400 if mode == "play" else 0), "speaker cadence")
        require(all(r["cc"] == IO["cc_busy_us"] and r["adc"] in (10,25) and
                    r["led"] in (0,1) and not r["action"] for r in rows), "unexpected tick")
        require(any(any(bytes.fromhex(r["pixels"])) for r in rows), "unlit window " + mode)


def model(log):
    memory = read("memory.json")
    cases = verify_parameters(memory)
    validate_windows(log)
    items = list(windows(log))
    baseline = mean(sum(r["main"]) for r in items[0][1])
    modes, frames = [], {}
    for name, rows, whole in items:
        modes.append(summarize(name, rows, whole, baseline, cases))
        frames[name] = [pixels(row) for row in rows[9::10]]
    report = dict(schema=1, version=VERSION, cpu_mhz=MHZ, cores=memory["hardware"]["cores"],
                  period_us=PERIOD, **IO, modes=modes, audio=audio_facts(log),
                  scenarios=cases, stress=stress_cases(modes), memory=memory,
                  offset=playback_offset(next(rows for name, rows, _ in items if name=="play"), cases),
                  xtensa=xtensa_metrics(read('inputs/xtensa.json')), evidence=evidence(log))
    leds = dict(schema=1, interval_ms=100, rings=ring_layout(), frames=frames)
    return report, leds


def as_json(x, compact=False):
    opts = {"separators":(",",":")} if compact else {"indent":2}
    return (json.dumps(x, ensure_ascii=False, allow_nan=False, **opts)+"\n").encode("utf-8")


def generate(log):
    report, leds = model(log)
    return {"model.json":as_json(report), "leds.json":as_json(leds, True),
            "ticks.csv":log_table(list(windows(log)), report["scenarios"])}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="new output directory, defaults to checking committed data")
    cli.add_argument("--check", action="store_true", help="compare the rebuild to results/")
    args = cli.parse_args()
    if args.out and args.out.exists():
        cli.error("output must be a new directory")
    outputs = generate(replay())
    if args.check or not args.out:
        for name,data in outputs.items():
            require(data == (HERE / "results" / name).read_bytes(), f"replay changed: {name}")
    if args.out:
        args.out.mkdir(parents=True)
        for name,data in outputs.items():
            (args.out / name).write_bytes(data)
    print("PASS: 2600 matched C ticks, 8 windows, 160 LED frames")


if __name__ == "__main__":
    main()
