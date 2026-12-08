"""
Hinglish Grammar & Tone Polisher for AKASHA.
Automatically cleans up LLM output: fixes gender mismatches, removes clownish translations,
and ensures authentic Indian conversational flow.

AKASHA is female (her voice is a woman's), so first-person verbs are made feminine:
"main kar sakta hoon" -> "main kar sakti hoon", "karunga" -> "karungi", "सकता हूं" -> "सकती हूं".
(Until 8 Dec 2026 this file did the opposite and turned her replies male.)
"""

import re

class HinglishPolisher:
    # Phrases to clean or rewrite
    REPLACEMENTS = {
        # Typos & weird translations
        r'\bbaap cheez karengi\b': 'ek number demo dungi',
        r'\bbaap cheez karunga\b': 'ek number demo dungi',
        r'\bbaap cheez\b': 'ek number cheez',
        r'\bchaliye\b': 'chahiye',
        r'\bbinaalaa\b': 'bhai',
        r'\bmujhse help karunga\b': 'teri help karungi',
        r'\bmain tujhse help karunga\b': 'main teri full help karungi',
        r'\baapki work kuch mast banate rahega\b': 'tera kaam ekdum smooth rakhenge',
        r'\bmain tujhse kuch bahut jaanti hoon\b': 'mujhe tere setup ke baare me sab pata hai',
        r'\bsoch paata hoon\b': 'soch sakti hoon',
        r'\bAkash here\b': 'AKASHA here',
        r'\bmain akash hoon\b': 'main AKASHA hoon',
    }

    # First-person masculine -> feminine. Only forms that are ALWAYS "I" ("...ta hoon", "raha hoon", "...unga"), so
    # "tu karta hai" / "wo karega" (other people) are left alone.
    FEMININE = [
        (r'\b(\w+?)ta(\s+)(hoon|hun|hu|hoo)\b', r'\1ti\2\3'),        # karta hoon -> karti hoon
        (r'\braha(\s+)(hoon|hun|hu|hoo)\b', r'rahi\1\2'),            # kar raha hoon -> kar rahi hoon
        (r'\bgaya(\s+)(hoon|hun|hu|hoo)\b', r'gayi\1\2'),            # aa gaya hoon -> aa gayi hoon
        (r'(?-i:\b([a-z]+?)(u|oo)nga\b)', r'\1\2ngi'),               # karunga -> karungi (lower case only: not "Sunga")
        # "main help karengi" -> "karungi" (not "main aur tu milke karenge": that's "we")
        (r'\b(main|mai)\b((?:(?!\b(?:aur|hum|tum|tu|saath|milke|sab)\b)[^.!?\n]){0,25}?)\bkar(?:engi|enge)\b',
         r'\1\2karungi'),
        (r'(\S+)ता(\s+)(हूं|हूँ|हू)', r'\1ती\2\3'),                   # सकता हूं -> सकती हूं
        (r'रहा(\s+)(हूं|हूँ|हू)', r'रही\1\2'),                         # रहा हूं -> रही हूं
        (r'गया(\s+)(हूं|हूँ|हू)', r'गयी\1\2'),
        (r'(ूं|ूँ)गा(?![ऀ-ॿ])', r'\1गी'),                   # करूंगा -> करूंगी
    ]

    FORBIDDEN_ENDINGS = [
        r'Kya kuch aur chahiye\??',
        r'Kya khushi ho\??',
        r'Kya kuch aur batao\??',
        r'Kya aapko aur sahayata chahiye\??',
        r'Aapko kya lagta hai\??'
    ]

    @classmethod
    def feminine(cls, text: str) -> str:
        for pattern, repl in cls.FEMININE:
            text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
        return text

    @classmethod
    def polish(cls, text: str) -> str:
        if not text:
            return text

        polished = text

        # 1. Apply regex replacements for broken grammar
        for pattern, replacement in cls.REPLACEMENTS.items():
            polished = re.sub(pattern, replacement, polished, flags=re.IGNORECASE)
        polished = cls.feminine(polished)

        # 2. Strip robotic question endings
        for ending in cls.FORBIDDEN_ENDINGS:
            polished = re.sub(ending, '', polished, flags=re.IGNORECASE).strip()

        # 3. Clean up double spaces or dangling punctuation (newlines are kept, so lists stay lists)
        polished = re.sub(r'[ \t]{2,}', ' ', polished)
        polished = re.sub(r'—\s*—', '—', polished)
        polished = polished.strip().rstrip('—').strip()

        return polished
