"""Chunk the documents, create embeddings and upload them to the index."""
import re

from azure.search.documents import SearchClient

from config import DOCS_DIR, INDEX_NAME, embed, get_credential, require_search

search = SearchClient(require_search(), INDEX_NAME, get_credential())


def chunk(text: str, max_chars: int = 400) -> list[str]:
    """Split by sentences and group them up to max_chars. Real documents need larger chunks with overlap."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, current = [], ""
    for sentence in sentences:
        if current and len(current) + len(sentence) > max_chars:
            chunks.append(current.strip())
            current = ""
        current += sentence + " "
    return chunks + [current.strip()] if current.strip() else chunks


records = []
for path in sorted(DOCS_DIR.glob("*.md")):
    text = path.read_text()
    title = text.splitlines()[0].lstrip("# ").strip()
    for i, piece in enumerate(chunk("\n".join(text.splitlines()[1:]))):
        records.append({"id": f"{path.stem}-{i}", "title": title, "content": piece, "category": path.stem,
                        "url": f"https://intranet.joedayz.example/handbook/{path.stem}"})

# >>> SOLUTION: embed all chunk contents in one call and add content_vector to each record
vectors = embed([r["content"] for r in records])
for record, vector in zip(records, vectors):
    record["content_vector"] = vector
# <<< SOLUTION

# >>> SOLUTION: upload the records with search.upload_documents() and check that every result succeeded
results = search.upload_documents(records)
assert all(r.succeeded for r in results), "some documents failed to upload"
# <<< SOLUTION
print(f"uploaded {len(records)} chunks from {len({r['category'] for r in records})} documents")
