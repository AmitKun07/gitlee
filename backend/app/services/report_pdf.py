from textwrap import wrap


def _pdf_escape(text: str) -> str:
    """Escape text safely for PDF Type1 string literals using ASCII/Latin-1 safe characters."""
    ascii_text = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _PDFCanvasBuilder:
    """Minimal pure-Python PDF 1.4 multi-page document builder with vector bars & pagination."""

    PAGE_WIDTH = 612
    PAGE_HEIGHT = 792
    MARGIN_X = 48
    TOP_Y = 740
    BOTTOM_Y = 58

    def __init__(self, *, title: str, subtitle: str, generated_at_label: str) -> None:
        self._title = title
        self._subtitle = subtitle
        self._generated_at = generated_at_label
        self._pages: list[list[str]] = []
        self._y = self.TOP_Y
        self._new_page()

    def _new_page(self) -> None:
        cmds: list[str] = [
            # Top dark header banner
            "0.043 0.059 0.078 rg 0 742 612 50 re f",
            # Violet & cyan accent rule
            "0.545 0.361 0.965 rg 0 739 360 3 re f",
            "0.133 0.827 0.933 rg 360 739 252 3 re f",
            # Gitlee brand mark & header text
            "0.900 0.906 0.922 rg BT /F2 13 Tf 48 763 Td (GITLEE) Tj ET",
            f"0.612 0.639 0.686 rg BT /F1 9 Tf 118 763 Td ({_pdf_escape(self._title)}) Tj ET",
            (
                "0.612 0.639 0.686 rg BT /F3 8 Tf 420 763 Td "
                f"({_pdf_escape(self._generated_at)}) Tj ET"
            ),
        ]
        self._pages.append(cmds)
        self._y = 716

    def _ensure_space(self, needed: float) -> None:
        if self._y - needed < self.BOTTOM_Y:
            self._new_page()

    def add_heading(
        self, text: str, *, color: tuple[float, float, float] = (0.35, 0.22, 0.72)
    ) -> None:
        self._ensure_space(28)
        self._y -= 6
        r, g, b = color
        self._pages[-1].append(
            f"{r:.3f} {g:.3f} {b:.3f} rg BT /F2 12 Tf {self.MARGIN_X} {self._y:.1f} Td "
            f"({_pdf_escape(text)}) Tj ET"
        )
        self._y -= 6
        self._pages[-1].append(
            f"0.84 0.86 0.89 RG 0.75 w {self.MARGIN_X} {self._y:.1f} m "
            f"{self.PAGE_WIDTH - self.MARGIN_X} {self._y:.1f} l S"
        )
        self._y -= 14

    def add_kv_row(self, label: str, value: str) -> None:
        self._ensure_space(16)
        self._pages[-1].append(
            f"0.35 0.39 0.45 rg BT /F2 9.5 Tf {self.MARGIN_X} {self._y:.1f} Td "
            f"({_pdf_escape(label)}) Tj ET"
        )
        for idx, line in enumerate(wrap(value or "-", width=68) or ["-"]):
            if idx > 0:
                self._y -= 12
                self._ensure_space(14)
            self._pages[-1].append(
                f"0.12 0.14 0.18 rg BT /F1 9.5 Tf 205 {self._y:.1f} Td ({_pdf_escape(line)}) Tj ET"
            )
        self._y -= 15

    def add_bar(
        self,
        label: str,
        value: int,
        max_value: int,
        *,
        color: tuple[float, float, float],
    ) -> None:
        self._ensure_space(22)
        bar_x = 205
        bar_w = 280.0
        ratio = min(1.0, max(0.0, value / max_value)) if max_value > 0 else 0.0
        fill_w = max(2.0 if value > 0 else 0.0, bar_w * ratio)
        r, g, b = color
        self._pages[-1].append(
            f"0.25 0.28 0.34 rg BT /F1 9 Tf {self.MARGIN_X} {self._y + 2:.1f} Td "
            f"({_pdf_escape(label)}) Tj ET"
        )
        self._pages[-1].append(f"0.92 0.93 0.95 rg {bar_x} {self._y:.1f} {bar_w:.1f} 9 re f")
        if fill_w > 0:
            self._pages[-1].append(
                f"{r:.3f} {g:.3f} {b:.3f} rg {bar_x} {self._y:.1f} {fill_w:.1f} 9 re f"
            )
        self._pages[-1].append(
            f"0.12 0.14 0.18 rg BT /F3 9 Tf 498 {self._y + 1.5:.1f} Td "
            f"({_pdf_escape(str(value))}) Tj ET"
        )
        self._y -= 18

    def add_paragraph(self, text: str, *, bullet: bool = False) -> None:
        lines = wrap(text.strip(), width=84) if text.strip() else [""]
        for idx, line in enumerate(lines):
            self._ensure_space(14)
            prefix = "- " if (bullet and idx == 0) else ("  " if bullet else "")
            self._pages[-1].append(
                f"0.20 0.24 0.29 rg BT /F1 9.5 Tf {self.MARGIN_X} {self._y:.1f} Td "
                f"({_pdf_escape(prefix + line)}) Tj ET"
            )
            self._y -= 13
        self._y -= 3

    def build_bytes(self) -> bytes:
        total_pages = len(self._pages)
        objects: list[bytes] = []

        # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold, 5: F3 Courier
        objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        page_obj_nums: list[int] = []
        content_objs: list[bytes] = []
        page_objs: list[bytes] = []

        for idx, cmds in enumerate(self._pages, start=1):
            footer = (
                f"0.45 0.49 0.55 rg 0.5 w {self.MARGIN_X} 42 m "
                f"{self.PAGE_WIDTH - self.MARGIN_X} 42 l S "
                f"BT /F3 8 Tf {self.MARGIN_X} 28 Td ({_pdf_escape(self._subtitle)}) Tj ET "
                f"BT /F3 8 Tf 505 28 Td (Page {idx} of {total_pages}) Tj ET"
            )
            stream_data = "\n".join([*cmds, footer]).encode("latin-1", errors="replace")
            content_num = 6 + (idx - 1) * 2
            page_num = content_num + 1
            page_obj_nums.append(page_num)
            content_objs.append(
                f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
                + stream_data
                + b"\nendstream"
            )
            page_objs.append(
                (
                    "<< /Type /Page /Parent 2 0 R /MediaBox "
                    f"[0 0 {self.PAGE_WIDTH} {self.PAGE_HEIGHT}] "
                    "/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
                    f"/Contents {content_num} 0 R >>"
                ).encode("ascii")
            )

        kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
        objects.append(
            f"<< /Type /Pages /Count {total_pages} /Kids [{kids_str}] >>".encode("ascii")
        )
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
        objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")

        for c_obj, p_obj in zip(content_objs, page_objs, strict=True):
            objects.append(c_obj)
            objects.append(p_obj)

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for index, obj_bytes in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{index} 0 obj\n".encode("ascii"))
            out.extend(obj_bytes)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        trailer = (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        )
        out.extend(trailer.encode("ascii"))
        return bytes(out)


