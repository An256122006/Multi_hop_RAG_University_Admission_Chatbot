"""Tests for Deterministic AST Calculator & Strict Citation Mapper guardrails."""

from __future__ import annotations

import pytest

from app.rag.calculator import compute_ptit_tuition_scenarios, safe_eval_math
from app.rag.citation_mapper import build_context_bundle, verify_and_map_citations
from app.rag.vector_store import RetrievedChunk


def test_safe_eval_math_and_blocks_injection():
    assert safe_eval_math("(18 - 4) * 1020000") == 14_280_000.0
    assert safe_eval_math("15 × 1,020,000 + 100000") == 15_400_000.0
    with pytest.raises(ValueError):
        safe_eval_math("__import__('os').system('echo hacked')")


def test_ptit_tuition_calculator_multihop_accuracy():
    q = "Em trúng tuyển ngành Công nghệ thông tin hệ đại trà có IELTS 6.5 thì tổng học phí học kỳ 1 là bao nhiêu?"
    res = compute_ptit_tuition_scenarios(q)
    assert len(res) == 1
    assert res[0]["payable_credits_hk1"] == 14
    assert res[0]["tuition_only_vnd"] == 14_280_000
    assert res[0]["total_with_hk1_exemption_fee"] == "14.380.000 VNĐ"
    assert res[0]["total_with_all_exemption_fees"] == "14.680.000 VNĐ"

    q_clc = "Trúng tuyển CNTT chất lượng cao có IELTS 6.0 thì học phí HK1 bao nhiêu?"
    res_clc = compute_ptit_tuition_scenarios(q_clc)
    assert res_clc[0]["tuition_only_vnd"] == 20_300_000


def test_citation_mapper_strips_hallucinated_tags():
    chunks = [
        RetrievedChunk(
            chunk_id="DOC1::P001::C01",
            parent_id="DOC1::P001",
            text="Đơn giá 1.020.000 VNĐ/TC",
            parent_text="Đơn giá học phí hệ đại trà là 1.020.000 VNĐ/tín chỉ.",
            doc_id="PTIT-TS-2025",
            doc_title="Đề án tuyển sinh PTIT 2025",
            doc_type="admission",
            academic_year="2025-2026",
            section_hierarchy="Chương III → Điều 4",
            page_number=3,
            content_type="table",
            source_url="https://tuyensinh.ptit.edu.vn",
            score=0.91,
        )
    ]
    _, lookup = build_context_bundle(chunks)
    raw = "Học phí là 1.020.000 VNĐ/TC [C1] và thông tin bịa [C99]."
    cleaned, verified = verify_and_map_citations(raw, lookup)

    assert "[C1]" in cleaned
    assert "[C99]" not in cleaned
    assert len(verified) == 1
    assert verified[0].page_number == 3
    assert verified[0].doc_id == "PTIT-TS-2025"
