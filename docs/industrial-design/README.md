# Light Ring 工程资料索引

[产品首页](../../README.md) · [工业设计主页](https://vegure.github.io/light-ring/) · [交互装配](https://vegure.github.io/light-ring/v0.6.7/) · [检索整机物料](https://vegure.github.io/light-ring/#bom)

**首件先取通风版。** 外壳、光学、热仿真和宣传片为 v0.6.7，电路板和固件为 v0.6.2。沿用 Ø74 mm PCB 和 603450 电池参考包络。打印、贴片和通电测试均需进一步确认。下面按使用场景列出资料、适用条件和复核入口。

## 设计与证据

| 目的 | 资料 | 已核对的内容 | 待实物验证 |
| --- | --- | --- | --- |
| 理解装配 | [图文顺序](../../enclosure/product/v0.6.7/README.md) · [在线拆解](https://vegure.github.io/light-ring/v0.6.7/#explode) · [剖面大图](../../enclosure/product/v0.6.7/preview/sections.png) | 上下隔光环、三扣、四孔夹持及拆解路径 | 手感、板弯、楔尖、声管和异响 |
| 复核机械 | [公差](../../enclosure/product/v0.6.7/fit.md) · [静态检查](../../enclosure/product/v0.6.7/output/proof.json) · [运动检查](../../enclosure/product/v0.6.7/output/motion.json) · [弹臂计算](../../enclosure/product/v0.6.7/output/spring.json) | 名义几何、配合条件与有限元估计 | 支撑残留、树脂偏差、循环寿命、蠕变 |
| 观察光场 | [逐灯试验台](https://vegure.github.io/light-ring/v0.6.7/optics/bench.html) · [参数与数据](../../enclosure/product/v0.6.7/optics/README.md) · [光场复核包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-optics.zip) | 两代外壳同画幅，76 个光源的几何光学模拟 | 材料光学参数、逐圈亮度、声孔阴影 |
| 解释热源 | [09:25 建模影片](https://vegure.github.io/light-ring/thermal/v0.6.7/#film) · [双底座逐层热场](https://vegure.github.io/light-ring/thermal/v0.6.7/#lab) · [单独开关气流](https://vegure.github.io/light-ring/thermal/v0.6.7/#air) | Ø84 mm SLA 装配下，16 种工况 × 2 种姿态 × 2 种底座 | 树脂成品物性、接触热阻、机壳漏风和电池位置 |
| 复算温度 | [输入、峰值与误差](thermal-v0.6.7/README.md) · [模型与脚本](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-solver.zip) · [逐秒数据](https://vegure.github.io/light-ring/thermal/v0.6.7/LightRing-v0.6.7-timeseries.zip) | 64 组闭环结果和 39 组固定热源与参数对照 | 用等效热试件校准，电芯或可触面达 40 °C 即停 |
| 核对板卡 | [电路、Gerber 与贴装](electronics/README.md) · [逐位号坐标](electronics/placements.csv) · [立创料号](electronics/bom.md) | 48 种贴片、250 个贴装位，另有 3 只外接探头 | 厂审、来料、导通、阻抗、充电与温控 |

## 打样文件怎样分发

| 工序 | 应使用 | 避免混入 |
| --- | --- | --- |
| 裸板 | [Gerber](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-Gerber.zip) 和[工艺要求](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-process.txt) | 根目录历史 KiCad 输出和逐件打印模型 |
| 双面 SMT | [实装 BOM](https://vegure.github.io/light-ring/electronics/release/Main_BOM.xlsx) 和 [CPL](https://vegure.github.io/light-ring/electronics/release/Main_CPL.xlsx) | 整机备料、DNP、后焊和装配补料 |
| 制网 | [钢网](https://vegure.github.io/light-ring/electronics/release/LightRing-v0.6.2-Stencil.zip) 与拼板后定位要求 | 已缩孔的 C26/C27 再缩孔、未确认的 U9 网厚 |
| 后焊 | [3 只探头](https://vegure.github.io/light-ring/electronics/release/Manual_NTC.csv) · [RT2 安装](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/rt2.md) | J6/J7 不装旧压力片，J12 不接旧功放板 |
| 试打一套 | [首件包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-trial.zip) · [数量表](../../enclosure/product/v0.6.7/production/trial.csv) · [首件记录](https://vegure.github.io/light-ring/v0.6.7/measure.html) | 每款按表设置数量，拆盖楔共 3 件，试片不装入成品 |
| 复制五套 | [五套包](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-five.zip) · [数量表](../../enclosure/product/v0.6.7/production/five.csv) | 5 款各 5 件，不含工装和试片。若首件需调整下架或键帽，先按实测选档 |
| 尺寸复核 | [STEP](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-step.zip) · [全部 STL 选项](https://vegure.github.io/light-ring/files/LightRing-ME-v0.6.7-print.zip) | 装配态弹臂和压缩态软垫不用作打印原件。打印选项中只选定一款底座和一档下架 |
| 备料 | [电子总表](electronics/bom.csv) · [五金与软料](../../enclosure/product/v0.6.7/production/nonprinted.csv) · [打印材料与费用](../../enclosure/product/v0.6.7/production/README.md) | 两表中的 PCB 与电池参照各计一次。可选件按目标版本取舍，五套净量未含损耗 |

站点的[生产文件区](https://vegure.github.io/light-ring/#downloads)可分工序直接下载。网页中输入的首件数据只在浏览器内处理，刷新前请导出 CSV。打印报价是 2026 年 12 月 28 日国内站未税试算，不含物流或其他工序。

## 版本与复核方法

- 电子来源为 [v0.6.6 标签](https://github.com/vegure/light-ring/tree/v0.6.6)里的 [v0.6.2 生产目录](https://github.com/vegure/light-ring/tree/v0.6.6/hardware/lceda/release) 与[固件](https://github.com/vegure/light-ring/tree/v0.6.6/firmware)。网页提供的六份原始生产文件与该标签逐字节比对。请同时核对 [5 mV 充电保护边界](https://github.com/vegure/light-ring/blob/v0.6.6/hardware/lceda/assembly/charge.md)。
- 机械目录的[清单](../../enclosure/product/v0.6.7/manifest.sha256)覆盖公开文件。下载四个机械专用 ZIP 后可先对照[站点摘要](https://vegure.github.io/light-ring/files/SHA256SUMS.txt)，再按每个包内的清单核对解压内容。
- [物料汇总脚本](electronics/build_bom.py)从专用生产文件核对型号、立创编号和坐标。[交互表生成脚本](electronics/build_search.py)再将电子表与通风版打印件、五金及软料合并，计入 71 项。制造清单与交互页面均使用同一组 CSV。
- 2026 年 12 月 28 日核对了 48 个 LCSC 商品页，页面标题中的型号与贴片表逐行一致。这项检查只确认目录对应关系，库存、价格、可贴数量及软端头来料批次还需另验。
- [v0.6.7 宣传片与分镜](../../video/v0.6.7/README.md)采用同代装配和灯效。[旧版 Ø80 mm PETG 热模型](thermal/README.md)只作存档。
- 本代网页静态文件保存在 [gh-pages 分支](https://github.com/vegure/light-ring/tree/gh-pages)。旧版[宣传片及制作说明](../../video/v0.6.6/README.md)、[装配影片](../../enclosure/product/v0.6.6/film/README.md)和 [Ø80 mm 交互预览](https://vegure.github.io/light-ring/v0.6.6/)保留原链接。
