from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader


def _esc(val: Any) -> str:
    return html.escape(str(val or "").strip(), quote=True)


def _short_url(url: str) -> str:
    u = str(url or "").strip()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


def _format_href(url: str) -> str:
    u = str(url or "").strip()
    if not u:
        return ""
    if u.startswith(("http://", "https://", "mailto:")):
        return u
    return f"https://{u}"


def render_resume_html(
    *,
    identity: dict[str, Any],
    headline: str,
    summary_text: str,
    skill_lines: list[dict[str, str]],
    chosen_exp: list[dict[str, Any]],
    chosen_proj: list[dict[str, Any]],
    education: list[dict[str, Any]],
    chosen_certs: list[str],
    never_set: set[str],
    template: str = "modern",
    density: str = "normal",  # normal | compact | tight
) -> str:
    """Render a crisp, recruiter-ready, ATS-safe single-column HTML resume.

    Templates:
      - 'modern' (Jake's Resume / Modern Deedy-inspired balanced layout)
      - 'minimal' (career-ops-inspired clean editorial layout)
    """
    is_minimal = template.lower() == "minimal"
    accent = "#0f172a" if is_minimal else "#1e3a8a"
    header_align = "left" if is_minimal else "center"

    if density == "tight":
        page_pad = "0.28in 0.38in 0.26in"
        base_fs = "8.5pt"
        lh = "1.23"
        sec_mt = "7pt"
        item_mb = "4pt"
        bullet_mb = "1pt"
        name_fs = "17pt"
    elif density == "compact":
        page_pad = "0.34in 0.42in 0.30in"
        base_fs = "8.9pt"
        lh = "1.27"
        sec_mt = "9pt"
        item_mb = "5.5pt"
        bullet_mb = "1.5pt"
        name_fs = "18.5pt"
    else:
        page_pad = "0.40in 0.48in 0.36in"
        base_fs = "9.3pt"
        lh = "1.32"
        sec_mt = "11pt"
        item_mb = "7pt"
        bullet_mb = "2pt"
        name_fs = "20pt"

    contact_bits: list[str] = []
    for key in ("location", "phone"):
        val = str(identity.get(key) or "").strip()
        if val:
            contact_bits.append(f"<span>{_esc(val)}</span>")
    email = str(identity.get("email") or "").strip()
    if email:
        contact_bits.append(f'<a href="mailto:{_esc(email)}">{_esc(email)}</a>')
    for key in ("linkedin", "github", "portfolio"):
        url = str(identity.get(key) or "").strip()
        if url:
            contact_bits.append(f'<a href="{_esc(_format_href(url))}">{_esc(_short_url(url))}</a>')
    contact_html = '<span class="sep">·</span>'.join(contact_bits)

    summary_html = ""
    if summary_text.strip():
        summary_html = f"""
        <section>
          <h2>Summary</h2>
          <p class="summary">{_esc(summary_text)}</p>
        </section>"""

    skills_html = ""
    if skill_lines:
        rows = "".join(
            f'<div class="skill-row"><span class="skill-label">{_esc(sl["label"])}:</span> '
            f'<span class="skill-items">{_esc(sl["items"])}</span></div>'
            for sl in skill_lines
        )
        skills_html = f"""
        <section>
          <h2>Technical Skills</h2>
          <div class="skills-block">{rows}</div>
        </section>"""

    exp_html = ""
    if chosen_exp:
        items_out: list[str] = []
        for exp in chosen_exp:
            role = _esc(exp.get("role", ""))
            comp = _esc(exp.get("company", ""))
            dur = _esc(exp.get("duration", ""))
            loc = _esc(exp.get("location", ""))
            right = " | ".join(p for p in (dur, loc) if p)
            bullets = "".join(f"<li>{_esc(b)}</li>" for b in (exp.get("_resolved_bullets") or []) if str(b).strip())
            ul = f"<ul>{bullets}</ul>" if bullets else ""
            items_out.append(f"""
            <div class="item">
              <div class="item-head">
                <div class="item-title">{role} <span class="company">— {comp}</span></div>
                <div class="item-date">{right}</div>
              </div>
              {ul}
            </div>""")
        exp_html = f"""
        <section>
          <h2>Experience</h2>
          {''.join(items_out)}
        </section>"""

    proj_html = ""
    if chosen_proj:
        items_out = []
        for proj in chosen_proj:
            name = _esc(proj.get("name", "Project"))
            link = str(proj.get("link") or "").strip()
            short_l = _short_url(link)
            right = f'<a class="proj-link" href="{_esc(_format_href(link))}">{_esc(short_l)}</a>' if short_l else ""
            tech_items = [str(t).strip() for t in (proj.get("tech") or []) if str(t).strip() and str(t).strip().lower() not in never_set]
            tech_html = f'<div class="tech-line">{_esc(", ".join(tech_items[:8]))}</div>' if tech_items else ""
            bullets = "".join(f"<li>{_esc(b)}</li>" for b in (proj.get("_resolved_bullets") or []) if str(b).strip())
            ul = f"<ul>{bullets}</ul>" if bullets else ""
            items_out.append(f"""
            <div class="item">
              <div class="item-head">
                <div class="item-title">{name}</div>
                <div class="item-date">{right}</div>
              </div>
              {tech_html}
              {ul}
            </div>""")
        proj_html = f"""
        <section>
          <h2>Projects</h2>
          {''.join(items_out)}
        </section>"""

    edu_html = ""
    if education:
        edu_rows = []
        for ed in education[:2]:
            deg = _esc(ed.get("degree", ""))
            inst = _esc(ed.get("institution", ""))
            right = _esc(" | ".join(p for p in (str(ed.get("year") or "").strip(), str(ed.get("score") or "").strip()) if p))
            edu_rows.append(f"""
            <div class="item item-compact">
              <div class="item-head">
                <div class="item-title">{deg} <span class="company">— {inst}</span></div>
                <div class="item-date">{right}</div>
              </div>
            </div>""")
        edu_html = f"""
        <section>
          <h2>Education</h2>
          {''.join(edu_rows)}
        </section>"""

    cert_html = ""
    if chosen_certs:
        li = "".join(f"<li>{_esc(c)}</li>" for c in chosen_certs if str(c).strip())
        if li:
            cert_html = f"""
            <section>
              <h2>Certifications</h2>
              <ul class="cert-list">{li}</ul>
            </section>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{_esc(identity.get('full_name', 'Resume'))} — {_esc(headline)}</title>
  <style>
    @page {{
      size: A4;
      margin: 0;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 210mm;
      background: #ffffff;
      color: #1e293b;
      font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
      font-size: {base_fs};
      line-height: {lh};
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .page {{
      padding: {page_pad};
    }}
    header {{
      text-align: {header_align};
      padding-bottom: 6pt;
      border-bottom: {"1.5pt solid #0f172a" if is_minimal else "none"};
      margin-bottom: {"6pt" if is_minimal else "2pt"};
    }}
    h1 {{
      font-size: {name_fs};
      font-weight: 700;
      letter-spacing: -0.02em;
      color: #0f172a;
      line-height: 1.1;
    }}
    .headline {{
      font-size: 9.8pt;
      font-weight: 600;
      color: {accent};
      margin-top: 2pt;
    }}
    .contact {{
      margin-top: 3.5pt;
      font-size: 8.3pt;
      color: #475569;
    }}
    .contact a {{
      color: #334155;
      text-decoration: none;
    }}
    .contact .sep {{
      margin: 0 5pt;
      color: #94a3b8;
    }}
    section {{
      margin-top: {sec_mt};
    }}
    h2 {{
      font-size: 9.1pt;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: {accent};
      border-bottom: 0.9pt solid {accent};
      padding-bottom: 1.8pt;
      margin-bottom: 4.5pt;
    }}
    .summary {{
      color: #1e293b;
    }}
    .skills-block {{
      display: flex;
      flex-direction: column;
      gap: 1.8pt;
    }}
    .skill-label {{
      font-weight: 700;
      color: #0f172a;
    }}
    .skill-items {{
      color: #1e293b;
    }}
    .item {{
      margin-bottom: {item_mb};
      break-inside: avoid;
    }}
    .item:last-child {{
      margin-bottom: 0;
    }}
    .item-compact {{
      margin-bottom: 3pt;
    }}
    .item-head {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 10pt;
    }}
    .item-title {{
      font-weight: 700;
      color: #0f172a;
      font-size: 9.3pt;
    }}
    .company {{
      font-weight: 500;
      color: #475569;
    }}
    .item-date {{
      font-size: 8.2pt;
      color: #475569;
      white-space: nowrap;
      flex-shrink: 0;
    }}
    .proj-link {{
      color: {accent};
      text-decoration: none;
      font-weight: 500;
    }}
    .tech-line {{
      font-size: 8.1pt;
      font-style: italic;
      color: #475569;
      margin-top: 0.5pt;
      margin-bottom: 1.5pt;
    }}
    ul {{
      margin-left: 13pt;
      margin-top: 1.5pt;
    }}
    li {{
      margin-bottom: {bullet_mb};
      padding-left: 1pt;
    }}
    li:last-child {{
      margin-bottom: 0;
    }}
    .cert-list {{
      columns: 1;
    }}
  </style>
</head>
<body>
  <div class="page">
    <header>
      <h1>{_esc(identity.get('full_name', 'Your Name'))}</h1>
      {f'<div class="headline">{_esc(headline)}</div>' if headline else ''}
      {f'<div class="contact">{contact_html}</div>' if contact_html else ''}
    </header>
    {summary_html}
    {skills_html}
    {exp_html}
    {proj_html}
    {edu_html}
    {cert_html}
  </div>
</body>
</html>"""


def render_html_to_pdf_playwright(html_content: str, out_path: Path) -> int:
    """Render HTML string to an A4 PDF using Playwright Chromium. Returns page count."""
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_content(html_content, wait_until="load")
            page.pdf(
                path=str(out_path),
                format="A4",
                print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            )
        finally:
            browser.close()
    try:
        return len(PdfReader(str(out_path)).pages)
    except Exception:
        return 1
