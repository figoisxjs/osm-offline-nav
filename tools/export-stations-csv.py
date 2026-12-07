#!/usr/bin/env python3
"""导出充电站数据为 CSV（用于 GitHub 分发）

从 Z:\\f60\\data\\stations_all.db 的 stations_merged 表导出。
输出：data/stations.csv

用法：
    python tools/export-stations-csv.py
"""
import csv
import sqlite3
import sys
from pathlib import Path

SRC = Path(r"Z:\f60\data\stations_all.db")
OUT = Path(__file__).resolve().parent.parent / "data" / "stations.csv"

FIELDS = [
    "cluster_id", "name", "address", "city",
    "lat", "lng", "ports_total", "ports_free",
    "sources", "n_sources", "geo_trusted",
]


def main():
    if not SRC.exists():
        print(f"源库不存在: {SRC}")
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT cluster_id, name, address, city, lat, lng, "
        "ports_total, ports_free, sources, n_sources, geo_trusted "
        "FROM stations_merged "
        "WHERE lat IS NOT NULL AND lng IS NOT NULL "
        "ORDER BY city, cluster_id"
    ).fetchall()
    con.close()

    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for r in rows:
            w.writerow([
                r[0],
                (r[1] or "").replace("\n", " ").replace("\r", " "),
                (r[2] or "").replace("\n", " ").replace("\r", " "),
                r[3] or "",
                f"{r[4]:.6f}",
                f"{r[5]:.6f}",
                r[6] or 0,
                r[7] or 0,
                r[8] or "",
                r[9] or 1,
                r[10] if r[10] is not None else "",
            ])

    size_mb = OUT.stat().st_size / 1024 / 1024
    print(f"导出 {len(rows)} 站 → {OUT} ({size_mb:.2f} MB)")

    # 统计
    from collections import Counter
    cities = Counter(r[3] or "(未标注)" for r in rows)
    print("\n按城市:")
    for c, n in cities.most_common(12):
        print(f"  {c}: {n}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
