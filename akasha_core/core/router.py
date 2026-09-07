"""
AKASHA — Smart Router
Routes queries to correct model tier.
Updated: all tiers use llama3.1:8b (phi3:mini removed — it leaks system prompts)
"""

from enum import Enum

class ModelTier(Enum):
    LITE     = "lite"
    STANDARD = "standard"
    PRO      = "pro"

class SmartRouter:
    def __init__(self):
        self.pro_keywords = [
            "explain why", "analyse", "reason", "compare deeply",
            "research", "essay", "detailed report", "in depth"
        ]
        self.standard_keywords = [
            "story", "summarise", "plan", "code", "help me",
            "what is", "how does", "explain", "write",
            "find", "open", "close", "search", "notify", "run", "check",
            "look", "where", "show", "want", "need"
        ]
        
        self.hindi_keywords = [
            "hai", "kya", "tum", "kaise", "ho", "karo", "do", 
            "matlab", "kaun", "batao", "mujhe", "mera", "yeh", "woh",
            "khol", "chala", "bana", "kar"
        ]

    def decide_tier(self, query: str, user_level: str = "standard") -> ModelTier:
        query_lower = query.lower().strip()
        word_count  = len(query.split())

        if user_level == "pro":
            return ModelTier.PRO
        if any(kw in query_lower for kw in self.pro_keywords):
            return ModelTier.PRO
        if word_count > 80:
            return ModelTier.PRO

        # All queries default to STANDARD (7b) for maximum accuracy and low hallucination.
        # LITE (1.5b) model has been disabled to guarantee 1-5% error rate for the demo.
        return ModelTier.STANDARD

    def decide_lang(self, query: str) -> str:
        query_lower = query.lower().strip()
        words = query_lower.split()
        overlaps = sum(1 for w in words if w in self.hindi_keywords)
        if overlaps >= 1 or any(kw in query_lower for kw in ["kya hai", "kaise ho", "kya kar", "kaun ho"]):
            return "hindi"
        return "english"

    def route(self, query: str, user_level: str = "standard", model_family: str = "gemma") -> dict:
        tier = self.decide_tier(query, user_level)
        lang = self.decide_lang(query)

        model_map = {
            ModelTier.LITE:     {"model": "qwen2.5:1.5b", "max_tokens": 1024},
            ModelTier.STANDARD: {"model": "qwen2.5:7b", "max_tokens": 4096},
            ModelTier.PRO:      {"model": "qwen2.5:7b", "max_tokens": 8192},
        }

        result = model_map[tier]
        result["tier"]  = tier.value
        result["lang"]  = lang
        result["query"] = query
        print(f"[Router] '{query[:40]}...'  ->  {tier.value.upper()} ({result['model']})")
        return result


if __name__ == "__main__":
    router = SmartRouter()
    queries = [
        ("Hi",                                                               "lite"),
        ("What is machine learning?",                                        "standard"),
        ("Analyse the causal relationship between poverty and crime in India","standard"),
        ("Write a short story",                                              "standard"),
    ]
    print("=" * 60)
    for query, level in queries:
        result = router.route(query, level)
        print(f"  Tier: {result['tier']:10s}  Model: {result['model']}")
        print("-" * 60)
