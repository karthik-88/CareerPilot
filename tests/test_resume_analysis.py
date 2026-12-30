from io import BytesIO

import pytest
from pypdf import PdfWriter
from fastapi.testclient import TestClient

import app.api as api
from app.tools.job_matcher import match_jobs
from app.tools.resume_parser import ResumeParsingError, extract_text_from_pdf
from app.tools.skill_extractor import extract_skills
from tests.conftest import API_TOKEN_A


def _text_pdf(text: str) -> bytes:
    escaped_text = text.replace("\\", "\\\\").replace("(", r"\(").replace(
        ")", r"\)"
    )
    stream = (
        "BT /F1 12 Tf 72 720 Td "
        f"({escaped_text}) Tj ET"
    ).encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        ),
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF"
        ).encode("ascii")
    )
    return bytes(pdf)


def test_extract_text_from_pdf():
    assert "Python FastAPI SQL" in extract_text_from_pdf(
        _text_pdf("Python FastAPI SQL")
    )


@pytest.mark.parametrize("pdf_bytes", [b"", b"not a PDF"])
def test_extract_text_rejects_empty_or_invalid_pdf(pdf_bytes):
    with pytest.raises(ResumeParsingError):
        extract_text_from_pdf(pdf_bytes)


def test_extract_text_rejects_encrypted_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("password")
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ResumeParsingError, match="Encrypted"):
        extract_text_from_pdf(output.getvalue())


def test_extract_text_rejects_textless_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ResumeParsingError, match="no extractable text"):
        extract_text_from_pdf(output.getvalue())


def test_extract_text_rejects_pdf_with_too_many_pages():
    writer = PdfWriter()
    for _ in range(51):
        writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)

    with pytest.raises(ResumeParsingError, match="more than 50 pages"):
        extract_text_from_pdf(output.getvalue())


def test_extract_skills_uses_supported_terms_and_word_boundaries():
    assert extract_skills(
        "Built APIs with python, FastAPI, REST APIs, C#, and LLMs. "
        "JavaScript is distinct from Java."
    ) == [
        "Python",
        "Java",
        "C#",
        "FastAPI",
        "REST API",
        "JavaScript",
        "LLM",
    ]
    assert extract_skills("JavaScript") == ["JavaScript"]


def test_extract_skills_supports_the_full_skill_dictionary():
    resume_text = (
        "Python Java C# SQL FastAPI Django Flask REST API ASP.NET Core "
        "Angular React JavaScript TypeScript Machine Learning Deep Learning "
        "NLP Generative AI LLM RAG TensorFlow PyTorch Git Docker AWS"
    )

    assert extract_skills(resume_text) == [
        "Python",
        "Java",
        "C#",
        "SQL",
        "FastAPI",
        "Django",
        "Flask",
        "REST API",
        "ASP.NET Core",
        "Angular",
        "React",
        "JavaScript",
        "TypeScript",
        "Machine Learning",
        "Deep Learning",
        "NLP",
        "Generative AI",
        "LLM",
        "RAG",
        "TensorFlow",
        "PyTorch",
        "Git",
        "Docker",
        "AWS",
    ]


def test_extract_skills_returns_no_skills_for_unmatched_text():
    assert extract_skills("Experienced professional with strong teamwork.") == []


def test_match_jobs_scores_and_explains_matches():
    matches = match_jobs(["Python", "LLM", "RAG"])

    assert matches[0]["job"]["id"] == 102
    assert matches[0]["score"] == 100
    assert matches[0]["matched_skills"] == ["Python", "LLMs", "RAG"]
    assert matches[0]["missing_skills"] == []
    assert matches[0]["fictional"] is True
    assert matches[1]["score"] == 33
    assert matches[1]["missing_skills"] == ["FastAPI", "SQL"]


def test_analyze_resume_endpoint_returns_skills_and_fictional_matches():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            headers={"Authorization": f"Bearer {API_TOKEN_A}"},
            files={
                "file": (
                    "resume.pdf",
                    _text_pdf("Python FastAPI SQL"),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["skills"] == ["Python", "SQL", "FastAPI"]
    assert body["matches"][0]["job"]["id"] == 101
    assert body["matches"][0]["score"] == 100
    assert "fictional" in body["data_notice"]
    assert "matched required skills" in body["scoring_formula"]


def test_analyze_resume_endpoint_handles_no_skill_resume():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            headers={"Authorization": f"Bearer {API_TOKEN_A}"},
            files={
                "file": (
                    "resume.pdf",
                    _text_pdf("Experienced professional"),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 200
    assert response.json()["skills"] == []
    assert all(match["score"] == 0 for match in response.json()["matches"])


def test_analyze_resume_rejects_oversized_upload():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            headers={"Authorization": f"Bearer {API_TOKEN_A}"},
            files={
                "file": (
                    "resume.pdf",
                    b"x" * (api.MAX_RESUME_UPLOAD_BYTES + 1),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 413


def test_analyze_resume_rejects_excessive_multipart_body_early():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            headers={"Authorization": f"Bearer {API_TOKEN_A}"},
            files={
                "file": (
                    "resume.pdf",
                    b"x" * (api.MAX_RESUME_UPLOAD_BYTES + 200 * 1024),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 413
    assert response.json()["detail"] == "Resume upload request is too large."


def test_analyze_resume_rejects_non_pdf_content_type():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            headers={"Authorization": f"Bearer {API_TOKEN_A}"},
            files={"file": ("resume.txt", b"not a PDF", "text/plain")},
        )

    assert response.status_code == 415


def test_analyze_resume_rejects_invalid_pdf():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            headers={"Authorization": f"Bearer {API_TOKEN_A}"},
            files={
                "file": ("resume.pdf", b"not a PDF", "application/pdf"),
            },
        )

    assert response.status_code == 400
    assert "not a readable PDF" in response.json()["detail"]


def test_analyze_resume_requires_authentication():
    with TestClient(api.create_app(cors_origins=[])) as client:
        response = client.post(
            "/resume/analyze",
            files={
                "file": (
                    "resume.pdf",
                    _text_pdf("Python"),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 401
