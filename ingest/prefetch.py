"""Bounded sequential web prefetch while the caller indexes the current page."""
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor

from .contracts import CrawlItem, SourceFetcher
from .web import SourceRejected


def prefetch_pages(fetcher: SourceFetcher, urls: list[str], *, window: int = 2,
                   should_skip: Callable[[str], bool] | None = None) -> Iterator[CrawlItem]:
    if not 0 <= window <= 4:
        raise ValueError("Prefetch window must be 0..4")

    def fetch(url: str) -> CrawlItem:
        try:
            return url, fetcher.get(url), None
        except SourceRejected as exc:
            return url, None, exc

    # Cache checks stay on the caller thread, where SQLite connections live.
    candidates = (url for url in urls if should_skip is None or not should_skip(url))
    if window == 0:
        for url in candidates:
            yield fetch(url)
        return

    # One worker preserves request pacing and avoids concurrent fetcher access.
    pending: deque[Future[CrawlItem]] = deque()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="lai-fetch") as executor:
        try:
            for _ in range(window):
                next_url = next(candidates, None)
                if next_url is not None:
                    pending.append(executor.submit(fetch, next_url))
            while pending:
                item = pending.popleft().result()
                next_url = next(candidates, None)
                if next_url is not None:
                    pending.append(executor.submit(fetch, next_url))
                yield item
        finally:
            for future in pending:
                future.cancel()
