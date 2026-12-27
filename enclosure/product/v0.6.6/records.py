"""Emit UTF-8 CSV versions of the purchase list and blank first article log."""

from pathlib import Path
from decimal import Decimal
import json, csv, math

ROOT = Path(__file__).resolve().parent


def save(file, header, rows):
    with file.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for row in rows:
            assert len(row) == len(header)
            w.writerow(row)


def purchase():
    here = ROOT / "procurement"
    cat = json.loads((here / "catalog.json").read_text())
    byid = {s["id"]: s for s in cat["sources"]}
    rows = []
    for key, name, spec, unit, q, extra, yield_, moq, price, status, advice in cat[
        "items"
    ]:
        n = q * cat["units"]
        count = max(moq, math.ceil((n + extra) / yield_))
        seller = byid[key]
        rows.append(
            [
                key,
                name,
                spec,
                q,
                n,
                extra,
                yield_,
                moq,
                count,
                unit,
                f"{price:.2f}",
                f"{Decimal(str(price)) * count:.2f}",
                status,
                seller["shop"],
                seller["link"],
                advice,
                cat["date"],
            ]
        )
    assert sum(Decimal(r[11]) for r in rows) == Decimal("45.18")
    save(
        here / "purchase.csv",
        [
            "编号",
            "品名",
            "规格 mm",
            "每套件数",
            "五套净用件数",
            "另备件数",
            "每采购单位出件数",
            "起订单位数",
            "建议采购量",
            "单位",
            "参考单价元",
            "参考小计元",
            "状态",
            "商家",
            "公开商品",
            "核验项",
            "资料日期",
        ],
        rows,
    )


def log():
    rows = []

    def add(id_, item, aim, units="mm", period="初装"):
        rows.append([id_, period, item, units, aim] + [""] * 8)

    add("A01", "来料与耗材批次", "记录五金和胶件批号、打印材料、干燥及方向", "批号")
    add(
        "A02",
        "喷嘴、首层、层厚与缺线",
        "喷嘴 0.4，首层底座 0.24、其他 0.20，后续 0.10。检查薄壁、桥接及毛刺",
    )
    add(
        "A03",
        "螺母试片对边",
        "试 4.20 / 4.30 / 4.40，正式窝 4.30，通过止转、取出与对正",
    )
    add("A04", "托具凸台和孔径", "高 2.10±0.10，六角 3.90，通孔 3.00，四孔同时自然落座")
    add("A05", "试扣及起盖片", "三点均可使用，不发白、开裂或顶板", "观察")
    add(
        "A06",
        "板、探头、引线和电池样块",
        "先用最大包络惰性样块，核绝缘、焊点及余量，避免挤压",
        "观察",
    )
    for i, deg in enumerate((50, 230, 130, 310), 1):
        for n, (item, aim) in enumerate(
            [
                ("螺钉头下长", "12，11.65–12.35 为自设筛选窗"),
                (
                    "头径 / 头高 / 内六角",
                    "3.50–3.80 / 1.50–1.80 / 1.25–1.37，核承力平面",
                ),
                ("螺母对边 / 厚", "4.00 / 1.60，牙距 0.40"),
                ("托面净高 / 窝深", "10.40 / 4.10"),
                ("PCB / 绝缘垫 / 小耳厚", "1.60 / 0.50 / 0.80"),
                (
                    "穿出 / 扣除内凹后膜距",
                    "穿出宜 ≥0.40，0.20–0.40 复查全牙，净膜距 ≥0.25",
                ),
                (
                    "耳孔径 / 凸肩径 / 偏心与贴合",
                    "耳孔径 > 凸肩径 + 2×偏心，头底贴平，绝缘完好，核见证线、压痕及板弯",
                ),
            ],
            1,
        ):
            add(f"S{i}.{n}", f"螺钉 {i} · {deg}° {item}", aim)
    for i, angle in enumerate((19.93, 109.93, 199.93, 289.93)):
        for n, (item, target, unit) in enumerate(
            [
                (
                    "平座高度及所选下架",
                    "从下架底面量，标准 2.50，备选 2.30 至 2.70",
                    "mm",
                ),
                ("干装净空 / 含胶自由厚", "名义 0.84 / 1.00，居中无翘边", "mm"),
                ("实际压缩率", "10–25，含单面胶", "%"),
                ("实际闭合位置反力", "正值且 ≤14.1，热后复核", "mN"),
            ],
            1,
        ):
            add(f"P{i + 1}.{n}", f"垫位 {'ABCD'[i]} · {angle}° {item}", target, unit)
    add(
        "B01",
        "导音管净长和反力",
        "按实际净高，参考 5.84，≤20 mN，贴合不漏声",
        "mm / mN",
    )
    add("B02", "按键自由间隙及到底行程", "常开无预压、回弹，模型行程 0.25，实物核定")
    add("B03", "USB-C / NTC / 线束", "拔插顺畅，J6、J7 探头和线束无干涉", "观察")
    for k, stage in enumerate(
        ("初装", "拆装 10 次", "拆装 30 次", "静置 24 小时", "正常工作温热", "冷却后")
    ):
        for n, (item, target, unit) in enumerate(
            [
                (
                    "扣臂、合缝、封贴与见证线",
                    "全周闭合，无白痕、裂纹、螺钉转动或翘起",
                    "观察",
                ),
                ("轻摇、按键及声道", "无松动异响，按键常开，录音无堵塞、漏声", "观察"),
                (
                    "同曝光 LED 测试",
                    "三圈逐圈白光与单点，对照四孔、四垫、250° 声管及 270° USB-C",
                    "照片编号",
                ),
                (
                    "热与电池",
                    "记录环境、U2、壳面、软包温度与压痕。未完成电气放行时留空",
                    "°C / 观察",
                ),
            ],
            1,
        ):
            add(f"R{k}.{n}", item, target, unit, stage)
    save(
        ROOT / "trial.csv",
        [
            "记录项",
            "阶段",
            "对象",
            "单位",
            "参考与判定",
            "样机01",
            "样机02",
            "样机03",
            "样机04",
            "样机05",
            "结论或处置",
            "日期",
            "检验人",
        ],
        rows,
    )


if __name__ == "__main__":
    purchase()
    log()
