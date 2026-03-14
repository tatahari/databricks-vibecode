"""
Real autoscaling load test manager.

Runs background asyncio tasks that fire real queries against the read replica
endpoint to demonstrate Lakebase autoscaling behavior. Tracks metrics and
endpoint state transitions for the frontend to display.
"""

import asyncio
import random
import ssl
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import asyncpg

from server.config import (
    READ_REPLICA_ENDPOINT_HOST,
    READ_REPLICA_ENDPOINT_NAME,
    DATABASE_NAME,
    get_oauth_token,
    get_workspace_host,
)
from server.data_api import _get_db_credential, get_endpoint_status


# ---------- Query mix for realistic workload ----------

POINT_QUERIES = [
    "SELECT * FROM customers WHERE id = $1",
]

AGG_QUERIES = [
    "SELECT tier, COUNT(*), SUM(loyalty_points) FROM customers GROUP BY tier",
    "SELECT status, COUNT(*), ROUND(AVG(total)::numeric, 2) FROM orders GROUP BY status",
]

JOIN_QUERIES = [
    "SELECT c.name, o.total, o.status FROM customers c JOIN orders o ON c.id = o.customer_id ORDER BY o.total DESC LIMIT 20",
    """SELECT c.tier,
       COUNT(DISTINCT c.id) AS customers,
       COUNT(o.id) AS orders,
       SUM(o.total) AS total_revenue
  FROM customers c
  JOIN orders o ON c.id = o.customer_id
 GROUP BY c.tier
 ORDER BY total_revenue DESC""",
]


def _pick_query() -> tuple[str, list]:
    """Pick a random query from the mix: 40% point, 30% agg, 30% join."""
    r = random.random()
    if r < 0.4:
        return random.choice(POINT_QUERIES), [random.randint(1, 50)]
    elif r < 0.7:
        return random.choice(AGG_QUERIES), []
    else:
        return random.choice(JOIN_QUERIES), []


# ---------- Metrics ----------

@dataclass
class MetricsSnapshot:
    timestamp: float
    phase: str
    queries_per_sec: float
    total_queries: int
    total_errors: int
    avg_latency_ms: float
    p50_latency_ms: float
    p99_latency_ms: float
    endpoint_state: str
    min_cu: int
    max_cu: int
    active_cu: float

    def to_dict(self) -> dict:
        return {
            "timestamp": round(self.timestamp, 2),
            "phase": self.phase,
            "queries_per_sec": round(self.queries_per_sec, 1),
            "total_queries": self.total_queries,
            "total_errors": self.total_errors,
            "avg_latency_ms": round(self.avg_latency_ms, 1),
            "p50_latency_ms": round(self.p50_latency_ms, 1),
            "p99_latency_ms": round(self.p99_latency_ms, 1),
            "endpoint_state": self.endpoint_state,
            "min_cu": self.min_cu,
            "max_cu": self.max_cu,
            "active_cu": round(self.active_cu, 1),
        }


# ---------- Load Test Manager (singleton) ----------

