"""Bounded ingestion of explicit HTTPS pages, site links and local documents."""
from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import chain
import os
import re
from pathlib import Path
import sys

import trafilatura
from bs4 import BeautifulSoup

from .contracts import CrawlItem, SourceFetcher
from .crawler import crawl
from .sitemap import sitemap_urls
from .remote import read_remote_pdf
from .documents import file_paths, format_document, read_document
from .folder import discover_import_folder
from .manifests import read_url_lines
from .prefetch import prefetch_pages
from .service import ingest_page
from .state import IngestState
from .web import SafeFetcher, SourceRejected, normalized_url
from .rag import RagError, RagIndex, RagKnowledge


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="L-ai: approved web pages and local documents -> local Ollama RAG")
    p.add_argument("--url", action="append", default=[])
    p.add_argument("--urls-file", type=Path)
    p.add_argument("--allow-domain", action="append", default=[])
    p.add_argument("--crawl", action="store_true", help="Follow allowed same-directory HTML links")
    p.add_argument("--sitemap", action="append", default=[], help="Authorized sitemap XML URL (repeatable)")
    p.add_argument("--remote-pdf", action="append", default=[], help="Explicit authorized PDF URL (repeatable)")
    p.add_argument("--max-depth", type=int, default=2)
    p.add_argument("--max-pages", type=int, default=25)
    p.add_argument("--file", type=Path, action="append", default=[])
    p.add_argument("--directory", type=Path)
    p.add_argument("--import-folder", type=Path, help="Import PDF/EPUB files and separate urls.txt/crawl.txt URL lists")
    p.add_argument("--max-documents", type=int, default=50)
    p.add_argument("--ocr", action="store_true", help="Use local Tesseract only for scanned PDF pages")
    knowledge = p.add_mutually_exclusive_group()
    knowledge.add_argument("--knowledge-id", help="Target local collection ID (default: default)")
    knowledge.add_argument("--knowledge-name", help="Exact local collection name")
    p.add_argument("--index", type=Path, default=Path("knowledge/rag.sqlite3"))
    p.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    p.add_argument("--embedding-model", default=os.getenv("L_AI_EMBED_MODEL", "nomic-embed-text"))
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="Refetch imported URLs and regenerate their embeddings")
    p.add_argument("--prefetch", type=int, choices=range(5), default=2,
                   help="Buffer 0..4 direct HTML downloads during indexing (default: 2; 0 disables)")
    p.add_argument("--state", type=Path, default=Path("knowledge/.web-ingest.sqlite3"))
    p.add_argument("--max-urls", type=int, default=25)
    args = p.parse_args(argv)
    return args


def _read_cli_manifest(path: Path | None) -> list[str]:
    if path is None:
        return []
    if path.stat().st_size > 65536:
        raise ValueError("URL list exceeds 64 KiB")
    return read_url_lines(path)


def _normalize_urls(urls: list[str], max_urls: int, domains: set[str]) -> dict[str, str]:
    if not 1 <= max_urls <= 100 or len(urls) > max_urls:
        raise ValueError("URL count outside allowed range")
    if urls and not domains:
        raise ValueError("--allow-domain is required for web URLs")
    return {url: normalized_url(url, domains) for url in dict.fromkeys(urls)}


def list_urls(args: argparse.Namespace, extra_urls: Iterable[str] = ()) -> list[str]:
    urls = [*args.url, *extra_urls, *_read_cli_manifest(args.urls_file)]
    normalized = _normalize_urls(urls, args.max_urls, set(args.allow_domain))
    return list(dict.fromkeys(normalized.values()))


def extract_markdown(url: str, html: bytes) -> tuple[str, str]:
    body = trafilatura.extract(html, output_format="markdown", include_formatting=True,
                               include_links=False, include_comments=False)
    if not body or len(body.strip()) < 100:
        raise ValueError("No substantial readable text found")
    # Markdown output can flatten HTML <pre> into ordinary text. Restore only
    # examples retained by the extractor, without adding navigation or scripts.
    if b"<pre" in html.lower():
        soup = BeautifulSoup(html, "html.parser")
        examples: dict[str, str] = {}
        for number, pre in enumerate(soup.find_all("pre")):
            code = pre.get_text().strip()
            if code and code in body:
                fence = "`" * max(3, max((len(value) + 1 for value in re.findall(r"`+", code)), default=3))
                placeholder = f"\x00LAI_CODE_{number}\x00"
                body, count = re.subn(r"(?m)^" + re.escape(code) + r"$",
                                     lambda _: placeholder, body, count=1)
                if count:
                    examples[placeholder] = f"\n{fence}\n{code}\n{fence}\n"
        for placeholder, example in examples.items():
            body = body.replace(placeholder, example)
    metadata = trafilatura.extract_metadata(html)
    title = (metadata.title if metadata and metadata.title else url).replace("\n", " ").strip()
    return title, body.strip()


def format_doc(url: str, title: str, body: str) -> str:
    return (f"# {title}\n\nOriginal source: {url}\n"
            f"Collected on: {datetime.now(timezone.utc).date().isoformat()}\n\n{body}\n")


@dataclass(frozen=True)
class IngestPlan:
    urls: list[str]
    crawl_targets: set[str]
    documents: list[Path]


