"""Pick the few KB entries relevant to a question, instead of sending the whole KB.

Method: BM25, the standard keyword-ranking formula used by search engines.
Each KB entry is searched as its `text` plus its `keywords` (the keywords carry
synonyms and Hinglish words like "kitne din chalega").
"""
import glob
import math
import re
from collections import Counter

import yaml

TOP_K = 3          # send at most this many entries
MIN_SCORE = 1.0    # entries scoring below this are treated as not relevant
MEDICAL_ENTRY_ID = "kb-003"

# Words that carry no meaning for matching. Includes common Hinglish fillers.
STOPWORDS = {
    # English
    "a", "an", "the", "is", "are", "am", "was", "were", "be", "been", "do", "does", "did",
    "i", "me", "my", "you", "your", "we", "our", "it", "its", "this", "that", "to", "of",
    "in", "on", "at", "for", "with", "and", "or", "can", "could", "should", "would", "will",
    "what", "which", "who", "how", "there", "any", "have", "has", "please", "hi", "hello",
    # Hinglish
    "hai", "hain", "ho", "ka", "ki", "ke", "ko", "mein", "me", "se", "aur", "kya", "bhai", "ji",
}

# BM25 tuning constants (the usual defaults).
K1 = 1.5   # how quickly repeated words stop adding score
B = 0.75   # how much long entries are penalised


def tokenize(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS]


def load_kb(folder="kb"):
    entries = []
    for path in sorted(glob.glob(f"{folder}/*.yaml")):
        entries.extend(yaml.safe_load(open(path, encoding="utf-8")))
    return entries


class Retriever:
    def __init__(self, entries):
        self.entries = entries
        self.docs = [tokenize(e["text"] + " " + " ".join(e["keywords"])) for e in entries]
        self.avg_len = sum(len(d) for d in self.docs) / len(self.docs)
        # Document frequency: in how many entries does each word appear?
        df = Counter(word for doc in self.docs for word in set(doc))
        n = len(self.docs)
        # Rare words get a high weight, common words a low one.
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}
        medical = next(e for e in entries if e["id"] == MEDICAL_ENTRY_ID)
        self.medical_entry = medical
        self.medical_phrases = [k.lower() for k in medical["keywords"]]

    def scores(self, question):
        """BM25 score of every entry for this question."""
        query = tokenize(question)
        result = []
        for doc in self.docs:
            tf = Counter(doc)
            score = 0.0
            for word in query:
                if word not in tf:
                    continue
                f = tf[word]
                score += self.idf[word] * f * (K1 + 1) / (f + K1 * (1 - B + B * len(doc) / self.avg_len))
            result.append(score)
        return result

    def is_medical(self, question):
        """True if the question contains any of kb-003's keywords as a whole word/phrase."""
        text = question.lower()
        return any(re.search(rf"\b{re.escape(p)}\b", text) for p in self.medical_phrases)

    def retrieve(self, question):
        """Return up to TOP_K relevant entries, best first. Always includes kb-003 for medical questions."""
        ranked = sorted(zip(self.scores(question), self.entries), key=lambda pair: -pair[0])
        chosen = [entry for score, entry in ranked if score >= MIN_SCORE][:TOP_K]
        if self.is_medical(question) and self.medical_entry not in chosen:
            chosen = [self.medical_entry] + chosen[: TOP_K - 1]
        return chosen
