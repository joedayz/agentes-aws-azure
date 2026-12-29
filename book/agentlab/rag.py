"""Minimal, inspectable RAG: chunking, BM25 retrieval, a relevance threshold and grounded answers.

It is deliberately small so that every decision is visible: how text is split, how passages are
scored, when the system abstains, and how the answer is tied to its sources.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .models import Message, Model, ModelResponse

TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = set("a an the of to in on for and or is are be by with what how do does i my me at as it this that "
                "can per from any our you your we will must".split())


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


@dataclass
class Chunk:
    id: str
    source: str
    text: str


def chunk_markdown(path: Path, max_chars: int = 400) -> list[Chunk]:
    """Split by sentences up to max_chars. Keeps the title in every chunk so it stays meaningful alone."""
    lines = path.read_text().strip().splitlines()
    title = lines[0].lstrip("# ").strip()
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(line.strip() for line in lines[1:] if line.strip()))
    chunks, current = [], ""
    for sentence in sentences:
        if current and len(current) + len(sentence) > max_chars:
            chunks.append(current.strip())
            current = ""
        current += sentence + " "
    if current.strip():
        chunks.append(current.strip())
    return [Chunk(f"{path.stem}-{i}", path.name, f"{title}. {text}") for i, text in enumerate(chunks)]


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.docs = [tokenize(c.text) for c in chunks]
        self.avg_len = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(term for doc in self.docs for term in set(doc))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 3) -> list[tuple[Chunk, float]]:
        terms = tokenize(query)
        scored = []
        for chunk, doc in zip(self.chunks, self.docs):
            tf = Counter(doc)
            score = sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) /
                        (tf[t] + self.k1 * (1 - self.b + self.b * len(doc) / self.avg_len)) for t in terms)
            if score > 0:
                scored.append((chunk, score))
        return sorted(scored, key=lambda x: x[1], reverse=True)[:k]


def load_index(docs_dir: Path) -> BM25Index:
    return BM25Index([c for p in sorted(docs_dir.glob("*.md")) for c in chunk_markdown(p)])


GROUNDED_SYSTEM = ("Answer ONLY from the numbered sources and cite them like [1]. If the sources do not contain "
                   "the answer, reply exactly: I do not know. Be brief.")


@dataclass
class RagAnswer:
    text: str
    sources: list[str]
    abstained: bool
    response: ModelResponse | None


def answer(model: Model, index: BM25Index, question: str, k: int = 3, min_score: float = 1.0) -> RagAnswer:
    """Retrieve, abstain without calling the model when nothing is relevant, otherwise answer grounded."""
    hits = [(c, s) for c, s in index.search(question, k) if s >= min_score]
    if not hits:   # deterministic abstention: no tokens spent, no chance to hallucinate
        return RagAnswer("I do not know.", [], True, None)
    context = "\n".join(f"[{i}] ({c.source}) {c.text}" for i, (c, _) in enumerate(hits, 1))
    response = model.complete([Message("system", GROUNDED_SYSTEM),
                               Message("user", f"Sources:\n{context}\n\nQuestion: {question}")], max_tokens=400)
    abstained = response.text.strip().lower().startswith("i do not know")
    return RagAnswer(response.text, [c.source for c, _ in hits], abstained, response)
