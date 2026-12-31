"""Minimal, inspectable RAG: chunking, BM25 retrieval, a relevance threshold and grounded answers.

It is deliberately small so that every decision is visible: how text is split, how passages are
scored, when the system abstains, and how the answer is tied to its sources.
"""
from __future__ import annotations

import hashlib
import json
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


# ---------- Embeddings and hybrid retrieval ----------

class TitanEmbedder:
    """Amazon Titan Text Embeddings v2 through Bedrock, with a local cache so a lab never pays twice."""

    def __init__(self, model_id: str = "amazon.titan-embed-text-v2:0", dimensions: int = 512,
                 region: str = "us-east-1", cache: Path | None = None, client=None):
        import boto3

        self.model_id, self.dimensions = model_id, dimensions
        self.client = client or boto3.client("bedrock-runtime", region_name=region)
        self.cache_path = cache or Path(__file__).parent.parent / ".cache" / f"embeddings-{dimensions}.json"
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        self.calls = 0

    def __call__(self, text: str) -> list[float]:
        key = hashlib.sha256(text.encode()).hexdigest()
        if key not in self.cache:
            body = json.dumps({"inputText": text, "dimensions": self.dimensions, "normalize": True})
            raw = self.client.invoke_model(modelId=self.model_id, body=body)
            self.cache[key] = json.loads(raw["body"].read())["embedding"]
            self.calls += 1
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache))
        return self.cache[key]


class AzureOpenAIEmbedder:
    """Azure OpenAI embeddings (for example text-embedding-3-small) with Entra ID, same interface and cache
    behavior as TitanEmbedder. A different embedding model needs its own abstention threshold (chapter 4)."""

    def __init__(self, endpoint: str, deployment: str, dimensions: int = 512, cache: Path | None = None,
                 api_version: str = "2024-10-21", client=None):
        if client is None:
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider
            from openai import AzureOpenAI
            token = get_bearer_token_provider(DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
            client = AzureOpenAI(azure_endpoint=endpoint, azure_ad_token_provider=token, api_version=api_version)
        self.client, self.deployment, self.dimensions = client, deployment, dimensions
        self.cache_path = cache or Path(__file__).parent.parent / ".cache" / f"embeddings-azure-{deployment}-{dimensions}.json"
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        self.calls = 0

    def __call__(self, text: str) -> list[float]:
        key = hashlib.sha256(text.encode()).hexdigest()
        if key not in self.cache:
            r = self.client.embeddings.create(model=self.deployment, input=text, dimensions=self.dimensions)
            self.cache[key] = r.data[0].embedding
            self.calls += 1
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache))
        return self.cache[key]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class EmbeddingIndex:
    def __init__(self, chunks: list[Chunk], embed):
        self.chunks, self.embed = chunks, embed
        self.vectors = [embed(c.text) for c in chunks]

    def search(self, query: str, k: int = 3) -> list[tuple[Chunk, float]]:
        q = self.embed(query)
        scored = [(c, cosine(q, v)) for c, v in zip(self.chunks, self.vectors)]
        return sorted(scored, key=lambda x: x[1], reverse=True)[:k]


def rrf(rankings: list[list[tuple[Chunk, float]]], k: int = 60, top: int = 3) -> list[tuple[Chunk, float]]:
    """Reciprocal rank fusion: combines rankings whose scores are not comparable (BM25 and cosine)."""
    scores: dict[str, float] = {}
    by_id: dict[str, Chunk] = {}
    for ranking in rankings:
        for rank, (chunk, _) in enumerate(ranking, 1):
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1 / (k + rank)
            by_id[chunk.id] = chunk
    return sorted(((by_id[i], s) for i, s in scores.items()), key=lambda x: x[1], reverse=True)[:top]


class HybridIndex:
    """BM25 + embeddings fused with RRF. Abstention uses the cosine score, which has a meaningful scale."""

    def __init__(self, chunks: list[Chunk], embed):
        self.bm25, self.vectors = BM25Index(chunks), EmbeddingIndex(chunks, embed)

    def search(self, query: str, k: int = 3) -> list[tuple[Chunk, float]]:
        dense = self.vectors.search(query, k=10)
        fused = rrf([self.bm25.search(query, k=10), dense], top=k)
        best_cosine = {c.id: s for c, s in dense}
        return [(c, best_cosine.get(c.id, 0.0)) for c, _ in fused]   # report cosine for thresholds


GROUNDED_SYSTEM = ("Answer ONLY from the numbered sources and cite them like [1]. If the sources do not contain "
                   "the answer, reply exactly: I do not know. Be brief.")


@dataclass
class RagAnswer:
    text: str
    sources: list[str]
    abstained: bool
    response: ModelResponse | None


def answer(model: Model, index, question: str, k: int = 3, min_score: float = 1.0,
           system: str = GROUNDED_SYSTEM) -> RagAnswer:
    """Retrieve, abstain without calling the model when nothing is relevant, otherwise answer grounded.

    index is a BM25Index, EmbeddingIndex or HybridIndex; min_score is in that index's scale.
    """
    hits = [(c, s) for c, s in index.search(question, k) if s >= min_score]
    if not hits:   # deterministic abstention: no tokens spent, no chance to hallucinate
        return RagAnswer("I do not know.", [], True, None)
    context = "\n".join(f"[{i}] ({c.source}) {c.text}" for i, (c, _) in enumerate(hits, 1))
    response = model.complete([Message("system", system),
                               Message("user", f"Sources:\n{context}\n\nQuestion: {question}")], max_tokens=400)
    abstained = response.text.strip().lower().startswith("i do not know")
    return RagAnswer(response.text, [c.source for c, _ in hits], abstained, response)
