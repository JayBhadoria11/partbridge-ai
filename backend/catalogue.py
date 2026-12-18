"""Loads the part catalogue and builds a TF-IDF index over part names.

TF-IDF (term frequency - inverse document frequency) turns text into numbers
where rare, specific pieces of text count more than common ones. We use
character n-grams (pieces of 2-4 letters) so that spelling variants such as
"thermocouple" / "thermo couple" / "TC" still overlap.
"""
import csv
import json
import os

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def _load():
    items = []
    with open(os.path.join(DATA, "catalogue.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["specs"] = json.loads(row["specs"])
            row["aliases"] = [a for a in row["aliases"].split("|") if a]
            items.append(row)
    return items


CATALOGUE = _load()
BY_PART = {c["part_no"]: c for c in CATALOGUE}
BEARING_BASES = {c["part_no"] for c in CATALOGUE if c["category"] == "bearing" and "-" not in c["part_no"]}

_docs = [f"{c['part_no']} {c['name']} " + " ".join(c["aliases"]) for c in CATALOGUE]
_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
_matrix = _vectorizer.fit_transform(_docs)


def tfidf_best(text, allowed_parts=None, k=3):
    """Return [(part_no, cosine similarity)] best first, optionally limited to allowed_parts."""
    sims = cosine_similarity(_vectorizer.transform([text]), _matrix)[0]
    ranked = sorted(range(len(CATALOGUE)), key=lambda i: -sims[i])
    out = []
    for i in ranked:
        pn = CATALOGUE[i]["part_no"]
        if allowed_parts is not None and pn not in allowed_parts:
            continue
        out.append((pn, float(sims[i])))
        if len(out) >= k:
            break
    return out


def text_similarity(query, texts):
    """Cosine similarity between one query and a list of texts (fit on the fly; lists are small)."""
    if not texts:
        return []
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True)
    m = vec.fit_transform([query] + list(texts))
    return [float(x) for x in cosine_similarity(m[0], m[1:])[0]]
