"""Offline CPU E5 adapter. Optional ML imports occur only during explicit loading."""

import math
from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from typing import Protocol

from app.rag.contracts import Contract, Digest, Embedding, EmbeddingModel, RAGError
from app.rag.storage_paths import safe_path

REVIEWED_ARTIFACTS = {
    "config.json": "69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959",
    "model.safetensors": "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477",
    "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
    "special_tokens_map.json": "d05497f1da52c5e09554c0cd874037a083e1dc1b9cfd48034d1c717f1afc07a7",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "tokenizer_config.json": "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b",
}
MAX_BATCH = 16
MODEL = EmbeddingModel(
    model_id="intfloat:multilingual-e5-small",
    model_revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
    dimensions=384,
)


class Artifact(Contract):
    name: str
    sha256: Digest


@dataclass(frozen=True)
class ModelArtifacts:
    """Provided by trusted deployment configuration, outside the model directory."""

    revision: str
    files: tuple[Artifact, ...]


class Encoder(Protocol):
    def __call__(self, texts: tuple[str, ...]) -> object: ...


def _items(value: object) -> tuple:
    if isinstance(value, (list, tuple)):
        return tuple(value)
    # NumPy arrays and CPU tensors can expose native scalars through tolist().
    convert = getattr(value, "tolist", None)
    if not callable(convert):
        raise ValueError("Invalid embedding output")
    converted = convert()
    if not isinstance(converted, (list, tuple)):
        raise ValueError("Invalid embedding output")
    return tuple(converted)


def validate_vector(raw: object, dimensions: int) -> Embedding:
    items = _items(raw)
    if len(items) != dimensions:
        raise ValueError("Invalid vector dimension")
    if any(isinstance(v, bool) or not isinstance(v, Real) for v in items):
        raise ValueError("Invalid embedding scalar")
    values = tuple(float(v) for v in items)
    if any(not math.isfinite(v) for v in values) or not any(values):
        raise ValueError("Invalid vector values")
    return values


class E5Embedder:
    """Dedicated query and passage methods. The legacy embed method is query-only."""

    model = MODEL

    def __init__(self, encode: Encoder) -> None:
        self._encode = encode
        self._verified_local = False

    @property
    def verified_local(self) -> bool:
        return self._verified_local

    @classmethod
    def from_local(
        cls,
        directory: Path,
        manifest: ModelArtifacts,
        *,
        supervisor_checked_volume: Path | None = None,
    ):
        from hashlib import file_digest

        try:
            if not directory.is_absolute() or manifest.revision != MODEL.model_revision:
                raise ValueError("Invalid local model configuration")
            root = safe_path(directory, supervisor_checked_volume=supervisor_checked_volume)
            entries = {item.name: item.sha256 for item in manifest.files}
            required = {"config.json", "tokenizer.json", "model.safetensors"}
            if len(entries) != len(manifest.files) or entries != REVIEWED_ARTIFACTS:
                raise ValueError("Incomplete model artifacts")
            if {item.name for item in root.iterdir()} != entries.keys():
                raise ValueError("Unverified model artifacts")
            for name, digest in entries.items():
                if name not in required | {
                    "tokenizer_config.json",
                    "special_tokens_map.json",
                    "sentencepiece.bpe.model",
                    "added_tokens.json",
                }:
                    raise ValueError("Unexpected model artifact")
                with safe_path(
                    root / name,
                    regular_file=True,
                    supervisor_checked_volume=supervisor_checked_volume,
                ).open("rb") as file:
                    if file_digest(file, "sha256").hexdigest() != digest:
                        raise ValueError("Model artifact digest mismatch")

            import torch
            from transformers import AutoModel, AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(
                str(root), local_files_only=True, trust_remote_code=False
            )
            model = (
                AutoModel.from_pretrained(
                    str(root), local_files_only=True, trust_remote_code=False, use_safetensors=True
                )
                .to("cpu")
                .eval()
            )
        except Exception:
            raise RAGError("adapter_unavailable") from None

        def encode(texts: tuple[str, ...]) -> object:
            batch = tokenizer(
                list(texts), padding=True, truncation=True, max_length=512, return_tensors="pt"
            )
            with torch.inference_mode():
                hidden = model(**batch).last_hidden_state
                mask = batch["attention_mask"].unsqueeze(-1)
                pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
                return torch.nn.functional.normalize(pooled, dim=1)

        result = cls(encode)
        result._verified_local = True
        return result

    def _embed(self, texts: tuple[str, ...], prefix: str) -> tuple[Embedding, ...]:
        if type(texts) is not tuple or not 1 <= len(texts) <= MAX_BATCH:
            raise RAGError("invalid_input")
        inputs = []
        for text in texts:
            if type(text) is not str or not 1 <= len(text.strip()) <= 4096:
                raise RAGError("invalid_input")
            value = text.strip()
            if value.startswith(("query:", "passage:")):
                raise RAGError("invalid_input")
            inputs.append(f"{prefix}: {value}")
        try:
            raw = self._encode(tuple(inputs))
        except Exception:
            raise RAGError("adapter_unavailable") from None
        try:
            rows = _items(raw)
            if len(rows) != len(inputs):
                raise ValueError("Invalid embedding cardinality")
            return tuple(validate_vector(row, self.model.dimensions) for row in rows)
        except Exception:
            raise RAGError("invalid_adapter_output") from None

    def embed_query(self, text: str) -> Embedding:
        return self._embed((text,), "query")[0]

    def embed_passages(self, texts: tuple[str, ...]) -> tuple[Embedding, ...]:
        return self._embed(texts, "passage")

    def embed(self, texts: tuple[str, ...]) -> tuple[Embedding, ...]:
        return self._embed(texts, "query")
