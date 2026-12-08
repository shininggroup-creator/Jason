"""配置：路径、时区、评分权重、私密配置加载。

私密配置（预算等）只从 private/jpis/config.json 读取，文件不存在时预算为 None，相关筛选跳过而不是猜测。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TZ = "Australia/Melbourne"
DEFAULT_PRIVATE_DIR = REPO_ROOT / "private" / "jpis"

# v2 权重（JPIS-PRIORITY-002）：价格 25 / 升值潜力 25 / 土地性价比 20 / 历史抗跌 15 / 流动性 10 / 租金持有 5
WEIGHTS = {"price_value": 25, "growth_potential": 25, "land_value": 20, "history_resilience": 15,
           "liquidity": 10, "yield_cost": 5}


@dataclass
class Config:
    private_dir: Path = DEFAULT_PRIVATE_DIR
    budget_price: float | None = None        # 纯房价预算
    budget_all_in: float | None = None       # 含印花税及费用的总预算
    budget_mode: str | None = None           # "price" | "all_in" | "either"（两种都行，看性价比）；None = 未确认
    purpose: str | None = None               # "owner"（自住）| "invest"；None = 未确认
    lvr: float | None = None                 # 贷款比例，如 0.8；None = 未确认
    rate_pct: float = 7.0                    # 自住浮动利率假设：现金利率约 4.85% + 约 2.15 个百分点，以银行报价为准
    stretch_pct: float = 5.0                 # 略高于预算但可能议价的上浮比例
    stale_days: int = 60                     # 长期未成交阈值
    price_drop_alert_pct: float = 3.0
    weights: dict = field(default_factory=lambda: dict(WEIGHTS))

    @property
    def db_path(self) -> Path:
        return self.private_dir / "jpis.sqlite"

    @property
    def reports_dir(self) -> Path:
        return self.private_dir / "reports"


def load(private_dir: str | Path | None = None) -> Config:
    pd = Path(private_dir or os.environ.get("JPIS_PRIVATE_DIR") or DEFAULT_PRIVATE_DIR)
    cfg = Config(private_dir=pd)
    f = pd / "config.json"
    if f.exists():
        data = json.loads(f.read_text(encoding="utf-8"))
        for k, v in data.items():
            if hasattr(cfg, k) and k != "private_dir":
                setattr(cfg, k, v)
    return cfg
