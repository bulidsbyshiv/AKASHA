"""
Persistent Memory System using RAG (Retrieval-Augmented Generation)
Stores user history and retrieves relevant context for each query.
Install for real use: pip install chromadb sentence-transformers
"""

import hashlib
from datetime import datetime


class _StubCollection:
    """Mimics ChromaDB so you can test without installing anything."""
    def __init__(self): self._store = {}
    def add(self, documents, metadatas, ids):
        for doc, meta, id_ in zip(documents, metadatas, ids):
            self._store[id_] = {"doc": doc, "meta": meta}
        print(f"  [MemoryDB] Stored {len(ids)} chunk(s).")
    def query(self, query_texts, n_results=3):
        items = list(self._store.values())[-n_results:]
        return {"documents": [[i["doc"] for i in items]],
                "metadatas": [[i["meta"] for i in items]]}


class MemorySystem:
    def __init__(self, user_id: str, use_real_db: bool = False):
        self.user_id   = user_id
        self.timestamp = datetime.now().isoformat()

        if use_real_db:
            import chromadb
            self.client     = chromadb.PersistentClient(path="./data/chroma_db")
            self.collection = self.client.get_or_create_collection(
                name=f"user_{user_id}",
                metadata={"hnsw:space": "cosine"}
            )
        else:
            print("[MemorySystem] Running in stub mode — no real DB needed.")
            self.collection = _StubCollection()

    def _make_id(self, text: str) -> str:
        return hashlib.md5((text + self.timestamp).encode()).hexdigest()[:12]

    def store(self, text: str, category: str = "conversation"):
        chunk_id = self._make_id(text)
        self.collection.add(
            documents=[text],
            metadatas=[{"user_id": self.user_id, "category": category,
                        "timestamp": datetime.now().isoformat()}],
            ids=[chunk_id],
        )
        return chunk_id

    def recall(self, query: str, top_k: int = 3) -> list:
        results  = self.collection.query(query_texts=[query], n_results=top_k)
        memories = results["documents"][0] if results["documents"] else []
        print(f"  [Memory] Recalled {len(memories)} memory/memories.")
        return memories

    def build_context(self, query: str) -> str:
        memories = self.recall(query)
        if not memories:
            return query
        block = "\n".join(f"- {m}" for m in memories)
        return f"[Relevant memories]\n{block}\n\n[Query]\n{query}"


if __name__ == "__main__":
    mem = MemorySystem(user_id="shivansh_01", use_real_db=False)

    print("\n── Storing memories ──")
    mem.store("User is an AIML student at LJ Polytechnic, Ahmedabad.", "profile")
    mem.store("User loves Hindi and Urdu ghazals.",                     "interest")

    print("\n── Context for a query ──")
    print(mem.build_context("Help me with my game project"))
