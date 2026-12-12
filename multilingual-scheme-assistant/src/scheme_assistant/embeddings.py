"""Encode E5 queries and passages in the same multilingual vector space."""

from typing import Literal

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

MODEL = "intfloat/multilingual-e5-small"
REVISION = "fd1525a9fd15316a2d503bf26ab031a61d056e98"


class Encoder:
    """Load the pinned weights once and reuse them across search requests."""

    def __init__(self, device: str = "cpu") -> None:
        self.device = device
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
        self.model = AutoModel.from_pretrained(
            MODEL, revision=REVISION, use_safetensors=True
        ).to(device).eval()

    @torch.inference_mode()
    def encode(
        self, texts: list[str], role: Literal["query", "passage"], batch_size: int = 16
    ) -> np.ndarray:
        """Mean-pool real tokens and normalize each vector for cosine search."""
        if not texts or batch_size < 1 or any(not t.strip() for t in texts):
            raise ValueError("Expected nonempty texts and a positive batch size")
        batches = []
        for start in range(0, len(texts), batch_size):
            batch = [f"{role}: {t.strip()}" for t in texts[start:start + batch_size]]
            inputs = self.tokenizer(
                batch, padding=True, truncation=False, return_tensors="pt"
            )
            if inputs.input_ids.size(1) > 512:
                raise ValueError("E5 limit exceeded. Shorten query or reduce chunk size.")
            inputs = inputs.to(self.device)
            hidden = self.model(**inputs).last_hidden_state
            mask = inputs.attention_mask.unsqueeze(-1)
            means = (hidden * mask).sum(dim=1) / mask.sum(dim=1)
            unit = torch.nn.functional.normalize(means, dim=1)
            batches.append(unit.cpu().numpy())
        vectors = np.ascontiguousarray(np.vstack(batches), dtype=np.float32)
        if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5):
            raise ValueError("Invalid embedding norms")
        return vectors
