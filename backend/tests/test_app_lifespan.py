"""Lifecycle checks use mocked scheduler methods and never start scheduler jobs."""

import asyncio
import os
import secrets
import unittest
from unittest.mock import patch


os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

from backend.app.main import app, lifespan, scheduler  # noqa: E402


class AppLifespanTests(unittest.TestCase):
    def test_scheduler_disable_skips_start_and_shutdown(self):
        with patch.dict(os.environ, {"CARELOOP_DISABLE_SCHEDULER": "1"}, clear=False):
            with patch.object(scheduler, "start") as start, patch.object(scheduler, "shutdown") as stop:
                async def exercise():
                    async with lifespan(app):
                        await asyncio.sleep(0)

                asyncio.run(exercise())

        start.assert_not_called()
        stop.assert_not_called()

    def test_default_lifecycle_calls_mocked_start_and_shutdown(self):
        with patch.dict(os.environ, {"CARELOOP_DISABLE_SCHEDULER": "0"}, clear=False):
            with patch.object(scheduler, "start") as start, patch.object(scheduler, "shutdown") as stop:
                async def exercise():
                    async with lifespan(app):
                        await asyncio.sleep(0)

                asyncio.run(exercise())

        start.assert_called_once_with()
        stop.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