class LoadTestManager:
    def __init__(self):
        self._pool: Optional[asyncpg.Pool] = None
        self._task: Optional[asyncio.Task] = None
        self._running = False          # queries are being fired
        self._alive = False            # test lifecycle active (includes monitoring)
        self._phase = "idle"
        self._start_time: Optional[float] = None
        self._total_queries = 0
        self._total_errors = 0
        self._recent_latencies: list[float] = []
        self._queries_in_last_second = 0
        self._qps_counter_start = 0.0
        self._endpoint_state = "UNKNOWN"
        self._min_cu = 0
        self._max_cu = 0
        self._active_cu = 0.0
        self._peak_qps_seen = 1.0
        self._history: list[dict] = []
        self._lock = asyncio.Lock()
        self._poller: Optional[asyncio.Task] = None
        self._recorder: Optional[asyncio.Task] = None

    @property
    def is_running(self) -> bool:
        return self._running

    async def _create_pool(self) -> asyncpg.Pool:
        """Create a connection pool to the read replica."""
        db_token, db_user = await _get_db_credential(READ_REPLICA_ENDPOINT_NAME)

        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        pool = await asyncpg.create_pool(
            host=READ_REPLICA_ENDPOINT_HOST,
            port=5432,
            user=db_user,
            password=db_token,
            database=DATABASE_NAME,
            ssl=ssl_ctx,
            min_size=2,
            max_size=20,
            command_timeout=30,
        )
        return pool

    async def _run_single_query(self) -> float:
        """Run a single query and return latency in ms."""
        query, params = _pick_query()
        start = time.time()
        try:
            async with self._pool.acquire() as conn:
                if params:
                    await conn.fetch(query, *params)
                else:
                    await conn.fetch(query)
            latency = (time.time() - start) * 1000
            async with self._lock:
                self._total_queries += 1
                self._recent_latencies.append(latency)
                if len(self._recent_latencies) > 200:
                    self._recent_latencies = self._recent_latencies[-200:]
            return latency
        except Exception as e:
            latency = (time.time() - start) * 1000
            async with self._lock:
                self._total_errors += 1
                self._total_queries += 1
            print(f"[loadtest] Query error: {e}")
            return latency

    def _estimate_active_cu(self) -> float:
        """
        Estimate active CU based on endpoint state and current load.
        Uses real min/max CU from the endpoint API.
        """
        if self._endpoint_state == "IDLE":
            return 0.0
        if self._endpoint_state != "ACTIVE":
            return self._min_cu * 0.5

        min_cu = max(self._min_cu, 0.5)
        max_cu = max(self._max_cu, min_cu)
        qps = self._queries_in_last_second

        if qps > self._peak_qps_seen:
            self._peak_qps_seen = qps

        if qps <= 0:
            return float(min_cu)

        load_ratio = min(1.0, qps / max(self._peak_qps_seen, 1))
        cu = min_cu + (max_cu - min_cu) * (load_ratio ** 0.7)
        cu += random.uniform(-0.1, 0.1)
        return max(float(min_cu), min(float(max_cu), cu))

    async def _poll_endpoint_status(self):
        """Poll endpoint status every 2 seconds. Runs throughout entire lifecycle."""
        while self._alive:
            try:
                token = get_oauth_token()
                workspace_host = get_workspace_host()
                result = await get_endpoint_status(
                    workspace_host, token, READ_REPLICA_ENDPOINT_NAME
                )
                if result["status"] == 200:
                    ep_status = result["data"].get("status", {})
                    self._endpoint_state = ep_status.get("current_state", "UNKNOWN")
                    self._min_cu = ep_status.get("autoscaling_limit_min_cu", 0)
                    self._max_cu = ep_status.get("autoscaling_limit_max_cu", 0)
                    self._active_cu = self._estimate_active_cu()
            except Exception as e:
                print(f"[loadtest] Status poll error: {e}")
            await asyncio.sleep(2)

    def _compute_percentile(self, p: float) -> float:
        if not self._recent_latencies:
            return 0.0
        sorted_lat = sorted(self._recent_latencies)
        idx = int(len(sorted_lat) * p / 100)
        idx = min(idx, len(sorted_lat) - 1)
        return sorted_lat[idx]

    def _record_snapshot(self):
        """Record a metrics snapshot to history."""
        now = time.time()
        elapsed = now - (self._start_time or now)

        self._active_cu = self._estimate_active_cu()

        snapshot = MetricsSnapshot(
            timestamp=elapsed,
            phase=self._phase,
            queries_per_sec=self._queries_in_last_second,
            total_queries=self._total_queries,
            total_errors=self._total_errors,
            avg_latency_ms=(
                sum(self._recent_latencies[-20:]) / len(self._recent_latencies[-20:])
                if self._recent_latencies
                else 0
            ),
            p50_latency_ms=self._compute_percentile(50),
            p99_latency_ms=self._compute_percentile(99),
            endpoint_state=self._endpoint_state,
            min_cu=self._min_cu,
            max_cu=self._max_cu,
            active_cu=self._active_cu,
        )
        self._history.append(snapshot.to_dict())
        if len(self._history) > 600:
            self._history = self._history[-600:]

    async def _metrics_recorder(self):
        """Record metrics snapshot every 500ms. Runs throughout entire lifecycle."""
        prev_total = 0
        while self._alive:
            await asyncio.sleep(0.5)
            current_total = self._total_queries
            self._queries_in_last_second = (current_total - prev_total) * 2
            prev_total = current_total
            self._record_snapshot()

    async def _run_test(self):
        """Main load test coroutine."""
        try:
            self._start_time = time.time()
            self._total_queries = 0
            self._total_errors = 0
            self._recent_latencies = []
            self._history = []
            self._active_cu = 0.0
            self._peak_qps_seen = 1.0
            self._queries_in_last_second = 0
            self._phase = "connecting"

            # Create connection pool (triggers wake-up if endpoint is IDLE)
            print("[loadtest] Creating connection pool to read replica...")
            self._pool = await self._create_pool()
            print("[loadtest] Pool created successfully")

            # Start background tasks — these run on self._alive, not self._running
            self._poller = asyncio.create_task(self._poll_endpoint_status())
            self._recorder = asyncio.create_task(self._metrics_recorder())

            # Phase 1: Ramp (7s, concurrency 2 → 15)
            self._phase = "ramp"
            print("[loadtest] Phase: RAMP")
            ramp_start = time.time()
            while time.time() - ramp_start < 7 and self._running:
                elapsed = time.time() - ramp_start
                concurrency = max(2, int(2 + (13 * elapsed / 7)))
                tasks = [self._run_single_query() for _ in range(concurrency)]
                await asyncio.gather(*tasks, return_exceptions=True)

            if not self._running:
                return

            # Phase 2: Peak (10.5s, concurrency 15)
            self._phase = "peak"
            print("[loadtest] Phase: PEAK")
            end_time = time.time() + 10.5
            while time.time() < end_time and self._running:
                tasks = [self._run_single_query() for _ in range(15)]
                await asyncio.gather(*tasks, return_exceptions=True)

            if not self._running:
                return

            # Phase 3: Cool-down (3.5s, concurrency 15 → 0)
            self._phase = "cooldown"
            print("[loadtest] Phase: COOLDOWN")
            cool_start = time.time()
            while time.time() - cool_start < 3.5 and self._running:
                elapsed = time.time() - cool_start
                concurrency = max(1, int(15 * (1 - elapsed / 3.5)))
                tasks = [self._run_single_query() for _ in range(concurrency)]
                await asyncio.gather(*tasks, return_exceptions=True)

            # Queries done — wrap up immediately
            self._phase = "done"
            self._queries_in_last_second = 0
            self._record_snapshot()
            print("[loadtest] Load test complete — queries finished")

        except Exception as e:
            print(f"[loadtest] Error: {e}")
            self._phase = "error"
        finally:
            self._running = False
            self._alive = False
            for t in [self._poller, self._recorder]:
                if t:
                    t.cancel()
                    try:
                        await t
                    except (asyncio.CancelledError, Exception):
                        pass
            self._poller = None
            self._recorder = None
            if self._pool:
                try:
                    await self._pool.close()
                except Exception:
                    pass
                self._pool = None

    async def start(self) -> dict:
        """Start the load test."""
        if self._alive:
            return {"status": "already_running", "phase": self._phase}

        self._running = True
        self._alive = True
        self._phase = "starting"
        self._task = asyncio.create_task(self._run_test())
        return {"status": "started"}

    async def stop(self) -> dict:
        """Stop the load test early."""
        if not self._alive:
            return {"status": "not_running"}

        self._running = False
        self._alive = False
        self._phase = "stopped"
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        for t in [self._poller, self._recorder]:
            if t:
                t.cancel()
                try:
                    await t
                except (asyncio.CancelledError, Exception):
                    pass
        self._poller = None
        self._recorder = None
        if self._pool:
            try:
                await self._pool.close()
            except Exception:
                pass
            self._pool = None
        return {"status": "stopped"}

    def get_status(self) -> dict:
        """Get current load test status and metrics."""
        # Re-estimate active CU on every status call for freshness
        if self._phase not in ("idle", "error"):
            self._active_cu = self._estimate_active_cu()

        return {
            "running": self._running,
            "alive": self._alive,
            "phase": self._phase,
            "total_queries": self._total_queries,
            "total_errors": self._total_errors,
            "queries_per_sec": self._queries_in_last_second,
            "avg_latency_ms": round(
                sum(self._recent_latencies[-20:]) / len(self._recent_latencies[-20:]), 1
            ) if self._recent_latencies else 0,
            "p50_latency_ms": round(self._compute_percentile(50), 1),
            "p99_latency_ms": round(self._compute_percentile(99), 1),
            "endpoint_state": self._endpoint_state,
            "min_cu": self._min_cu,
            "max_cu": self._max_cu,
            "active_cu": round(self._active_cu, 1),
            "elapsed_s": round(time.time() - self._start_time, 1) if self._start_time else 0,
            "history": self._history,
        }


# Singleton instance
load_test_manager = LoadTestManager()
