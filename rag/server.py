import hashlib
import math
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from threading import RLock

import chromadb
import torch
from fastapi import FastAPI
from pydantic import BaseModel, Field
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer


def chunks(root):
    docs = []
    for path in sorted(root.rglob("*")):
        if (
            path.suffix.lower()
            not in {".md", ".txt", ".log", ".yaml", ".yml", ".json", ".jsonl"}
            or not path.is_file()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            continue
        content = path.read_text(encoding="utf-8")
        for i in range(0, len(content), 800):
            text = content[i : i + 960].strip()
            if text:
                docs.append(
                    {
                        "source": path.relative_to(root).as_posix(),
                        "offset": i,
                        "text": text,
                    }
                )
    return docs


def tokens(text):
    return re.findall(r"[\w-]+", text.lower())


class Index:
    def __init__(self):
        self.lock = RLock()
        self.encoder = SentenceTransformer("/opt/rag-models/encoder", device="cpu")
        self.reranker = CrossEncoder(
            "/opt/rag-models/reranker", device="cpu", max_length=384
        )
        self.db = chromadb.PersistentClient(path=os.getenv("INDEX_DIR", "/index"))
        self.refresh()

    def refresh(self):
        with self.lock:
            docs = chunks(Path(os.getenv("CORPUS_DIR", "/corpus")))
            digest = hashlib.sha256(repr(docs).encode()).hexdigest()[:24]
            name = "kb-" + digest
            collection = self.db.get_or_create_collection(
                name, metadata={"hnsw:space": "cosine"}
            )
            if collection.count() != len(docs):
                for i in range(0, len(docs), 64):
                    batch = docs[i : i + 64]
                    texts = [doc["text"] for doc in batch]
                    vectors = self.encoder.encode(
                        texts, normalize_embeddings=True, show_progress_bar=False
                    )
                    collection.upsert(
                        ids=[str(j) for j in range(i, i + len(batch))],
                        documents=texts,
                        embeddings=vectors.tolist(),
                        metadatas=[
                            {"source": d["source"], "offset": d["offset"]}
                            for d in batch
                        ],
                    )
            sparse = (
                BM25Okapi([tokens(doc["text"]) or ["_"] for doc in docs])
                if docs
                else None
            )
            self.docs, self.collection, self.sparse = docs, collection, sparse
            for previous in self.db.list_collections():
                if previous.name.startswith("kb-") and previous.name != name:
                    self.db.delete_collection(previous.name)
            return {"chunks": len(docs), "revision": digest}

    def query(self, text):
        with self.lock:
            if not self.docs:
                return []
            k = min(12, len(self.docs))
            vector = self.encoder.encode(
                [text], normalize_embeddings=True, show_progress_bar=False
            )
            ids = self.collection.query(query_embeddings=vector.tolist(), n_results=k)[
                "ids"
            ][0]
            sparse = self.sparse.get_scores(tokens(text))
            fusion = {}
            for ranking in ([int(i) for i in ids], sparse.argsort()[::-1][:k]):
                for rank, i in enumerate(ranking):
                    fusion[i] = fusion.get(i, 0) + 1 / (60 + rank + 1)
            pool = sorted(fusion, key=fusion.get, reverse=True)[:12]
            scores = self.reranker.predict(
                [(text, self.docs[i]["text"]) for i in pool],
                activation_fct=torch.nn.Identity(),
            )
            ranked = sorted(zip(pool, scores), key=lambda x: -x[1])[:3]
            return [
                {
                    **self.docs[i],
                    "relevance": round(
                        1 / (1 + math.exp(-max(-40, min(40, float(score))))), 4
                    ),
                }
                for i, score in ranked
            ]


class Query(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@asynccontextmanager
async def lifespan(app):
    torch.set_num_threads(1)
    app.state.index = Index()
    yield


app = FastAPI(title="CloudPulse knowledge index", lifespan=lifespan)


@app.get("/health")
def health():
    return {"chunks": len(app.state.index.docs)}


@app.post("/index")
def reindex():
    return app.state.index.refresh()


@app.post("/search")
def search(body: Query):
    return {"sources": app.state.index.query(body.text)}
