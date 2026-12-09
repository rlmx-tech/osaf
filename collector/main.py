"""OSAF Collector — main entry point.

Schedules pollers on configurable intervals and processes items
through the extraction → verification → submission pipeline.
"""

import asyncio
import logging
import signal
import sys

from collector.config import settings
from collector.extractor import check_model_available
from collector.news_client import NewsClient
from collector.pipeline import process_items
from collector.pollers.base import BasePoller
from collector.pollers.dlnr import DlnrPoller
from collector.pollers.gdelt import GdeltPoller
from collector.pollers.news import NewsPoller
from collector.pollers.reddit import RedditPoller
from collector.pollers.tracker import TrackerPoller
from collector.pollers.youtube import YouTubePoller
from collector.state import StateManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("collector")


class Scheduler:
    """Manages polling loops for all sources."""

    def __init__(self) -> None:
        self._state = StateManager()
        self._news = NewsClient()
        self._running = True

        self._pollers: list[tuple[BasePoller, int]] = [
            (GdeltPoller(), settings.gdelt_interval),
            (NewsPoller(), settings.news_interval),
            (YouTubePoller(), settings.youtube_interval),
            (TrackerPoller(), settings.tracker_interval),
            (DlnrPoller(), settings.dlnr_interval),
        ]
        if settings.reddit_enabled:
            self._pollers.append((RedditPoller(), settings.reddit_interval))
        else:
            logger.info("scheduler: reddit poller disabled (COLLECTOR_REDDIT_ENABLED unset)")

    async def _poll_loop(self, poller: BasePoller, interval: int) -> None:
        """Run a single poller on a loop."""
        logger.info("scheduler: starting %s (every %ds)", poller.name, interval)

        while self._running:
            items = await poller.safe_poll()

            if items:
                stats = await process_items(items, self._news)
                logger.info(
                    "scheduler: %s batch — %d processed, %d captured, "
                    "%d candidates, %d skipped, %d retryable, %d errors",
                    poller.name,
                    stats["processed"],
                    stats["captured_news"],
                    stats["candidates"],
                    stats["skipped_seen"] + stats["skipped_not_shark"]
                    + stats["skipped_irrelevant"] + stats["skipped_low_confidence"]
                    + stats["skipped_duplicate"],
                    stats["retryable_failures"],
                    stats["errors"],
                )

            self._state.set_last_poll(poller.name)

            # Sleep in small increments so we can respond to shutdown
            for _ in range(interval):
                if not self._running:
                    break
                await asyncio.sleep(1)

    async def run(self) -> None:
        """Start all polling loops."""
        logger.info("=" * 60)
        logger.info("OSAF Collector starting")
        logger.info("  Ollama: %s (%s)", settings.ollama_url, settings.ollama_model)
        logger.info("  OSAF API: %s", settings.osaf_api_url)
        logger.info("  State: %s", self._state.stats)
        logger.info("=" * 60)

        # Authenticate with OSAF API
        if not await self._news.authenticate():
            logger.error("Failed to authenticate news client with OSAF API")
            sys.exit(1)

        # Preflight the LLM. Without this a retired or misspelled model tag
        # fails silently on every item while the service looks healthy.
        usable, reason = await check_model_available()
        if not usable:
            logger.error(
                "Ollama model %r is unusable: %s", settings.ollama_model, reason
            )
            logger.error(
                "Set COLLECTOR_OLLAMA_MODEL to a model this account can reach; "
                "https://ollama.com/api/tags lists what is currently served."
            )
            sys.exit(1)
        if reason != "ok":
            logger.warning("Ollama model %r: %s", settings.ollama_model, reason)
        else:
            logger.info("Ollama model %r responded to preflight", settings.ollama_model)

        # Launch all pollers concurrently
        tasks = [
            asyncio.create_task(
                self._poll_loop(poller, interval), name=f"poll-{poller.name}"
            )
            for poller, interval in self._pollers
        ]

        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            logger.info("scheduler: shutting down")
        finally:
            await self._cleanup()

    async def _cleanup(self) -> None:
        """Clean up resources."""
        for poller, _ in self._pollers:
            if hasattr(poller, "close"):
                await poller.close()
        await self._news.close()
        logger.info("scheduler: cleanup complete")

    def stop(self) -> None:
        self._running = False


def main() -> None:
    scheduler = Scheduler()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Handle graceful shutdown
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, scheduler.stop)

    try:
        loop.run_until_complete(scheduler.run())
    finally:
        loop.close()


if __name__ == "__main__":
    main()