def prepare_inputs(args: argparse.Namespace) -> IngestPlan:
    """Discover and validate inputs without creating API or state resources."""
    folder_documents, folder_urls, folder_crawl_urls = (
        discover_import_folder(args.import_folder)
        if args.import_folder else ([], [], []))
    domains = set(args.allow_domain)
    manifest_urls = _read_cli_manifest(args.urls_file)
    normalized = _normalize_urls(
        [*args.url, *folder_urls, *folder_crawl_urls, *manifest_urls],
        args.max_urls,
        domains,
    )
    urls = list(dict.fromkeys(normalized.values()))
    crawl_targets = {normalized[url] for url in folder_crawl_urls}
    if args.crawl:
        manual_seeds = args.url + manifest_urls
        if not manual_seeds:
            raise ValueError("--crawl requires a seed from --url or --urls-file")
        crawl_targets.update(normalized[url] for url in manual_seeds)
    documents = file_paths(args.file + folder_documents, args.directory, args.max_documents)
    if args.sitemap or args.remote_pdf:
        if not args.allow_domain:
            raise ValueError("--allow-domain required for remote resources")
        for remote_url in args.sitemap + args.remote_pdf:
            normalized_url(remote_url, domains)
    if not urls and not documents and not args.sitemap and not args.remote_pdf:
        raise ValueError("Provide --url, --urls-file, --file, --directory, or --import-folder with supported content")
    if len(crawl_targets) > args.max_pages:
        raise ValueError("Crawler seed count exceeds --max-pages")
    if not 1 <= args.max_pages <= 100 or not 0 <= args.max_depth <= 3:
        raise ValueError("--max-pages must be 1..100 and --max-depth 0..3")
    return IngestPlan(urls, crawl_targets, documents)


SourceProcessor = Callable[[str, str, str, str], None]


def execute_web_sources(args: argparse.Namespace, plan: IngestPlan,
                        fetcher: SourceFetcher, process: SourceProcessor,
                        should_skip: Callable[[str], bool] | None = None) -> int:
    urls, crawl_targets = plan.urls, plan.crawl_targets
    failed = 0

    if args.sitemap:
        try:
            urls = list(dict.fromkeys(urls + sitemap_urls(fetcher, args.sitemap, max_urls=args.max_pages)))
        except (SourceRejected, ValueError, OSError) as exc:
            failed += 1
            print(f"FAILED sitemap: {exc}", file=sys.stderr)
    # The two input lists have independent behavior within the same run.
    # URLs appearing in both lists are crawled once rather than fetched twice.
    direct_urls = [url for url in urls if url not in crawl_targets]
    crawl_seeds = [url for url in urls if url in crawl_targets]
    sources: Iterator[CrawlItem] = prefetch_pages(
        fetcher, direct_urls, window=args.prefetch, should_skip=should_skip)
    if crawl_seeds:
        sources = chain(sources, crawl(fetcher, crawl_seeds, args.max_pages, args.max_depth,
                                       should_skip=should_skip))
    for url, html, error in sources:
        try:
            if error is not None:
                raise error
            if html is None:
                raise ValueError("No HTML returned")
            title, body = extract_markdown(url, html)
            process(url, title, body, format_doc(url, title, body))
        except (ValueError, RagError, OSError) as exc:
            failed += 1
            print(f"FAILED web page: {exc}", file=sys.stderr)
    for remote_url in args.remote_pdf:
        try:
            if should_skip is not None and should_skip(normalized_url(remote_url, set(args.allow_domain))):
                continue
            doc = read_remote_pdf(fetcher, remote_url)
            process(doc.source, doc.title, doc.body, format_document(doc))
        except (ValueError, RagError, OSError) as exc:
            failed += 1
            print(f"FAILED remote PDF: {exc}", file=sys.stderr)
    return failed


def execute_sources(args: argparse.Namespace, plan: IngestPlan,
                    fetcher: SourceFetcher | None, process: SourceProcessor,
                    should_skip: Callable[[str], bool] | None = None) -> int:
    """Process prepared sources in order and report partial failures."""
    failed = execute_web_sources(args, plan, fetcher, process, should_skip) if fetcher is not None else 0
    for path in plan.documents:
        try:
            doc = read_document(path, ocr=args.ocr)
            process(doc.source, doc.title, doc.body, format_document(doc))
        except (ValueError, RagError, OSError) as exc:
            failed += 1
            print(f"FAILED {path.name}: {exc}", file=sys.stderr)
    return 1 if failed else 0


def run(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        plan = prepare_inputs(args)
    except (ValueError, OSError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    fetcher = SafeFetcher(set(args.allow_domain)) if plan.urls or args.sitemap or args.remote_pdf else None
    if args.dry_run:
        def preview(source: str, title: str, body: str, _formatted: str) -> None:
            print(f"DRY RUN {source}: {title} ({len(body)} chars)")

        return execute_sources(args, plan, fetcher, preview)

    with ExitStack() as resources:
        try:
            index = RagIndex(args.index, args.ollama_url, args.embedding_model)
            resources.callback(index.close)
            collection_id = index.resolve_collection(args.knowledge_id, args.knowledge_name)
        except (ValueError, RagError, OSError) as exc:
            print(f"Knowledge selection failed: {exc}", file=sys.stderr)
            return 2
        rag = RagKnowledge(index, collection_id)
        state = IngestState(args.state)
        resources.callback(state.close)

        def publish(source: str, title: str, body: str, formatted: str) -> None:
            result = ingest_page(state, rag, source, title, body, formatted, force=args.force)
            print(f"{result} {source}")

        def should_skip(url: str) -> bool:
            if args.force:
                return False
            old = state.get(url, collection_id)
            if old and old['status'] == 'ready' and rag.has_document(old['file_id']):
                print(f"SKIPPED {url} (already imported; use --force to refresh)")
                return True
            return False

        return execute_sources(args, plan, fetcher, publish, should_skip)


if __name__ == "__main__":
    sys.exit(run())
