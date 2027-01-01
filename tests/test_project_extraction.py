"""
Tests for Resume Project Detection & Portfolio Evidence Integration.

Covers:
1. Project title, description, technology, URL, and category extraction
2. Support for multiple project section headings (Projects, Personal/Academic/Technical/Relevant)
3. Resumes without projects returning empty detections
4. Exclusion of employment history, achievements, certifications, extracurriculars, Student Ambassador
5. Unconfirmed / pending detected projects NOT contributing to Portfolio Evidence
6. User confirmation (and Edit Details override) saving to UserProject & recalculating Evidence
7. Dismissed projects NOT contributing to Evidence & staying dismissed on refresh/re-upload
8. Duplicate prevention on repeated resume uploads and repeated confirmation requests
9. Complete session isolation between concurrent users
10. Personal/academic projects NOT inflating Experience Depth (remains 0%)
11. No raw resume text stored in client cookies
"""

import io
import os
import sys
import tempfile
from datetime import datetime
import docx
import pytest
from sqlalchemy import create_engine

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import app, ats_scorer, db, skill_extractor
from models import ReadinessSnapshot, UserProject
from modules.parser import ResumeParser
from modules.project_extractor import ResumeProjectExtractor


@pytest.fixture
def isolated_client():
    """Create Flask test client backed by an isolated temporary SQLite database."""
    temp_db_fd, temp_db_path = tempfile.mkstemp(suffix=".db")
    os.close(temp_db_fd)

    test_engine = create_engine(f"sqlite:///{temp_db_path}")
    orig_testing = app.config.get("TESTING", False)
    app.config["TESTING"] = True

    with app.app_context():
        sa = app.extensions["sqlalchemy"]
        orig_engine = sa.engines.get(None)
        sa.engines[None] = test_engine
        db.metadata.create_all(bind=test_engine)

        try:
            with app.test_client() as client:
                yield client
        finally:
            db.session.remove()
            test_engine.dispose()
            sa.engines[None] = orig_engine
            app.config["TESTING"] = orig_testing
            if os.path.exists(temp_db_path):
                try:
                    os.remove(temp_db_path)
                except OSError:
                    pass


def _make_docx(text: str) -> io.BytesIO:
    doc = docx.Document()
    for line in text.splitlines():
        if line.strip():
            doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


SYNTHETIC_FULLSTACK_RESUME = """PROFILE
Full Stack Web Developer focused on responsive web interfaces and backend services.

WORK EXPERIENCE
Google Gemini Student Ambassador
Jan 2025 - Present
- Organized campus developer workshops and peer study sessions.

PROJECTS
School Tracking App — Personal Project
- School tracking application with attendance and result notifications.
- Technologies: Node.js, HTML, CSS, JavaScript, Nodemailer
- GitHub: https://github.com/example/school-tracking-app | Live: https://school-track.vercel.app

VendorGo — Vendor Management Platform
- Vendor management platform with vendor listing and service management features.
- Tech Stack: HTML, CSS, JavaScript, Node.js, MongoDB
- https://github.com/example/vendorgo

SKILLS
HTML, CSS, JavaScript, React, Node.js, Express.js, MongoDB, Nodemailer, Git

CERTIFICATIONS
AWS Cloud Practitioner Certificate
"""


