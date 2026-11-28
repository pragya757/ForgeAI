import os
import hashlib
import numpy as np
from typing import List

# Only enforce offline mode if explicitly requested by the environment
if os.getenv("OFFLINE_MODE", "0").lower() in ("1", "true"):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# Standard conversational stop words that dilute query-document matching
RETRIEVAL_STOPWORDS = {
    "what", "is", "the", "for", "each", "a", "an", "and", "or", "in", "on", "at",
    "to", "of", "by", "with", "from", "does", "do", "are", "can", "you", "how",
    "much", "which", "when", "where", "please", "tell", "me", "about"
}

class EmbeddingModel:
    """Wrapper around SentenceTransformer with macOS thread safety and robust deterministic fallback."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None
        self._dim = 384

    def _load_model(self):
        if self._model is None:
            try:
                import torch
                torch.set_num_threads(1)
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name, device="cpu")
                # Handle method rename in latest sentence_transformers
                if hasattr(self._model, "get_embedding_dimension"):
                    self._dim = self._model.get_embedding_dimension()
                elif hasattr(self._model, "get_sentence_embedding_dimension"):
                    self._dim = self._model.get_sentence_embedding_dimension()
                else:
                    self._dim = 384
            except Exception:
                # Deterministic fallback
                self._model = "fallback"
                self._dim = 384

    @property
    def dimension(self) -> int:
        self._load_model()
        return self._dim

    def encode(self, texts: List[str]) -> np.ndarray:
        self._load_model()
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)

        if self._model != "fallback":
            try:
                embeddings = self._model.encode(
                    texts,
                    device="cpu",
                    batch_size=4,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                    normalize_embeddings=True
                )
                return np.ascontiguousarray(embeddings, dtype=np.float32)
            except Exception:
                pass

        # Robust, deterministic MD5-based feature hashing fallback
        vectors = []
        for t in texts:
            vec = np.zeros(self.dimension, dtype=np.float32)
            # Tokenize, strip punctuation and filter conversational stopwords
            raw_words = [w.strip("?,.:;!\"'()[]{}").lower() for w in t.split()]
            words = [w for w in raw_words if len(w) > 1 and w not in RETRIEVAL_STOPWORDS]

            # 1. Unigram word hashing with MD5 (reproducible across processes and seeds)
            for w in words:
                h = int(hashlib.md5(w.encode("utf-8")).hexdigest(), 16) % self.dimension
                vec[h] += 2.0

            # 2. Character trigram hashing for morphological and partial matching
            clean_text = " ".join(words)
            if len(clean_text) >= 3:
                for i in range(len(clean_text) - 2):
                    tri = clean_text[i:i+3]
                    h_tri = int(hashlib.md5(tri.encode("utf-8")).hexdigest(), 16) % self.dimension
                    vec[h_tri] += 0.5

            norm = np.linalg.norm(vec)
            if norm > 0:
                vec /= norm
            vectors.append(vec)
        return np.ascontiguousarray(np.array(vectors), dtype=np.float32)
