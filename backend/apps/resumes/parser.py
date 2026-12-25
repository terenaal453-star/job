import re
from datetime import date
from pathlib import Path
from typing import Any
from apps.skills.services import extract_skills_from_text, normalize_skill

SECTION_ALIASES: dict[str, list[str]] = {
    "summary": [
        "summary",
        "professional summary",
        "career summary",
        "objective",
        "career objective",
        "profile",
        "about me",
    ],
    "education": [
        "education",
        "academic background",
        "academic qualifications",
        "qualifications",
        "educational qualification",
    ],
    "skills": [
        "skills",
        "technical skills",
        "core skills",
        "technologies",
        "tech stack",
        "core competencies",
        "skills & tools",
    ],
    "projects": [
        "projects",
        "academic projects",
        "personal projects",
        "key projects",
        "selected projects",
        "software projects",
    ],
    "experience": [
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "internships",
        "internship experience",
        "work history",
    ],
    "certifications": [
        "certifications",
        "certificates",
        "licenses & certifications",
        "licenses and certifications",
        "courses & certifications",
    ],
    "achievements": [
        "achievements",
        "awards",
        "honors",
        "accomplishments",
        "extracurricular achievements",
    ],
    "publications": [
        "publications",
        "research publications",
        "papers",
        "research",
    ],
    "links": [
        "links",
        "profiles",
        "social links",
        "online profiles",
    ],
}

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>()\"',]+", re.I)
DOMAIN_LINK_RE = re.compile(
    r"\b(?:github\.com|linkedin\.com|leetcode\.com|codechef\.com|hackerrank\.com|codeforces\.com|portfolio)[^\s,;)]*",
    re.I,
)
PHONE_RE = re.compile(r"(?<!\d)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{5}[\s.-]?\d{5}(?!\d)|(?<!\d)\+\d{1,3}[\s.-]?\d{8,12}(?!\d)")
YEAR_RANGE_RE = re.compile(r"\b(19\d{2}|20\d{2})\s*[-–—to]+\s*(19\d{2}|20\d{2}|present|current|expected)\b", re.I)
SINGLE_YEAR_RE = re.compile(r"\b(20\d{2}|19\d{2})\b")
CGPA_RE = re.compile(r"(?:cgpa|gpa|grade)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?(?:\s*/\s*(?:10|4(?:\.0)?))?)", re.I)
PERCENT_RE = re.compile(r"\b(\d{2}(?:\.\d{1,2})?\s*%)")
DEGREE_RE = re.compile(
    r"\b(B\.?\s*Tech|Bachelor\s+of\s+Technology|B\.?\s*E\.?|M\.?\s*Tech|Master\s+of\s+Technology|B\.?\s*C\.?\s*A|M\.?\s*C\.?\s*A|B\.?\s*Sc|M\.?\s*Sc|Bachelor|Master|Class\s*XII|Class\s*X|12th|10th|HSC|SSC)\b",
    re.I,
)
INDIAN_CITY_HINTS = [
    "pune", "mumbai", "nagpur", "nashik", "thane", "navi mumbai", "aurangabad",
    "maharashtra", "bengaluru", "bangalore", "hyderabad", "chennai", "delhi",
    "new delhi", "noida", "gurgaon", "gurugram", "bhopal", "indore", "kolkata",
    "ahmedabad", "jaipur", "chandigarh", "kochi", "trivandrum", "india",
]


