"""v0.6.10 • All cases use the released sealed SLA geometry and real C policy.
No phase forces a reduced current when the medium allowance expires.
"""

from copy import deepcopy

CASES = {}
WOOD = {"desk.wood_k": 0.10, "desk.wood_J_m3K": 740000.0}
EDGE = {"mount.bond": 0.80, "mount.rg": 0.006, "mount.extra_edge": 0.0032}
PACK = {
    "pack.k_normal": 0.40,
    "pack.k_parallel": 12.0,
    "pack.cell_cp_J_gK": 0.8,
    "pack.cell_DC_ohm": 0.12,
}
SLA = {"case.k": 0.20, "case.k_black": 0.20, "case.k_white": 0.20}


def offset(t):
    return {"drive.rt1_offset_K": t, "drive.rt2_offset_K": t}


BASE = WOOD | EDGE | PACK | SLA | {"drive.system_mA": 60.0} | offset(0.50)
THICK = BASE | {"pack.thickness_mm": 6.40, "mount.ra": 0.002, "mount.hdelta": -0.10}
THIN = BASE | {"pack.thickness_mm": 5.80, "mount.ra": 0.008, "mount.hdelta": 0.10}
UNDER = THICK | offset(-0.50)


def stage(sec=3600, request="medium", usb="battery", active=True, **kw):
    return dict(seconds=sec, request=request, usb=usb, active=active, **kw)


def case(key, title, opt=None, *, temp=25, soc=100, stages=None, **opts):
    assert key not in CASES and not (stages and opts)
    CASES[key] = dict(
        id=key,
        title=title,
        ambient=temp,
        soc=soc,
        stages=deepcopy(stages or [stage(**opts)]),
        override=dict(opt or {}),
    )


case("desk", "满电 · 普通木桌")
case("thick", "厚包 · 板温偏高 0.5°C", THICK)
case("under", "厚包 · 板温偏低 0.5°C", UNDER)
case("thin", "薄包 · 板温偏高 0.5°C", THIN)
case("t35", "35°C · 中亮", temp=35)
case("t35under", "35°C · 不利厚包", UNDER, temp=35)
case("t35low", "35°C · 低亮", temp=35, request="low")
case("t35high", "35°C · 一次高亮", temp=35, request="high")
case("high", "一次高亮", request="high")
case("repeat", "持续尝试高亮", request="high", repeat_high=True)
case("repeat_under", "不利厚包 · 反复高亮", UNDER, request="high", repeat_high=True)
case("usb", "USB-C 高电流广播 · 冷启动", usb="rilim", soc=25)
case("usb35", "35°C · USB-C 高电流广播", usb="rilim", soc=25, temp=35)
case(
    "plug",
    "亮灯 10 分钟后插入 USB",
    soc=60,
    stages=[stage(600), stage(1200, usb="rilim"), stage(1800)],
)
case("long", "持续活动两小时", sec=7200)
case("low", "持续低亮", request="low")
case("idle", "静置 30 分钟", active=False, sec=1800)
case("cell64", "仅电池增厚至 6.4 mm", {"pack.thickness_mm": 6.4})
case("soft", "低导热木桌", WOOD)
case("desk75", "初始电量 75%", soc=75)
case("t30", "30°C · 中亮", temp=30)
case("t40", "40°C · 高温观察", temp=40)
case("t45", "45°C · 热保护观察", temp=45, sec=1200)
case("usb100", "USB100 · 冷启动", usb="usb100", soc=25, sec=1800)
case("uv", "低电量 · 起始 12%", soc=12)
case("noedge", "四段热导失效", {"mount.extra_edge": 0.0})
case(
    "larger_gap",
    "底隙上偏 0.20 mm",
    {"desk.gap": 0.70, "desk.foot_mm": 1.2, "desk.feet_R": 0.011},
)
case(
    "smaller_gap",
    "底隙下偏 0.20 mm",
    {"desk.gap": 0.30, "desk.foot_mm": 0.8, "desk.feet_R": 0.009},
)
case("debond", "有效贴胶面积降至一半", {"mount.bond": 0.50, "mount.rg": 0.012})
case("air", "底面水平架空", {"desk.enabled": False})
case("standing", "垂直放置", {"case.pose": "standing", "desk.enabled": False})
case(
    "dark",
    "低出光率和系统功耗上偏",
    UNDER | {"drive.external_light": 0.05, "drive.system_mA": 70.0},
)
case(
    "t35stack",
    "35°C · 功耗上偏和厚包",
    UNDER | {"drive.external_light": 0.05, "drive.system_mA": 70.0},
    temp=35,
)
case("bias1", "偏低 1°C · 厚包", THICK | offset(-1.0))
case(
    "prewarm",
    "低亮 90 秒后尝试重选中亮",
    UNDER,
    stages=[
        stage(900),
        stage(90, request="low"),
        stage(900),
        stage(90, request="low"),
        stage(1620),
    ],
)
case("usb_under", "不利厚包 · USB 充电", UNDER, soc=25, usb="rilim")
case("usb_hot", "接近充电高温窗口", UNDER, soc=25, usb="rilim", temp=35)
case("continuous", "不利厚包 · 两小时", UNDER, sec=7200)
case(
    "hot_restart",
    "35°C · 低亮 90 秒后尝试重选中亮",
    UNDER,
    temp=35,
    stages=[
        stage(900),
        stage(90, request="low"),
        stage(900),
        stage(90, request="low"),
        stage(1620),
    ],
)

