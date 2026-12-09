"""分辖区官方规则与数据源登记。Gold Coast、Redland 与州一级分开存放，代码按房源的 lga 取规则，不混用。

每条规则：{"id", "topic", "rule", "source", "confidence": "confirmed"|"partial"|"unknown", "checked": 日期}
confidence 只有 confirmed 才能当作已核实规则使用；partial / unknown 只能作为待查线索。
"""
from __future__ import annotations

STATE = [
    {"id": "QLD-01", "topic": "approval",
     "rule": "码头、浮桥属于规定潮汐工程（prescribed tidal works）；全部或部分位于地方政府潮汐区时由地方政府按"
             "《Coastal Protection and Management Regulation 2017》附表 3 审查规范审批；涉及州利益时 SARA 按 SDAP State Code 8 转介",
     "source": "https://www.qld.gov.au/environment/coasts-waterways/plans/development/tidal-works",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "QLD-02", "topic": "water_rights",
     "rule": "天然水道中的州有土地须取得州（DETSI）土地所有人同意；人工运河没有这道程序。取得开发批准即免费获得占用州有土地的权利，"
             "但批准不等于拥有土地",
     "source": "https://www.detsi.qld.gov.au/policies?a=272936:policy_registry/gl-cd-complying-with-ptw-code.pdf",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "QLD-03", "topic": "approval",
     "rule": "2005-11-18 前的潮汐工程批准由 DETSI 保管，可在 Queensland Globe 历史图层查或付费查档；之后的批准查地方政府",
     "source": "https://www.qld.gov.au/environment/coasts-waterways/plans/development/tidal-works/approvals-search",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "QLD-04", "topic": "flood",
     "rule": "地块级洪水数据须向地方政府取得（FloodCheck 只是区域尺度）；东南昆州风暴潮淹没默认值为 HAT 以上 1.5 m，州海岸灾害图可按地块号免费索取",
     "source": "https://www.qld.gov.au/environment/coasts-waterways/plans/hazards/about",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "QLD-05", "topic": "boundary",
     "rule": "地籍数据（DCDB）为开放数据，CC BY 4.0；可用 Queensland Globe 查询",
     "source": "https://www.business.qld.gov.au/running-business/support-services/mapping-data-imagery/data/digital-cadastral/access",
     "confidence": "confirmed", "checked": "2026-12-09"},
]

GOLD_COAST = [
    {"id": "GC-01", "topic": "approval",
     "rule": "潮汐工程开工前须取得营运工程开发批准，附 RPEQ 图纸、完工 RPEQ 认证；二手浮桥同样须申请；12 个月内更换超过 20% 须重新批准；"
             "2005-11 后的批准在 Development.i 查",
     "source": "https://www.goldcoast.qld.gov.au/Planning-building/Development-applications/DA-types/Operational-works/Coastal-development-works",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "GC-02", "topic": "navigation",
     "rule": "能否建浮桥取决于地块是否有足够的水域分配范围；浮桥不得超出 quay line；最大船长写在批准文件或批准图纸上，具体地址须书面问 GCWA",
     "source": "https://www.goldcoast.qld.gov.au/Planning-building/Development-applications/DA-types/Operational-works/Coastal-development-works",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "GC-03", "topic": "approval",
     "rule": "GCWA 是转介机构，按《Development Assessment Code》v1.0（2025-07-09）审查：不超出 quay line、船不超出 vessel envelope、"
             "掉头圆 1.5×船长；现有不合规结构不作先例（改建或新建时可能被缩小）",
     "source": "https://gcwa.qld.gov.au/wp-content/uploads/2025/07/Development-Assessment-Code-July-2025.pdf",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "GC-04", "topic": "wall",
     "rule": "临水业主负责其地块上护岸墙的维护；市政府可依 Local Law No. 17 强制维修；改建护岸墙一般须重新审批",
     "source": "https://www.goldcoast.qld.gov.au/Planning-building/Development-applications/DA-types/Operational-works/Waterfront-revetment-walls",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "GC-05", "topic": "navigation",
     "rule": "运河和湖泊由市政府负责维护和疏浚，主航道由 GCWA 疏浚；船只吃水是否适合运河由船主自负",
     "source": "https://www.goldcoast.qld.gov.au/Environment-sustainability/Living-on-our-waterways",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "GC-06", "topic": "water_rights",
     "rule": "Hope Island Resort 界内（IRDA）、Sanctuary Cove 界内（Sanctuary Cove Resort Act 1985）工程不向市政府申请；伸到 Coomera River 的须申请。"
             "两处是否有船闸、是否非潮汐，官方未说明；水道由总业主委员会管理（仅度假区自述）",
     "source": "https://www.goldcoast.qld.gov.au/Planning-building/Development-applications/DA-types/Operational-works/Coastal-development-works",
     "confidence": "partial", "checked": "2026-12-09"},
    {"id": "GC-07", "topic": "flood",
     "rule": "City Plan 有 Flood overlay；1% AEP 洪水位图只给水位不给范围；海岸风险认知图非法定",
     "source": "https://www.goldcoast.qld.gov.au/Planning-building/Development-resources/Planning-for-flood",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "GC-08", "topic": "navigation",
     "rule": "Broadbeach Waters、Isle of Capri 等运河桥梁净空：未找到官方数据；运河专项收费：未找到",
     "source": "https://www.goldcoast.qld.gov.au/Environment-sustainability/Living-on-our-waterways",
     "confidence": "unknown", "checked": "2026-12-09"},
]

