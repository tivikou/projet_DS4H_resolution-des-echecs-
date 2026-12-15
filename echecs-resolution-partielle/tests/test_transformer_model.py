import pytest

torch = pytest.importorskip("torch")
import torch.nn as nn

from echecs_solver.transformer_model import TransformerModel


class CaptureTransformer(nn.Module):
    def forward(self, src, tgt, **kwargs):
        self.kwargs = kwargs
        return tgt


def test_forward_masque_padding_source_cible_et_causalite():
    model = TransformerModel(
        vocab_size=12,
        pad_id=0,
        d_model=8,
        nhead=2,
        num_encoder_layers=1,
        num_decoder_layers=1,
        dim_feedforward=16,
        dropout=0,
        max_len=5,
    )
    capture = CaptureTransformer()
    model.transformer = capture
    src = torch.tensor([[2, 0, 0]])
    tgt = torch.tensor([[3, 4, 0]])

    logits = model(src, tgt)

    assert logits.shape == (1, 3, 12)
    assert torch.equal(capture.kwargs["src_key_padding_mask"], src.eq(0))
    assert torch.equal(capture.kwargs["memory_key_padding_mask"], src.eq(0))
    assert torch.equal(capture.kwargs["tgt_key_padding_mask"], tgt.eq(0))
    assert torch.equal(
        capture.kwargs["tgt_mask"],
        torch.tensor(
            [[False, True, True], [False, False, True], [False, False, False]]
        ),
    )


def test_forward_refuse_sequences_plus_longues_que_position_encoding():
    model = TransformerModel(
        vocab_size=8,
        pad_id=0,
        d_model=8,
        nhead=2,
        num_encoder_layers=1,
        num_decoder_layers=1,
        max_len=2,
    )

    with pytest.raises(ValueError, match="ne peuvent pas depasser"):
        model(torch.tensor([[1, 2, 3]]), torch.tensor([[1]]))


def test_forward_reel_produit_logits_et_ne_consulte_pas_les_tokens_futurs():
    model = TransformerModel(
        vocab_size=10,
        pad_id=0,
        d_model=8,
        nhead=2,
        num_encoder_layers=1,
        num_decoder_layers=1,
        dim_feedforward=16,
        dropout=0,
        max_len=4,
    ).eval()
    src = torch.tensor([[1, 2, 0]])
    tgt_a = torch.tensor([[3, 4]])
    tgt_b = torch.tensor([[3, 5]])

    with torch.no_grad():
        logits_a = model(src, tgt_a)
        logits_b = model(src, tgt_b)

    assert logits_a.shape == (1, 2, 10)
    torch.testing.assert_close(logits_a[:, 0], logits_b[:, 0])
