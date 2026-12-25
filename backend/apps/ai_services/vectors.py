import hashlib
import math
import re
from typing import Sequence

VECTOR_DIM = 384

# Semantic synonym clusters so local embeddings align equivalent concepts
SEMANTIC_SYNONYM_GROUPS: dict[str, list[str]] = {
    "concept_salary": [
        "salary", "compensation", "ctc", "pay", "package", "remuneration", "stipend",
        "expected salary", "desired salary", "expected ctc", "salary expectation", "lpa",
    ],
    "concept_current_salary": ["current ctc", "current salary", "present salary", "last drawn"],
    "concept_notice_period": [
        "notice period", "join", "joining", "availability", "start date", "how soon", "available to start",
        "immediately available", "earliest start",
    ],
    "concept_location": [
        "location", "city", "relocate", "relocation", "willing to relocate", "preferred location",
        "current city", "base location", "onsite", "hybrid", "remote",
    ],
    "concept_work_auth": [
        "work authorization", "authorized to work", "visa", "sponsorship", "citizenship",
        "legally authorized", "eligible to work", "require sponsorship", "work permit",
    ],
    "concept_experience": [
        "years of experience", "experience", "yoe", "total experience", "work experience", "fresher",
    ],
    "concept_education": [
        "degree", "cgpa", "gpa", "percentage", "graduation", "university", "college", "b.tech", "btech",
    ],
    "concept_links": ["linkedin", "github", "portfolio", "website", "url", "profile link"],
    "concept_backend": ["backend", "api", "django", "fastapi", "flask", "node", "spring", "microservices", "database"],
    "concept_frontend": ["frontend", "react", "next.js", "typescript", "javascript", "ui", "css", "tailwind"],
    "concept_cloud_devops": ["cloud", "aws", "azure", "gcp", "docker", "kubernetes", "devops", "linux", "ci/cd", "terraform"],
    "concept_ai_data": ["ai", "ml", "machine learning", "llm", "nlp", "data science", "pytorch", "tensorflow"],
}


def _tokenize(text: str) -> list[str]:
    lowered = re.sub(r"[^a-z0-9+.#]+", " ", (text or "").lower())
    return [t for t in lowered.split() if len(t) >= 2]


def _hash_index(token: str, dim: int = VECTOR_DIM) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "big")
    idx = val % dim
    sign = 1.0 if ((val >> 1) & 1) == 0 else -1.0
    return idx, sign


def local_embed_text(text: str) -> list[float]:
    """
    Generate a deterministic 384-dimensional unit vector using semantic concept anchors
    plus word unigrams, bigrams, and character 3-grams. Runs locally with zero external APIs.
    """
    vec = [0.0] * VECTOR_DIM
    if not text or not text.strip():
        return vec

    lowered = text.lower()
    for concept, phrases in SEMANTIC_SYNONYM_GROUPS.items():
        hits = sum(1 for p in phrases if p in lowered)
        if hits:
            idx, _ = _hash_index(concept)
            vec[idx] += 2.5 * min(hits, 3)

    tokens = _tokenize(text)
    for tok in tokens:
        idx, sign = _hash_index(f"w:{tok}")
        vec[idx] += 1.2 * sign

    for i in range(len(tokens) - 1):
        bigram = f"bg:{tokens[i]}_{tokens[i + 1]}"
        idx, sign = _hash_index(bigram)
        vec[idx] += 1.5 * sign

    compact = re.sub(r"\s+", " ", lowered.strip())
    for i in range(max(0, len(compact) - 2)):
        trigram = f"c3:{compact[i:i + 3]}"
        idx, sign = _hash_index(trigram)
        vec[idx] += 0.35 * sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))
