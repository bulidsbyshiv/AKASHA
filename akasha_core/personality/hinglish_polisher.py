"""
Hinglish Grammar & Tone Polisher for AKASHA.
Automatically cleans up LLM output: fixes gender mismatches, removes clownish translations,
and ensures authentic Indian conversational flow.
"""

import re

class HinglishPolisher:
    # Phrases to clean or rewrite
    REPLACEMENTS = {
        # Typos & weird translations
        r'\bbaap cheez karengi\b': 'ek number demo dunga',
        r'\bbaap cheez karunga\b': 'ek number demo dunga',
        r'\bbaap cheez\b': 'ek number cheez',
        r'\bkarengi\b': 'karunga',
        r'\bjaanti hoon\b': 'jaanta hoon',
        r'\bchaliye\b': 'chahiye',
        r'\bbinaalaa\b': 'bhai',
        r'\bmujhse help karunga\b': 'teri help karunga',
        r'\bmain tujhse help karunga\b': 'main teri full help karunga',
        r'\baapki work kuch mast banate rahega\b': 'tera kaam ekdum smooth rakhenge',
        r'\bmain tujhse kuch bahut jaanti hoon\b': 'mujhe tere setup ke baare me sab pata hai',
        r'\bsoch paata hoon\b': 'soch sakta hoon',
        r'\bAkash here\b': 'AKASHA here',
        r'\bmain akash hoon\b': 'main AKASHA hoon',
    }

    FORBIDDEN_ENDINGS = [
        r'Kya kuch aur chahiye\??',
        r'Kya khushi ho\??',
        r'Kya kuch aur batao\??',
        r'Kya aapko aur sahayata chahiye\??',
        r'Aapko kya lagta hai\??',
        r'How can I assist you today\??',
        r'How can I help you today\??',
        r'How can I help you\??',
        r'What else can I do\??',
        r'Kya main kuch help kar sakta hai\??',
        r'Kya main kuch help kar sakta hoon\??',
        r'Kya main kuch help kar sakti hoon\??',
        r'Is there anything else I can help you with\??',
        r'Could you please clarify your request\??',
        r'What can I do for you\??'
    ]

    @classmethod
    def polish(cls, text: str) -> str:
        if not text:
            return text
            
        polished = text
        
        # 1. Apply regex replacements for broken grammar
        for pattern, replacement in cls.REPLACEMENTS.items():
            polished = re.sub(pattern, replacement, polished, flags=re.IGNORECASE)
            
        # 2. Strip robotic question endings
        for ending in cls.FORBIDDEN_ENDINGS:
            polished = re.sub(ending, '', polished, flags=re.IGNORECASE).strip()
            
        # 3. Clean up double spaces or dangling punctuation
        polished = re.sub(r'\s{2,}', ' ', polished)
        polished = re.sub(r'—\s*—', '—', polished)
        polished = polished.strip().rstrip('—').strip()
        
        return polished
