"""JPIS-WATER-001：昆州水岸住宅（私人码头 / 浮桥）调查实验室的通用代码。

只放方法和规则，不放房源数据。房源、证据、候选结果存私人仓库 Jason-AI-Hub。
与墨尔本 JPIS 独立：不导入、不修改 `jpis/`；只复用侦察大脑 `tools.jib.recon.api` 的通用检查。

模块：
- rules       分辖区（Gold Coast / Redland / 州）的官方规则与数据源登记，不混用
- facility    私人码头三态：存在 / 合法 / 实际可用，分开判定
- checklist   每套房 12 项必查，缺失一律 unknown
- models      模型 A（常规住宅）与模型 B（水岸住宅），以及两模型比较
- recon_bridge 转成侦察大脑案件，调用 verification / gaps / ach
"""
