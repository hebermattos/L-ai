"""List and create local knowledge collections."""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence

from pathlib import Path

from .rag import RagError, RagIndex


def run(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=Path("knowledge/rag.sqlite3"))
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--embedding-model", default=os.getenv("L_AI_EMBED_MODEL", "nomic-embed-text"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Print accessible bases as JSON (IDs and names)")
    create = commands.add_parser("create", help="Create a knowledge collection")
    create.add_argument("--name", required=True)
    create.add_argument("--description", default="")
    commands.add_parser("reindex", help="Regenerate all embeddings with the selected model")
    args = parser.parse_args(argv)
    try:
        api = RagIndex(args.index, args.ollama_url, args.embedding_model)
        try:
            result: list[dict[str, str]] | dict[str, str] | dict[str, int]
            if args.command == "list":
                result = api.collections()
            elif args.command == "create":
                result = api.create_collection(args.name, args.description)
            else:
                result = {"reindexed_documents": api.reindex_all()}
            print(json.dumps(result, ensure_ascii=False, indent=2))
        finally:
            api.close()
    except (ValueError, RagError, OSError) as exc:
        print(f"Knowledge operation failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(run())
