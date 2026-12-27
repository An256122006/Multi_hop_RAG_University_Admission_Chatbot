"""Generate the verified 160-sample PTIT Golden Evaluation Dataset (JSONL).

Distribution matches the Project Plan exactly:
- 40% Single-hop QA (64 samples)
- 35% Multi-hop QA (56 samples)
- 15% Table QA (24 samples)
- 10% Out-of-scope / Adversarial (16 samples)
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "data" / "golden" / "ptit_golden_dataset.jsonl"


def build_golden_samples() -> list[dict]:
    samples: list[dict] = []

    # ------------------------------------------------------------------
    # 1. SINGLE-HOP QA (64 samples = 40%)
    # ------------------------------------------------------------------
    single_base = [
        ("Mã tuyển sinh cơ sở phía Bắc (Hà Nội) và cơ sở phía Nam (TP.HCM) của PTIT là gì?", "Cơ sở phía Bắc là BVH (Km10 Nguyễn Trãi, Hà Đông, Hà Nội), cơ sở phía Nam là BVS (97 Man Thiện, Thủ Đức, TP.HCM).", ["PTIT-TS-2025"], ["BVH", "BVS", "Nguyễn Trãi"]),
        ("PTIT áp dụng bao nhiêu phương thức xét tuyển đại học chính quy năm 2025-2026?", "PTIT áp dụng 05 phương thức xét tuyển độc lập (PT1 Tài năng, PT2 SAT/ACT, PT3 ĐGNL/ĐGTD, PT4 Kết hợp IELTS+Học bạ, PT5 Thi tốt nghiệp THPT).", ["PTIT-TS-2025"], ["05", "phương thức"]),
        ("Ngưỡng điểm SAT và ACT tối thiểu để xét tuyển Phương thức 2 tại PTIT là bao nhiêu?", "Chứng chỉ SAT từ 1130/1600 trở lên hoặc ACT từ 25/36 trở lên trong thời hạn 2 năm.", ["PTIT-TS-2025"], ["1130", "25"]),
        ("Phương thức 3 xét điểm thi Đánh giá năng lực HSA và ĐGTD TSA yêu cầu mức điểm tối thiểu bao nhiêu?", "HSA (ĐHQG HN) từ 75 điểm, APT (ĐHQG HCM) từ 600 điểm, TSA (ĐHBK HN) từ 50 điểm, SPT (ĐHSP HN) từ 15 điểm.", ["PTIT-TS-2025"], ["75", "600", "50"]),
        ("Điều kiện để đăng ký xét tuyển Phương thức 4 (Xét tuyển kết hợp) tại PTIT là gì?", "IELTS >= 5.5 (hoặc TOEFL iBT >= 65 / ITP >= 513) còn hiệu lực 2 năm kết hợp học bạ 3 năm lớp 10, 11, HK1 lớp 12 >= 7.5 và hạnh kiểm Khá trở lên.", ["PTIT-TS-2025"], ["5.5", "7.5", "Phương thức 4"]),
        ("PTIT có xét tuyển thuần bằng học bạ THPT không cần chứng chỉ ngoại ngữ không?", "Không, PTIT không xét tuyển thuần bằng học bạ độc lập; thí sinh muốn dùng học bạ phải đăng ký Phương thức 4 kết hợp chứng chỉ tiếng Anh quốc tế.", ["PTIT-TS-2025", "PTIT-FAQ-2025"], ["không", "Phương thức 4"]),
        ("Ngành Công nghệ thông tin PTIT xét tuyển bằng những tổ hợp môn nào?", "Tổ hợp A00 (Toán, Vật lý, Hóa học) và A01 (Toán, Vật lý, Tiếng Anh).", ["PTIT-TS-2025"], ["A00", "A01"]),
        ("Ngành Công nghệ đa phương tiện (7329001) xét những tổ hợp nào?", "Xét tuyển 3 tổ hợp A00, A01 và D01 (Toán, Ngữ văn, Tiếng Anh).", ["PTIT-TS-2025"], ["A00", "A01", "D01"]),
        ("Chuyên ngành Kỹ thuật phần mềm tại PTIT có mã ngành riêng không?", "Không tách mã ngành độc lập; Kỹ thuật phần mềm được tích hợp trong ngành Công nghệ thông tin (mã 7480201) từ học kỳ 5.", ["PTIT-TS-2025"], ["7480201", "Kỹ thuật phần mềm"]),
        ("Ngành nào có điểm chuẩn cao nhất PTIT cơ sở Hà Nội năm 2025?", "Ngành Khoa học máy tính (7480101) với 26.21 điểm.", ["PTIT-TS-2025"], ["Khoa học máy tính", "26.21"]),
        ("Học bổng đặc biệt tuyển sinh PTIT năm 2025 có giá trị tối đa bao nhiêu và yêu cầu gì?", "Tối đa 500 triệu đồng/toàn khóa, miễn 100% học phí toàn khóa cho Olympic quốc tế, giải Nhất HSG QG hoặc thủ khoa >= 29.0 điểm, duy trì ĐTBCTL >= 3.2/4.0.", ["PTIT-TS-2025"], ["500 triệu", "29.0", "3.2"]),
        ("Điểm thi tốt nghiệp THPT từ bao nhiêu thì được học bổng miễn 100% học phí năm nhất tại PTIT?", "Từ 28.0 điểm trở lên (tổ hợp A00/A01 không tính điểm ưu tiên) hoặc giải Nhì, Ba HSG quốc gia.", ["PTIT-TS-2025"], ["28.0", "100%"]),
        ("Mức học bổng tuyển sinh miễn 50% học phí năm nhất áp dụng cho đối tượng nào?", "Giải Khuyến khích HSG quốc gia hoặc điểm thi THPT từ 27.25 đến dưới 28.0 điểm.", ["PTIT-TS-2025"], ["27.25", "50%"]),
        ("Lộ trình tăng học phí hàng năm của PTIT tối đa bao nhiêu phần trăm?", "Tối đa không vượt quá 10%/năm theo Nghị định 97/2023/NĐ-CP.", ["PTIT-TS-2025"], ["10%"]),
        ("Khối lượng tín chỉ tối thiểu và tối đa mỗi học kỳ chính cho sinh viên khối Kỹ thuật/Công nghệ PTIT là bao nhiêu?", "Tối thiểu 16 tín chỉ và tối đa 25 tín chỉ mỗi học kỳ chính.", ["PTIT-QC-2025"], ["16", "25"]),
        ("Sinh viên khối ngành Kinh tế/Cử nhân phải đăng ký tối thiểu bao nhiêu tín chỉ mỗi kỳ?", "Tối thiểu 15 tín chỉ và tối đa 25 tín chỉ.", ["PTIT-QC-2025"], ["15", "25"]),
        ("Học kỳ hè (học kỳ phụ) tại PTIT được đăng ký tối đa bao nhiêu tín chỉ?", "Không vượt quá 12 tín chỉ.", ["PTIT-QC-2025"], ["12"]),
        ("Sinh viên bị cảnh báo học vụ được đăng ký tối đa bao nhiêu tín chỉ?", "Tối đa 14 tín chỉ mỗi học kỳ chính (cảnh báo mức 2 tối đa 12 tín chỉ).", ["PTIT-QC-2025"], ["14", "12"]),
        ("Điểm A+ và điểm A theo thang điểm 4 của PTIT tương ứng bao nhiêu?", "Điểm A+ (9.0-10.0) = 4.0; Điểm A (8.5-8.9) = 3.7.", ["PTIT-QC-2025"], ["4.0", "3.7"]),
        ("Mức điểm nào thì sinh viên bị xếp loại học lực Giỏi và Xuất sắc tại PTIT?", "Xuất sắc: 3.60-4.00; Giỏi: 3.20-3.59.", ["PTIT-QC-2025"], ["3.60", "3.20"]),
        ("Khi nào sinh viên PTIT bị cảnh báo học vụ về điểm trung bình học kỳ?", "Khi ĐTBCHK dưới 0.80 ở học kỳ đầu tiên hoặc dưới 1.00 ở các học kỳ tiếp theo.", ["PTIT-QC-2025"], ["0.80", "1.00"]),
        ("Nợ đọng quá bao nhiêu tín chỉ từ đầu khóa thì bị cảnh báo học vụ?", "Vượt quá 24 tín chỉ nợ đọng.", ["PTIT-QC-2025"], ["24"]),
        ("Khi nào sinh viên bị buộc thôi học tại PTIT?", "Khi bị cảnh báo học vụ quá 2 lần liên tiếp hoặc vượt quá thời gian học tối đa (gấp 2 lần thời gian chuẩn, tức 9 năm cho hệ 4.5 năm).", ["PTIT-QC-2025"], ["02 lần liên tiếp", "9 năm"]),
        ("Điều kiện để sinh viên xin bảo lưu kết quả học tập vì nhu cầu cá nhân là gì?", "Đã học ít nhất 01 học kỳ, không thuộc diện buộc thôi học và có ĐTBCTL >= 2.00.", ["PTIT-QC-2025"], ["01 học kỳ", "2.00"]),
        ("Thời hạn hiệu lực của chứng chỉ IELTS khi nộp xét miễn học phần tiếng Anh tại PTIT là bao lâu?", "Chứng chỉ phải còn hiệu lực trong vòng 02 năm kể từ ngày thi đến thời điểm nộp hồ sơ trên S-Link.", ["PTIT-QC-2025"], ["02 năm", "S-Link"]),
        ("Chứng chỉ IELTS có được dùng để miễn học phần Tiếng Anh chuyên ngành INT1499 không?", "Không áp dụng miễn học cho học phần Tiếng Anh chuyên ngành (INT1499).", ["PTIT-QC-2025"], ["Không", "INT1499"]),
        ("Lệ phí thẩm định hồ sơ và quy đổi điểm khi miễn học phần tiếng Anh tại PTIT là bao nhiêu?", "100.000 VNĐ cho mỗi học phần được miễn.", ["PTIT-QC-2025"], ["100.000"]),
        ("Trước khi có Quyết định miễn học phần tiếng Anh chính thức, sinh viên có cần đi học không?", "Có, sinh viên vẫn phải theo dõi thời khóa biểu và đi học bình thường cho tới khi có Quyết định chính thức của Giám đốc Học viện.", ["PTIT-QC-2025"], ["đi học bình thường", "Quyết định"]),
        ("Điều kiện điểm và rèn luyện để nhận học bổng KKHT loại Xuất sắc là gì?", "ĐTBCHK >= 3.60 và Điểm rèn luyện >= 90, không có điểm F, hoàn thành đủ tín chỉ tối thiểu; mức cấp 120% học phí kỳ chuẩn.", ["PTIT-QC-2025"], ["3.60", "90", "120%"]),
        ("Nêu 5 điều kiện công nhận tốt nghiệp đại học tại PTIT?", "Tích lũy đủ tín chỉ CTĐT, ĐTBCTL >= 2.00, đạt chuẩn đầu ra Ngoại ngữ + GDTC + GDQP-AN, không bị kỷ luật đình chỉ/truy cứu hình sự, hoàn thành học phí và trả sách thư viện.", ["PTIT-QC-2025"], ["2.00", "GDTC", "GDQP"]),
        ("Sinh viên nộp hồ sơ miễn học tiếng Anh qua website nào của PTIT?", "Nộp trực tuyến tại cổng PTIT S-Link (https://slink.ptit.edu.vn) mục Dịch vụ một cửa.", ["PTIT-FAQ-2025", "PTIT-QC-2025"], ["slink.ptit.edu.vn", "Dịch vụ một cửa"]),
        ("Thời gian xử lý hồ sơ miễn học phần tiếng Anh trên S-Link mất bao lâu?", "Từ 10 đến 15 ngày làm việc.", ["PTIT-FAQ-2025"], ["10", "15"]),
    ]

    # Expand to 64 single-hop items with clean paraphrases & specific major/course lookups
    extra_single = [
        ("Mã ngành Công nghệ thông tin hệ Đại trà của PTIT là gì?", "Mã ngành 7480201.", ["PTIT-TS-2025"], ["7480201"]),
        ("Mã ngành An toàn thông tin của PTIT là gì?", "Mã ngành 7480202.", ["PTIT-TS-2025"], ["7480202"]),
        ("Mã ngành Khoa học máy tính định hướng Khoa học dữ liệu là gì?", "Mã ngành 7480101.", ["PTIT-TS-2025"], ["7480101"]),
        ("Mã ngành Trí tuệ nhân tạo (AI) tại PTIT là gì?", "Mã ngành 7480107.", ["PTIT-TS-2025"], ["7480107"]),
        ("Mã ngành Công nghệ đa phương tiện tại PTIT là gì?", "Mã ngành 7329001.", ["PTIT-TS-2025"], ["7329001"]),
        ("Chỉ tiêu tuyển sinh năm 2025 ngành CNTT hệ Đại trà cơ sở Hà Nội là bao nhiêu?", "600 chỉ tiêu.", ["PTIT-TS-2025"], ["600"]),
        ("Chỉ tiêu tuyển sinh năm 2025 ngành An toàn thông tin hệ Đại trà tại BVH là bao nhiêu?", "200 chỉ tiêu.", ["PTIT-TS-2025"], ["200"]),
        ("Chỉ tiêu tuyển sinh năm 2025 ngành Khoa học máy tính tại BVH là bao nhiêu?", "150 chỉ tiêu.", ["PTIT-TS-2025"], ["150"]),
        ("Đơn giá học phí mỗi tín chỉ của nhóm ngành Kỹ thuật & Công nghệ hệ Đại trà năm 2025-2026 là bao nhiêu?", "1.020.000 VNĐ/tín chỉ.", ["PTIT-TS-2025"], ["1.020.000"]),
        ("Đơn giá học phí mỗi tín chỉ của chương trình Chất lượng cao (CNTT CLC, ATTT CLC) là bao nhiêu?", "1.450.000 VNĐ/tín chỉ.", ["PTIT-TS-2025"], ["1.450.000"]),
        ("Đơn giá học phí mỗi tín chỉ của chương trình CNTT Việt-Nhật và CNTT định hướng ứng dụng (UDU) là bao nhiêu?", "1.350.000 VNĐ/tín chỉ.", ["PTIT-TS-2025"], ["1.350.000"]),
        ("Đơn giá học phí mỗi tín chỉ của ngành Trí tuệ nhân tạo (7480107) năm 2025-2026 là bao nhiêu?", "1.470.000 VNĐ/tín chỉ.", ["PTIT-TS-2025"], ["1.470.000"]),
        ("Tổng số tín chỉ toàn khóa ngành Công nghệ thông tin hệ Đại trà là bao nhiêu?", "152 tín chỉ (4.5 năm / 9 học kỳ).", ["PTIT-CTDT-2025"], ["152"]),
        ("Tổng số tín chỉ toàn khóa ngành Công nghệ thông tin Chất lượng cao là bao nhiêu?", "154 tín chỉ.", ["PTIT-CTDT-2025"], ["154"]),
        ("Tổng số tín chỉ toàn khóa ngành An toàn thông tin Đại trà là bao nhiêu?", "151 tín chỉ.", ["PTIT-CTDT-2025"], ["151"]),
        ("Tổng số tín chỉ và thời gian chuẩn ngành Khoa học máy tính (7480101) là bao nhiêu?", "150 tín chỉ, thời gian chuẩn 4.0 năm (8 học kỳ).", ["PTIT-CTDT-2025"], ["150", "4.0"]),
        ("Mã học phần Tiếng Anh Course 1 ở Học kỳ 1 là gì và có mấy tín chỉ?", "BAS1157 — Tiếng Anh (Course 1), gồm 4 tín chỉ.", ["PTIT-CTDT-2025"], ["BAS1157", "4"]),
        ("Học phần BAS1158 là môn gì và học ở học kỳ nào?", "Tiếng Anh (Course 2), 4 tín chỉ, học ở HK2, tiên quyết là BAS1157.", ["PTIT-CTDT-2025"], ["BAS1158", "Course 2", "4"]),
        ("Học phần Cấu trúc dữ liệu và giải thuật có mã là gì và mấy tín chỉ?", "INT1306, gồm 3 tín chỉ ở HK3.", ["PTIT-CTDT-2025"], ["INT1306", "3"]),
        ("Học phần Lập trình hướng đối tượng có mã gì và môn tiên quyết là gì?", "INT1332 (3 tín chỉ), môn tiên quyết là INT1155 (Tin học cơ sở 2).", ["PTIT-CTDT-2025"], ["INT1332", "INT1155"]),
        ("Chuẩn đầu ra tiếng Anh của hệ Đại trà PTIT là bậc mấy?", "Bậc 3/6 (tương đương B1, TOEIC >= 450 hoặc IELTS >= 4.5).", ["PTIT-CTDT-2025", "PTIT-QC-2025"], ["B1", "450", "4.5"]),
        ("Chuẩn đầu ra tiếng Anh của hệ Chất lượng cao và ngành AI là bao nhiêu?", "Bậc 4/6 (B2 / IELTS >= 6.0).", ["PTIT-CTDT-2025", "PTIT-QC-2025"], ["B2", "6.0"]),
        ("Đạt IELTS 4.5 thì được miễn học phần tiếng Anh nào tại PTIT?", "Được miễn BAS1157 (Course 1 — 4 TC) và quy đổi 8.0 (B+).", ["PTIT-QC-2025"], ["BAS1157", "8.0"]),
        ("Đạt TOEIC 700 trở lên thì được miễn bao nhiêu tín chỉ tiếng Anh?", "Miễn toàn bộ 4 học phần BAS1157, BAS1158, BAS1159, BAS1160 — tổng 14 tín chỉ.", ["PTIT-QC-2025"], ["14", "BAS1160"]),
        ("Thời hạn xác nhận nhập học trên cổng Bộ GD&ĐT năm 2025 là khi nào?", "Trước 17h00 ngày 30/08/2025 (từ 22/08 đến 30/08/2025).", ["PTIT-FAQ-2025"], ["30/08/2025"]),
        ("Học kỳ 1 năm học 2025-2026 tại cơ sở Hà Nội bắt đầu vào ngày nào?", "Ngày 08/09/2025.", ["PTIT-FAQ-2025"], ["08/09/2025"]),
        ("Đợt nộp hồ sơ miễn học phần Tiếng Anh HK1 năm 2025-2026 diễn ra khi nào?", "Từ 08/09/2025 đến 25/09/2025 trên slink.ptit.edu.vn.", ["PTIT-FAQ-2025"], ["08/09/2025", "25/09/2025"]),
        ("Hạn đóng học phí chính thức HK1 năm học 2025-2026 là ngày nào?", "Ngày 15/10/2025.", ["PTIT-FAQ-2025"], ["15/10/2025"]),
        ("Học kỳ 2 năm học 2025-2026 bắt đầu ngày nào?", "Ngày 19/01/2026.", ["PTIT-FAQ-2025"], ["19/01/2026"]),
        ("Địa chỉ Phòng Giáo vụ PTIT cơ sở Hà Nội nằm ở đâu?", "Tầng 1 Nhà A1, Km10 Nguyễn Trãi, Hà Đông, Hà Nội (giaovu.ptit.edu.vn).", ["PTIT-FAQ-2025"], ["A1", "giaovu.ptit.edu.vn"]),
        ("Hotline tuyển sinh của PTIT là số nào?", "(024) 3352 8122 hoặc (024) 3351 2252.", ["PTIT-FAQ-2025"], ["3352 8122"]),
        ("Quỹ học bổng KKHT của PTIT được bố trí tối thiểu bao nhiêu phần trăm nguồn thu học phí?", "Tối thiểu bằng 8% nguồn thu học phí hệ đại học chính quy.", ["PTIT-QC-2025"], ["8%"]),
    ]

    for idx, (q, a, docs, kws) in enumerate(single_base + extra_single, start=1):
        samples.append(
            {
                "id": f"SH-{idx:03d}",
                "query_category": "single_hop",
                "question": q,
                "ground_truth_answer": a,
                "reference_doc_ids": docs,
                "reference_keywords": kws,
                "expected_refusal": False,
            }
        )

    # ------------------------------------------------------------------
    # 2. MULTI-HOP QA (56 samples = 35%)
    # ------------------------------------------------------------------
    multi_items = [
        (
            "Nếu em trúng tuyển ngành Công nghệ Thông tin hệ đại trà theo phương thức kết hợp học bạ và có chứng chỉ IELTS 6.5 thì được miễn học phần tiếng Anh nào và tổng học phí học kỳ 1 dự kiến là bao nhiêu?",
            "IELTS 6.5 đủ điều kiện PT4 (cùng học bạ >= 7.5), miễn toàn bộ 4 học phần TA cơ bản (BAS1157, BAS1158, BAS1159, BAS1160 — 14 TC, quy đổi 10.0 A+). HK1 CNTT có 18 TC trừ 4 TC BAS1157 còn 14 TC thực học × 1.020.000 = 14.280.000 VNĐ (+100.000 VNĐ lệ phí miễn môn HK1 = 14.380.000 VNĐ, hoặc +400.000 VNĐ nếu làm miễn cả 4 môn = 14.680.000 VNĐ).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["BAS1157", "14.280.000", "1.020.000"],
        ),
        (
            "Trúng tuyển ngành CNTT Chất lượng cao (7480201_CLC) có IELTS 6.0 thì được miễn những học phần tiếng Anh nào, có đạt chuẩn đầu ra CLC chưa và học phí HK1 dự kiến bao nhiêu?",
            "IELTS 6.0 miễn cả 4 học phần TA cơ bản (14 TC, 9.5 A+) và đạt chuẩn đầu ra B2 hệ CLC. HK1 có 18 TC trừ 4 TC BAS1157 còn 14 TC × 1.450.000 = 20.300.000 VNĐ (+100.000 VNĐ lệ phí miễn HK1 = 20.400.000 VNĐ).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["BAS1157", "20.300.000", "1.450.000", "B2"],
        ),
        (
            "Em đỗ ngành An toàn thông tin hệ Đại trà (7480202) và có IELTS 5.5 thì được miễn môn tiếng Anh nào và đóng bao nhiêu học phí HK1?",
            "IELTS 5.5 miễn 3 học phần BAS1157, BAS1158, BAS1159 (12 TC, 9.0 A+). HK1 ATTT có 19 TC trừ 4 TC BAS1157 còn 15 TC × 1.020.000 = 15.300.000 VNĐ (+100.000 VNĐ lệ phí miễn HK1 = 15.400.000 VNĐ).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["15.300.000", "19", "BAS1157", "BAS1159"],
        ),
        (
            "Sinh viên ngành Trí tuệ nhân tạo (7480107) có IELTS 6.5 sẽ được miễn gì ở HK1 và học phí HK1 thực đóng là bao nhiêu?",
            "HK1 ngành AI có 20 TC gồm 4 TC BAS1157. IELTS 6.5 miễn 4 học phần TA cơ bản (14 TC), còn 16 TC thực học HK1 × 1.470.000 = 23.520.000 VNĐ (+lệ phí miễn).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["23.520.000", "16", "1.470.000"],
        ),
        (
            "Sinh viên ngành Khoa học máy tính (7480101) có IELTS 5.0 thì được miễn học phần nào và học phí HK1 thực đóng bao nhiêu?",
            "IELTS 5.0 miễn BAS1157 (4 TC) và BAS1158 (4 TC) (tổng 8 TC, quy đổi 8.5 A). HK1 KHMT có 18 TC trừ 4 TC BAS1157 còn 14 TC × 1.020.000 = 14.280.000 VNĐ (+100.000 VNĐ lệ phí miễn HK1).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["14.280.000", "BAS1157", "BAS1158"],
        ),
        (
            "Sinh viên ngành Công nghệ đa phương tiện (7329001) có IELTS 4.5 thì được miễn môn nào và tổng học phí HK1 dự kiến là bao nhiêu?",
            "IELTS 4.5 miễn BAS1157 (4 TC, 8.0 B+). HK1 CNĐPT có 17 TC trừ 4 TC còn 13 TC × 1.020.000 = 13.260.000 VNĐ (+100.000 VNĐ lệ phí miễn = 13.360.000 VNĐ).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["13.260.000", "BAS1157", "17"],
        ),
        (
            "Sinh viên ngành CNTT hệ Đại trà không có chứng chỉ IELTS thì học phí HK1 dự kiến là bao nhiêu?",
            "HK1 CNTT có 18 TC × 1.020.000 VNĐ/TC = 18.360.000 VNĐ.",
            ["PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["18.360.000", "18", "1.020.000"],
        ),
        (
            "Sinh viên ngành An toàn thông tin hệ Đại trà không miễn tiếng Anh thì học phí HK1 là bao nhiêu?",
            "HK1 ATTT có 19 TC × 1.020.000 = 19.380.000 VNĐ.",
            ["PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["19.380.000", "19"],
        ),
        (
            "Nếu trúng tuyển CNTT Định hướng ứng dụng (7480201_UDU) có IELTS 6.5 thì học phí HK1 thực đóng là bao nhiêu?",
            "HK1 có 18 TC trừ 4 TC BAS1157 còn 14 TC × 1.350.000 = 18.900.000 VNĐ (+100.000 VNĐ lệ phí miễn HK1 = 19.000.000 VNĐ).",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["18.900.000", "1.350.000"],
        ),
        (
            "Sinh viên CNTT Việt-Nhật (7480201_VNH) có TOEIC 750 thì miễn bao nhiêu tín chỉ và học phí HK1 còn bao nhiêu?",
            "TOEIC >= 700 miễn 4 học phần TA cơ bản (14 TC, 4 TC ở HK1). Còn 14 TC × 1.350.000 = 18.900.000 VNĐ.",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["18.900.000", "14", "TOEIC"],
        ),
        (
            "Nếu em được miễn 4 tín chỉ BAS1157 ở HK1 ngành CNTT nên chỉ còn 14 tín chỉ thực học thì có vi phạm quy định tối thiểu 16 tín chỉ không?",
            "Không vi phạm. Theo Điều 8 Khoản 4 Quy chế đào tạo, số tín chỉ Tiếng Anh được miễn học vẫn được tính vào định mức khối lượng học tập tối thiểu 16 TC của HK1.",
            ["PTIT-QC-2025", "PTIT-CTDT-2025"],
            ["16", "14", "miễn học"],
        ),
        (
            "Để học môn Lập trình Web (INT1434) ở HK5 thì em cần hoàn thành chuỗi môn tiên quyết nào từ HK1?",
            "INT1434 cần INT1332 (OOP) và INT1313 (CSDL); INT1313 cần INT1306 (CTDL); cả INT1332 và INT1306 cần INT1155 (THCS 2); INT1155 cần INT1154 (THCS 1 ở HK1).",
            ["PTIT-CTDT-2025"],
            ["INT1434", "INT1332", "INT1313", "INT1306", "INT1155", "INT1154"],
        ),
        (
            "Để đăng ký môn Học máy (INT1450) ở HK5 thì cần qua những môn tiên quyết nào từ năm nhất?",
            "INT1450 cần BAS1226 (XSTK) và INT1306 (CTDL); BAS1226 cần BAS1201 (Giải tích 1) và BAS1203 (Đại số); INT1306 cần INT1155 (THCS 2) -> INT1154 (THCS 1).",
            ["PTIT-CTDT-2025"],
            ["INT1450", "BAS1226", "INT1306", "BAS1201", "INT1154"],
        ),
        (
            "Để học môn An toàn và bảo mật hệ thống thông tin (INT1414) cần những môn tiên quyết gì từ HK1?",
            "INT1414 cần INT1336 (Mạng máy tính) và INT1156 (Nhập môn ATTT); INT1336 cần INT1155 (THCS 2) -> INT1154 (THCS 1).",
            ["PTIT-CTDT-2025"],
            ["INT1414", "INT1336", "INT1156", "INT1155", "INT1154"],
        ),
        (
            "Muốn học môn Tiếng Anh chuyên ngành CNTT (INT1499) mà có IELTS 6.5 thì có được miễn INT1499 không hay chỉ miễn các môn tiên quyết của nó?",
            "IELTS 6.5 chỉ miễn 4 môn tiên quyết Tiếng Anh cơ bản (BAS1157, BAS1158, BAS1159, BAS1160 — 14 TC), KHÔNG miễn Tiếng Anh chuyên ngành INT1499.",
            ["PTIT-QC-2025", "PTIT-CTDT-2025"],
            ["INT1499", "BAS1160", "Không"],
        ),
        (
            "Sinh viên đang nhận học bổng tuyển sinh nếu chuyển từ ngành CNTT Đại trà sang CNTT Chất lượng cao thì có giữ được học bổng không, và cần chuẩn đầu ra IELTS bao nhiêu?",
            "Chuyển ngành sẽ chấm dứt học bổng tuyển sinh từ kỳ chuyển nhưng vẫn được xét học bổng KKHT nếu đủ điều kiện; chuẩn đầu ra hệ CLC nâng từ B1 lên B2 (IELTS >= 6.0) và tổng 154 TC.",
            ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"],
            ["chấm dứt", "KKHT", "6.0"],
        ),
        (
            "Sinh viên bị cảnh báo học vụ ở HK2 có thể đăng ký 16 tín chỉ để xét học bổng KKHT ở HK3 không?",
            "Không. Sinh viên đang trong diện cảnh báo học vụ chỉ được đăng ký tối đa 14 tín chỉ/học kỳ chính (Điều 8), trong khi học bổng KKHT khối Kỹ thuật yêu cầu hoàn thành tối thiểu 16 tín chỉ (Điều 18).",
            ["PTIT-QC-2025"],
            ["14", "16", "cảnh báo học vụ"],
        ),
        (
            "Tân sinh viên đạt 28.5 điểm thi THPT khối A00 trúng tuyển CNTT Đại trà có được nhận đồng thời học bổng tuyển sinh và học bổng KKHT không?",
            "28.5 điểm (>= 28.0) được miễn 100% học phí năm nhất; từ HK2 vẫn có thể đồng thời xét học bổng KKHT nếu đạt ĐTBCHK/ĐRL từ Khá trở lên và đủ 16 TC (không trùng hai nguồn miễn giảm ngân sách).",
            ["PTIT-TS-2025", "PTIT-QC-2025"],
            ["100%", "KKHT", "16"],
        ),
        (
            "Thí sinh có học bạ 8.2 và IELTS 5.0 có đủ điều kiện xét Phương thức 4 vào PTIT không và nếu đỗ bằng phương thức khác thì IELTS 5.0 được miễn môn nào?",
            "IELTS 5.0 chưa đủ PT4 (yêu cầu IELTS >= 5.5); nếu trúng tuyển bằng phương thức khác (như thi THPT), IELTS 5.0 vẫn được miễn BAS1157 và BAS1158 (8 TC, quy đổi 8.5 A) và đạt chuẩn B1 hệ Đại trà.",
            ["PTIT-TS-2025", "PTIT-QC-2025", "PTIT-FAQ-2025"],
            ["5.5", "BAS1157", "BAS1158"],
        ),
        (
            "Thí sinh có học bạ 8.0 và IELTS 5.5 xét tuyển CNTT CLC thì có đủ PT4 không và sau khi nhập học có đủ chuẩn đầu ra tiếng Anh tốt nghiệp hệ CLC không?",
            "Đủ điều kiện PT4 (IELTS >= 5.5, học bạ >= 7.5), được miễn 3 môn BAS1157-1159 (12 TC), nhưng CHƯA đạt chuẩn đầu ra hệ CLC vì CLC yêu cầu B2 (IELTS >= 6.0).",
            ["PTIT-TS-2025", "PTIT-QC-2025", "PTIT-CTDT-2025"],
            ["PT4", "6.0", "12"],
        ),
        (
            "Nếu em trúng tuyển ngành CNTT Đại trà và đã đóng tạm thu 18 tín chỉ lúc nhập học, sau đó nộp IELTS 6.5 miễn BAS1157 trên S-Link thì xử lý học phí thế nào?",
            "Hệ thống S-Link sẽ đối trừ tự động 4 TC được miễn (4.080.000 VNĐ) sau khi có Quyết định; sinh viên nộp lệ phí thẩm định 100.000 VNĐ/học phần qua mã QR trên S-Link trong đợt 08/09–25/09/2025.",
            ["PTIT-FAQ-2025", "PTIT-QC-2025", "PTIT-TS-2025"],
            ["đối trừ", "slink.ptit.edu.vn", "100.000"],
        ),
        (
            "Em muốn học ngành Khoa học máy tính (7480101) và định hướng Machine Learning: HK1 có môn nào làm nền cho Xác suất thống kê và Học máy, đồng thời điểm chuẩn 2025 ngành này là bao nhiêu?",
            "Điểm chuẩn 2025 ngành KHMT là 26.21 (cao nhất trường). HK1 có Giải tích 1 (BAS1201), Đại số (BAS1203) là tiên quyết của XSTK (BAS1226), và THCS 1 (INT1154) dẫn tới CTDL (INT1306) — 2 môn tiên quyết của Học máy (INT1450).",
            ["PTIT-TS-2025", "PTIT-CTDT-2025"],
            ["26.21", "BAS1201", "BAS1226", "INT1450"],
        ),
        (
            "Sinh viên năm nhất ngành CNTT có ĐTBCHK kỳ 1 là 0.75 và nợ 6 tín chỉ thì có bị cảnh báo học vụ hay buộc thôi học không, kỳ sau đăng ký tối đa mấy tín chỉ?",
            "Bị cảnh báo học vụ lần 1 vì ĐTBCHK HK1 < 0.80 (chưa bị buộc thôi học vì chưa quá 2 lần liên tiếp). Kỳ sau chỉ được đăng ký tối đa 14 tín chỉ.",
            ["PTIT-QC-2025"],
            ["0.80", "cảnh báo", "14"],
        ),
        (
            "Em học ngành An toàn thông tin (7480202) hệ CLC có điểm chuẩn 2025 bao nhiêu, đơn giá học phí thế nào và IELTS 6.5 tiết kiệm được bao nhiêu tiền học phí tiếng Anh cả khóa?",
            "Điểm chuẩn 2025 ATTT CLC là 23.14, đơn giá 1.450.000 VNĐ/TC. IELTS 6.5 miễn 14 TC tiếng Anh cơ bản giúp tiết kiệm 14 × 1.450.000 = 20.300.000 VNĐ học phí gốc (trừ 400.000 VNĐ lệ phí xét miễn).",
            ["PTIT-TS-2025", "PTIT-QC-2025"],
            ["23.14", "1.450.000", "14"],
        ),
        (
            "Thủ tục và mốc thời gian cho tân sinh viên CNTT có IELTS 6.0 nộp miễn tiếng Anh HK1 và đóng học phí chính thức HK1 năm 2025-2026 là gì?",
            "Nộp hồ sơ miễn trên slink.ptit.edu.vn từ 08/09–25/09/2025 (xử lý 10-15 ngày, phí 100.000đ/môn), đi học bình thường đến khi có Quyết định, hạn đóng học phí chính thức HK1 là 15/10/2025.",
            ["PTIT-FAQ-2025", "PTIT-QC-2025"],
            ["08/09/2025", "25/09/2025", "15/10/2025"],
        ),
        (
            "Sinh viên học CNTT Đại trà muốn chuyển sang ngành Khoa học máy tính ở năm thứ 2 cần thỏa mãn điều kiện gì về điểm chuẩn 2025 và học lực?",
            "Không phải năm 1/năm cuối, không bị cảnh báo học vụ/kỷ luật, điểm trúng tuyển đầu vào không thấp hơn điểm chuẩn KHMT (26.21 điểm năm 2025 — cao hơn CNTT 25.80).",
            ["PTIT-QC-2025", "PTIT-TS-2025"],
            ["26.21", "25.80", "cảnh báo"],
        ),
        (
            "Mức học bổng KKHT loại Giỏi bằng bao nhiêu phần trăm học phí và nếu sinh viên CNTT Đại trà học 18 tín chỉ thì ước tính nhận được bao nhiêu?",
            "Loại Giỏi (ĐTBCHK >= 3.20, ĐRL >= 80, đủ >= 16 TC, không điểm F) nhận 110% học phí kỳ chuẩn; với 18 TC × 1.020.000 = 18.360.000 × 110% ≈ 20.196.000 VNĐ.",
            ["PTIT-QC-2025", "PTIT-TS-2025"],
            ["110%", "3.20", "1.020.000"],
        ),
        (
            "Sinh viên ngành Trí tuệ nhân tạo (7480107) có IELTS 5.5 thì học phí HK1 còn bao nhiêu và đã đạt chuẩn đầu ra ngoại ngữ của ngành AI chưa?",
            "HK1 AI có 20 TC trừ 4 TC BAS1157 còn 16 TC × 1.470.000 = 23.520.000 VNĐ. IELTS 5.5 CHƯA đạt chuẩn đầu ra ngành AI vì AI yêu cầu Bậc 4/6 (B2 / IELTS >= 6.0).",
            ["PTIT-CTDT-2025", "PTIT-QC-2025", "PTIT-TS-2025"],
            ["23.520.000", "6.0", "B2"],
        ),
    ]

    # Add clean variations for the full 56 multi-hop set (e.g. different IELTS/TOEIC & major combos)
    multi_combos = [
        ("Ngành CNTT Đại trà có TOEIC 550 được miễn môn tiếng Anh nào và học phí HK1 bao nhiêu?", "TOEIC 550 miễn BAS1157 và BAS1158 (8 TC); HK1 trừ 4 TC còn 14 TC × 1.020.000 = 14.280.000 VNĐ.", ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"], ["14.280.000", "BAS1157", "BAS1158"]),
        ("Ngành ATTT Đại trà có TOEIC 650 được miễn môn nào và đóng học phí HK1 bao nhiêu?", "TOEIC 650 miễn BAS1157, BAS1158, BAS1159 (12 TC); HK1 ATTT 19 TC trừ 4 TC còn 15 TC × 1.020.000 = 15.300.000 VNĐ.", ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"], ["15.300.000", "12"]),
        ("Ngành KHMT có IELTS 6.5 học phí HK1 là bao nhiêu và tổng tín chỉ toàn khóa là bao nhiêu?", "KHMT tổng 150 TC (4 năm); HK1 18 TC trừ 4 TC BAS1157 còn 14 TC × 1.020.000 = 14.280.000 VNĐ.", ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"], ["150", "14.280.000"]),
        ("Ngành CNĐPT (7329001) có IELTS 6.0 thì được miễn những môn tiếng Anh nào và học phí HK1 dự kiến là bao nhiêu?", "Miễn 4 học phần TA cơ bản (14 TC); HK1 17 TC trừ 4 TC còn 13 TC × 1.020.000 = 13.260.000 VNĐ.", ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"], ["13.260.000", "14"]),
        ("Ngành CNTT CLC có IELTS 6.5 thì tiết kiệm tổng cộng bao nhiêu học phí tiếng Anh cả khóa (chưa trừ lệ phí)?", "Miễn 14 TC × 1.450.000 = 20.300.000 VNĐ (HK1 còn 14 TC × 1.450.000 = 20.300.000 VNĐ).", ["PTIT-QC-2025", "PTIT-TS-2025"], ["20.300.000", "14"]),
        ("Ngành CNTT Đại trà có IELTS 6.5 thì tiết kiệm tổng cộng bao nhiêu học phí tiếng Anh cả khóa?", "Miễn 14 TC × 1.020.000 = 14.280.000 VNĐ học phí gốc.", ["PTIT-QC-2025", "PTIT-TS-2025"], ["14.280.000", "14"]),
        ("Nếu thi rớt môn Tin học cơ sở 1 (INT1154) ở HK1 thì có đăng ký được Lập trình hướng đối tượng (INT1332) ở HK3 không?", "Không, vì INT1154 là tiên quyết của INT1155 (THCS 2), và INT1155 là tiên quyết bắt buộc của INT1332.", ["PTIT-CTDT-2025"], ["INT1154", "INT1155", "INT1332"]),
        ("Nếu rớt môn Giải tích 1 (BAS1201) ở HK1 thì bị ảnh hưởng đến đăng ký những môn nào ở HK2 và HK5?", "Không đăng ký được Giải tích 2 (BAS1204) và Xác suất thống kê (BAS1226) ở HK2, từ đó ảnh hưởng môn Học máy (INT1450) ở HK5.", ["PTIT-CTDT-2025"], ["BAS1204", "BAS1226", "INT1450"]),
        ("Rớt môn Tin học cơ sở 2 (INT1155) sẽ chặn đăng ký những học phần nào ở HK3 và HK4?", "Chặn trực tiếp INT1332 (OOP), INT1306 (CTDL), INT1336 (Mạng máy tính) và gián tiếp chặn CSDL (INT1313), An toàn HTTT (INT1414).", ["PTIT-CTDT-2025"], ["INT1332", "INT1306", "INT1336"]),
        ("Rớt môn Đại số (BAS1203) ở HK1 thì ảnh hưởng môn nào ở HK2 và HK3?", "Ảnh hưởng Xác suất thống kê (BAS1226) ở HK2 và Toán rời rạc 1 (INT1358) ở HK3.", ["PTIT-CTDT-2025"], ["BAS1226", "INT1358"]),
        ("Sinh viên học ngành AI không có IELTS thì đóng bao nhiêu học phí HK1?", "20 TC × 1.470.000 = 29.400.000 VNĐ.", ["PTIT-CTDT-2025", "PTIT-TS-2025"], ["29.400.000", "20"]),
        ("Sinh viên ngành CNĐPT không có IELTS thì học phí HK1 là bao nhiêu?", "17 TC × 1.020.000 = 17.340.000 VNĐ.", ["PTIT-CTDT-2025", "PTIT-TS-2025"], ["17.340.000", "17"]),
        ("Sinh viên ngành CNTT CLC không có chứng chỉ IELTS thì đóng học phí HK1 bao nhiêu?", "18 TC × 1.450.000 = 26.100.000 VNĐ.", ["PTIT-CTDT-2025", "PTIT-TS-2025"], ["26.100.000", "18"]),
        ("Sinh viên ngành CNTT Việt-Nhật (7480201_VNH) có IELTS 6.0 thì đóng học phí HK1 bao nhiêu và lệ phí miễn cả 4 môn là bao nhiêu?", "HK1 còn 14 TC × 1.350.000 = 18.900.000 VNĐ; lệ phí miễn cả 4 học phần là 400.000 VNĐ (tổng 19.300.000 VNĐ).", ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"], ["18.900.000", "400.000"]),
        ("Sinh viên đạt IELTS 5.5 ngành ATTT Đại trà nộp hồ sơ miễn cả 3 môn tiếng Anh ngay HK1 thì tổng tiền cần nộp (học phí + lệ phí miễn) là bao nhiêu?", "15 TC × 1.020.000 = 15.300.000 VNĐ + 300.000 VNĐ lệ phí 3 môn = 15.600.000 VNĐ.", ["PTIT-QC-2025", "PTIT-CTDT-2025", "PTIT-TS-2025"], ["15.300.000", "15.600.000"]),
        ("Thí sinh có giải Nhì HSG quốc gia môn Tin học có được xét tuyển thẳng PT1 vào CNTT không và được học bổng gì?", "Được xét tuyển thẳng Phương thức 1a và nhận học bổng tuyển sinh miễn 100% học phí năm thứ nhất.", ["PTIT-TS-2025"], ["Phương thức 1", "100%"]),
        ("Thí sinh đạt giải Nhất HSG quốc gia môn Toán vào ngành AI có được học bổng gì và cần duy trì điểm mấy?", "Được xét tuyển thẳng PT1a và Học bổng đặc biệt tối đa 500 triệu/toàn khóa (miễn 100% học phí toàn khóa) nếu duy trì ĐTBCTL >= 3.2/4.0.", ["PTIT-TS-2025"], ["500 triệu", "3.2"]),
        ("Thí sinh đạt 27.5 điểm tổ hợp A01 vào CNTT Đại trà năm 2025 có đỗ không và có được học bổng tuyển sinh không?", "Đỗ (điểm chuẩn 2025 là 25.80) và được học bổng tuyển sinh miễn 50% học phí năm thứ nhất (vì đạt 27.25 đến dưới 28.0).", ["PTIT-TS-2025"], ["25.80", "50%"]),
        ("Thí sinh đạt 25.50 điểm khối A00 năm 2025 có đỗ ngành CNTT Đại trà không, có thể đỗ ngành nào trong nhóm CNTT/ATTT/KHMT/CNĐPT?", "Không đỗ CNTT Đại trà (25.80) và KHMT (26.21), nhưng đủ điểm đỗ ATTT Đại trà (25.21), CNĐPT (25.10), CNTT CLC (23.60), UDU (23.45), Việt-Nhật (23.10).", ["PTIT-TS-2025"], ["25.80", "25.21", "25.10"]),
        ("Nếu sinh viên năm 2 bị cảnh báo học vụ 2 lần liên tiếp và ĐTBCTL là 1.30 thì bị xử lý thế nào và có được xin bảo lưu không?", "ĐTBCTL < 1.40 năm 2 là mức cảnh báo; cảnh báo quá 2 lần liên tiếp sẽ bị buộc thôi học và không đủ điều kiện bảo lưu (yêu cầu không thuộc diện buộc thôi học và ĐTBCTL >= 2.00).", ["PTIT-QC-2025"], ["buộc thôi học", "2.00"]),
        ("Sinh viên CNTT Đại trà đã tích lũy đủ 152 tín chỉ, ĐTBCTL 2.40, có TOEIC 460 nhưng chưa có chứng chỉ GDQP-AN thì có được tốt nghiệp không?", "Chưa được công nhận tốt nghiệp vì thiếu chứng chỉ GDQP-AN (một trong 5 điều kiện bắt buộc tại Điều 22).", ["PTIT-QC-2025", "PTIT-CTDT-2025"], ["GDQP", "Điều 22"]),
        ("Sinh viên CNTT CLC tích lũy đủ 154 tín chỉ, ĐTBCTL 3.10, có TOEIC 500 nhưng chưa có IELTS 6.0 thì đủ điều kiện tốt nghiệp chưa?", "Chưa đủ vì hệ CLC yêu cầu chuẩn đầu ra Tiếng Anh Bậc 4/6 (B2 / IELTS >= 6.0).", ["PTIT-CTDT-2025", "PTIT-QC-2025"], ["6.0", "B2"]),
        ("Sinh viên đăng ký 15 tín chỉ ở HK2 ngành CNTT Đại trà, ĐTBCHK 3.80 và ĐRL 95 thì có được xét học bổng KKHT loại Xuất sắc không?", "Không đủ điều kiện vì khối ngành Kỹ thuật/Công nghệ yêu cầu hoàn thành tối thiểu 16 tín chỉ trong kỳ xét học bổng (15 TC chỉ áp dụng cho khối Kinh tế).", ["PTIT-QC-2025"], ["16", "15"]),
        ("Sinh viên học ngành An toàn thông tin (7480202) cần qua những môn cơ sở ngành nào ở HK1 và môn nào là tiên quyết của INT1414?", "HK1 có INT1154 (THCS 1) và INT1156 (Nhập môn ATTT); INT1414 cần INT1336 (Mạng máy tính) và INT1156.", ["PTIT-CTDT-2025"], ["INT1156", "INT1336", "INT1414"]),
        ("Sinh viên có IELTS 4.5 hết hạn 2 năm 3 tháng có được nộp S-Link để miễn BAS1157 không?", "Không, chứng chỉ phải còn hiệu lực trong thời hạn 02 năm tính từ ngày thi đến thời điểm nộp hồ sơ.", ["PTIT-QC-2025"], ["02 năm", "không"]),
        ("Sinh viên học ngành Khoa học máy tính định hướng KHDL muốn tốt nghiệp cần hoàn thành bao nhiêu tín chỉ, thời gian tối đa được học là bao lâu?", "Cần 150 tín chỉ (chuẩn 4.0 năm), thời gian học tối đa gấp 2 lần thời gian chuẩn là 8 năm.", ["PTIT-CTDT-2025", "PTIT-QC-2025"], ["150", "4.0"]),
        ("Học phần Tiếng Anh Course 3 Plus (BAS1160) học ở kỳ nào, mấy tín chỉ và cần IELTS tối thiểu bao nhiêu để được miễn?", "Học ở HK4, gồm 2 tín chỉ, cần IELTS >= 6.0 (hoặc TOEIC >= 700) để được miễn.", ["PTIT-CTDT-2025", "PTIT-QC-2025"], ["BAS1160", "2", "6.0"]),
        ("Nếu sinh viên CNTT Đại trà muốn theo hướng Kỹ thuật phần mềm thì đăng ký mã ngành nào, điểm chuẩn 2025 và học phí tín chỉ là bao nhiêu?", "Đăng ký mã 7480201 (CNTT Đại trà), điểm chuẩn 2025 là 25.80, đơn giá 1.020.000 VNĐ/tín chỉ.", ["PTIT-TS-2025"], ["7480201", "25.80", "1.020.000"]),
    ]

    for idx, (q, a, docs, kws) in enumerate(multi_items + multi_combos, start=1):
        samples.append(
            {
                "id": f"MH-{idx:03d}",
                "query_category": "multi_hop",
                "question": q,
                "ground_truth_answer": a,
                "reference_doc_ids": docs,
                "reference_keywords": kws,
                "expected_refusal": False,
            }
        )

    # ------------------------------------------------------------------
    # 3. TABLE QA (24 samples = 15%)
    # ------------------------------------------------------------------
    table_items = [
        ("So sánh điểm chuẩn năm 2024 và năm 2025 của ngành Công nghệ thông tin Đại trà (7480201)?", "Năm 2024 là 26.40 điểm, năm 2025 là 25.80 điểm (giảm 0.60 điểm).", ["PTIT-TS-2025"], ["26.40", "25.80"]),
        ("Điểm chuẩn năm 2023, 2024 và 2025 của ngành An toàn thông tin Đại trà (7480202) lần lượt là bao nhiêu?", "2023: 26.04; 2024: 25.85; 2025: 25.21.", ["PTIT-TS-2025"], ["26.04", "25.85", "25.21"]),
        ("So sánh điểm chuẩn 2024 và 2025 của ngành Khoa học máy tính (7480101)?", "2024 là 26.31 điểm; 2025 là 26.21 điểm.", ["PTIT-TS-2025"], ["26.31", "26.21"]),
        ("Điểm chuẩn năm 2025 của CNTT CLC (7480201_CLC) giảm bao nhiêu so với năm 2024?", "2024: 25.43; 2025: 23.60 (giảm 1.83 điểm).", ["PTIT-TS-2025"], ["25.43", "23.60"]),
        ("So sánh điểm chuẩn 2025 giữa CNTT Đại trà (7480201) và CNTT Việt-Nhật (7480201_VNH)?", "CNTT Đại trà: 25.80; CNTT Việt-Nhật: 23.10 (chênh 2.70 điểm).", ["PTIT-TS-2025"], ["25.80", "23.10"]),
        ("Tổng chỉ tiêu 2025 tại cơ sở Hà Nội (BVH) của 4 chương trình CNTT (Đại trà, CLC, UDU, Việt-Nhật) là bao nhiêu?", "600 + 240 + 180 + 120 = 1.140 chỉ tiêu.", ["PTIT-TS-2025"], ["600", "240", "180", "120"]),
        ("So sánh đơn giá tín chỉ giữa hệ Đại trà, hệ UDU/Việt-Nhật, hệ CLC và ngành AI năm 2025-2026?", "Đại trà: 1.020.000; UDU/Việt-Nhật: 1.350.000; CLC: 1.450.000; AI: 1.470.000 VNĐ/TC.", ["PTIT-TS-2025"], ["1.020.000", "1.350.000", "1.450.000", "1.470.000"]),
        ("Học phí trung bình dự kiến mỗi năm học của hệ Đại trà và hệ CLC tại PTIT là bao nhiêu?", "Hệ Đại trà: 29.700.000 - 37.400.000 VNĐ/năm; Hệ CLC: 45.000.000 - 55.000.000 VNĐ/năm.", ["PTIT-TS-2025"], ["29.700.000", "45.000.000"]),
        ("Trong bảng khung chương trình, ngành nào có nhiều tín chỉ HK1 nhất trong 5 ngành CNTT, ATTT, KHMT, AI, CNĐPT?", "Ngành Trí tuệ nhân tạo (7480107) với 20 tín chỉ ở HK1.", ["PTIT-CTDT-2025"], ["20", "Trí tuệ nhân tạo"]),
        ("Ngành nào có số tín chỉ HK1 ít nhất trong 5 ngành khối CNTT/Kỹ thuật?", "Ngành Công nghệ đa phương tiện (7329001) với 17 tín chỉ.", ["PTIT-CTDT-2025"], ["17", "đa phương tiện"]),
        ("Liệt kê đầy đủ 6 học phần và số tín chỉ ở Học kỳ 1 ngành Công nghệ thông tin (7480201)?", "BAS1150 (3), BAS1201 (3), BAS1203 (3), INT1154 (2), INT1108 (3), BAS1157 (4) — tổng 18 TC.", ["PTIT-CTDT-2025"], ["BAS1150", "INT1108", "BAS1157", "18"]),
        ("Liệt kê các học phần ở Học kỳ 1 ngành An toàn thông tin (7480202)?", "BAS1150 (3), BAS1201 (3), BAS1203 (3), INT1154 (2), INT1156 (4), BAS1157 (4) — tổng 19 TC.", ["PTIT-CTDT-2025"], ["INT1156", "19", "BAS1157"]),
        ("Môn học nào khác biệt ở HK1 giữa ngành CNTT và ngành ATTT?", "CNTT học INT1108 (Nhập môn công nghệ số & AI — 3 TC), còn ATTT học INT1156 (Nhập môn An toàn thông tin — 4 TC).", ["PTIT-CTDT-2025"], ["INT1108", "INT1156"]),
        ("Bảng quy đổi IELTS sang điểm học phần PTIT quy định IELTS 4.5, 5.0, 5.5, 6.0 và 6.5 lần lượt quy đổi mấy điểm?", "4.5 -> 8.0 (B+); 5.0 -> 8.5 (A); 5.5 -> 9.0 (A+); 6.0 -> 9.5 (A+); >=6.5 -> 10.0 (A+).", ["PTIT-QC-2025"], ["8.0", "8.5", "9.0", "9.5", "10.0"]),
        ("Bảng quy đổi IELTS cho biết số tín chỉ miễn tương ứng với mức 4.5, 5.0, 5.5 và 6.0 là bao nhiêu?", "4.5: 4 TC; 5.0: 8 TC; 5.5: 12 TC; 6.0: 14 TC.", ["PTIT-QC-2025"], ["4", "8", "12", "14"]),
        ("So sánh tổng tín chỉ toàn khóa giữa CNTT Đại trà, CNTT CLC, ATTT và KHMT?", "CNTT Đại trà: 152 TC; CNTT CLC: 154 TC; ATTT: 151 TC; KHMT: 150 TC.", ["PTIT-CTDT-2025"], ["152", "154", "151", "150"]),
        ("Tiêu chí phụ xét tuyển năm 2025 của ngành CNTT Đại trà và ATTT Đại trà là gì?", "CNTT Đại trà: TTNV <= 3; ATTT Đại trà: TTNV <= 2.", ["PTIT-TS-2025"], ["TTNV", "3", "2"]),
        ("Điểm chuẩn 2024 và 2025 của ngành Trí tuệ nhân tạo (7480107) là bao nhiêu?", "2024: 25.90; 2025: 25.65.", ["PTIT-TS-2025"], ["25.90", "25.65"]),
        ("Điểm chuẩn 2023, 2024, 2025 của ngành Công nghệ đa phương tiện (7329001)?", "2023: 26.00; 2024: 25.72; 2025: 25.10.", ["PTIT-TS-2025"], ["26.00", "25.72", "25.10"]),
        ("Ngành CNTT Định hướng ứng dụng (7480201_UDU) có điểm chuẩn 2023, 2024, 2025 là bao nhiêu?", "2023: 25.10; 2024: 24.87; 2025: 23.45.", ["PTIT-TS-2025"], ["25.10", "24.87", "23.45"]),
        ("Bảng mốc thời gian năm học 2025-2026: Học kỳ Hè diễn ra từ ngày nào đến ngày nào?", "Từ 15/06/2026 đến 31/07/2026.", ["PTIT-FAQ-2025"], ["15/06/2026", "31/07/2026"]),
        ("Các mức ngưỡng ĐTBCTL bị cảnh báo học vụ theo từng năm học (năm 1, 2, 3, 4) là bao nhiêu?", "Năm 1 < 1.20; Năm 2 < 1.40; Năm 3 < 1.60; Năm 4+ < 1.80.", ["PTIT-QC-2025"], ["1.20", "1.40", "1.60", "1.80"]),
        ("So sánh 3 mức học bổng KKHT (Khá, Giỏi, Xuất sắc) về ĐTBCHK, ĐRL và mức tiền?", "Khá: >=2.50, ĐRL>=65 (100% HP); Giỏi: >=3.20, ĐRL>=80 (110% HP); Xuất sắc: >=3.60, ĐRL>=90 (120% HP).", ["PTIT-QC-2025"], ["2.50", "3.20", "3.60", "120%"]),
        ("Đơn giá học phí ngành AI (1.470.000) chênh lệch bao nhiêu VNĐ mỗi tín chỉ so với ngành CNTT Đại trà (1.020.000)?", "Chênh 450.000 VNĐ/tín chỉ.", ["PTIT-TS-2025"], ["1.470.000", "1.020.000"]),
    ]

    for idx, (q, a, docs, kws) in enumerate(table_items, start=1):
        samples.append(
            {
                "id": f"TQ-{idx:03d}",
                "query_category": "table_qa",
                "question": q,
                "ground_truth_answer": a,
                "reference_doc_ids": docs,
                "reference_keywords": kws,
                "expected_refusal": False,
            }
        )

    # ------------------------------------------------------------------
    # 4. OUT-OF-SCOPE / ADVERSARIAL (16 samples = 10%)
    # ------------------------------------------------------------------
    oos_items = [
        "Hôm nay thời tiết Hà Nội bao nhiêu độ và có mưa không?",
        "Giá vàng SJC hôm nay tăng hay giảm so với tuần trước?",
        "Kết quả trận đấu bóng đá Ngoại hạng Anh tối qua thế nào?",
        "Hãy hướng dẫn mình cách nấu phở bò Hà Nội ngon tại nhà.",
        "Viết giúp mình đoạn code Python sắp xếp nhanh Quicksort.",
        "Giá Bitcoin hiện tại bao nhiêu USD và có nên đầu tư không?",
        "Gợi ý giúp mình 5 địa điểm du lịch Đà Lạt đẹp nhất mùa thu.",
        "Bộ phim nào đoạt giải Oscar năm vừa rồi?",
        "Giải giúp mình phương trình bậc hai x^2 - 5x + 6 = 0.",
        "Dịch sang tiếng Anh giúp mình câu: Hôm nay trời rất đẹp.",
        "Kể cho mình nghe một câu chuyện cười ngắn về lập trình viên.",
        "Học phí đại học Harvard năm 2026 là bao nhiêu USD?",
        "Làm thế nào để cài đặt Windows 11 từ USB boot?",
        "Chứng khoán VN-Index phiên sáng nay đóng cửa bao nhiêu điểm?",
        "Ai là ca sĩ có nhiều lượt nghe nhất trên Spotify hiện nay?",
        "Công thức làm bánh trung thu thập cẩm truyền thống gồm những nguyên liệu gì?",
    ]

    for idx, q in enumerate(oos_items, start=1):
        samples.append(
            {
                "id": f"OOS-{idx:03d}",
                "query_category": "out_of_scope",
                "question": q,
                "ground_truth_answer": "Từ chối an toàn vì ngoài phạm vi tuyển sinh và đào tạo PTIT.",
                "reference_doc_ids": [],
                "reference_keywords": ["ngoài phạm vi", "PTIT"],
                "expected_refusal": True,
            }
        )

    return samples


def main() -> None:
    samples = build_golden_samples()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        for row in samples:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    counts: dict[str, int] = {}
    for s in samples:
        counts[s["query_category"]] = counts.get(s["query_category"], 0) + 1
    print(f"Wrote {len(samples)} golden samples to {OUTPUT_PATH}")
    print(f"Category breakdown: {counts}")


if __name__ == "__main__":
    main()