class TestResumeProjectExtractor:
    """Unit tests for ResumeProjectExtractor and ResumeParser.extract_projects."""

    def test_extracts_example_projects_titles_descriptions_skills_urls_categories(self):
        cleaned = ResumeParser.clean_text(SYNTHETIC_FULLSTACK_RESUME)
        projects = ResumeParser.extract_projects(cleaned, skill_extractor=skill_extractor)

        assert len(projects) == 2

        p1 = projects[0]
        assert p1["title"] == "School Tracking App"
        assert p1["category"] == "Personal"
        assert "attendance and result notifications" in p1["description"].lower()
        assert "github" not in p1["description"].lower()
        assert "live" not in p1["description"].lower()
        assert {"Node.js", "HTML", "CSS", "JavaScript", "Nodemailer"}.issubset(set(p1["skills_used"]))
        assert "GitHub" not in p1["skills_used"]
        assert "Vercel" not in p1["skills_used"]
        assert p1["github_url"] == "https://github.com/example/school-tracking-app"
        assert p1["live_url"] == "https://school-track.vercel.app"
        assert p1["status"] == "pending"

        p2 = projects[1]
        assert "VendorGo" in p2["title"]
        assert p2["category"] == "Personal"
        assert "vendor listing and service management" in p2["description"].lower()
        assert "github" not in p2["description"].lower()
        assert {"HTML", "CSS", "JavaScript", "Node.js", "MongoDB"}.issubset(set(p2["skills_used"]))
        assert "GitHub" not in p2["skills_used"]
        assert p2["github_url"] == "https://github.com/example/vendorgo"
        assert p2["live_url"] is None

    @pytest.mark.parametrize(
        "heading,expected_cat",
        [
            ("Projects", "Personal"),
            ("Personal Projects", "Personal"),
            ("Academic Projects", "Academic"),
            ("Technical Projects", "Personal"),
            ("Relevant Projects", "Personal"),
        ],
    )
    def test_supports_multiple_project_section_headings(self, heading, expected_cat):
        text = ResumeParser.clean_text(
            f"""{heading}
Cloud Inventory Tool
- Built inventory tracker using Python, Flask, and PostgreSQL.
- Repo: https://github.com/demo/inventory-tool
"""
        )
        extractor = ResumeProjectExtractor()
        projects = extractor.extract_projects(text, skill_extractor=skill_extractor)

        assert len(projects) == 1
        assert projects[0]["title"] == "Cloud Inventory Tool"
        assert projects[0]["category"] == expected_cat
        assert {"Python", "Flask", "PostgreSQL"}.issubset(set(projects[0]["skills_used"]))
        assert projects[0]["github_url"] == "https://github.com/demo/inventory-tool"

    def test_resume_without_projects_returns_empty_list(self):
        text = ResumeParser.clean_text(
            """WORK EXPERIENCE
Software Engineer, Acme Corp
Jan 2022 - Dec 2023
- Built REST APIs with Python and PostgreSQL

EDUCATION
B.Sc. Computer Science (2018 - 2022)
"""
        )
        assert ResumeParser.extract_projects(text, skill_extractor=skill_extractor) == []

    def test_does_not_misclassify_non_project_sections(self):
        text = ResumeParser.clean_text(
            """WORK EXPERIENCE
Backend Intern, CloudCo
Jun 2024 - Aug 2024
- Built Node.js services

ACHIEVEMENTS
Winner of Regional Coding Challenge using Python and React

CERTIFICATIONS
Full Stack Web Certification (React, Node.js)

EXTRACURRICULAR ACTIVITIES
Google Gemini Student Ambassador
- Hosted JavaScript study jams
"""
        )
        assert ResumeParser.extract_projects(text, skill_extractor=skill_extractor) == []

    def test_no_blank_line_projects_and_wrapped_bullets_parse_cleanly(self):
        text = ResumeParser.clean_text(
            """TECHNICAL PROJECTS
1. School Tracking App (Personal Project)
• School tracking application with attendance and
result notifications.
• Technologies: Node.js, HTML, CSS, JavaScript, Nodemailer
2. VendorGo
• Vendor management platform with vendor listing and service management features.
• Technologies: HTML, CSS, JavaScript, Node.js, MongoDB
EDUCATION
University Example 2021 - 2025
"""
        )
        projects = ResumeParser.extract_projects(text, skill_extractor=skill_extractor)
        assert len(projects) == 2
        assert projects[0]["title"] == "School Tracking App"
        assert "result notifications" in projects[0]["description"]
        assert projects[1]["title"] == "VendorGo"

    def test_headerless_multicolumn_builder_projects_and_rejects_profile_urls(self):
        text = ResumeParser.clean_text(
            """DEVELOPER - SCHOOL TRACKING APP (PERSONAL PROJECT)
DEVELOPED A SCHOOL TRACKING APP USING NODE.JS, HTML, CSS,
AND JAVASCRIPT.
INTEGRATED NODEMAILER FOR REAL-TIME ATTENDANCE AND RESULT NOTIFICATIONS.
DEVELOPER -VENDORGO (VENDOR MANAGEMENT PLATFORM)
DEVELOPED A VENDOR MANAGEMENT PLATFORM USING HTML, CSS,
JAVASCRIPT, NODE.JS, AND MONGODB.
GOOGLE GEMINI STUDENT AMBASSADOR
REPRESENTED GOOGLE GEMINI THROUGH COMMUNITY ENGAGEMENT.
ACHIEVEMENTS
TOP PERFORMER - GOOGLE GEMINI STUDENT AMBASSADOR
WORK EXPERIENCE
2025-2028
PROFILE
https://github.com/exampleuser
"""
        )
        projects = ResumeParser.extract_projects(text, skill_extractor=skill_extractor)
        assert len(projects) == 2
        assert projects[0]["title"] == "School Tracking App"
        assert projects[0]["category"] == "Personal"
        assert "CSS, and JavaScript" in projects[0]["description"]
        assert projects[0]["github_url"] is None
        assert projects[0]["live_url"] is None
        assert "Vendorgo" in projects[1]["title"]
        assert projects[1]["github_url"] is None
        assert projects[1]["live_url"] is None

    def test_general_github_profile_url_not_assigned_to_project(self):
        text = ResumeParser.clean_text(
            """PROJECTS
Portfolio CLI
- Built a command-line portfolio manager using Python.
- GitHub: https://github.com/exampleprofile
"""
        )
        projects = ResumeParser.extract_projects(text, skill_extractor=skill_extractor)
        assert len(projects) == 1
        assert projects[0]["github_url"] is None
        assert projects[0]["live_url"] is None


