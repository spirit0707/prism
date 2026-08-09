import logging
import threading
import warnings

from sentence_transformers import SentenceTransformer
import torch

MODEL_NAME = "intfloat/multilingual-e5-small"
DIM = 384
MAX_CHARS = 4000

_model_lock = threading.Lock()
_model: SentenceTransformer | None = None


def _load_sentence_transformer() -> SentenceTransformer:
    hub_log = logging.getLogger("huggingface_hub")
    tx_log = logging.getLogger("transformers")
    prev_hub, prev_tx = hub_log.level, tx_log.level
    hub_log.setLevel(logging.ERROR)
    tx_log.setLevel(logging.ERROR)
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*[Uu]nauthenticated requests.*")
            return SentenceTransformer(MODEL_NAME, device="cpu")
    finally:
        hub_log.setLevel(prev_hub)
        tx_log.setLevel(prev_tx)


def get_model() -> SentenceTransformer:
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        try:
            torch.set_num_threads(1)
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass
        _model = _load_sentence_transformer()
        return _model


def embed_passage(text: str) -> list[float]:
    prefixed = f"passage: {text[:MAX_CHARS]}"
    vec = get_model().encode(prefixed, normalize_embeddings=True, show_progress_bar=False)
    return vec.tolist()


def embed_query(text: str) -> list[float]:
    prefixed = f"query: {text[:MAX_CHARS]}"
    vec = get_model().encode(prefixed, normalize_embeddings=True, show_progress_bar=False)
    return vec.tolist()
