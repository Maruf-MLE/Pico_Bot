# Pico Bot Knowledge Base

Place your source documents in this directory. The ingestion pipeline supports:

| Format | Extension |
|--------|-----------|
| Plain text | `.txt` |
| Markdown | `.md` |
| PDF | `.pdf` |
| Word document | `.docx` |
| CSV | `.csv` |
| JSON | `.json` |

You can organise files in subdirectories — the loader will discover them recursively.

## Running ingestion

From the `server/` directory:

```bash
python -m app.rag.ingestion.ingest
```

This embeds all documents and stores them in `app/rag/chroma_db/`.
Re-run after adding or updating documents.
