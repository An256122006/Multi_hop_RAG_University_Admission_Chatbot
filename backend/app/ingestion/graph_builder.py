"""Schema-Guided Knowledge Graph Builder (NetworkX) with Entity Canonicalization.

Extracts clean typed entities & directed relations bound to exact `parent_id` / `doc_id` / `page_number`:
- Node types: Major, AdmissionMethod, Course, Certificate, TuitionRule, RegulationArticle
- Edge types: HAS_ADMISSION_METHOD, HAS_TUITION_RULE, INCLUDES_COURSE, PREREQUISITE_OF,
              EXEMPTS_COURSE, MEETS_GRADUATION_ENGLISH, GOVERNED_BY
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import networkx as nx

from app.ingestion.chunker import ChunkRecord

# Canonical alias dictionary prevents duplicate noisy entities ("CNTT" == "Công nghệ thông tin" == "7480201")
ENTITY_CATALOG: dict[str, dict[str, Any]] = {
    # Majors
    "major:7480201": {
        "label": "Công nghệ thông tin (7480201)",
        "type": "Major",
        "aliases": ["7480201", "công nghệ thông tin", "cntt", "kỹ thuật phần mềm", "ktpm"],
        "attributes": {"code": "7480201", "hk1_credits": 18, "total_credits": 152, "tuition_per_credit": 1020000},
    },
    "major:7480201_CLC": {
        "label": "Công nghệ thông tin CLC (7480201_CLC)",
        "type": "Major",
        "aliases": ["7480201_clc", "cntt chất lượng cao", "cntt clc", "công nghệ thông tin chất lượng cao"],
        "attributes": {"code": "7480201_CLC", "hk1_credits": 18, "total_credits": 154, "tuition_per_credit": 1450000},
    },
    "major:7480201_UDU": {
        "label": "CNTT Định hướng ứng dụng (7480201_UDU)",
        "type": "Major",
        "aliases": ["7480201_udu", "cntt định hướng ứng dụng", "udu"],
        "attributes": {"code": "7480201_UDU", "tuition_per_credit": 1350000},
    },
    "major:7480201_VNH": {
        "label": "CNTT Việt – Nhật (7480201_VNH)",
        "type": "Major",
        "aliases": ["7480201_vnh", "cntt việt nhật", "việt – nhật", "vnh"],
        "attributes": {"code": "7480201_VNH", "tuition_per_credit": 1350000},
    },
    "major:7480202": {
        "label": "An toàn thông tin (7480202)",
        "type": "Major",
        "aliases": ["7480202", "an toàn thông tin", "attt"],
        "attributes": {"code": "7480202", "hk1_credits": 19, "total_credits": 151, "tuition_per_credit": 1020000},
    },
    "major:7480101": {
        "label": "Khoa học máy tính (7480101)",
        "type": "Major",
        "aliases": ["7480101", "khoa học máy tính", "khmt", "khoa học dữ liệu"],
        "attributes": {"code": "7480101", "hk1_credits": 18, "total_credits": 150, "tuition_per_credit": 1020000},
    },
    "major:7480107": {
        "label": "Trí tuệ nhân tạo (7480107)",
        "type": "Major",
        "aliases": ["7480107", "trí tuệ nhân tạo", "ngành ai"],
        "attributes": {"code": "7480107", "hk1_credits": 20, "total_credits": 152, "tuition_per_credit": 1470000},
    },
    "major:7329001": {
        "label": "Công nghệ đa phương tiện (7329001)",
        "type": "Major",
        "aliases": ["7329001", "công nghệ đa phương tiện", "cnđpt", "đa phương tiện"],
        "attributes": {"code": "7329001", "hk1_credits": 17, "total_credits": 150, "tuition_per_credit": 1020000},
    },
    # Admission Methods
    "method:PT1": {
        "label": "PT1: Xét tuyển tài năng (HSG / HSNL)",
        "type": "AdmissionMethod",
        "aliases": ["phương thức 1", "pt1", "xét tuyển tài năng", "hồ sơ năng lực", "hsg quốc gia"],
    },
    "method:PT2": {
        "label": "PT2: Chứng chỉ quốc tế (SAT / ACT)",
        "type": "AdmissionMethod",
        "aliases": ["phương thức 2", "pt2", "sat", "act"],
    },
    "method:PT3": {
        "label": "PT3: Đánh giá năng lực / tư duy (HSA, APT, TSA, SPT)",
        "type": "AdmissionMethod",
        "aliases": ["phương thức 3", "pt3", "đánh giá năng lực", "đgnl", "đánh giá tư duy", "đgtd", "hsa", "tsa"],
    },
    "method:PT4": {
        "label": "PT4: Xét tuyển kết hợp (IELTS/TOEFL + Học bạ)",
        "type": "AdmissionMethod",
        "aliases": ["phương thức 4", "pt4", "xét tuyển kết hợp", "học bạ", "kết hợp chứng chỉ"],
    },
    "method:PT5": {
        "label": "PT5: Điểm thi tốt nghiệp THPT (A00, A01, D01)",
        "type": "AdmissionMethod",
        "aliases": ["phương thức 5", "pt5", "thi tốt nghiệp thpt", "điểm chuẩn", "a00", "a01", "d01"],
    },
    # English Certificates
    "cert:IELTS_4.5": {"label": "IELTS 4.5", "type": "Certificate", "aliases": ["ielts 4.5"]},
    "cert:IELTS_5.0": {"label": "IELTS 5.0", "type": "Certificate", "aliases": ["ielts 5.0"]},
    "cert:IELTS_5.5": {"label": "IELTS 5.5", "type": "Certificate", "aliases": ["ielts 5.5"]},
    "cert:IELTS_6.0": {"label": "IELTS 6.0", "type": "Certificate", "aliases": ["ielts 6.0"]},
    "cert:IELTS_6.5": {"label": "IELTS 6.5+", "type": "Certificate", "aliases": ["ielts 6.5", "ielts 7.0", "ielts 7.5", "ielts 8.0"]},
    "cert:TOEIC_450": {"label": "TOEIC 450+", "type": "Certificate", "aliases": ["toeic 450", "toeic 500", "toeic 600", "toeic 700", "toeic"]},
    # Core Courses
    "course:BAS1157": {"label": "BAS1157: Tiếng Anh Course 1 (4 TC)", "type": "Course", "aliases": ["bas1157", "course 1", "tiếng anh 1", "tiếng anh course 1"]},
    "course:BAS1158": {"label": "BAS1158: Tiếng Anh Course 2 (4 TC)", "type": "Course", "aliases": ["bas1158", "course 2", "tiếng anh 2", "tiếng anh course 2"]},
    "course:BAS1159": {"label": "BAS1159: Tiếng Anh Course 3 (4 TC)", "type": "Course", "aliases": ["bas1159", "course 3", "tiếng anh 3", "tiếng anh course 3"]},
    "course:BAS1160": {"label": "BAS1160: Tiếng Anh Course 3 Plus (2 TC)", "type": "Course", "aliases": ["bas1160", "course 3 plus"]},
    "course:INT1499": {"label": "INT1499: Tiếng Anh chuyên ngành CNTT (2 TC)", "type": "Course", "aliases": ["int1499", "tiếng anh chuyên ngành"]},
    "course:BAS1201": {"label": "BAS1201: Giải tích 1 (3 TC)", "type": "Course", "aliases": ["bas1201", "giải tích 1"]},
    "course:BAS1203": {"label": "BAS1203: Đại số (3 TC)", "type": "Course", "aliases": ["bas1203", "đại số"]},
    "course:BAS1204": {"label": "BAS1204: Giải tích 2 (3 TC)", "type": "Course", "aliases": ["bas1204", "giải tích 2"]},
    "course:BAS1226": {"label": "BAS1226: Xác suất thống kê (3 TC)", "type": "Course", "aliases": ["bas1226", "xác suất thống kê"]},
    "course:INT1154": {"label": "INT1154: Tin học cơ sở 1 (2 TC)", "type": "Course", "aliases": ["int1154", "tin học cơ sở 1"]},
    "course:INT1155": {"label": "INT1155: Tin học cơ sở 2 (2 TC)", "type": "Course", "aliases": ["int1155", "tin học cơ sở 2"]},
    "course:INT1358": {"label": "INT1358: Toán rời rạc 1 (3 TC)", "type": "Course", "aliases": ["int1358", "toán rời rạc"]},
    "course:INT1332": {"label": "INT1332: Lập trình hướng đối tượng (3 TC)", "type": "Course", "aliases": ["int1332", "lập trình hướng đối tượng", "oop"]},
    "course:INT1306": {"label": "INT1306: Cấu trúc dữ liệu và giải thuật (3 TC)", "type": "Course", "aliases": ["int1306", "cấu trúc dữ liệu", "ctdl"]},
    "course:INT1313": {"label": "INT1313: Cơ sở dữ liệu (3 TC)", "type": "Course", "aliases": ["int1313", "cơ sở dữ liệu", "csdl"]},
    "course:INT1336": {"label": "INT1336: Mạng máy tính (3 TC)", "type": "Course", "aliases": ["int1336", "mạng máy tính"]},
    "course:INT1414": {"label": "INT1414: An toàn bảo mật HTTT (3 TC)", "type": "Course", "aliases": ["int1414", "an toàn và bảo mật", "bảo mật hệ thống"]},
    "course:INT1434": {"label": "INT1434: Lập trình Web (3 TC)", "type": "Course", "aliases": ["int1434", "lập trình web"]},
    "course:INT1450": {"label": "INT1450: Học máy / Machine Learning (3 TC)", "type": "Course", "aliases": ["int1450", "học máy", "machine learning"]},
    # Tuition Rules & Policies
    "tuition:STANDARD": {
        "label": "Học phí Đại trà: 1.020.000 VNĐ/TC",
        "type": "TuitionRule",
        "aliases": ["học phí đại trà", "1.020.000", "đơn giá tín chỉ", "học phí"],
    },
    "tuition:CLC": {
        "label": "Học phí Chất lượng cao: 1.450.000 VNĐ/TC",
        "type": "TuitionRule",
        "aliases": ["học phí chất lượng cao", "học phí clc", "1.450.000"],
    },
    "tuition:SPECIAL": {
        "label": "Học phí UDU / Việt-Nhật: 1.350.000 VNĐ/TC",
        "type": "TuitionRule",
        "aliases": ["1.350.000", "học phí udu", "học phí việt nhật"],
    },
    "tuition:AI": {
        "label": "Học phí ngành AI: 1.470.000 VNĐ/TC",
        "type": "TuitionRule",
        "aliases": ["1.470.000", "học phí trí tuệ nhân tạo", "học phí ai"],
    },
    # Key Academic Regulations
    "reg:SCHOLARSHIP": {
        "label": "Học bổng Tuyển sinh & KKHT",
        "type": "RegulationArticle",
        "aliases": ["học bổng", "kkht", "khuyến khích học tập"],
    },
    "reg:ACADEMIC_WARNING": {
        "label": "Cảnh báo học vụ & Buộc thôi học (Điều 12)",
        "type": "RegulationArticle",
        "aliases": ["cảnh báo học vụ", "buộc thôi học", "nợ tín chỉ"],
    },
    "reg:TRANSFER_LEAVE": {
        "label": "Bảo lưu & Chuyển ngành / Chuyển hệ (Điều 13)",
        "type": "RegulationArticle",
        "aliases": ["bảo lưu", "chuyển ngành", "chuyển hệ", "nghỉ học tạm thời"],
    },
    "reg:GRADUATION": {
        "label": "Điều kiện xét Tốt nghiệp (Điều 22)",
        "type": "RegulationArticle",
        "aliases": ["tốt nghiệp", "chuẩn đầu ra", "điều kiện tốt nghiệp"],
    },
    "reg:CREDIT_LIMIT": {
        "label": "Định mức tín chỉ tối thiểu/tối đa (Điều 8)",
        "type": "RegulationArticle",
        "aliases": ["tín chỉ tối thiểu", "tín chỉ tối đa", "đăng ký tín chỉ", "học kỳ hè"],
    },
    "reg:SLINK": {
        "label": "Thủ tục S-Link & Miễn tiếng Anh",
        "type": "RegulationArticle",
        "aliases": ["s-link", "slink", "dịch vụ một cửa", "lệ phí miễn", "miễn học phần tiếng anh", "miễn tiếng anh"],
    },
}

# Verified PTIT Domain Ontology Relations (Multi-hop backbone!)
DOMAIN_RELATIONS: list[tuple[str, str, str, str]] = [
    # Tuition mapping
    ("major:7480201", "HAS_TUITION_RULE", "tuition:STANDARD", "Đơn giá 1.020.000 VNĐ/TC"),
    ("major:7480202", "HAS_TUITION_RULE", "tuition:STANDARD", "Đơn giá 1.020.000 VNĐ/TC"),
    ("major:7480101", "HAS_TUITION_RULE", "tuition:STANDARD", "Đơn giá 1.020.000 VNĐ/TC"),
    ("major:7329001", "HAS_TUITION_RULE", "tuition:STANDARD", "Đơn giá 1.020.000 VNĐ/TC"),
    ("major:7480201_CLC", "HAS_TUITION_RULE", "tuition:CLC", "Đơn giá 1.450.000 VNĐ/TC"),
    ("major:7480201_UDU", "HAS_TUITION_RULE", "tuition:SPECIAL", "Đơn giá 1.350.000 VNĐ/TC"),
    ("major:7480201_VNH", "HAS_TUITION_RULE", "tuition:SPECIAL", "Đơn giá 1.350.000 VNĐ/TC"),
    ("major:7480107", "HAS_TUITION_RULE", "tuition:AI", "Đơn giá 1.470.000 VNĐ/TC"),
    # Admission links
    ("cert:IELTS_5.5", "QUALIFIES_FOR", "method:PT4", "IELTS ≥ 5.5 + Học bạ ≥ 7.5"),
    ("cert:IELTS_6.0", "QUALIFIES_FOR", "method:PT4", "IELTS ≥ 5.5 + Học bạ ≥ 7.5"),
    ("cert:IELTS_6.5", "QUALIFIES_FOR", "method:PT4", "IELTS ≥ 5.5 + Học bạ ≥ 7.5"),
    ("method:PT4", "ADMITS_TO", "major:7480201", "Áp dụng cho CNTT"),
    ("method:PT4", "ADMITS_TO", "major:7480202", "Áp dụng cho ATTT"),
    ("method:PT4", "ADMITS_TO", "major:7480101", "Áp dụng cho KHMT"),
    # English exemptions
    ("cert:IELTS_4.5", "EXEMPTS_COURSE", "course:BAS1157", "Miễn 4 TC (8.0 B+)"),
    ("cert:IELTS_5.0", "EXEMPTS_COURSE", "course:BAS1157", "Miễn 4 TC (8.5 A)"),
    ("cert:IELTS_5.0", "EXEMPTS_COURSE", "course:BAS1158", "Miễn 4 TC (8.5 A)"),
    ("cert:IELTS_5.5", "EXEMPTS_COURSE", "course:BAS1157", "Miễn 4 TC (9.0 A+)"),
    ("cert:IELTS_5.5", "EXEMPTS_COURSE", "course:BAS1158", "Miễn 4 TC (9.0 A+)"),
    ("cert:IELTS_5.5", "EXEMPTS_COURSE", "course:BAS1159", "Miễn 4 TC (9.0 A+)"),
    ("cert:IELTS_6.0", "EXEMPTS_COURSE", "course:BAS1157", "Miễn 4 TC (9.5 A+)"),
    ("cert:IELTS_6.0", "EXEMPTS_COURSE", "course:BAS1158", "Miễn 4 TC (9.5 A+)"),
    ("cert:IELTS_6.0", "EXEMPTS_COURSE", "course:BAS1159", "Miễn 4 TC (9.5 A+)"),
    ("cert:IELTS_6.0", "EXEMPTS_COURSE", "course:BAS1160", "Miễn 2 TC (9.5 A+)"),
    ("cert:IELTS_6.5", "EXEMPTS_COURSE", "course:BAS1157", "Miễn 4 TC (10.0 A+)"),
    ("cert:IELTS_6.5", "EXEMPTS_COURSE", "course:BAS1158", "Miễn 4 TC (10.0 A+)"),
    ("cert:IELTS_6.5", "EXEMPTS_COURSE", "course:BAS1159", "Miễn 4 TC (10.0 A+)"),
    ("cert:IELTS_6.5", "EXEMPTS_COURSE", "course:BAS1160", "Miễn 2 TC (10.0 A+)"),
    ("cert:TOEIC_450", "EXEMPTS_COURSE", "course:BAS1157", "Miễn Course 1 (≥450)"),
    ("course:BAS1157", "PART_OF_HK1", "major:7480201", "4 TC trong 18 TC HK1 CNTT"),
    ("course:BAS1157", "PART_OF_HK1", "major:7480202", "4 TC trong 19 TC HK1 ATTT"),
    ("course:BAS1157", "PART_OF_HK1", "major:7480101", "4 TC trong 18 TC HK1 KHMT"),
    ("course:BAS1157", "PART_OF_HK1", "major:7480107", "4 TC trong 20 TC HK1 AI"),
    ("course:BAS1157", "PART_OF_HK1", "major:7329001", "4 TC trong 17 TC HK1 CNĐPT"),
    ("cert:IELTS_6.5", "PROCESSED_VIA", "reg:SLINK", "Lệ phí 100.000đ/HP trên S-Link"),
    ("cert:IELTS_6.0", "MEETS_GRADUATION_ENGLISH", "reg:GRADUATION", "Đạt B2 (CLC & Đại trà)"),
    ("cert:IELTS_4.5", "MEETS_GRADUATION_ENGLISH", "reg:GRADUATION", "Đạt B1 (Hệ Đại trà)"),
    # Course Prerequisites chain
    ("course:BAS1201", "PREREQUISITE_OF", "course:BAS1204", "Giải tích 1 → Giải tích 2"),
    ("course:BAS1201", "PREREQUISITE_OF", "course:BAS1226", "Giải tích 1 → XSTK"),
    ("course:BAS1203", "PREREQUISITE_OF", "course:BAS1226", "Đại số → XSTK"),
    ("course:BAS1203", "PREREQUISITE_OF", "course:INT1358", "Đại số → Toán rời rạc 1"),
    ("course:INT1154", "PREREQUISITE_OF", "course:INT1155", "THCS 1 → THCS 2"),
    ("course:INT1155", "PREREQUISITE_OF", "course:INT1332", "THCS 2 → Lập trình HĐT"),
    ("course:INT1155", "PREREQUISITE_OF", "course:INT1306", "THCS 2 → CTDL & Giải thuật"),
    ("course:INT1155", "PREREQUISITE_OF", "course:INT1336", "THCS 2 → Mạng máy tính"),
    ("course:INT1306", "PREREQUISITE_OF", "course:INT1313", "CTDL → Cơ sở dữ liệu"),
    ("course:INT1306", "PREREQUISITE_OF", "course:INT1450", "CTDL → Học máy"),
    ("course:BAS1226", "PREREQUISITE_OF", "course:INT1450", "XSTK → Học máy"),
    ("course:INT1332", "PREREQUISITE_OF", "course:INT1434", "Lập trình HĐT → Lập trình Web"),
    ("course:INT1313", "PREREQUISITE_OF", "course:INT1434", "CSDL → Lập trình Web"),
    ("course:INT1336", "PREREQUISITE_OF", "course:INT1414", "Mạng máy tính → An toàn HTTT"),
    ("course:BAS1157", "PREREQUISITE_OF", "course:BAS1158", "Course 1 → Course 2"),
    ("course:BAS1158", "PREREQUISITE_OF", "course:BAS1159", "Course 2 → Course 3"),
    ("course:BAS1159", "PREREQUISITE_OF", "course:BAS1160", "Course 3 → Course 3 Plus"),
    ("course:BAS1160", "PREREQUISITE_OF", "course:INT1499", "Course 3 Plus → TA Chuyên ngành"),
    # Policy cross-document links
    ("reg:TRANSFER_LEAVE", "AFFECTS_POLICY", "reg:SCHOLARSHIP", "Chuyển ngành chấm dứt HB tuyển sinh, giữ quyền xét KKHT"),
    ("reg:CREDIT_LIMIT", "AFFECTS_POLICY", "reg:SCHOLARSHIP", "Đủ 16 TC (Kỹ thuật) mới xét KKHT"),
    ("reg:ACADEMIC_WARNING", "AFFECTS_POLICY", "reg:CREDIT_LIMIT", "Cảnh báo học vụ giới hạn tối đa 14 TC/kỳ"),
]


def match_entities_in_text(text: str) -> list[str]:
    """Identify canonical entity IDs referenced inside arbitrary Vietnamese text."""
    lower = text.lower()
    found: list[str] = []
    for entity_id, spec in ENTITY_CATALOG.items():
        for alias in spec.get("aliases", []):
            if re.search(rf"(?<!\w){re.escape(alias.lower())}(?!\w)", lower):
                found.append(entity_id)
                break
    return found


def build_knowledge_graph(parent_chunks: list[ChunkRecord]) -> nx.DiGraph:
    """Build a schema-guided PTIT Knowledge Graph bound to real parent chunk IDs."""
    graph = nx.DiGraph()

    # 1. Seed typed ontology nodes
    for entity_id, spec in ENTITY_CATALOG.items():
        graph.add_node(
            entity_id,
            label=spec["label"],
            entity_type=spec["type"],
            chunk_ids=[],
            doc_ids=[],
            attributes=spec.get("attributes", {}),
        )

    # 2. Bind each parent chunk to entities it mentions + infer co-occurrence edges for uploaded docs
    for chunk in parent_chunks:
        entities = match_entities_in_text(f"{chunk.section_hierarchy}\n{chunk.text}")
        for eid in entities:
            node = graph.nodes[eid]
            if chunk.parent_id not in node["chunk_ids"]:
                node["chunk_ids"].append(chunk.parent_id)
            if chunk.doc_id not in node["doc_ids"]:
                node["doc_ids"].append(chunk.doc_id)

        # Also extract arbitrary course codes like `INT1234` or `BAS1234` from newly uploaded documents
        for code in set(re.findall(r"\b(?:BAS|INT|MUL|ELE|SKD)\d{4}\b", chunk.text)):
            cid = f"course:{code}"
            if cid not in graph:
                graph.add_node(
                    cid,
                    label=f"{code}",
                    entity_type="Course",
                    chunk_ids=[chunk.parent_id],
                    doc_ids=[chunk.doc_id],
                    attributes={"code": code},
                )
            else:
                if chunk.parent_id not in graph.nodes[cid]["chunk_ids"]:
                    graph.nodes[cid]["chunk_ids"].append(chunk.parent_id)

    # 3. Attach domain relations with supporting chunk_ids
    for src, rel, dst, desc in DOMAIN_RELATIONS:
        if src in graph and dst in graph:
            src_chunks = set(graph.nodes[src].get("chunk_ids", []))
            dst_chunks = set(graph.nodes[dst].get("chunk_ids", []))
            shared = sorted(src_chunks & dst_chunks)
            evidence_chunks = shared if shared else sorted(src_chunks | dst_chunks)[:4]
            graph.add_edge(
                src,
                dst,
                relation=rel,
                description=desc,
                chunk_ids=evidence_chunks,
            )

    return graph


def serialize_graph(graph: nx.DiGraph) -> dict[str, Any]:
    return {
        "nodes": [{"id": nid, **attrs} for nid, attrs in graph.nodes(data=True)],
        "edges": [{"source": u, "target": v, **attrs} for u, v, attrs in graph.edges(data=True)],
    }


def deserialize_graph(payload: dict[str, Any] | None) -> nx.DiGraph:
    graph = nx.DiGraph()
    if not payload or not isinstance(payload, dict):
        return graph
    for raw_node in payload.get("nodes", []):
        node = dict(raw_node)
        nid = node.pop("id")
        graph.add_node(nid, **node)
    for raw_edge in payload.get("edges", []):
        edge = dict(raw_edge)
        u = edge.pop("source")
        v = edge.pop("target")
        graph.add_edge(u, v, **edge)
    return graph


def save_graph(graph: nx.DiGraph, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(serialize_graph(graph), ensure_ascii=False, indent=2), encoding="utf-8")


def load_graph(path: Path) -> nx.DiGraph:
    if not path.exists():
        return nx.DiGraph()
    return deserialize_graph(json.loads(path.read_text(encoding="utf-8")))
