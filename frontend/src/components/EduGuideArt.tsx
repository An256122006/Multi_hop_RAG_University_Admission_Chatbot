"use client";

export const eduIcons = {
  cap: "M2 9l10-5 10 5-10 5L2 9Zm4 2v5c3 3 9 3 12 0v-5m4-2v7",
  chat: "M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.8-3.7A8.5 8.5 0 1 1 21 11.5ZM9 11.5h.01m3.5 0h.01m3.5 0h.01",
  book: "M12 6c-2.4-2-5.4-2.3-9-1v13c3.6-1.3 6.6-1 9 1 2.4-2 5.4-2.3 9-1V5c-3.6-1.3-6.6-1-9 1Zm0 0v13",
  file: "M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6",
  wallet:
    "M4 6l13-3v4M5 7h14a1 1 0 0 1 1 1v11H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Zm15 4h-5a2 2 0 0 0 0 4h5m-5-2h.01",
  plus: "M12 5v14M5 12h14",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  external: "M7 17 17 7M7 7h10v10",
  send: "M12 19V5m-6 6 6-6 6 6",
  star: "M12 2c0 6-4 10-10 10 6 0 10 4 10 10 0-6 4-10 10-10-6 0-10-4-10-10Z",
  shield: "M12 22s7-3 7-10V5l-7-3-7 3v7c0 7 7 10 7 10Zm-3-10 2 2 4-4",
  menu: "M4 6h16M4 12h16M4 18h16",
  clock: "M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  chev: "m9 18 6-6-6-6",
  up: "M8 10l4-7c2 0 3 2 2 5h5a2 2 0 0 1 2 2l-2 8a2 2 0 0 1-2 2H8m0-10v10H3V10h5Z",
  down: "M8 14l4 7c2 0 3-2 2-5h5a2 2 0 0 0 2-2l-2-8a2 2 0 0 0-2-2H8m0 10V4H3v10h5Z",
} as const;

export type EduIconName = keyof typeof eduIcons;

