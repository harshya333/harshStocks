"""The scalping/status GET endpoints do blocking work, so they must be plain `def` (FastAPI runs them in its thread
pool): an `async def` that blocks stalls every other request (1 Dec 2026: 10 s replies, dashboard 'engine not
reachable'). Also: scikit-learn and LightGBM are preloaded at startup so LGBMClassifier works in the server."""
import inspect
import unittest

from ml_pipeline import api_server

THREADPOOL = ["/stream/status", "/stream/live", "/scalp/overview", "/scalp/signal", "/scalp/ml-status",
              "/scalp/orderflow-live", "/health/alerts", "/scalp/postmortem", "/scalp/trades", "/scalp/analytics",
              "/data/flow-status"]


class Threadpool(unittest.TestCase):
    def test_blocking_endpoints_are_sync(self):
        routes = {(r.path, tuple(sorted(r.methods))): r.endpoint for r in api_server.app.routes if hasattr(r, "methods")}
        for path in THREADPOOL:
            fn = routes.get((path, ("GET",)))
            self.assertIsNotNone(fn, path)
            self.assertFalse(inspect.iscoroutinefunction(fn), f"{path} must be def, not async def")

    def test_context_fetches_leave_the_event_loop(self):
        """21 Dec 2026: /context and /decision fetched NSE / Angel / Yahoo on the event loop (4-15 s freezes)."""
        import asyncio
        import threading
        from unittest import mock
        from ml_pipeline import market_context
        seen = []
        with mock.patch.object(market_context, "get_context", side_effect=lambda: seen.append(threading.get_ident()) or {}):
            asyncio.run(api_server.context())
        self.assertEqual(len(seen), 1)
        self.assertNotEqual(seen[0], threading.get_ident())
        src = inspect.getsource(api_server.decision)
        self.assertIn("run_in_threadpool(get_context)", src)
        self.assertIn("run_in_threadpool(option_chain_levels, spot)", src)
        self.assertIn("run_in_threadpool(lambda: _clean(build_decision(", src)

    def test_preload_ml_libs(self):
        self.assertTrue(api_server._preload_ml_libs())
        import lightgbm.compat
        self.assertTrue(lightgbm.compat.SKLEARN_INSTALLED)


if __name__ == "__main__":
    unittest.main()
