import io
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from docx import Document
from rest_framework.test import APIClient

User = get_user_model()

SAMPLE_RESUME_TEXT = """Aarav Deshmukh
aarav.deshmukh@example.com | +91 9876543210 | Pune, Maharashtra
https://github.com/aaravdev | https://linkedin.com/in/aaravdev

SUMMARY
Final-year B.Tech Computer Science student focused on Python backend development, REST APIs, and cloud infrastructure.

EDUCATION
B.Tech in Computer Science and Engineering
VIT Bhopal University | 2023 - 2027
CGPA: 8.65/10

TECHNICAL SKILLS
Languages: Python, SQL, JavaScript, TypeScript
Frameworks: Django, FastAPI, React
Databases: PostgreSQL, Redis
Cloud & DevOps: Docker, Linux, Git, AWS

PROJECTS
TaskFlow API | https://github.com/aaravdev/taskflow
- Built a distributed task scheduler using Python, Django, Celery, and Kubernetes.
- Containerized services with Docker and automated tests using Pytest.

CERTIFICATIONS
AWS Cloud Practitioner Foundations

ACHIEVEMENTS
Finalist at Smart India Hackathon 2025
"""


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="aarav",
        email="aarav.deshmukh@example.com",
        password="StrongPassword!123",
        full_name="Aarav Deshmukh",
        email_verified=True,
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        username="other",
        email="other@example.com",
        password="OtherPassword!123",
        full_name="Other User",
        email_verified=True,
    )


@pytest.fixture
def api_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def sample_txt_resume():
    return SimpleUploadedFile(
        "aarav_resume.txt",
        SAMPLE_RESUME_TEXT.encode("utf-8"),
        content_type="text/plain",
    )


@pytest.fixture
def sample_docx_resume():
    doc = Document()
    for line in SAMPLE_RESUME_TEXT.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return SimpleUploadedFile(
        "aarav_resume.docx",
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@pytest.fixture
def sample_pdf_resume():
    """Generate a valid minimal PDF containing the sample resume lines."""
    lines = [l.strip() for l in SAMPLE_RESUME_TEXT.splitlines() if l.strip()]
    escaped = [l.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for l in lines]
    stream_lines = ["BT", "/F1 10 Tf", "50 760 Td", "14 TL"]
    for i, text_line in enumerate(escaped):
        if i == 0:
            stream_lines.append(f"({text_line}) Tj")
        else:
            stream_lines.append(f"T* ({text_line}) Tj")
    stream_lines.append("ET")
    stream_bytes = "\n".join(stream_lines).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(out.tell())
        out.write(obj)
    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))
    out.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return SimpleUploadedFile("aarav_resume.pdf", out.getvalue(), content_type="application/pdf")