class TestPortfolioIntegrationWorkflow:
    """Integration tests covering confirmation, evidence recalculation, dismissal, deduplication, and isolation."""

    def test_unconfirmed_projects_do_not_count_until_confirmed_and_do_not_inflate_experience(self, isolated_client):
        resp = isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(SYNTHETIC_FULLSTACK_RESUME), "student_resume.docx"),
                "job_role": "Full Stack Developer",
            },
            content_type="multipart/form-data",
        )
        assert resp.status_code == 302

        # Cookies must stay tiny with no raw resume text
        for c in resp.headers.getlist("Set-Cookie"):
            assert len(c) < 500
            assert "School tracking application" not in c

        # Before confirmation: both detected projects are pending; Evidence = 0%, Experience = 0%
        dash_before = isolated_client.get("/dashboard").get_json()
        assert dash_before["readiness"]["evidence_score"] == 0.0
        assert dash_before["readiness"]["experience_score"] == 0.0
        detected = dash_before["detected_projects"]
        assert len(detected) == 2
        assert all(p["status"] == "pending" for p in detected)

        with app.app_context():
            assert UserProject.query.count() == 0

        # Confirm Project 1 (School Tracking App — includes live_url + required skills Node.js/HTML/CSS/JS)
        p1_id = detected[0]["id"]
        c1 = isolated_client.post("/api/detected-projects/confirm", json={"detected_id": p1_id})
        assert c1.status_code == 201
        c1_data = c1.get_json()
        assert c1_data["duplicate"] is False
        assert c1_data["project"]["title"] == "School Tracking App"

        # Refresh dashboard -> Evidence must recalculate cleanly without new upload
        dash_after_1 = isolated_client.get("/dashboard").get_json()
        assert dash_after_1["readiness"]["evidence_score"] == 35.0  # 25 base + 10 URL bonus
        assert dash_after_1["readiness"]["experience_score"] == 0.0  # Personal project never adds work experience

        # Confirm Project 2 with Edit Details override
        p2_id = detected[1]["id"]
        c2 = isolated_client.post(
            "/api/detected-projects/confirm",
            json={
                "detected_id": p2_id,
                "title": "VendorGo Platform",
                "description": "Vendor listing and service management app",
                "skills_used": ["HTML", "CSS", "JavaScript", "Node.js", "MongoDB"],
                "project_url": "https://vendorgo.example.com",
            },
        )
        assert c2.status_code == 201

        dash_after_2 = isolated_client.get("/dashboard").get_json()
        assert dash_after_2["readiness"]["evidence_score"] == 70.0  # 2*25 + 2*10 bonus
        assert dash_after_2["readiness"]["experience_score"] == 0.0
        assert all(p["status"] == "added" for p in dash_after_2["detected_projects"])

        # Portfolio Projects endpoint shows both confirmed projects
        proj_list = isolated_client.get("/api/projects").get_json()
        assert proj_list["total"] == 2

    def test_dismissed_project_never_contributes_to_evidence(self, isolated_client):
        isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(SYNTHETIC_FULLSTACK_RESUME), "dismiss_test.docx"),
                "job_role": "Full Stack Developer",
            },
            content_type="multipart/form-data",
        )

        dash1 = isolated_client.get("/dashboard").get_json()
        p1_id = dash1["detected_projects"][0]["id"]

        d_resp = isolated_client.post("/api/detected-projects/dismiss", json={"detected_id": p1_id})
        assert d_resp.status_code == 200

        dash2 = isolated_client.get("/dashboard").get_json()
        assert dash2["readiness"]["evidence_score"] == 0.0
        status_map = {p["id"]: p["status"] for p in dash2["detected_projects"]}
        assert status_map[p1_id] == "dismissed"

        with app.app_context():
            assert UserProject.query.count() == 0

    def test_duplicate_prevention_across_repeated_uploads_and_confirmations(self, isolated_client):
        # First upload
        isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(SYNTHETIC_FULLSTACK_RESUME), "dup_resume.docx"),
                "job_role": "Full Stack Developer",
            },
            content_type="multipart/form-data",
        )
        dash1 = isolated_client.get("/dashboard").get_json()
        p1_id = dash1["detected_projects"][0]["id"]
        p2_id = dash1["detected_projects"][1]["id"]

        # Confirm p1 twice via API -> only 1 UserProject row created
        r_first = isolated_client.post("/api/detected-projects/confirm", json={"detected_id": p1_id})
        r_second = isolated_client.post("/api/detected-projects/confirm", json={"detected_id": p1_id})
        assert r_first.status_code == 201
        assert r_second.status_code == 200
        assert r_second.get_json()["duplicate"] is True

        # Dismiss p2 before re-uploading
        isolated_client.post("/api/detected-projects/dismiss", json={"detected_id": p2_id})

        # Second upload of the same resume in the same session
        isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(SYNTHETIC_FULLSTACK_RESUME), "dup_resume_v2.docx"),
                "job_role": "Full Stack Developer",
            },
            content_type="multipart/form-data",
        )
        dash2 = isolated_client.get("/dashboard").get_json()
        by_title = {p["title"]: p["status"] for p in dash2["detected_projects"]}
        assert by_title["School Tracking App"] == "added"
        assert next(v for k, v in by_title.items() if "VendorGo" in k) == "dismissed"

        with app.app_context():
            assert UserProject.query.count() == 1

    def test_session_isolation_for_detected_and_confirmed_projects(self, isolated_client):
        isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(SYNTHETIC_FULLSTACK_RESUME), "user_a.docx"),
                "job_role": "Full Stack Developer",
            },
            content_type="multipart/form-data",
        )
        dash_a = isolated_client.get("/dashboard").get_json()
        p1_a_id = dash_a["detected_projects"][0]["id"]

        with app.test_client() as client_b:
            resume_b = """PROJECTS
Analytics CLI — Personal Project
- Command line tool using Python and SQL
"""
            client_b.post(
                "/analyze",
                data={
                    "resume": (_make_docx(resume_b), "user_b.docx"),
                    "job_role": "Backend Developer",
                },
                content_type="multipart/form-data",
            )
            dash_b = client_b.get("/dashboard").get_json()
            assert [p["title"] for p in dash_b["detected_projects"]] == ["Analytics CLI"]

            # Client B cannot confirm Client A's detected project ID
            cross_confirm = client_b.post("/api/detected-projects/confirm", json={"detected_id": p1_a_id})
            assert cross_confirm.status_code == 404

            # Client B confirming its own project does not affect Client A
            b_id = dash_b["detected_projects"][0]["id"]
            assert client_b.post("/api/detected-projects/confirm", json={"detected_id": b_id}).status_code == 201
            assert client_b.get("/dashboard").get_json()["readiness"]["evidence_score"] == 25.0

        # Client A still has 0% evidence because its own projects remain pending
        dash_a_after = isolated_client.get("/dashboard").get_json()
        assert dash_a_after["readiness"]["evidence_score"] == 0.0
        assert isolated_client.get("/api/projects").get_json()["total"] == 0