def extract_raw_text_and_links(file_path: str, file_format: str) -> tuple[str, list[str], list[str]]:
    """Extract raw text and embedded hyperlinks from PDF, DOCX, or TXT."""
    path = Path(file_path)
    fmt = file_format.lower().lstrip(".")
    warnings: list[str] = []
    links: list[str] = []
    text_parts: list[str] = []

    if fmt == "txt":
        raw_bytes = path.read_bytes()
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_bytes.decode("latin-1", errors="replace")
        return text, links, warnings

    if fmt == "docx":
        from docx import Document

        doc = Document(str(path))
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)
        for table in doc.tables:
            for row in table.rows:
                row_vals = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_vals:
                    text_parts.append(" | ".join(dict.fromkeys(row_vals)))
        try:
            for rel in doc.part.rels.values():
                if "hyperlink" in rel.reltype and getattr(rel, "target_ref", None):
                    links.append(rel.target_ref)
        except Exception:
            pass
        return "\n".join(text_parts), links, warnings

    if fmt == "pdf":
        try:
            import pdfplumber

            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        text_parts.append(page_text)
                    for hl in getattr(page, "hyperlinks", []) or []:
                        if isinstance(hl, dict) and hl.get("uri"):
                            links.append(hl["uri"])
        except Exception as exc:
            warnings.append(f"pdfplumber fallback used: {exc}")

        if not "\n".join(text_parts).strip():
            try:
                from pypdf import PdfReader

                reader = PdfReader(str(path))
                for page in reader.pages:
                    txt = page.extract_text() or ""
                    if txt.strip():
                        text_parts.append(txt)
                    annots = page.get("/Annots") or []
                    for annot in annots:
                        obj = annot.get_object()
                        a = obj.get("/A")
                        if a and a.get("/URI"):
                            links.append(str(a["/URI"]))
            except Exception as exc:
                warnings.append(f"pypdf extraction issue: {exc}")

        return "\n".join(text_parts), links, warnings

    raise ValueError(f"Unsupported resume format: {file_format}")


def _detect_section(line: str) -> str | None:
    cleaned = re.sub(r"^[\s\-=*_•|:]+|[\s\-=*_•|:]+$", "", line).strip().lower()
    if not cleaned or len(cleaned) > 48:
        return None
    for section, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return section
    return None


def _split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        sec = _detect_section(line)
        if sec:
            current = sec
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)
    return sections


def _extract_links(text: str, extra_links: list[str]) -> dict[str, Any]:
    found: list[str] = []
    for url in extra_links + URL_RE.findall(text) + DOMAIN_LINK_RE.findall(text):
        u = url.strip().rstrip(".,;)")
        if not u.startswith(("http://", "https://")):
            u = f"https://{u}"
        if u not in found:
            found.append(u)

    links: dict[str, Any] = {
        "github": "",
        "linkedin": "",
        "leetcode": "",
        "portfolio": "",
        "other": [],
    }
    for u in found:
        low = u.lower()
        if "github.com" in low and not links["github"]:
            links["github"] = u
        elif "linkedin.com" in low and not links["linkedin"]:
            links["linkedin"] = u
        elif ("leetcode.com" in low or "hackerrank.com" in low or "codechef.com" in low) and not links["leetcode"]:
            links["leetcode"] = u
        elif not links["portfolio"] and "mailto:" not in low:
            links["portfolio"] = u
        else:
            links["other"].append(u)
    return links


def _extract_phone(text: str) -> str:
    for match in PHONE_RE.findall(text):
        digits = re.sub(r"\D", "", match)
        # Avoid false positives like 2023-2027 (8 digits)
        if 10 <= len(digits) <= 15:
            return match.strip()
    return ""


def _extract_name(header_lines: list[str]) -> tuple[str, float]:
    skip_words = {"resume", "curriculum vitae", "cv", "profile", "contact"}
    for line in header_lines[:6]:
        low = line.lower().strip()
        if any(w == low for w in skip_words):
            continue
        if EMAIL_RE.search(line) or URL_RE.search(line) or _extract_phone(line):
            # Line may contain "Name | email | phone"
            parts = [p.strip() for p in re.split(r"[|•·]", line) if p.strip()]
            for part in parts:
                if (
                    not EMAIL_RE.search(part)
                    and not URL_RE.search(part)
                    and not re.search(r"\d", part)
                    and 2 <= len(part.split()) <= 4
                ):
                    return part, 0.85
            continue
        if not re.search(r"\d", line) and 1 <= len(line.split()) <= 5 and len(line) <= 60:
            return line.strip(), 0.88
    return "", 0.0


def _extract_location(header_lines: list[str]) -> tuple[str, float]:
    for line in header_lines[:10]:
        m = re.search(r"(?:location|address|city)\s*[:\-]\s*(.+)", line, re.I)
        if m:
            return m.group(1).strip()[:160], 0.9
        parts = [p.strip() for p in re.split(r"[|•·]", line) if p.strip()]
        for part in parts:
            low = part.lower()
            if EMAIL_RE.search(part) or URL_RE.search(part) or _extract_phone(part):
                continue
            if any(hint in low for hint in INDIAN_CITY_HINTS) and len(part) <= 80:
                return part, 0.78
    return "", 0.0