case("hot_low", "35°C · 厚包持续低亮", UNDER, temp=35, request="low")
case("boost35", "35°C · 厚包反复高亮", UNDER, temp=35, request="high", repeat_high=True)
case("hotbias", "35°C · 厚包低估 1°C", THICK | offset(-1.0), temp=35)
case("nearfull", "USB-C · 接近满电", usb="rilim", soc=97)
case(
    "dark35",
    "35°C · 系统功耗高且初始低亮",
    UNDER | {"drive.system_mA": 70.0},
    temp=35,
    request="low",
)
case("t32", "32°C · 夏季桌面", temp=32)
case("t28", "28°C · 室内", temp=28)
case("uv25", "25% 电量 · 电池供电", soc=25)
case("t15", "15°C · 室内", temp=15)
case(
    "occluded",
    "25°C · 桌面隔热、上表面部分遮挡",
    UNDER
    | {"desk.enabled": False, "case.rear_exposure": 0.1, "case.front_exposure": 0.6},
)

# Stress envelopes, not production guarantees. Offset is an assumed
# indication minus physical temperature, kept constant over each run.
LATE = THICK | {"drive.rt1_offset_K": -1.6, "drive.rt2_offset_K": -2.5}
case("uncal", "厚包 · 探头明显低读", LATE)
case("uncal35", "35°C · 厚包和探头低读", LATE, temp=35)
case(
    "uncal_repeat",
    "厚包 · 探头低读并反复请求高亮",
    LATE,
    request="high",
    repeat_high=True,
)
case("late35low", "35°C · 厚包低读且始终请求低亮", LATE, temp=35, request="low")
case("uncal_usb", "35°C · USB 和探头低读", LATE, temp=35, soc=25, usb="rilim")
case(
    "replug",
    "电池启动 · 两次插拔 USB",
    soc=60,
    stages=[
        stage(60),
        stage(600, usb="rilim"),
        stage(300),
        stage(600, usb="rilim"),
        stage(2040),
    ],
)
case("usb_idle", "USB-C 充电静置", soc=25, usb="rilim", active=False)
case(
    "desk_charge",
    "35°C · 亮灯后插入 USB",
    UNDER,
    soc=60,
    temp=35,
    stages=[stage(60), stage(900, usb="rilim"), stage(2640)],
)
case(
    "t35repeat",
    "35°C · 反复请求高亮且探头低读",
    LATE,
    temp=35,
    request="high",
    repeat_high=True,
)
case(
    "usb_recovery",
    "USB-C 过热后拔出并重插",
    soc=65,
    stages=[stage(180, usb="rilim"), stage(300), stage(720, usb="rilim"), stage(600)],
)
case(
    "desk_duty",
    "中亮退档后两次尝试重选",
    stages=[
        stage(900),
        stage(90, request="low"),
        stage(900),
        stage(90, request="low"),
        stage(1620),
    ],
)
# The same grid and thermal time step are used for every reported scenario.
# Regressions below change only the specified grid or thermal step.
DETAIL = (
    "desk",
    "high",
    "repeat_under",
    "under",
    "thin",
    "t35",
    "t35under",
    "usb",
    "usb35",
    "plug",
    "t40",
    "low",
    "uncal35",
    "t35repeat",
    "desk_charge",
    "occluded",
)
REGRESSION = {}
for k in ("desk", "under", "t35under", "repeat_under", "uncal35", "late35low"):
    for scale, grid, dt in (
        ("fine", 112, 1),
        ("coarse", 70, 1),
        ("half", 84, 0.5),
        ("double", 84, 2),
    ):
        REGRESSION[k + "_" + scale] = (k, grid, dt)

# USB current is still integrated every 10 ms. Thermal transients near
# the charger are also checked under finer and coarser thermal steps.
for k in ("usb", "usb35", "plug"):
    for scale, dt in (("quarter", 0.25), ("double", 2)):
        REGRESSION[k + "_" + scale] = (k, 84, dt)