def build_developer_report_pdf(report: dict[str, object]) -> bytes:
    """Render a multi-section Gitlee developer intelligence report as PDF bytes."""
    scope = str(report.get("report_scope", "session"))
    generated = str(report.get("generated_at", ""))[:19].replace("T", " ") + " UTC"
    dev = report.get("developer")
    dev_dict = dev if isinstance(dev, dict) else {}
    display_name = str(dev_dict.get("display_name") or "Developer")

    pdf = _PDFCanvasBuilder(
        title=f"Developer Report // {display_name}",
        subtitle=f"Gitlee v1.0 | Scope: {scope} | Evidence-backed metrics",
        generated_at_label=generated,
    )

    pdf.add_heading("1. Developer Overview")
    pdf.add_kv_row("Display Name", display_name)
    pdf.add_kv_row("Timezone", str(dev_dict.get("timezone", "UTC")))
    if dev_dict.get("bio"):
        pdf.add_kv_row("Bio", str(dev_dict["bio"]))
    if scope == "public_published":
        pdf.add_paragraph(
            "Public export restricted strictly to sections approved for sharing by the developer."
        )

    gh = report.get("github")
    if isinstance(gh, dict):
        pdf.add_heading("2. GitHub Summary", color=(0.545, 0.361, 0.965))
        pdf.add_kv_row("GitHub Username", str(gh.get("username", "-")))
        pdf.add_kv_row("Public Repositories", str(gh.get("public_repos", 0)))
        pdf.add_kv_row(
            "Followers / Following", f"{gh.get('followers', 0)} / {gh.get('following', 0)}"
        )
        if gh.get("last_synced_at"):
            pdf.add_kv_row("Last Synced", str(gh["last_synced_at"]))

    lc = report.get("leetcode")
    if isinstance(lc, dict):
        pdf.add_heading("3. LeetCode Problem-Solving Summary", color=(0.055, 0.455, 0.565))
        pdf.add_kv_row("LeetCode Username", str(lc.get("username", "-")))
        pdf.add_kv_row("Total Solved", str(lc.get("total_solved", 0)))
        easy = int(lc.get("easy_solved", 0) or 0)
        med = int(lc.get("medium_solved", 0) or 0)
        hard = int(lc.get("hard_solved", 0) or 0)
        peak = max(1, easy, med, hard)
        pdf.add_bar("Easy Solved", easy, peak, color=(0.133, 0.773, 0.369))
        pdf.add_bar("Medium Solved", med, peak, color=(0.133, 0.827, 0.933))
        pdf.add_bar("Hard Solved", hard, peak, color=(0.545, 0.361, 0.965))
        if lc.get("ranking") is not None:
            pdf.add_kv_row("Ranking", str(lc["ranking"]))

    act = report.get("activity")
    if isinstance(act, dict):
        pdf.add_heading("4. Unified Activity & Consistency")
        gh_total = int(act.get("github_total", 0) or 0)
        lc_total = int(act.get("leetcode_total", 0) or 0)
        peak_act = max(1, gh_total, lc_total)
        pdf.add_bar(
            "GitHub Contributions (Window)", gh_total, peak_act, color=(0.545, 0.361, 0.965)
        )
        pdf.add_bar(
            "LeetCode Submissions (Window)", lc_total, peak_act, color=(0.133, 0.827, 0.933)
        )
        pdf.add_kv_row("Total Combined Activity", str(act.get("total_activity", 0)))
        pdf.add_kv_row("Active Days", str(act.get("active_days", 0)))
        if act.get("current_streak") is not None:
            pdf.add_kv_row(
                "Current / Longest Streak",
                f"{act.get('current_streak', 0)}d / {act.get('longest_streak', 0)}d",
            )
        if act.get("active_day_ratio") is not None:
            pdf.add_kv_row("Active Day Ratio", f"{float(act['active_day_ratio']) * 100:.1f}%")

    insights = report.get("insights")
    if isinstance(insights, list) and insights:
        pdf.add_heading("5. Evidence-Backed Intelligence Insights")
        for item in insights[:8]:
            if isinstance(item, dict):
                pdf.add_paragraph(
                    f"[{item.get('category', 'insight')}] {item.get('title', '')}: "
                    f"{item.get('summary', '')}",
                    bullet=True,
                )

    cov = report.get("coverage")
    pdf.add_heading("6. Data Coverage & Definitions", color=(0.35, 0.39, 0.45))
    pdf.add_paragraph(
        "Metrics derive strictly from persisted GitHub GraphQL contribution calendars "
        "(when GITHUB_TOKEN is configured), bounded LeetCode GraphQL submissions, and "
        "developer-timezone daily aggregations. Missing history is never reported as zero activity."
    )
    if isinstance(cov, dict) and isinstance(cov.get("notes"), list):
        for note in cov["notes"]:
            pdf.add_paragraph(str(note), bullet=True)

    return pdf.build_bytes()
