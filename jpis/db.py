"""SQLite 数据库：15 张业务表 + 房屋档案表。

每条业务记录带来源（source_id）、采集时间（collected_at）、有效日期（valid_from）、可信度（confidence 0–1）和版本（version）。
predictions 表只追加：预测字段写入后不得修改（触发器阻止），结算只能填 actual / settled_at。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .privacy import ensure_private_path

SCHEMA_VERSION = 1
PROV = "source_id TEXT NOT NULL, collected_at TEXT NOT NULL, valid_from TEXT, confidence REAL, version INTEGER NOT NULL DEFAULT 1"

SCHEMA = f"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS source_registry(
  source_id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, url TEXT, access TEXT NOT NULL,
  terms_note TEXT, reliability TEXT, enabled INTEGER NOT NULL DEFAULT 1,
  last_success TEXT, last_failure TEXT, last_error TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS job_runs(
  run_id INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL, run_key TEXT, started_at TEXT NOT NULL,
  finished_at TEXT, status TEXT NOT NULL, records INTEGER DEFAULT 0, detail TEXT, error TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS job_runs_key ON job_runs(job, run_key) WHERE run_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS suburbs(
  suburb_id TEXT PRIMARY KEY, name TEXT NOT NULL, postcode TEXT, lga TEXT, dist_cbd_km REAL, train INTEGER,
  notes TEXT, {PROV});
CREATE TABLE IF NOT EXISTS historical_prices(
  id INTEGER PRIMARY KEY AUTOINCREMENT, region TEXT NOT NULL, dwelling_type TEXT NOT NULL,
  series_type TEXT NOT NULL CHECK(series_type IN ('median','index','repeat_sales')),
  freq TEXT NOT NULL CHECK(freq IN ('Y','Q','M')), period TEXT NOT NULL, value REAL NOT NULL, n_sales INTEGER,
  {PROV}, UNIQUE(region, dwelling_type, series_type, freq, period, source_id, version));
CREATE TABLE IF NOT EXISTS economic_indicators(
  id INTEGER PRIMARY KEY AUTOINCREMENT, indicator TEXT NOT NULL, region TEXT NOT NULL, freq TEXT NOT NULL,
  period TEXT NOT NULL, value REAL NOT NULL, unit TEXT, {PROV},
  UNIQUE(indicator, region, freq, period, source_id, version));
CREATE TABLE IF NOT EXISTS properties(
  property_id TEXT PRIMARY KEY, address TEXT NOT NULL, address_norm TEXT NOT NULL UNIQUE, suburb TEXT,
  postcode TEXT, prop_type TEXT, land_sqm REAL, building_sqm REAL, beds INTEGER, baths INTEGER, cars INTEGER,
  year_built INTEGER, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS listings(
  listing_id TEXT PRIMARY KEY, property_id TEXT NOT NULL REFERENCES properties(property_id),
  platform TEXT NOT NULL, platform_key TEXT NOT NULL, url TEXT, status TEXT NOT NULL, sale_method TEXT,
  auction_date TEXT, guide_text TEXT, guide_low REAL, guide_high REAL, agency TEXT,
  listed_date TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, missing_since TEXT, raw_json TEXT, {PROV},
  UNIQUE(platform, platform_key));
CREATE TABLE IF NOT EXISTS listing_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id TEXT NOT NULL REFERENCES listings(listing_id),
  property_id TEXT NOT NULL, observed_at TEXT NOT NULL, event TEXT NOT NULL, guide_low REAL, guide_high REAL,
  status TEXT, detail TEXT, source_id TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS lh_prop ON listing_history(property_id, observed_at);
CREATE TABLE IF NOT EXISTS sold_properties(
  id INTEGER PRIMARY KEY AUTOINCREMENT, property_id TEXT, address TEXT NOT NULL, suburb TEXT, sold_date TEXT,
  price REAL, price_withheld INTEGER DEFAULT 0, method TEXT, prop_type TEXT, land_sqm REAL, building_sqm REAL,
  beds INTEGER, baths INTEGER, cars INTEGER, lat REAL, lon REAL, {PROV},
  UNIQUE(address, sold_date, price));
CREATE TABLE IF NOT EXISTS comparable_sales(
  id INTEGER PRIMARY KEY AUTOINCREMENT, subject_property_id TEXT NOT NULL, sold_id INTEGER NOT NULL REFERENCES sold_properties(id),
  similarity REAL, adjustments_json TEXT, adjusted_price REAL, created_at TEXT NOT NULL, model_version TEXT);
CREATE TABLE IF NOT EXISTS property_geo(
  id INTEGER PRIMARY KEY AUTOINCREMENT, property_id TEXT NOT NULL, lat REAL, lon REAL, property_pfi TEXT, ezi_address TEXT,
  parcel_json TEXT, zones_json TEXT, overlays_json TEXT, bushfire_prone INTEGER, schools_json TEXT, {PROV});
CREATE TABLE IF NOT EXISTS planning_overlays(
  id INTEGER PRIMARY KEY AUTOINCREMENT, property_id TEXT NOT NULL, zone TEXT, overlay_code TEXT, description TEXT, {PROV});
CREATE TABLE IF NOT EXISTS property_risks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, property_id TEXT NOT NULL, risk_type TEXT NOT NULL,
  severity TEXT NOT NULL CHECK(severity IN ('veto','verify','info')), detail TEXT, resolved INTEGER DEFAULT 0,
  resolved_note TEXT, {PROV});
CREATE TABLE IF NOT EXISTS suburb_scores(
  id INTEGER PRIMARY KEY AUTOINCREMENT, suburb_id TEXT NOT NULL, scored_at TEXT NOT NULL, score REAL,
  low REAL, high REAL, confidence REAL, status TEXT, components_json TEXT, weights_json TEXT, model_version TEXT);
CREATE TABLE IF NOT EXISTS property_scores(
  id INTEGER PRIMARY KEY AUTOINCREMENT, property_id TEXT NOT NULL, scored_at TEXT NOT NULL, score REAL,
  low REAL, high REAL, confidence REAL, status TEXT, components_json TEXT, flags_json TEXT, model_version TEXT, rank INTEGER);
CREATE TABLE IF NOT EXISTS predictions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, made_at TEXT NOT NULL, subject TEXT NOT NULL, metric TEXT NOT NULL,
  horizon TEXT NOT NULL, predicted_low REAL, predicted_point REAL, predicted_high REAL, assumptions TEXT,
  model_version TEXT, settled_at TEXT, actual REAL);
CREATE TRIGGER IF NOT EXISTS predictions_immutable BEFORE UPDATE OF made_at, subject, metric, horizon,
  predicted_low, predicted_point, predicted_high, assumptions, model_version ON predictions
  BEGIN SELECT RAISE(ABORT, '历史预测不得修改'); END;
CREATE TRIGGER IF NOT EXISTS predictions_nodelete BEFORE DELETE ON predictions
  BEGIN SELECT RAISE(ABORT, '历史预测不得删除'); END;
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, kind TEXT NOT NULL, property_id TEXT,
  suburb_id TEXT, title TEXT NOT NULL, evidence_json TEXT NOT NULL, sources_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'new', dedupe_key TEXT NOT NULL UNIQUE);
"""

TABLES = ["suburbs", "historical_prices", "economic_indicators", "listings", "listing_history",
          "sold_properties", "comparable_sales", "planning_overlays", "property_geo", "property_risks", "suburb_scores",
          "property_scores", "predictions", "alerts", "source_registry", "job_runs"]


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        p = ensure_private_path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        path = p
    c = sqlite3.connect(str(path), timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    c.execute("INSERT OR IGNORE INTO meta VALUES('schema_version', ?)", (str(SCHEMA_VERSION),))
    c.commit()
    return c
