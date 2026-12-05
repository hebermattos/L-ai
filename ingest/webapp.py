"""Minimal local chat and document upload interface for Ollama RAG."""
from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

from .documents import read_document
from .rag import MAX_DOCUMENT_CHARS, RagError, RagIndex

ALLOWED_EXTENSIONS = {".pdf", ".epub", ".txt", ".md", ".markdown"}
MAX_UPLOAD_BYTES = 30 * 1024 * 1024


def create_app(index: RagIndex | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.config["RAG_INDEX"] = index or RagIndex(
        Path(os.getenv("L_AI_INDEX_PATH", "knowledge/rag.sqlite3")),
        os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        os.getenv("L_AI_EMBED_MODEL", "nomic-embed-text"),
    )
    app.config["CHAT_MODEL"] = os.getenv("L_AI_CHAT_MODEL", "lai")
    rag: RagIndex = app.config["RAG_INDEX"]

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/api/collections")
    def collections():
        return jsonify(rag.collections())

    @app.get("/api/documents")
    def documents():
        collection_id = rag.resolve_collection(request.args.get("collection_id"))
        return jsonify(rag.list_documents(collection_id))

    @app.post("/api/documents")
    def upload_document():
        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            return jsonify(error="Choose a document to upload"), 400
        filename = secure_filename(uploaded.filename)
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            return jsonify(error="Supported formats: PDF, EPUB, TXT, and Markdown"), 400
        collection_id = rag.resolve_collection(request.form.get("collection_id"))
        if suffix in {".pdf", ".epub"}:
            temp_path = Path("/tmp") / f"lai-upload-{uuid4().hex}{suffix}"
            try:
                uploaded.save(temp_path)
                document = read_document(temp_path)
            finally:
                temp_path.unlink(missing_ok=True)
            title, body, source = document.title, document.body, filename
        else:
            raw = uploaded.read(MAX_UPLOAD_BYTES + 1)
            if len(raw) > MAX_UPLOAD_BYTES:
                return jsonify(error="Document upload exceeds 30 MiB"), 413
            try:
                body = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                return jsonify(error="Text documents must use UTF-8 encoding"), 400
            if len(body) > MAX_DOCUMENT_CHARS or len(body.strip()) < 20:
                return jsonify(error="Text must contain 20..2,000,000 characters"), 400
            title = Path(filename).stem
            source = filename
        document_id = rag.index_document(
            collection_id,
            f"upload:{uuid4().hex}:{source}",
            title,
            body,
        )
        return jsonify({"id": document_id, "title": title, "source": source}), 201

    @app.delete("/api/documents/<document_id>")
    def delete_document(document_id: str):
        collection_id = rag.resolve_collection(request.args.get("collection_id"))
        if not rag.delete_document(document_id, collection_id):
            return jsonify(error="Document not found"), 404
        return "", 204

    @app.post("/api/chat")
    def chat():
        payload = request.get_json(silent=False)
        if not isinstance(payload, dict):
            return jsonify(error="Expected a JSON object"), 400
        question = payload.get("question")
        if not isinstance(question, str):
            return jsonify(error="Question must be text"), 400
        history = payload.get("history", [])
        if not isinstance(history, list) or len(history) > 10:
            return jsonify(error="Conversation history must contain at most 10 messages"), 400
        if any(
            not isinstance(item, dict)
            or item.get("role") not in {"user", "assistant"}
            or not isinstance(item.get("content"), str)
            or not item["content"].strip()
            or len(item["content"]) > 8000
            for item in history
        ):
            return jsonify(error="Conversation history contains an invalid message"), 400
        collection_id = rag.resolve_collection(payload.get("collection_id"))
        result = rag.chat(app.config["CHAT_MODEL"], collection_id, question, history)
        return jsonify(result)

    @app.errorhandler(RagError)
    def handle_rag_error(error: RagError):
        app.logger.error("RAG operation failed: %s", error)
        return jsonify(error=str(error)), 502

    @app.errorhandler(ValueError)
    def handle_value_error(error: ValueError):
        return jsonify(error=str(error)), 400

    @app.errorhandler(413)
    def handle_upload_too_large(_error):
        return jsonify(error="Document upload exceeds 30 MiB"), 413

    return app


def main() -> None:
    create_app().run(host=os.getenv("L_AI_HOST", "127.0.0.1"), port=3000)


if __name__ == "__main__":
    main()