def _estimate_duration_months(text: str) -> int:
    # Check "Month YYYY - Month YYYY / Present"
    m = re.search(
        r"([A-Za-z]{3,9})\s+(20\d{2}|19\d{2})\s*[-–—to]+\s*(?:([A-Za-z]{3,9})\s+(20\d{2}|19\d{2})|(present|current))",
        text,
        re.I,
    )
    if m:
        sm = MONTH_MAP.get(m.group(1).lower(), 1)
        sy = int(m.group(2))
        if m.group(5):
            today = date.today()
            ey, em = today.year, today.month
        else:
            em = MONTH_MAP.get(m.group(3).lower(), 12)
            ey = int(m.group(4))
        months = (ey - sy) * 12 + (em - sm) + 1
        return max(1, min(months, 240))

    m_dur = re.search(r"(\d+)\s*(?:\+?\s*)?(months?|mos?)", text, re.I)
    if m_dur:
        return max(1, min(int(m_dur.group(1)), 120))
    return 0


def _parse_education(lines: list[str]) -> list[dict[str, Any]]:
    if not lines:
        return []
    entries: list[dict[str, Any]] = []
    # Group lines where a degree or university or year range begins a block
    blocks: list[list[str]] = []
    current_block: list[str] = []
    for line in lines:
        is_new = bool(DEGREE_RE.search(line) or re.search(r"\b(university|institute|college|school|vit|iit|nit|iiit)\b", line, re.I))
        if is_new and current_block and len(current_block) >= 1:
            # Check if previous block already has an institution and degree
            prev_text = " ".join(current_block)
            if DEGREE_RE.search(prev_text) and re.search(r"\b(university|institute|college|school|vit|iit|nit|iiit)\b", prev_text, re.I):
                blocks.append(current_block)
                current_block = [line]
                continue
        current_block.append(line)
    if current_block:
        blocks.append(current_block)

    for blk in blocks:
        joined = " | ".join(blk)
        degree_m = DEGREE_RE.search(joined)
        degree = degree_m.group(0).strip() if degree_m else ""
        branch = ""
        branch_m = re.search(
            r"(?:in|[-–,])\s*(Computer Science(?:\s+and\s+Engineering)?|CSE|Information Technology|IT|Electronics|ECE|Mechanical|Data Science|Artificial Intelligence|AI\s*&\s*ML)",
            joined,
            re.I,
        )
        if branch_m:
            branch = branch_m.group(1).strip()

        institution = ""
        for line in blk:
            if re.search(r"\b(university|institute|college|school|vit|iit|nit|iiit|academy)\b", line, re.I):
                inst_clean = re.sub(r"\b(19\d{2}|20\d{2})\b.*", "", line).strip(" ,-|")
                institution = inst_clean or line
                break
        if not institution:
            institution = blk[0][:200]

        start_year = None
        end_year = None
        yr_m = YEAR_RANGE_RE.search(joined)
        if yr_m:
            start_year = int(yr_m.group(1))
            if yr_m.group(2).isdigit():
                end_year = int(yr_m.group(2))
        else:
            years = [int(y) for y in SINGLE_YEAR_RE.findall(joined)]
            if years:
                end_year = max(years)

        grade = ""
        cgpa_m = CGPA_RE.search(joined)
        pct_m = PERCENT_RE.search(joined)
        if cgpa_m:
            grade = cgpa_m.group(1).strip()
        elif pct_m:
            grade = pct_m.group(1).strip()

        entries.append(
            {
                "institution": institution[:250],
                "degree": degree[:200],
                "field_of_study": branch[:200],
                "start_year": start_year,
                "end_year": end_year,
                "grade": grade[:64],
                "confidence": 0.85 if (degree or institution) else 0.6,
            }
        )
    return entries