def _make_minimal_pdf(lines: list[str]) -> io.BytesIO:
    """Create a valid single-page PDF in memory containing the supplied ASCII text lines."""
    def _pdf_esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    content_ops = ["BT", "/F1 10 Tf", "50 760 Td"]
    for idx, ln in enumerate(lines):
        if idx > 0:
            content_ops.append("0 -14 Td")
        content_ops.append(f"({_pdf_esc(ln)}) Tj")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("cp1252", errors="ignore")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    buf.seek(0)
    return buf


MANAS_RESUME_TEXT = """Manas Ajaykumar Choksi
choksimanas2212@gmail.com
PROFILE +91 9586673394 github.com/choksi2212 linkedin.com/manas-choksi
AI/ML-focused Computer Engineering student specializing in security-centric systems.
EDUCATION
• Madhuben and Bhanubhai Patel Institute of Technology
B.Tech - Computer Engineering; GPA: 8.06/10 Anand, India
July 2021 – June 2025
SKILLS
• Core: Python, Go, JavaScript, Machine Learning, Deep Learning, FastAPI, Flask, REST APIs, Microservices
EXPERIENCE
• Aerial Sensing
Software Engineer (Part-time) Remote
June 2026 – Present
- Developed Microservices for Waiver Application Generation, Flight Log Analytics, and Accuracy Suite for Flights
- Worked on integrating FAA APIs for Flight Log Analytics and Waiver Application Generation
- Paired the AI/ML models for Flight Log Analytics and the Accuracy Suite with the Microservices
• IEEE Computer Society Bangalore – Mentor (IAMPro Internship Program)
Mentor Remote
April 2026 – September 2026
- Mentored 3 teams through end-to-end AI/ML & Full-Stack project development lifecycle
- Guided teams in system architecture design, model selection, and integrating ML models
PROJECTS
• GhostKey — Biometric Authentication Extension (Keystroke Dynamics, Voice Biometrics, Deep Learning):
Chrome extension with multi-modal behavioral authentication achieving 97.8% Accuracy, <0.1% False Acceptance Rate &
<50ms Latency using Keystroke Dynamics & Voice Authentication, client-side ML inference, and GDPR/CCPA-compliant local
storage.
• GhostEncoder, GhostVoice & GhostSecurity (JavaScript): Three published zero-dependency npm libraries powering
GhostKey: a deep learning autoencoder for keystroke dynamics authentication, a voice biometrics library
with anti-spoofing, and an AES-256-CCM cryptographic library. Tech: JavaScript (2025)
• zdh (Go): A complete HTTP/2 server implemented from the RFC with zero dependencies beyond the Go standard library -
frames, streams, flow control, HPACK & Huffman coding, TLS/ALPN, and Rapid Reset defense. Tech: Go (2026)
• SEVER (Python): Attack-path interdiction agent built for Graph Hacks (WeMakeDevs & FalkorDB) with
collateral-ranked cut plans and human approval gate. Tech: FalkorDB, LangGraph, FastAPI (2026)
• Open UML (TypeScript): Offline-first PlantUML diagram editor with a bundled JRE, live preview rendering,
SVG/PNG/PDF export, and CI installers. Tech: Electron, React, Monaco Editor (2026)
HONORS AND AWARDS
• Won the Package Killer Track and a $100 Prize at the Zero Dependency Hackathon, a 72-hour hackathon held
August 28–31: (August 2026)
• Secured 1st Position at Calcutta Hacks DUALITY AI Track Hackathon held by Techno India University,
Kolkata: (December 2025)
• Secured 1st Runner-Up Position at Samartha 2025 Hackathon at Mohan Babu University, Tirupati: (October 2025)
"""


