"""
Persistent Memory System using RAG (Retrieval-Augmented Generation)
Stores user history and retrieves relevant context for each query.
Install for real use: pip install chromadb sentence-transformers
"""

import hashlib
import os
import sys
import uuid
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config


class _StubCollection:
    """Mimics ChromaDB so you can test without installing anything."""
    def __init__(self): self._store = {}
    def count(self): return len(self._store)
    def add(self, documents, metadatas, ids):
        for doc, meta, id_ in zip(documents, metadatas, ids):
            self._store[id_] = {"doc": doc, "meta": meta}
    def query(self, query_texts, n_results=3):
        items = list(self._store.values())[-n_results:]
        return {"documents": [[i["doc"] for i in items]],
                "metadatas": [[i["meta"] for i in items]]}


class MemorySystem:
    def __init__(self, user_id: str, use_real_db: bool = False):
        self.user_id   = user_id
        self.timestamp = datetime.now().isoformat()

        self.client = None
        if use_real_db:
            try:
                import chromadb
                self.client     = chromadb.PersistentClient(path=config.CHROMA_DIR)
                self.collection = self.client.get_or_create_collection(
                    name=self._collection_name(),
                    metadata={"hnsw:space": "cosine"}
                )
            except Exception as e:
                print(f"[MemorySystem] ChromaDB unavailable ({e.__class__.__name__}: {e}) — using in-RAM memory.")
                self.client = None
                self.collection = _StubCollection()
        else:
            print("[MemorySystem] Running in stub mode — no real DB needed.")
            self.collection = _StubCollection()

    def _collection_name(self) -> str:
        safe = "".join(c for c in str(self.user_id).lower() if c.isalnum() or c in "-_") or "guest"
        return f"user_{safe}"[:60].ljust(3, "_")

    def wipe(self) -> int:
        """Erase this user's long-term memory (vector store + profile facts)."""
        n = 0
        try:
            if self.client is not None:
                n = self.collection.count()
                self.client.delete_collection(self._collection_name())
                self.collection = self.client.get_or_create_collection(
                    name=self._collection_name(), metadata={"hnsw:space": "cosine"})
            else:
                n = len(getattr(self.collection, "_store", {}))
                self.collection = _StubCollection()
        except Exception as e:
            print(f"  [Memory] wipe error: {e}")
        profile = self._load_profile()
        n += len(profile.get("facts", []))
        profile["facts"] = []
        self._save_profile(profile)
        return n

    def _get_profile_path(self) -> str:
        import os
        safe_id = "".join(c for c in str(self.user_id).lower() if c.isalnum() or c in ("-", "_")) or "guest"
        profiles_dir = os.path.join(config.DATA_DIR, "profiles")
        os.makedirs(profiles_dir, exist_ok=True)
        return os.path.join(profiles_dir, f"{safe_id}.json")

    def _load_profile(self) -> dict:
        import os, json
        path = self._get_profile_path()
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        
        # Check backwards-compatible legacy path for Shivansh
        safe_id = "".join(c for c in str(self.user_id).lower() if c.isalnum() or c in ("-", "_"))
        if "shivansh" in safe_id:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            legacy_path = os.path.join(base_dir, "data", "user_profile.json")
            if os.path.exists(legacy_path):
                try:
                    with open(legacy_path, "r", encoding="utf-8") as f:
                        return json.load(f)
                except Exception:
                    pass

        try:
            try:
                from personality.honesty_layer import get_user_profile
            except ImportError:
                from akasha_core.personality.honesty_layer import get_user_profile
            cfg = get_user_profile(self.user_id)
            profile_data = {
                "name": cfg["name"],
                "role": cfg["role"],
                "about": cfg["short_desc"],
                "facts": [f"Tone mode: {cfg['tone_badge']}"]
            }
            if cfg["id"] == "shivansh":
                profile_data["device"] = "ASUS ROG Strix G16 Laptop (Intel Core i7-14650HX, NVIDIA RTX 5050 Laptop GPU, 16GB RAM)"
            return profile_data
        except Exception:
            return {
                "name": str(self.user_id).capitalize(),
                "role": "User",
                "about": "User of AKASHA",
                "facts": []
            }

    def _save_profile(self, profile: dict):
        import os, json
        path = self._get_profile_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"  [Memory] Error saving user profile: {e}")

    def remember_user_fact(self, fact: str):
        profile = self._load_profile()
        facts = profile.setdefault("facts", [])
        if fact not in facts:
            facts.append(fact)
            self._save_profile(profile)
            print(f"  [Memory] Added permanent fact to profile: {fact}")
        return self.store(fact, category="user_fact")

    def get_nickname(self) -> str:
        return str(self._load_profile().get("nickname", "") or "")

    def set_nickname(self, nickname: str) -> str:
        """What AKASHA calls the user (Settings → Nickname). Saved in the user's profile; "" removes it."""
        import re
        nick = re.sub(r'[\x00-\x1f<>{}\[\]"`\\]', "", str(nickname or "")).strip()[:30]
        profile = self._load_profile()
        profile["nickname"] = nick
        self._save_profile(profile)
        return nick

    def get_profile_summary(self) -> str:
        p = self._load_profile()
        name = p.get("name", self.user_id)
        role = p.get("role", "User")
        facts = p.get("facts", [])
        
        lines = [
            "USER PROFILE (ACTIVE):",
            f"- Name: {name}",
            f"- Role: {role}",
        ]
        if p.get("nickname"):
            lines.append(f"- Likes to be called: {p['nickname']} (use this name when you address them)")
        if p.get("device"):
            lines.append(f"- Device/Hardware: {p['device']}")
        if facts:
            lines.append("- Facts about the User:")
            for f in facts[-8:]:
                lines.append(f"  * {f}")
        return "\n".join(lines)

    def _make_id(self, text: str) -> str:
        # uuid suffix: the same sentence said twice in one session no longer collides
        return hashlib.md5(text.encode()).hexdigest()[:8] + "-" + uuid.uuid4().hex[:8]

    def store(self, text: str, category: str = "conversation"):
        if category in ["user_fact", "profile", "fact"]:
            profile = self._load_profile()
            facts = profile.setdefault("facts", [])
            if text not in facts:
                facts.append(text)
                self._save_profile(profile)

        chunk_id = self._make_id(text)
        try:
            self.collection.add(
                documents=[text],
                metadatas=[{"user_id": self.user_id, "category": category,
                            "timestamp": datetime.now().isoformat()}],
                ids=[chunk_id],
            )
        except Exception:
            pass
        return chunk_id

    def recall(self, query: str, top_k: int = 3) -> list:
        try:
            count = self.collection.count() if hasattr(self.collection, "count") else top_k
            if not count:
                return []
            results  = self.collection.query(query_texts=[query], n_results=min(top_k, count))
            memories = results["documents"][0] if results["documents"] else []
            print(f"  [Memory] Recalled {len(memories)} memory/memories.")
            return memories
        except Exception:
            return []

    def build_context(self, query: str) -> str:
        profile_block = self.get_profile_summary()
        memories = self.recall(query)
        
        relevant_mems = [m for m in memories if not m.startswith("User ID:")]
        # What this turn used, for the UI's "memory used" panel (profile lines are not memories)
        self.last_recalled = [m for m in relevant_mems if not m.startswith("User Profile:")]
        if relevant_mems:
            mem_block = "\n".join(f"- {m}" for m in relevant_mems)
            return f"{profile_block}\n\n[Recent Relevant History]\n{mem_block}\n\n[Query]\n{query}"
        return f"{profile_block}\n\n[Query]\n{query}"


if __name__ == "__main__":
    mem = MemorySystem(user_id="shivansh_01", use_real_db=False)

    print("\n── Storing memories ──")
    mem.store("User is an AIML student at LJ Polytechnic, Ahmedabad.", "profile")
    mem.store("User loves Hindi and Urdu ghazals.",                     "interest")

    print("\n── Context for a query ──")
    print(mem.build_context("Help me with my game project"))