REDLAND = [
    {"id": "RC-01", "topic": "wall",
     "rule": "Raby Bay 护岸墙由市政府管理维护，业主承担 90%、市政府 10%（2018-06-25 特别预算会议），经差别普通税率分摊",
     "source": "https://www.redland.qld.gov.au/files/assets/public/v/1/rates-fees-and-infringements/documents/rating-categories_fact-sheet_raby-bay-web-ready.pdf",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "RC-02", "topic": "wall",
     "rule": "2026-27 税率：Raby Bay 自住 1d（估值≤$830k）0.00420075/最低 $2,026，1e（>$830k）0.00356098/最低 $3,487；"
             "Aquatic Paradise 1f 0.004647224/$1,625，1g 0.00307064/$2,813；普通住宅 1a 0.00278945/$1,436",
     "source": "https://www.redland.qld.gov.au/files/assets/public/v/1/about-council/documents/budget-publication-2026-2027.pdf",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "RC-03", "topic": "repair_cost",
     "rule": "2026-27 资本工程：Raby Bay 护岸墙计划（设计阶段）、墙体稳固替代方案研究、Sternlight Court 段（设计施工）；"
             "截至 2026-08-31 护岸墙储备金 $6.399m，另 $2m 应急储备",
     "source": "https://www.redland.qld.gov.au/files/assets/public/v/1/about-council/documents/strategy-planning-and-policy/council-plans-and-financial-information/annual-capital-works-program/documents/rcc_capital_works_program_2026-27.pdf",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "RC-04", "topic": "approval",
     "rule": "所有海事结构须提交规定潮汐工程营运工程申请并附 RPEQ 认证；维护合法现有结构属豁免工程",
     "source": "https://www.redland.qld.gov.au/Planning-building-and-development/What-approvals-do-I-need/Residential-projects/Outdoors/Building-a-sea-wall",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "RC-05", "topic": "navigation",
     "rule": "Raby Bay 航道维持水深及最大吃水 1.9 m；Aquatic Paradise 1.5 m；船距延长侧边界至少 1.5 m；浮桥和船不得伸入航道；浮桥设计由市政府审、MSQ 提意见",
     "source": "https://www.redland.qld.gov.au/Roads-and-marine/Marine-facilities-permits-and-licences/Vessel-navigation-and-berthingmooring-in-canal-and-lake-estates",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "RC-06", "topic": "flood",
     "rule": "Redland City Plan Flood and Storm Tide Hazard Overlay 以 2100 年 1% AEP 风暴潮为法定基准；侵蚀易发区另有覆盖图",
     "source": "https://www.redland.qld.gov.au/Planning-building-and-development/Redland-City-Plan/Storm-tide-mapping-information",
     "confidence": "confirmed", "checked": "2026-12-09"},
    {"id": "RC-07", "topic": "title_planning",
     "rule": "护岸墙 9 m 范围内的建设须规划批准和工程证书（简报无日期，现行 City Plan 条文待核）；Raby Bay 是否属社区产权计划未查到",
     "source": "https://yoursay.redland.qld.gov.au/canal-and-lake-waterways",
     "confidence": "partial", "checked": "2026-12-09"},
]

BY_LGA = {"Gold Coast": GOLD_COAST, "Redland": REDLAND}

# 数据源（只登记来源；能否自动采集、许可条款逐项标注）
SOURCES = [
    {"id": "SRC-LISTING-AGENCY", "what": "中介官网房源页", "use": "挂牌状态、价格、面积、浮桥广告文字",
     "licence": "事实字段仅私人研究；不存照片和文案", "auto": "可，限速，遵守 robots"},
    {"id": "SRC-DCDB", "what": "Queensland 地籍（DCDB）/ Queensland Globe", "use": "地块边界、是否到水面",
     "licence": "开放数据（许可待逐项核实）", "auto": "待测"},
    {"id": "SRC-GC-CITYPLAN", "what": "Gold Coast City Plan 交互地图", "use": "洪水、风暴潮、覆盖层", "licence": "待核", "auto": "否，人工"},
    {"id": "SRC-RC-CITYPLAN", "what": "Redland City Plan 地图", "use": "洪水、风暴潮、海岸灾害覆盖层", "licence": "待核", "auto": "否，人工"},
    {"id": "SRC-GC-DEVI", "what": "Gold Coast Development.i 开发申请查询（2005-11 后）", "use": "浮桥 / 护岸墙审批记录", "licence": "公开查询", "auto": "否，人工"},
    {"id": "SRC-QLD-TIDAL-HIST", "what": "Queensland Globe 历史潮汐工程图层（2005-11 前）", "use": "旧浮桥审批", "licence": "公开", "auto": "否，人工"},
    {"id": "SRC-RC-DEVI", "what": "Redland 开发申请查询（Development.i，查询方法未核实）", "use": "浮桥审批记录", "licence": "公开查询", "auto": "否，人工"},
    {"id": "SRC-MSQ-TIDE", "what": "MSQ 潮汐表（Gold Coast Seaway、Brisbane Bar 等）", "use": "潮差、低潮水深推算", "licence": "公开", "auto": "待测"},
    {"id": "SRC-GCWA", "what": "GCWA 航道与水深测量、技术指南", "use": "航道、桥梁、水深", "licence": "公开", "auto": "否，人工"},
    {"id": "SRC-RC-RATES", "what": "Redland 税率类别与运河收费", "use": "Raby Bay 护岸墙分担", "licence": "公开", "auto": "否，人工"},
]


def rules_for(lga: str) -> list:
    """取某地的规则（本地规则 + 州规则）。未登记的地方政府抛错，避免误用其他地方的规则。"""
    if lga not in BY_LGA:
        raise KeyError(f"未登记的地方政府：{lga}；不得套用其他地方的规则")
    return BY_LGA[lga] + STATE


def confirmed(lga: str, topic: str) -> list:
    return [r for r in rules_for(lga) if r["topic"] == topic and r["confidence"] == "confirmed"]
