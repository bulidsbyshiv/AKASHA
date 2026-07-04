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
            "what is", "how does", "explain", "write"
        ]

    def decide_tier(self, query: str, user_level: str = "standard") -> ModelTier:
        query_lower = query.lower()
        word_count  = len(query.split())

        if user_level == "pro":
            return ModelTier.PRO
        if any(kw in query_lower for kw in self.pro_keywords):
            return ModelTier.PRO
        if word_count > 80:
            return ModelTier.PRO
        if any(kw in query_lower for kw in self.standard_keywords):
            return ModelTier.STANDARD
        if word_count > 20:
            return ModelTier.STANDARD

        return ModelTier.LITE

    def route(self, query: str, user_level: str = "standard") -> dict:
        tier = self.decide_tier(query, user_level)

        # All tiers use llama3.1:8b — phi3:mini removed (leaks system prompts)
        # Pro tier gets more tokens for deeper responses
        model_map = {
            ModelTier.LITE:     {"model": "gemma4:latest", "max_tokens": 612},
            ModelTier.STANDARD: {"model": "gemma4:latest", "max_tokens": 2048},
            ModelTier.PRO:      {"model": "gemma4:latest", "max_tokens": 5000},
        }

        result = model_map[tier]
        result["tier"]  = tier.value
        result["query"] = query
        print(f"[Router] '{query[:40]}...'  →  {tier.value.upper()} ({result['model']})")
        return result


if __name__ == "__main__":
    router = SmartRouter()
    queries = [
        ("Hi",                                                               "lite"),
        ("What is machine learning?",                                        "standard"),
        ("Analyse the causal relationship between poverty and crime in India","standard"),
        ("Write a short story",                                              "lite"),
    ]
    print("=" * 60)
    for query, level in queries:
        result = router.route(query, level)
        print(f"  Tier: {result['tier']:10s}  Model: {result['model']}")
        print("-" * 60)