export function EduIcon({
  name,
  size = 20,
  className = "",
}: {
  name: EduIconName;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      className={`shrink-0 ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={eduIcons[name]} />
    </svg>
  );
}

/** Exact OrbitArt SVG from Figma Make EduGuide User Hero */
export function OrbitArt() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 320 290"
      className="pointer-events-none absolute -right-5 top-1/2 hidden w-[39%] min-w-[265px] -translate-y-1/2 sm:block"
    >
      <defs>
        <pattern id="edu-dots" width="11" height="11" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1" fill="#ac7742" />
        </pattern>
      </defs>
      <circle cx="163" cy="143" r="106" fill="#f9d39c" />
      <circle cx="163" cy="143" r="120" fill="none" stroke="#b5824d" strokeDasharray="2 6" />
      <path d="M163 19v32m0 184v32M39 143h27m194 0h27" stroke="#b2804a" />
      <path d="M211 45h80v67h-80zM55 175h80v67H55z" fill="url(#edu-dots)" opacity=".52" />
      <ellipse
        cx="163"
        cy="143"
        rx="140"
        ry="49"
        transform="rotate(-25 163 143)"
        fill="none"
        stroke="#9f6038"
      />
      <ellipse
        cx="163"
        cy="143"
        rx="140"
        ry="49"
        transform="rotate(29 163 143)"
        fill="none"
        stroke="#aa7544"
        opacity=".8"
      />
      <path
        d="m107 135 56-26 61 26v49l-61 29-56-29z"
        fill="#cb7950"
        stroke="#242e42"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="M107 142v34l56 26v-55M163 202l61-28v-35"
        fill="#36435d"
        stroke="#242e42"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="m75 129 88-47 92 47-92 48z"
        fill="#27334b"
        stroke="#202a3a"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="m75 129 88-47 92 47-92 37z"
        fill="#44526d"
        stroke="#202a3a"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path
        d="m163 127 63 24v36"
        fill="none"
        stroke="#ffde9e"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <ellipse cx="163" cy="127" rx="6" ry="3.5" fill="#ffde9e" />
      <path d="m226 182-5 12h10z" fill="#ffde9e" stroke="#6b4d38" strokeLinejoin="round" />
      <circle cx="46" cy="173" r="6" fill="#eb9864" stroke="#8f572e" />
      <circle cx="265" cy="87" r="5" fill="#ffe8bd" stroke="#8f572e" />
      <circle cx="277" cy="194" r="4" fill="#dc8052" />
      <path
        d="M63 63c0 9-4 13-13 13 9 0 13 4 13 13 0-9 4-13 13-13-9 0-13-4-13-13Zm176 143c0 10-5 15-15 15 10 0 15 5 15 15 0-10 5-15 15-15-10 0-15-5-15-15Z"
        fill="#fff4da"
        stroke="#925c37"
      />
    </svg>
  );
}

/** Exact Compass SVG from Figma Make EduGuide Auth/Login Screen */
export function CompassArt() {
  return (
    <svg aria-hidden="true" viewBox="0 0 430 300" className="mx-auto w-full max-w-[420px]">
      <defs>
        <pattern id="auth-dots" width="11" height="11" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1" fill="#aa835f" />
        </pattern>
      </defs>
      <path d="M55 137h92v107H55zm232-87h84v101h-84z" fill="url(#auth-dots)" />
      <circle cx="212" cy="154" r="103" fill="#27364e" stroke="#a28163" strokeDasharray="2 6" />
      <circle cx="212" cy="154" r="77" fill="#34445f" stroke="#cfaf89" />
      <circle cx="212" cy="154" r="60" fill="#f7d4a2" stroke="#242e42" strokeWidth="2" />
      <path d="M212 96v116m-58-58h116" stroke="#966644" opacity=".6" />
      <path
        d="m237 119-16 46-34 24 16-46z"
        fill="#23324a"
        stroke="#23324a"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path d="m237 119-25 35-9-11z" fill="#ae542e" />
      <circle cx="212" cy="154" r="5" fill="#fff0d9" stroke="#23324a" />
      <ellipse
        cx="212"
        cy="154"
        rx="158"
        ry="53"
        transform="rotate(-21 212 154)"
        fill="none"
        stroke="#ddae83"
      />
      <ellipse
        cx="212"
        cy="154"
        rx="158"
        ry="53"
        transform="rotate(22 212 154)"
        fill="none"
        stroke="#c49877"
        opacity=".65"
      />
      <path
        d="M91 75c0 11-5 16-16 16 11 0 16 5 16 16 0-11 5-16 16-16-11 0-16-5-16-16Zm243 123c0 10-5 15-15 15 10 0 15 5 15 15 0-10 5-15 15-15-10 0-15-5-15-15Z"
        fill="#ffd6a9"
      />
      <circle cx="73" cy="189" r="7" fill="#eb9864" />
      <circle cx="350" cy="113" r="5" fill="#f9d9af" />
    </svg>
  );
}

export const EDUGUIDE_TOPICS = [
  {
    value: "admission",
    label: "Tuyển sinh",
    icon: "cap" as EduIconName,
    prompt: "PTIT 2025 có những phương thức xét tuyển nào và điểm chuẩn ngành CNTT, ATTT, KHMT ra sao?",
    color: "bg-[#fff0dd] text-[#97451c]",
  },
  {
    value: "tuition",
    label: "Học phí & học bổng",
    icon: "wallet" as EduIconName,
    prompt:
      "Nếu em trúng tuyển ngành Công nghệ thông tin hệ đại trà theo phương thức học bạ kết hợp IELTS 6.5 thì được miễn môn nào và tổng học phí học kỳ 1 là bao nhiêu?",
    color: "bg-[#e8f3ec] text-[#246447]",
  },
  {
    value: "curriculum",
    label: "Chương trình đào tạo",
    icon: "book" as EduIconName,
    prompt:
      "Để học môn Học máy (INT1450) và Lập trình Web (INT1434) thì cần qua những môn tiên quyết nào từ học kỳ 1?",
    color: "bg-[#ecebfc] text-[#51438e]",
  },
  {
    value: "student",
    label: "Quy chế & học vụ",
    icon: "file" as EduIconName,
    prompt:
      "Quy định miễn học phần tiếng Anh bằng IELTS trên S-Link và điều kiện xét tốt nghiệp hệ Đại trà vs CLC như thế nào?",
    color: "bg-[#e7f0fe] text-[#345990]",
  },
] as const;
