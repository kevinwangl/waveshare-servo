"""记录每次操作的结果和耗时，输出成功率与延迟分布，并保存 CSV。"""

import csv
import statistics
import time
from pathlib import Path

REPORT_DIR = Path(__file__).resolve().parents[1] / "reports"


def percentile(sorted_values, fraction):
    if not sorted_values:
        return float("nan")
    index = min(len(sorted_values) - 1, int(len(sorted_values) * fraction))
    return sorted_values[index]


class Recorder:
    def __init__(self, name):
        self.name = name
        self.rows = []  # (时间戳, 是否成功, 耗时毫秒, 错误信息)

    def call(self, function, *args, **kwargs):
        """执行一次操作并记录。失败不向外抛，由调用方看汇总。"""
        started = time.perf_counter()
        try:
            value = function(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 稳定性测试要把所有失败都计入
            self.rows.append((time.time(), False, (time.perf_counter() - started) * 1000, repr(exc)[:80]))
            return None
        self.rows.append((time.time(), True, (time.perf_counter() - started) * 1000, ""))
        return value

    @property
    def total(self):
        return len(self.rows)

    @property
    def failures(self):
        return [row for row in self.rows if not row[1]]

    @property
    def success_rate(self):
        return 1.0 if not self.rows else 1 - len(self.failures) / len(self.rows)

    def latencies(self):
        return sorted(row[2] for row in self.rows if row[1])

    def summary(self):
        values = self.latencies()
        return {
            "name": self.name,
            "total": self.total,
            "failures": len(self.failures),
            "success_rate": self.success_rate,
            "median_ms": statistics.median(values) if values else float("nan"),
            "p90_ms": percentile(values, 0.90),
            "p99_ms": percentile(values, 0.99),
            "max_ms": values[-1] if values else float("nan"),
        }

    def describe(self):
        s = self.summary()
        return (
            f"{s['name']}: 共 {s['total']} 次，失败 {s['failures']}，成功率 {s['success_rate']:.4f}，"
            f"中位数 {s['median_ms']:.1f} ms，p90 {s['p90_ms']:.1f}，p99 {s['p99_ms']:.1f}，最大 {s['max_ms']:.1f}"
        )

    def save(self):
        REPORT_DIR.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        path = REPORT_DIR / f"{stamp}_{self.name.replace('/', '_')}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["timestamp", "ok", "latency_ms", "error"])
            writer.writerows(self.rows)
        return path
