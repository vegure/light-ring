# Light Ring v0.6.10 · 沿用的三种 TDK 卷标号

2026-12-26 复核立创商城公开目录与 TDK 文档。本版[嘉立创 SMT 备料快照](sourcing.csv)更新于 2026-12-29。三个设计目录号对应的原匹配编号在 SMT 库存均为 0。网页上的编号映射只确认供应目录，不代表某一批次已验货。以下页码按 PDF 从封面开始计数。

|位号|设计目录号与原匹配编号|发布 BOM 中的卷标描述号与立创编号|判断|
|---|---|---|---|
|C6|[C1608X5R1E475K080AC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X5R1E475K080AC) / [C2167443](https://item.szlcsc.com/2259495.html)|C1608X5R1E475KT000E / [C76615](https://item.szlcsc.com/77742.html)|可按同厂同料映射。4.7 μF ±10%，X5R，25 V，0603，厚 0.80 ±0.10 mm。|
|C18、C29|[C1005X5R1V105K050BC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X5R1V105K050BC) / [C5331012](https://item.szlcsc.com/6090281.html)|C1005X5R1V105KT000E / [C694272](https://item.szlcsc.com/727371.html)|可按同厂同料映射。1 μF ±10%，X5R，35 V，0402，厚 0.50 ±0.05 mm。|
|C26、C27|[C1005X7R1H102K050BE](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X7R1H102K050BE) / [C2177000](https://item.szlcsc.com/2269066.html)|C1005X7R1H102KT000S / [C49296929](https://item.szlcsc.com/51750887.html)|卷标型号与软端头规格一致，商城附件指向普通品系列。实物须确认软端头、卷盘全码及批次后放行。1 nF ±10%，X7R，50 V，0402，厚 0.45–0.60 mm。|

## C26、C27 的证据与处置

1. [TDK 目录号与描述号规则](https://product.tdk.com/en/contact/faq/capacitors-0116.html)说明分销目录号与厂内描述号的关系。[原厂 050BE 特性表](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1005x7r1h102k050be.pdf)明确列出 `C1005X7R1H102KT***S`，特征为软端头，厚度 0.50 +0.10/−0.05 mm。[软端头产品交付规格第 4 页](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/specification/mlccspec_commercial_soft_en.pdf#page=4)将 T 解释为编带，末尾 S 表示软端头，其余三位属于可变的内部编码。
2. TDK 产品页列出的分销商 [DigiKey 5809693](https://www.digikey.com/en/products/detail/tdk/C1005X7R1H102K050BE/5809693) 在 Part Number Alias 中逐字列出 C1005X7R1H102KT000S，同时标出软端头和 0.60 mm 厚度上限。[C2177000 的附件第 13 页](https://atta.szlcsc.com/upload/public/pdf/source/20230606/B9E1D4FA5049A6C4984F2DC41D008D88.pdf#page=13)也给出 050BE 和非对称厚度公差。
3. [C49296929 的实际附件第 33 页](https://atta.szlcsc.com/upload/public/pdf/source/20250708/8C178D06A46C25E22ED2D56735A78E69.pdf#page=33)为 2025 年 5 月普通系列，列出 050BA 和厚度 0.50 ±0.05 mm。[TDK 变更通知镜像第 14 页第 545 项](https://device.report/m/4fca8f307a721a45a8876f77b287a052db6e4e2b53f03d24ab289f33954a4ac8.pdf#page=14)对应普通型 050BA 与 T000F，不能作为 050BE 和 T000S 的证据。
4. 通用附件与商品型号不一致，尚不足以推断实际库存有误。保留设计目录号。供应方能提供对应批次的原厂卷标全码和可追溯的软端头规格对应关系时，可按同料接收。不能确认时，改为调拨或采购可追溯的 050BE，避免使用普通 050BA 或 T000F。

## C6 和 C18、C29 的交叉核验

- C6 见 [TDK 2012-12-17 通知镜像第 16 页第 835 项](https://device.report/m/4fca8f307a721a45a8876f77b287a052db6e4e2b53f03d24ab289f33954a4ac8.pdf#page=16)及 [C76615 附件第 43 页](https://atta.szlcsc.com/upload/public/pdf/source/20191009/C435256_A698304126E0DD2EAD15F9D05758F127.pdf#page=43)。
- C18、C29 见 [同一通知第 13 页第 480 项](https://device.report/m/4fca8f307a721a45a8876f77b287a052db6e4e2b53f03d24ab289f33954a4ac8.pdf#page=13)及 [C694272 附件第 43 页](https://atta.szlcsc.com/upload/public/pdf/source/20191008/C432930_1569A900251E35B50161EFC1E9A1C511.pdf#page=43)。
