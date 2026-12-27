"""Safe AST Python Calculator & PTIT Tuition/Credit Deterministic Helper.

Prevents LLM arithmetic hallucinations on multi-hop tuition & credit subtraction problems.
"""

from __future__ import annotations

import ast
import operator
import re
from typing import Any

SAFE_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval_math(expression: str) -> float:
    """Safely evaluate pure numeric arithmetic expressions via AST (no eval/exec)."""
    expr = expression.strip().replace(",", "").replace("×", "*").replace("÷", "/")
    if not expr or len(expr) > 120:
        raise ValueError("Expression is empty or too long.")
    tree = ast.parse(expr, mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_UNARY_OPS:
            return float(SAFE_UNARY_OPS[type(node.op)](_eval(node.operand)))
        if isinstance(node, ast.BinOp) and type(node.op) in SAFE_BINARY_OPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("Exponent too large.")
            return float(SAFE_BINARY_OPS[type(node.op)](left, right))
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")

    return _eval(tree)


def format_vnd(amount: float | int) -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + " VNĐ"


# Structured PTIT 2025-2026 Tuition & Credit lookup synchronized with official raw docs
MAJOR_TUITION_TABLE: dict[str, dict[str, Any]] = {
    "7480201_CLC": {"name": "Công nghệ thông tin (Chất lượng cao)", "hk1_credits": 18, "unit_price": 1_450_000, "hk1_english_credits": 4},
    "7480202_CLC": {"name": "An toàn thông tin (Chất lượng cao)", "hk1_credits": 19, "unit_price": 1_450_000, "hk1_english_credits": 4},
    "7480201_UDU": {"name": "CNTT Định hướng ứng dụng (UDU)", "hk1_credits": 18, "unit_price": 1_350_000, "hk1_english_credits": 4},
    "7480201_VNH": {"name": "CNTT Việt – Nhật (VNH)", "hk1_credits": 18, "unit_price": 1_350_000, "hk1_english_credits": 4},
    "7480201": {"name": "Công nghệ thông tin (Hệ Đại trà)", "hk1_credits": 18, "unit_price": 1_020_000, "hk1_english_credits": 4},
    "7480202": {"name": "An toàn thông tin (Hệ Đại trà)", "hk1_credits": 19, "unit_price": 1_020_000, "hk1_english_credits": 4},
    "7480101": {"name": "Khoa học máy tính (Định hướng KHDL)", "hk1_credits": 18, "unit_price": 1_020_000, "hk1_english_credits": 4},
    "7480107": {"name": "Trí tuệ nhân tạo (AI)", "hk1_credits": 20, "unit_price": 1_470_000, "hk1_english_credits": 4},
    "7329001": {"name": "Công nghệ đa phương tiện", "hk1_credits": 17, "unit_price": 1_020_000, "hk1_english_credits": 4},
}


def compute_ptit_tuition_scenarios(question: str) -> list[dict[str, Any]]:
    """Detect tuition/credit calculation questions and return verified deterministic math steps."""
    lower = question.lower()
    if not any(k in lower for k in ("học phí", "hoc phi", "tổng chi phí", "bao nhiêu tiền", "bao nhieu tien", "đóng bao nhiêu")):
        return []

    # Detect major (specific CLC/UDU/VNH variants first!)
    major_code = None
    if any(k in lower for k in ("7480201_clc", "cntt chất lượng cao", "cntt clc", "công nghệ thông tin chất lượng cao")):
        major_code = "7480201_CLC"
    elif any(k in lower for k in ("7480202_clc", "attt chất lượng cao", "attt clc", "an toàn thông tin chất lượng cao")):
        major_code = "7480202_CLC"
    elif any(k in lower for k in ("7480201_udu", "định hướng ứng dụng", "udu")):
        major_code = "7480201_UDU"
    elif any(k in lower for k in ("7480201_vnh", "việt nhật", "việt – nhật", "vnh")):
        major_code = "7480201_VNH"
    elif any(k in lower for k in ("7480202", "an toàn thông tin", "attt")):
        major_code = "7480202"
    elif any(k in lower for k in ("7480101", "khoa học máy tính", "khmt")):
        major_code = "7480101"
    elif any(k in lower for k in ("7480107", "trí tuệ nhân tạo", "ngành ai")):
        major_code = "7480107"
    elif any(k in lower for k in ("7329001", "đa phương tiện", "cnđpt")):
        major_code = "7329001"
    elif any(k in lower for k in ("7480201", "công nghệ thông tin", "cntt", "kỹ thuật phần mềm")):
        major_code = "7480201"

    if not major_code:
        return []

    info = MAJOR_TUITION_TABLE[major_code]
    hk1_credits = int(info["hk1_credits"])
    unit_price = int(info["unit_price"])

    # Detect IELTS or TOEIC score
    ielts_match = re.search(r"ielts\s*(?:đạt|từ|>=|≥)?\s*(\d(?:\.\d)?)", lower)
    toeic_match = re.search(r"toeic\s*(?:đạt|từ|>=|≥)?\s*(\d{3})", lower)

    exempt_courses: list[str] = []
    exempt_hk1_credits = 0
    total_exempt_credits = 0
    exempt_courses_count = 0

    if ielts_match:
        score = float(ielts_match.group(1))
        if score >= 6.0:
            exempt_courses = ["BAS1157 (4 TC - HK1)", "BAS1158 (4 TC - HK2)", "BAS1159 (4 TC - HK3)", "BAS1160 (2 TC - HK4)"]
            exempt_hk1_credits = 4
            total_exempt_credits = 14
            exempt_courses_count = 4
        elif score >= 5.5:
            exempt_courses = ["BAS1157 (4 TC - HK1)", "BAS1158 (4 TC - HK2)", "BAS1159 (4 TC - HK3)"]
            exempt_hk1_credits = 4
            total_exempt_credits = 12
            exempt_courses_count = 3
        elif score >= 5.0:
            exempt_courses = ["BAS1157 (4 TC - HK1)", "BAS1158 (4 TC - HK2)"]
            exempt_hk1_credits = 4
            total_exempt_credits = 8
            exempt_courses_count = 2
        elif score >= 4.5:
            exempt_courses = ["BAS1157 (4 TC - HK1)"]
            exempt_hk1_credits = 4
            total_exempt_credits = 4
            exempt_courses_count = 1
    elif toeic_match:
        score = int(toeic_match.group(1))
        if score >= 700:
            exempt_courses = ["BAS1157", "BAS1158", "BAS1159", "BAS1160"]
            exempt_hk1_credits = 4
            total_exempt_credits = 14
            exempt_courses_count = 4
        elif score >= 600:
            exempt_courses = ["BAS1157", "BAS1158", "BAS1159"]
            exempt_hk1_credits = 4
            total_exempt_credits = 12
            exempt_courses_count = 3
        elif score >= 500:
            exempt_courses = ["BAS1157", "BAS1158"]
            exempt_hk1_credits = 4
            total_exempt_credits = 8
            exempt_courses_count = 2
        elif score >= 450:
            exempt_courses = ["BAS1157"]
            exempt_hk1_credits = 4
            total_exempt_credits = 4
            exempt_courses_count = 1

    payable_credits = int(safe_eval_math(f"{hk1_credits} - {exempt_hk1_credits}"))
    tuition_hk1 = int(safe_eval_math(f"{payable_credits} * {unit_price}"))
    fee_1_course = int(safe_eval_math("100000 * 1")) if exempt_hk1_credits > 0 else 0
    fee_all_courses = int(safe_eval_math(f"100000 * {exempt_courses_count}"))

    results = [
        {
            "label": f"Tính học phí HK1 ngành {info['name']} ({major_code})",
            "formula": f"({hk1_credits} TC HK1 - {exempt_hk1_credits} TC miễn BAS1157) × {format_vnd(unit_price)}",
            "payable_credits_hk1": payable_credits,
            "unit_price_vnd": unit_price,
            "tuition_only_vnd": tuition_hk1,
            "tuition_only_formatted": format_vnd(tuition_hk1),
            "exemption_fee_hk1_only_vnd": fee_1_course,
            "total_with_hk1_exemption_fee": format_vnd(tuition_hk1 + fee_1_course),
            "exemption_fee_all_courses_vnd": fee_all_courses,
            "total_with_all_exemption_fees": format_vnd(tuition_hk1 + fee_all_courses),
            "exempt_courses": exempt_courses,
            "total_exempt_credits_program": total_exempt_credits,
            "savings_program_tuition": format_vnd(safe_eval_math(f"{total_exempt_credits} * {unit_price}")),
        }
    ]
    return results
