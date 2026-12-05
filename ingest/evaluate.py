"""Evaluate retrieval against reference sources; optionally inspect answer signals."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

from .rag import RagError, RagIndex


def _contains_term(answer: str, term: str) -> bool:
    if term.startswith("-"):
        return re.search(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", answer) is not None
    return term.casefold() in answer.casefold()


def load_cases(path: Path) -> list[dict[str, Any]]:
    if path.stat().st_size > 1_000_000:
        raise ValueError("Evaluation file exceeds 1 MB")
    cases: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not 1 <= len(cases) <= 200:
        raise ValueError("Evaluation must contain 1..200 cases")
    identifiers = set()
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not case["id"]:
            raise ValueError("Every evaluation case needs a nonempty string id")
        if case["id"] in identifiers:
            raise ValueError(f"Duplicate evaluation id: {case['id']}")
        identifiers.add(case["id"])
        question = case.get("question")
        sources = case.get("expected_sources")
        groups = case.get("answer_terms", [])
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("Every case needs a question of 1..8,000 characters")
        if not isinstance(sources, list) or not sources or any(not isinstance(s, str) or not s for s in sources):
            raise ValueError("Every case needs nonempty expected_sources")
        if not isinstance(groups, list) or any(
            not isinstance(group, list) or not group or any(not isinstance(term, str) or not term for term in group)
            for group in groups
        ):
            raise ValueError("answer_terms must contain groups of alternative nonempty terms")
    return cases


def evaluate(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Score previously captured rankings offline (the original public API)."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("No evaluation cases")
    hits = 0
    reciprocal = 0.0
    for case in cases:
        relevant = case.get("relevant_sources")
        retrieved = case.get("retrieved_sources")
        if not isinstance(relevant, list) or not relevant or not isinstance(retrieved, list):
            raise ValueError("Each case needs relevant_sources and retrieved_sources lists")
        expected = set(relevant)
        rank = next((number for number, source in enumerate(retrieved, 1) if source in expected), None)
        if rank is not None:
            hits += 1
            reciprocal += 1 / rank
    return {"cases": len(cases), "hit_at_k": hits / len(cases), "mrr": reciprocal / len(cases)}


def evaluate_index(index: RagIndex, collection_id: str, cases: list[dict[str, Any]], *,
             mode: str = "hybrid", limit: int = 4, answer_model: str | None = None) -> dict[str, Any]:
    documents = {item["source"] for item in index.list_documents(collection_id)}
    results = []
    for case in cases:
        answer = None
        if answer_model:
            response = index.chat(answer_model, collection_id, case["question"],
                                  retrieval_mode=mode, limit=limit)
            passages = response["sources"]
            answer = response["answer"]
        else:
            passages = index.retrieve(collection_id, case["question"], limit, mode=mode)
        expected = set(case["expected_sources"])
        found = {item["source"] for item in passages} & expected
        ranks = [rank for rank, item in enumerate(passages, 1) if item["source"] in expected]
        row: dict[str, Any] = {
            "id": case["id"], "question": case["question"],
            "expected_sources": sorted(expected), "missing_sources": sorted(expected - documents),
            "retrieved_sources": [item["source"] for item in passages],
            "hit": bool(found), "source_recall": len(found) / len(expected),
            "reciprocal_rank": 1 / min(ranks) if ranks else 0.0,
        }
        if answer is not None:
            citations = re.findall(r"\[Source (\d+)\]", answer)
            valid = [int(value) for value in citations if 1 <= int(value) <= len(passages)]
            groups = case.get("answer_terms", [])
            matched = sum(any(_contains_term(answer, term) for term in group) for group in groups)
            row.update({
                "answer": answer,
                "answer_term_coverage": matched / len(groups) if groups else None,
                "has_valid_citations": bool(citations) and len(valid) == len(citations),
                "expected_source_cited": any(passages[number - 1]["source"] in expected for number in valid),
            })
        results.append(row)
    return {
        "mode": mode, "k": limit, "cases": len(results),
        "hit_at_k": sum(row["hit"] for row in results) / len(results),
        "mean_source_recall_at_k": sum(row["source_recall"] for row in results) / len(results),
        "mrr_at_k": sum(row["reciprocal_rank"] for row in results) / len(results),
        "missing_sources": sorted({source for row in results for source in row["missing_sources"]}),
        "results": results,
    }


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", nargs="?", type=Path, help="Score previously captured rankings offline")
    parser.add_argument("--cases", type=Path, default=Path("eval/nmap.json"))
    parser.add_argument("--index", type=Path, default=Path("knowledge/rag.sqlite3"))
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--embedding-model", default=os.getenv("L_AI_EMBED_MODEL", "nomic-embed-text"))
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument("--knowledge-id")
    selector.add_argument("--knowledge-name", default=None)
    parser.add_argument("--mode", choices=["all", "hybrid", "semantic", "keyword"], default="all")
    parser.add_argument("--limit", type=int, choices=range(1, 21), default=4)
    parser.add_argument("--answers", action="store_true", help="Generate answers; check terms and citation labels heuristically")
    parser.add_argument("--model", default=os.getenv("L_AI_CHAT_MODEL", "lai"))
    parser.add_argument("--allow-missing-sources", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    index = None
    try:
        if args.dataset is not None:
            if args.dataset.stat().st_size > 1_000_000:
                raise ValueError("Evaluation file exceeds 1 MB")
            captured = json.loads(args.dataset.read_text(encoding="utf-8"))
            output = json.dumps(evaluate(captured), ensure_ascii=False, indent=2) + "\n"
            if args.output:
                args.output.write_text(output, encoding="utf-8")
            else:
                print(output, end="")
            return 0
        cases = load_cases(args.cases)
        if not args.index.is_file():
            raise ValueError("Index does not exist; import documents before evaluating")
        index = RagIndex(args.index, args.ollama_url, args.embedding_model)
        collection = index.resolve_collection(args.knowledge_id, args.knowledge_name)
        documents = {item["source"] for item in index.list_documents(collection)}
        missing = {source for case in cases for source in case["expected_sources"]} - documents
        if missing and not args.allow_missing_sources:
            raise ValueError(f"{len(missing)} reference sources missing; import them or use --allow-missing-sources")
        modes = ["semantic", "keyword", "hybrid"] if args.mode == "all" else [args.mode]
        report = {"reports": [evaluate_index(index, collection, cases, mode=mode, limit=args.limit,
                                        answer_model=args.model if args.answers else None) for mode in modes]}
        output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(output, encoding="utf-8")
        else:
            print(output, end="")
        return 0
    except (ValueError, OSError, RagError) as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        return 2
    finally:
        if index is not None:
            index.close()


if __name__ == "__main__":
    sys.exit(run())
