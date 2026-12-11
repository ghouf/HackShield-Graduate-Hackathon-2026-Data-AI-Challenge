"""Record measured stages without changing the decision or evidence contract."""

from time import perf_counter


class Execution:
    def __init__(self, enabled: bool, shared=()):
        self.enabled = enabled
        self.stages = list(shared)
        self.started = perf_counter()
        self.fraud_checks = []

    def measure(self, stage, operation, *args, **kwargs):
        if not self.enabled:
            return operation(*args, **kwargs)
        start = perf_counter()
        status = "ok"
        try:
            return operation(*args, **kwargs)
        except Exception:
            status = "error"
            raise
        finally:
            self.stages.append({
                "id": stage,
                "status": status,
                "ms": round((perf_counter() - start) * 1000, 3),
            })

    def annotate(self, stage, status, **details):
        if self.enabled:
            next(item for item in reversed(self.stages) if item["id"] == stage).update(
                status=status, **details
            )

    def report(self):
        return {
            "elapsed_ms": round((perf_counter() - self.started) * 1000, 3),
            "shared_ms": round(sum(step["ms"] for step in self.stages if step.get("shared")), 3),
            "stages": self.stages,
            "fraud_checks": self.fraud_checks,
        }