def _parse_skills(skill_lines: list[str], project_lines: list[str]) -> list[dict[str, Any]]:
    skills_map: dict[str, dict[str, Any]] = {}
    skill_text = "\n".join(skill_lines)

    # 1. Explicit taxonomy matches in Skills section
    for canonical, category in extract_skills_from_text(skill_text):
        skills_map[canonical] = {
            "name": canonical,
            "canonical_name": canonical,
            "category": category,
            "proficiency": "listed",
            "source": "resume_skills_section",
            "confidence": 0.92,
        }

    # 2. Comma/pipe-delimited tokens from Skills section not yet matched
    for line in skill_lines:
        clean_line = re.sub(r"^[A-Za-z\s/&]+:\s*", "", line)
        for token in re.split(r"[,|•·/]+", clean_line):
            tok = token.strip(" .;-")
            if not tok or len(tok) > 45 or len(tok.split()) > 4:
                continue
            canonical, cat = normalize_skill(tok)
            if canonical and canonical not in skills_map:
                skills_map[canonical] = {
                    "name": tok,
                    "canonical_name": canonical,
                    "category": cat,
                    "proficiency": "listed",
                    "source": "resume_skills_section",
                    "confidence": 0.82,
                }

    # 3. Skills mentioned only in projects (NEVER fabricate proficiency!)
    project_text = "\n".join(project_lines)
    for canonical, category in extract_skills_from_text(project_text):
        if canonical not in skills_map:
            skills_map[canonical] = {
                "name": canonical,
                "canonical_name": canonical,
                "category": category,
                "proficiency": "mentioned_in_project",
                "source": "resume_project",
                "confidence": 0.7,
            }

    return list(skills_map.values())


def _is_bullet(line: str) -> bool:
    return bool(re.match(r"^(?:[-•*▪◦‣]|\d+\.)\s+", line))


def _strip_bullet(line: str) -> str:
    return re.sub(r"^(?:[-•*▪◦‣]|\d+\.)\s+", "", line).strip()


def _parse_projects(project_lines: list[str]) -> list[dict[str, Any]]:
    if not project_lines:
        return []
    projects: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line in project_lines:
        is_bullet = _is_bullet(line)
        if not is_bullet and (current is None or len(current["bullets"]) > 0 or "|" in line or "—" in line or len(line) < 110):
            if current:
                projects.append(current)
            urls = URL_RE.findall(line)
            title = re.sub(URL_RE, "", line).strip(" |-–—•:")
            tech_pairs = extract_skills_from_text(line)
            current = {
                "title": (title or line)[:250],
                "bullets": [],
                "technologies": [c for c, _ in tech_pairs],
                "url": urls[0] if urls else "",
            }
        else:
            if current is None:
                current = {"title": _strip_bullet(line)[:250], "bullets": [], "technologies": [], "url": ""}
            else:
                text_item = _strip_bullet(line)
                current["bullets"].append(text_item)
                for c, _ in extract_skills_from_text(text_item):
                    if c not in current["technologies"]:
                        current["technologies"].append(c)
                if not current["url"]:
                    urls = URL_RE.findall(text_item)
                    if urls:
                        current["url"] = urls[0]
    if current:
        projects.append(current)

    results = []
    for p in projects:
        results.append(
            {
                "title": p["title"],
                "description": " ".join(p["bullets"]).strip(),
                "technologies": p["technologies"],
                "url": p["url"],
                "confidence": 0.85,
            }
        )
    return results


def _parse_experiences(exp_lines: list[str]) -> list[dict[str, Any]]:
    if not exp_lines:
        return []
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line in exp_lines:
        is_bullet = _is_bullet(line)
        has_date = bool(
            re.search(r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|20\d{2}|present)", line, re.I)
        )
        if not is_bullet and (current is None or len(current["bullets"]) > 0 or has_date or "|" in line or " at " in line.lower()):
            if current:
                entries.append(current)
            parts = [p.strip() for p in re.split(r"\s+[|—–-]\s+|\s+at\s+", line) if p.strip()]
            title = parts[0] if parts else line
            company = parts[1] if len(parts) > 1 and not re.search(r"20\d{2}|present", parts[1], re.I) else ""
            if not company and len(parts) > 2:
                company = parts[2]
            exp_type = "internship" if re.search(r"\b(intern|internship|trainee|apprentice)\b", line, re.I) else "full_time"
            current = {
                "title": title[:200],
                "company": (company or "Employer (unspecified)")[:200],
                "experience_type": exp_type,
                "duration_months": _estimate_duration_months(line),
                "bullets": [],
                "technologies": [c for c, _ in extract_skills_from_text(line)],
                "raw_header": line,
            }
        else:
            if current is None:
                current = {
                    "title": _strip_bullet(line)[:200],
                    "company": "Employer (unspecified)",
                    "experience_type": "internship" if "intern" in line.lower() else "full_time",
                    "duration_months": _estimate_duration_months(line),
                    "bullets": [],
                    "technologies": [],
                    "raw_header": line,
                }
            else:
                txt = _strip_bullet(line)
                current["bullets"].append(txt)
                if current["duration_months"] == 0:
                    current["duration_months"] = _estimate_duration_months(txt)
                for c, _ in extract_skills_from_text(txt):
                    if c not in current["technologies"]:
                        current["technologies"].append(c)

    if current:
        entries.append(current)

    return [
        {
            "title": e["title"],
            "company": e["company"],
            "experience_type": e["experience_type"],
            "duration_months": e["duration_months"] or 1,
            "description": " ".join(e["bullets"]).strip(),
            "technologies": e["technologies"],
            "confidence": 0.85,
        }
        for e in entries
    ]