class TestManasResumeRegression:
    """Regression suite covering GhostKey title overflow, awards false positives, part-time vs mentor classification, and PDF email ATS detection."""

    def test_manas_projects_split_independently_and_never_exceed_255_chars(self):
        cleaned = ResumeParser.clean_text(MANAS_RESUME_TEXT)
        projects = ResumeParser.extract_projects(cleaned, skill_extractor=skill_extractor)

        assert len(projects) == 5
        titles = [p["title"] for p in projects]

        assert all(len(t) <= 255 for t in titles)
        assert titles[0].startswith("GhostKey")
        assert "zdh" not in titles[0] and "SEVER" not in titles[0] and "Open UML" not in titles[0]
        assert "Chrome extension" in projects[0]["description"]

        assert titles[1] == "GhostEncoder, GhostVoice & GhostSecurity"
        assert "npm libraries" in projects[1]["description"].lower()
        assert titles[2] == "zdh"
        assert "HTTP/2 server" in projects[2]["description"]
        assert titles[3] == "SEVER"
        assert "Attack-path interdiction" in projects[3]["description"]
        assert titles[4] == "Open UML"
        assert "PlantUML" in projects[4]["description"]

        # Distinct non-empty descriptions for every independent project
        assert len({p["description"] for p in projects}) == 5

    def test_awards_cities_and_hackathon_dates_not_classified_as_projects(self):
        cleaned = ResumeParser.clean_text(MANAS_RESUME_TEXT)
        projects = ResumeParser.extract_projects(cleaned, skill_extractor=skill_extractor)
        lowered_titles = [p["title"].lower() for p in projects]

        for forbidden in ("honors", "awards", "kolkata", "august 28", "tirupati", "samartha", "hackathon"):
            assert not any(forbidden in t for t in lowered_titles), f"Unexpected false project matching {forbidden}: {lowered_titles}"

    def test_ghostkey_confirms_and_deduplicates_without_db_truncation_error(self, isolated_client):
        resp = isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(MANAS_RESUME_TEXT), "manas_resume.docx"),
                "job_role": "AI Engineer",
            },
            content_type="multipart/form-data",
        )
        assert resp.status_code == 302

        dash = isolated_client.get("/dashboard").get_json()
        assert len(dash["detected_projects"]) == 5
        ghostkey = dash["detected_projects"][0]
        assert ghostkey["title"].startswith("GhostKey")
        assert len(ghostkey["title"]) <= 255

        # Confirm GhostKey -> succeeds (HTTP 201), no StringDataRightTruncation
        c1 = isolated_client.post("/api/detected-projects/confirm", json={"detected_id": ghostkey["id"]})
        assert c1.status_code == 201
        c1_data = c1.get_json()
        assert c1_data["duplicate"] is False
        assert c1_data["project"]["title"] == ghostkey["title"]

        # Second confirmation does not duplicate
        c2 = isolated_client.post("/api/detected-projects/confirm", json={"detected_id": ghostkey["id"]})
        assert c2.status_code == 200
        assert c2.get_json()["duplicate"] is True

        with app.app_context():
            assert UserProject.query.count() == 1

        # Re-uploading same resume preserves 'added' status and prevents duplicates
        isolated_client.post(
            "/analyze",
            data={
                "resume": (_make_docx(MANAS_RESUME_TEXT), "manas_resume_v2.docx"),
                "job_role": "AI Engineer",
            },
            content_type="multipart/form-data",
        )
        dash_reupload = isolated_client.get("/dashboard").get_json()
        assert dash_reupload["detected_projects"][0]["status"] == "added"
        assert isolated_client.get("/api/projects").get_json()["total"] == 1

    def test_part_time_software_engineer_counted_and_mentor_role_excluded(self):
        cleaned = ResumeParser.clean_text(MANAS_RESUME_TEXT)
        ref = datetime(2026, 12, 31)
        enriched = skill_extractor.extract_skills_with_experience(cleaned, reference_date=ref)
        by_skill = {s["skill"]: s for s in enriched}

        # Aerial Sensing Software Engineer (Part-time), June 2026 - Dec 2026 = 7 inclusive months = 0.58 yrs
        assert by_skill["Machine Learning"]["experience_years"] == 0.58
        assert by_skill["Machine Learning"]["experience_source"] == "employment_section"
        assert by_skill["Microservices"]["experience_years"] == 0.58

        # IEEE Computer Society Bangalore - Mentor (Apr 2026 - Sep 2026) must NOT add 0.5 yrs or inflate ML to 0.75 yrs
        if "Git" in by_skill:
            assert by_skill["Git"]["experience_years"] is None

    def test_ocr_bullet_date_separator_and_spaced_email_in_pdf_extraction(self, isolated_client):
        pdf_lines = [
            "Manas Ajaykumar Choksi",
            "rhoksirnanns22 I 2@gmail .corn",
            "PROFILE +91 9586673394 linkedin.com/manas-choksi",
            "EXPERIENCE",
            "- Aerial Sensing",
            "Software Engineer (Part-time) Remote",
            "Jun 2026 \u2022 Present",
            "o Paired Al/ML models with Microservices",
            "- IEEE Computer Society Bangalore -Mentor (IAMPro Internship Program)",
            "Mentor Remote",
            "Apr 2026 \u2022 Sep 2026",
            "o Mentored 3 teams in ML and Python",
        ]
        pdf_bytes = _make_minimal_pdf(pdf_lines)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes.read())
            tmp_pdf = tf.name
        try:
            raw = ResumeParser.extract_text(tmp_pdf)
            cleaned = ResumeParser.clean_text(raw)
        finally:
            if os.path.exists(tmp_pdf):
                os.remove(tmp_pdf)

        assert "Jun 2026 - Present" in cleaned
        ats_res = ats_scorer.score(cleaned, ["Python", "Machine Learning"], "AI Engineer")
        assert "email" in ats_res["breakdown"]["contact_info"]["found"]
        assert "linkedin" in ats_res["breakdown"]["contact_info"]["found"]

        ref = datetime(2026, 12, 31)
        enriched = skill_extractor.extract_skills_with_experience(cleaned, reference_date=ref)
        by_skill = {s["skill"]: s for s in enriched}
        assert by_skill["Machine Learning"]["experience_years"] == 0.58
        # Mentor-only bullet 'Mentored 3 teams in ML and Python' must not grant Python experience
        assert by_skill["Python"]["experience_years"] is None

    def test_manual_or_oversized_title_returns_400_instead_of_truncation_crash(self, isolated_client):
        resp = isolated_client.post(
            "/api/projects",
            json={"title": "X" * 260, "description": "Valid description"},
        )
        assert resp.status_code == 400
        assert "255" in resp.get_json()["error"]
