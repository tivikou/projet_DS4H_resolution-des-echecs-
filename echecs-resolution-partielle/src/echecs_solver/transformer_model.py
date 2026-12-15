"""Optional Transformer encoder-decoder for sequence-to-sequence tasks."""

import math

import torch
import torch.nn as nn


class TransformerModel(nn.Module):
    def __init__(
        self,
        vocab_size: int,
        pad_id: int,
        d_model: int = 512,
        nhead: int = 8,
        num_encoder_layers: int = 6,
        num_decoder_layers: int = 6,
        dim_feedforward: int = 2048,
        dropout: float = 0.1,
        max_len: int = 100,
    ) -> None:
        super().__init__()
        if vocab_size <= 0:
            raise ValueError("vocab_size doit etre strictement positif")
        if not 0 <= pad_id < vocab_size:
            raise ValueError("pad_id doit etre compris entre 0 et vocab_size - 1")
        if max_len <= 0:
            raise ValueError("max_len doit etre strictement positif")

        self.pad_id = pad_id
        self.max_len = max_len
        self.embedding = nn.Embedding(vocab_size, d_model, padding_idx=pad_id)
        self.embedding_scale = math.sqrt(d_model)
        self.register_buffer(
            "positional_encoding",
            self._make_positional_encoding(max_len, d_model),
            persistent=False,
        )
        self.embedding_dropout = nn.Dropout(dropout)
        self.transformer = nn.Transformer(
            d_model=d_model,
            nhead=nhead,
            num_encoder_layers=num_encoder_layers,
            num_decoder_layers=num_decoder_layers,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.fc_out = nn.Linear(d_model, vocab_size, bias=False)
        self.fc_out.weight = self.embedding.weight

    @staticmethod
    def _make_positional_encoding(max_len: int, d_model: int) -> torch.Tensor:
        positions = torch.arange(max_len, dtype=torch.float32).unsqueeze(1)
        frequencies = torch.exp(
            torch.arange(0, d_model, 2, dtype=torch.float32)
            * (-math.log(10000.0) / d_model)
        )
        encoding = torch.zeros(max_len, d_model)
        encoding[:, 0::2] = torch.sin(positions * frequencies)
        encoding[:, 1::2] = torch.cos(
            positions * frequencies[: encoding[:, 1::2].shape[1]]
        )
        return encoding.unsqueeze(0)

    def forward(self, src: torch.Tensor, tgt: torch.Tensor) -> torch.Tensor:
        if src.ndim != 2 or tgt.ndim != 2:
            raise ValueError("src et tgt doivent avoir la forme (batch, sequence)")
        if src.size(0) != tgt.size(0):
            raise ValueError("src et tgt doivent avoir la meme taille de batch")
        if src.size(1) > self.max_len or tgt.size(1) > self.max_len:
            raise ValueError(f"les sequences ne peuvent pas depasser {self.max_len} tokens")

        src_pad_mask = src.eq(self.pad_id)
        tgt_pad_mask = tgt.eq(self.pad_id)
        tgt_mask = torch.triu(
            torch.ones(
                tgt.size(1),
                tgt.size(1),
                dtype=torch.bool,
                device=tgt.device,
            ),
            diagonal=1,
        )

        src_emb = self._embed(src)
        tgt_emb = self._embed(tgt)
        output = self.transformer(
            src_emb,
            tgt_emb,
            tgt_mask=tgt_mask,
            src_key_padding_mask=src_pad_mask,
            tgt_key_padding_mask=tgt_pad_mask,
            memory_key_padding_mask=src_pad_mask,
        )
        return self.fc_out(output)

    def _embed(self, tokens: torch.Tensor) -> torch.Tensor:
        embeddings = self.embedding(tokens) * self.embedding_scale
        positions = self.positional_encoding[:, : tokens.size(1)].to(
            dtype=embeddings.dtype
        )
        return self.embedding_dropout(embeddings + positions)