def _parse_list_items(lines: list[str]) -> list[str]:
    items = []
    for line in lines:
        cleaned = _strip_bullet(line)
        if cleaned:
            items.append(cleaned)
    return items


def parse_resume_file(file_path: str, file_format: str) -> dict[str, Any]:
    """
    Parse PDF, DOCX, or TXT resume into structured factual data with confidence scores.
    Never fabricates experience, never converts projects into employment, never invents CGPA/skills.
    """
    raw_text, embedded_links, warnings = extract_raw_text_and_links(file_path, file_format)
    sections = _split_sections(raw_text)
    header_lines = sections.get("header", [])

    name, name_conf = _extract_name(header_lines)
    email_m = EMAIL_RE.search(raw_text)
    email = email_m.group(0).lower() if email_m else ""
    phone = _extract_phone(raw_text)
    location, loc_conf = _extract_location(header_lines)
    links = _extract_links(raw_text, embedded_links)
    summary = " ".join(sections.get("summary", []))[:2500]

    educations = _parse_education(sections.get("education", []))
    skills = _parse_skills(sections.get("skills", []), sections.get("projects", []))
    projects = _parse_projects(sections.get("projects", []))
    experiences = _parse_experiences(sections.get("experience", []))
    certifications = [
        {"name": item[:250], "issuer": "", "confidence": 0.82}
        for item in _parse_list_items(sections.get("certifications", []))
    ]
    achievements = _parse_list_items(sections.get("achievements", []))
    publications = _parse_list_items(sections.get("publications", []))

    primary_edu = educations[0] if educations else {}
    total_exp_months = sum(e.get("duration_months", 0) for e in experiences)

    # Group skills by category for clear UI presentation
    skills_by_category = {
        "programming_languages": [s["canonical_name"] for s in skills if s["category"] == "language"],
        "frameworks": [s["canonical_name"] for s in skills if s["category"] == "framework"],
        "databases": [s["canonical_name"] for s in skills if s["category"] == "database"],
        "cloud_technologies": [s["canonical_name"] for s in skills if s["category"] == "cloud"],
        "devops": [s["canonical_name"] for s in skills if s["category"] == "devops"],
        "development_tools": [s["canonical_name"] for s in skills if s["category"] == "tool"],
        "ai_ml": [s["canonical_name"] for s in skills if s["category"] == "ai_ml"],
        "core_cs": [s["canonical_name"] for s in skills if s["category"] == "core_cs"],
        "other": [s["canonical_name"] for s in skills if s["category"] == "other"],
    }

    return {
        "raw_text": raw_text,
        "warnings": warnings,
        "profile": {
            "full_name": (name, name_conf),
            "email": (email, 0.97 if email else 0.0),
            "phone": (phone, 0.92 if phone else 0.0),
            "location": (location, loc_conf),
            "summary": (summary, 0.88 if summary else 0.0),
            "college_university": (primary_edu.get("institution", ""), 0.85 if primary_edu.get("institution") else 0.0),
            "degree": (primary_edu.get("degree", ""), 0.85 if primary_edu.get("degree") else 0.0),
            "branch": (primary_edu.get("field_of_study", ""), 0.80 if primary_edu.get("field_of_study") else 0.0),
            "graduation_year": (primary_edu.get("end_year"), 0.85 if primary_edu.get("end_year") else 0.0),
            "cgpa_or_percentage": (primary_edu.get("grade", ""), 0.88 if primary_edu.get("grade") else 0.0),
            "portfolio_links": (links, 0.9 if any(links.values()) else 0.0),
            "achievements": (achievements, 0.82 if achievements else 0.0),
            "publications": (publications, 0.82 if publications else 0.0),
        },
        "educations": educations,
        "skills": skills,
        "skills_by_category": skills_by_category,
        "projects": projects,
        "experiences": experiences,
        "certifications": certifications,
        "total_experience_years": round(total_exp_months / 12.0, 2),
    }
