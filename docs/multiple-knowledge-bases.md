# Knowledge collections

Collections keep unrelated material separate. Each chat request retrieves
passages only from the collection selected in the interface.

## Create and list collections

Run commands from the repository root. Collections are stored in the local
SQLite index at `knowledge/rag.sqlite3`:

```bash
python -m ingest.knowledge create --name "Programming" --description "Language and framework documentation"
python -m ingest.knowledge create --name "Research"
python -m ingest.knowledge list
```

The CLI prints IDs and names as JSON. Collections are not created implicitly
by an import. To use a non-default index path or Ollama endpoint, pass
`--index`, `--ollama-url`, and, if needed, `--embedding-model` before the
`list` or `create` command.

## Import into a collection

Each import targets one collection:

```bash
python -m ingest.cli --import-folder ./programming --knowledge-name "Programming"
python -m ingest.cli --import-folder ./research --knowledge-id YOUR_COLLECTION_ID
```

The `--knowledge-name` selector must match an exact, case-sensitive name.
`--knowledge-id` and `--knowledge-name` are mutually exclusive. If neither is
provided, imports target `Default`. See the [import guide](advanced-import.md)
for all input options and limits.

The interface lists all collections and lets you select one before uploading
documents or chatting. Collection selection scopes document retrieval; it does
not remove the model's general knowledge or guarantee that every answer uses a
retrieved passage.
