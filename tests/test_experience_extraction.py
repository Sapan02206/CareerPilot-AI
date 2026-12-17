"""
Permanent regression tests for Fix 4: Experience Scoring Accuracy.

Covers:
- Phase D synthetic date-range, interval-merging, dynamic reference_date,
  section isolation, and fresher preservation cases (TC-1 to TC-14).
- Phase E/F defects: Unicode dashes & bullet normalization in parser.py,
  Project/Education exclusion in hybrid fallback, Seniority non-override,
  sub-labels inside jobs vs top-level headers, Hackathons/Activities/Leadership,
  invalid months, historical bullet dates, year-only semantics, and 'Go' boundaries.
- Phase G/H fixes: Headerless project leakage (H5), explicit professional/practical
  modifier phrases (M6), headerless employment entries (M7), Student Ambassador vs
  Developer Community precedence (M8), and bounded multi-skill narrative clauses.

Run with:
    pytest tests/test_experience_extraction.py -v
"""

import os
import sys
from datetime import datetime

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

SKILLS_JSON = os.path.join(PROJECT_ROOT, "data", "skills.json")


@pytest.fixture(scope="module")
def skill_extractor():
    if not os.path.exists(SKILLS_JSON):
        pytest.skip("skills.json not found")
    from modules.skill_extractor import SkillExtractor
    return SkillExtractor(SKILLS_JSON)


@pytest.fixture(scope="module")
def exp_extractor():
    from modules.experience_extractor import ExperienceExtractor
    return ExperienceExtractor()


@pytest.fixture(scope="module")
def readiness_calc():
    from modules.readiness_calculator import ReadinessCalculator
    return ReadinessCalculator()


@pytest.fixture(scope="module")
def ats_scorer():
    from modules.ats_scorer import ATSScorer
    return ATSScorer()


def _find_skill(enriched, name):
    return next((s for s in enriched if s["skill"].lower() == name.lower()), None)


# ---------------------------------------------------------------------------
# 1. Core Discrete-Month, Interval Merging & Section Isolation (Phase D)
# ---------------------------------------------------------------------------

class TestSectionAwareExperienceExtraction:
    """Verify date ranges, overlapping/contiguous interval union, and section boundaries."""

    def test_tc1_month_year_range(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = (
            "Jane Doe\nEXPERIENCE\nSoftware Engineer at TechCorp\n"
            "Jan 2023 - Dec 2023\n- Developed backend services in Python and PostgreSQL\n\n"
            "EDUCATION\nB.Tech Computer Science 2018 - 2022\n"
        )
        cleaned = ResumeParser.clean_text(text)
        skills = skill_extractor.extract_skills_with_experience(cleaned)
        py = _find_skill(skills, "Python")
        assert py is not None
        assert py["experience_years"] == 1.0
        assert py["experience_source"] == "employment_section"
        assert py["experience_confidence"] == 0.85
        assert readiness_calc.calculate_experience_score(skills, ["Python"]) == 40.0

    def test_tc2_three_month_internship(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = (
            "Alex Smith\nINTERNSHIP EXPERIENCE\nFrontend Intern at StartupX\n"
            "June 2024 - August 2024\n- Developed responsive components using React\n\n"
            "EDUCATION\nBS Software Engineering 2021 - 2025\n"
        )
        cleaned = ResumeParser.clean_text(text)
        skills = skill_extractor.extract_skills_with_experience(cleaned)
        react = _find_skill(skills, "React")
        assert react is not None
        assert react["experience_years"] == 0.25
        assert react["experience_source"] == "employment_section"
        assert readiness_calc.calculate_experience_score(skills, ["React"]) == 20.0

    def test_tc3_single_month_role(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = (
            "WORK EXPERIENCE\nData Analyst Intern\n"
            "July 2024 - July 2024\n- Queried databases using SQL\n\n"
            "EDUCATION\nBS 2020 - 2024\n"
        )
        cleaned = ResumeParser.clean_text(text)
        skills = skill_extractor.extract_skills_with_experience(cleaned)
        sql = _find_skill(skills, "SQL")
        assert sql is not None
        assert sql["experience_years"] == 0.08
        assert readiness_calc.calculate_experience_score(skills, ["SQL"]) == 20.0

    def test_tc4_overlapping_roles_merged_without_double_counting(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = (
            "WORK EXPERIENCE\nBackend Engineer, Acme Corp\nJan 2023 - Dec 2023\n"
            "- Wrote Python microservices\n\n"
            "Contract Python Consultant, Beta LLC\nJune 2023 - August 2023\n"
            "- Maintained Python APIs\n"
        )
        cleaned = ResumeParser.clean_text(text)
        skills = skill_extractor.extract_skills_with_experience(cleaned)
        py = _find_skill(skills, "Python")
        assert py is not None
        assert py["experience_years"] == 1.0
        assert readiness_calc.calculate_experience_score(skills, ["Python"]) == 40.0

    def test_tc5_contiguous_roles_merged(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = (
            "WORK EXPERIENCE\nJunior Python Developer, Alpha Inc\nJan 2023 - June 2023\n"
            "- Developed Python scripts\n\n"
            "Python Developer, Beta LLC\nJuly 2023 - Dec 2023\n"
            "- Scaled Python services\n"
        )
        cleaned = ResumeParser.clean_text(text)
        skills = skill_extractor.extract_skills_with_experience(cleaned)
        py = _find_skill(skills, "Python")
        assert py is not None
        assert py["experience_years"] == 1.0
        assert readiness_calc.calculate_experience_score(skills, ["Python"]) == 40.0

    def test_tc6_year_only_range_semantics(self, skill_extractor, exp_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = "EXPERIENCE\nSoftware Engineer, Acme Corp\n2022 - 2024\n- Built Python web apps\n"
        cleaned = ResumeParser.clean_text(text)
        skills = skill_extractor.extract_skills_with_experience(cleaned)
        py = _find_skill(skills, "Python")
        assert py is not None
        assert py["experience_years"] == 2.0
        assert exp_extractor.extract_experience_from_dates("2022", "2024") == 2.0
        assert readiness_calc.calculate_experience_score(skills, ["Python"]) == 60.0

    def test_tc7_tc8_tc9_dynamic_ongoing_reference_date_and_synonyms(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        ref1 = datetime(2025, 7, 1)
        ref2 = datetime(2027, 1, 1)

        text_present = "WORK EXPERIENCE\nPython Developer, Global Tech\nJan 2024 - Present\n- Built Python applications\n"
        s1 = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(text_present), reference_date=ref1)
        py1 = _find_skill(s1, "Python")
        assert py1 is not None and py1["experience_years"] == 1.58
        assert readiness_calc.calculate_experience_score(s1, ["Python"]) == 40.0

        text_current = "WORK EXPERIENCE\nPython Developer, Global Tech\nJan 2024 - Current\n- Built Python applications\n"
        s2 = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(text_current), reference_date=ref2)
        py2 = _find_skill(s2, "Python")
        assert py2 is not None and py2["experience_years"] == 3.08
        assert readiness_calc.calculate_experience_score(s2, ["Python"]) == 60.0

        for term in ("Present", "Current", "Now", "Till Date", "Ongoing"):
            t = f"WORK EXPERIENCE\nDev\nJan 2024 - {term}\n- Python backend"
            sk = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(t), reference_date=ref1)
            py = _find_skill(sk, "Python")
            assert py is not None and py["experience_years"] == 1.58

    def test_tc10_word_numbers(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = "Summary: I have two years of Python experience.\n"
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(text))
        py = _find_skill(skills, "Python")
        assert py is not None
        assert py["experience_years"] == 2.0
        assert py["experience_source"] == "explicit_years"
        assert py["experience_confidence"] == 0.95
        assert readiness_calc.calculate_experience_score(skills, ["Python"]) == 60.0

    def test_tc11_tc12_tc13_education_projects_and_unquantified_zero_experience(self, skill_extractor, exp_extractor, readiness_calc):
        from modules.parser import ResumeParser
        edu_text = (
            "EDUCATION\nBachelor of Science in Computer Science\n2020 - 2024\n"
            "- Coursework included Python and SQL (2021 - 2023)\n"
        )
        edu_skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(edu_text))
        assert _find_skill(edu_skills, "Python")["experience_years"] is None
        assert _find_skill(edu_skills, "SQL")["experience_years"] is None
        assert readiness_calc.calculate_experience_score(edu_skills, ["Python", "SQL"]) == 0.0

        proj_text = (
            "EDUCATION\nB.Tech Computer Science 2020 - 2024\n\n"
            "PROJECTS\nE-Commerce Platform in Python (2022-2024)\n"
            "- Built backend with Django for 18 months\n- Designed REST APIs\n"
        )
        proj_skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(proj_text))
        for name in ("Python", "Django", "REST API"):
            sk = _find_skill(proj_skills, name)
            assert sk is not None and sk["experience_years"] is None
        assert readiness_calc.calculate_experience_score(proj_skills, ["Python", "Django", "REST API"]) == 0.0

        unquant = (
            "Developed web applications using Python and Django. "
            "Built a school tracking app and a vendor management platform."
        )
        assert exp_extractor.extract_experience(unquant, "Python") is None
        unq_skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(unquant))
        assert _find_skill(unq_skills, "Python")["experience_years"] is None
        assert readiness_calc.calculate_experience_score(unq_skills, ["Python"]) == 0.0

    def test_tc14_multi_job_skill_isolation(self, skill_extractor, readiness_calc):
        from modules.parser import ResumeParser
        text = (
            "WORK EXPERIENCE\nSenior Backend Engineer, Acme Corp\nJan 2023 - Dec 2023\n"
            "- Built REST APIs in Python and PostgreSQL\n\n"
            "Frontend Intern, Beta LLC\nJune 2024 - August 2024\n"
            "- Built UI with React and TypeScript\n\n"
            "EDUCATION\nB.Tech 2018 - 2022\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(text))
        assert _find_skill(skills, "Python")["experience_years"] == 1.0
        assert _find_skill(skills, "PostgreSQL")["experience_years"] == 1.0
        assert _find_skill(skills, "REST API")["experience_years"] == 1.0
        assert _find_skill(skills, "React")["experience_years"] == 0.25
        assert _find_skill(skills, "TypeScript")["experience_years"] == 0.25
        assert readiness_calc.calculate_experience_score(skills, ["Python", "PostgreSQL"]) == 40.0
        assert readiness_calc.calculate_experience_score(skills, ["React", "TypeScript"]) == 20.0


# ---------------------------------------------------------------------------
# 2. Phase E / F Defect Regression Tests
# ---------------------------------------------------------------------------

class TestPhaseEFDefectRegressions:
    """Verify parser punctuation/bullets, seniority isolation, subheaders, and date edge cases."""

    def test_en_dash_and_em_dash_date_ranges(self, skill_extractor):
        from modules.parser import ResumeParser
        raw = (
            "WORK EXPERIENCE\nSoftware Engineer, Acme Corp\n"
            "Jan 2023 \u2013 Dec 2023\n- Built backend in Python and Django\n\n"
            "Frontend Intern, Beta LLC\nJune 2024 \u2014 August 2024\n- Built UI in React\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        assert _find_skill(skills, "Python")["experience_years"] == 1.0
        assert _find_skill(skills, "Django")["experience_years"] == 1.0
        assert _find_skill(skills, "React")["experience_years"] == 0.25

    def test_bullet_preservation_isolates_adjacent_employers_without_blank_lines(self, skill_extractor):
        from modules.parser import ResumeParser
        raw = (
            "WORK EXPERIENCE\nAcme Corp, Python Developer\nJan 2023 - Dec 2023\n"
            "\u2022 Built Python backend APIs\n\u2022 Managed PostgreSQL\n"
            "Beta LLC, React Intern\nJune 2024 - August 2024\n"
            "\u2022 Built React UI\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        assert _find_skill(skills, "Python")["experience_years"] == 1.0
        assert _find_skill(skills, "PostgreSQL")["experience_years"] == 1.0
        assert _find_skill(skills, "React")["experience_years"] == 0.25

    def test_seniority_wording_does_not_override_verified_dates_or_invent_experience(self, skill_extractor, exp_extractor):
        from modules.parser import ResumeParser
        raw = (
            "SUMMARY\nAspiring Senior Python Developer\n\n"
            "WORK EXPERIENCE\nPython Intern, Acme Corp\nJune 2024 - August 2024\n"
            "- Built Python scripts\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        py = _find_skill(skills, "Python")
        assert py is not None
        assert py["experience_years"] == 0.25
        assert py["experience_source"] == "employment_section"

        standalone = "Lead React Developer and Expert Python Engineer"
        s_only = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(standalone))
        assert _find_skill(s_only, "React")["experience_years"] is None
        assert _find_skill(s_only, "Python")["experience_years"] is None

        implied = exp_extractor.extract_experience(standalone, "Python", include_seniority=True)
        assert implied is not None
        assert implied["years"] == 5.0
        assert implied["source"] == "seniority_implied"
        assert implied["confidence"] == 0.6

    def test_job_subheadings_remain_inside_employment_and_non_emp_sections_excluded(self, skill_extractor):
        from modules.parser import ResumeParser
        raw = (
            "WORK EXPERIENCE\nSoftware Engineer, Acme Corp\nJan 2023 - Dec 2023\n"
            "Responsibilities:\n- Developed Python APIs\n"
            "Achievements:\n- Reduced latency using PostgreSQL\n"
            "Projects:\n- Delivered GraphQL gateway\n"
            "Skills - Django, Docker\n\n"
            "EDUCATION & CERTIFICATIONS\nAWS Certified 2020 - 2024\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        for name in ("Python", "PostgreSQL", "GraphQL", "Django", "Docker"):
            sk = _find_skill(skills, name)
            assert sk is not None and sk["experience_years"] == 1.0
        assert _find_skill(skills, "AWS")["experience_years"] is None

    def test_hackathons_activities_leadership_por_excluded(self, skill_extractor):
        from modules.parser import ResumeParser
        raw = (
            "WORK EXPERIENCE\nIntern, Acme Corp\nJune 2024 - August 2024\n- Built HTML pages\n\n"
            "HACKATHONS\nSmart India Hackathon\nJan 2022 - Dec 2023\n- Built Python and TensorFlow model\n\n"
            "LEADERSHIP\nTech Club Lead\n2021 - 2024\n- Organized C++ bootcamps\n\n"
            "POSITIONS OF RESPONSIBILITY\nCoordinator 2022 - 2024\n- Managed SQL database\n\n"
            "STUDENT ACTIVITIES\nCoding Society 2021 - 2023\n- Taught React\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        assert _find_skill(skills, "HTML")["experience_years"] == 0.25
        for excluded in ("Python", "TensorFlow", "C++", "SQL", "React"):
            sk = _find_skill(skills, excluded)
            if sk is not None:
                assert sk["experience_years"] is None

    def test_invalid_months_and_end_dates_rejected(self, exp_extractor):
        from modules.experience_extractor import DATE_RANGE_REGEX
        for bad in ("13/2023 - 14/2024", "00/2023 - 12/2023", "06/2023 - 15/2024"):
            m = DATE_RANGE_REGEX.search(bad)
            iv = exp_extractor._parse_single_date_range(m) if m else None
            assert iv is None
        assert exp_extractor.extract_experience_from_dates("13/2023", "12/2024") is None
        assert exp_extractor.extract_experience_from_dates("01/2023", "invalid_end") is None

    def test_historical_dates_in_responsibility_bullets_ignored(self, skill_extractor):
        from modules.parser import ResumeParser
        raw = (
            "WORK EXPERIENCE\nSoftware Engineer, Acme Corp\nJan 2023 - Dec 2023\n"
            "- Migrated 2020 to 2022 legacy Python services\n"
            "- Upgraded 2019 - 2021 PostgreSQL cluster\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        assert _find_skill(skills, "Python")["experience_years"] == 1.0
        assert _find_skill(skills, "PostgreSQL")["experience_years"] == 1.0

    def test_same_year_only_range_returns_none(self, skill_extractor, exp_extractor):
        from modules.parser import ResumeParser
        raw = "WORK EXPERIENCE\nContractor, Acme Corp\n2024 - 2024\n- Built Python scripts\n"
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
        assert _find_skill(skills, "Python")["experience_years"] is None
        assert exp_extractor.extract_experience_from_dates("2024", "2024") is None

    def test_go_does_not_match_google_and_job_history_merges_overlaps(self, exp_extractor):
        assert exp_extractor.extract_experience("I have two years of Google Cloud experience", "Go") is None
        go_res = exp_extractor.extract_experience("I have two years of Go experience", "Go")
        assert go_res is not None and go_res["years"] == 2.0

        merged = exp_extractor.extract_experience_from_job_history([
            {"start_date": "Jan 2023", "end_date": "Dec 2023", "skills": ["Python"]},
            {"start_date": "June 2023", "end_date": "August 2023", "skills": ["Python"]},
        ])
        assert merged["Python"] == 1.0
        assert exp_extractor.extract_experience_from_dates("June 2024", "August 2024") == 0.25
        assert exp_extractor.extract_experience_from_dates("July 2024", "July 2024") == 0.08

    def test_ats_contact_info_preserved_with_newline_cleanup(self, skill_extractor, ats_scorer):
        from modules.parser import ResumeParser
        raw = (
            "Jane Doe\njane.doe@example.com | (555) 123-4567 | "
            "https://github.com/janedoe | linkedin.com/in/janedoe\n"
            "PROFESSIONAL EXPERIENCE\nPython Developer, Global Tech\nJan 2024 - Present\n"
            "- Built REST APIs reducing latency by 40%\n"
            "SKILLS\nPython, REST API\nEDUCATION\nBS CS 2018 - 2022\n"
        )
        cleaned = ResumeParser.clean_text(raw)
        ref = datetime(2025, 7, 1)
        skills = skill_extractor.extract_skills_with_experience(cleaned, reference_date=ref)
        assert _find_skill(skills, "Python")["experience_years"] == 1.58

        ats_res = ats_scorer.score(cleaned, ["Python", "REST API"], "Backend Developer")
        assert {"email", "phone", "github", "linkedin", "website"}.issubset(
            set(ats_res["breakdown"]["contact_info"]["found"])
        )


# ---------------------------------------------------------------------------
# 3. Phase G / H Defect Corrections (H5, M6, M7, M8, Multi-Skill Clauses)
# ---------------------------------------------------------------------------

class TestPhaseGHCorrections:
    """Regression tests for headerless safety, modifiers, ambassadors, and multi-skill clauses."""

    def test_h5_headerless_projects_and_academic_dates_not_counted(self, skill_extractor, exp_extractor):
        from modules.parser import ResumeParser
        project_cases = [
            "Built an AI Chatbot personal project in Python (2022-2024) for university coursework using Flask.",
            "Project: E-Commerce Platform in Python (2022-2024) with Django",
            "Capstone project in Python (2021-2023) for B.Tech thesis.",
            "Homework assignment built with JavaScript (2023-2024) during bootcamp.",
            "Built an AI Chatbot in Python (2022-2024)",  # ambiguous prose without employment evidence
        ]
        for raw in project_cases:
            cleaned = ResumeParser.clean_text(raw)
            skills = skill_extractor.extract_skills_with_experience(cleaned)
            for sk in skills:
                assert sk["experience_years"] is None, f"False experience on '{raw}': {sk}"

        assert exp_extractor.extract_experience(
            "Built an AI Chatbot personal project in Python (2022-2024)", "Python"
        ) is None

    def test_h5_concise_skill_date_snippet_preserved(self, skill_extractor, exp_extractor):
        from modules.parser import ResumeParser
        direct = exp_extractor.extract_experience("JavaScript: 2019-2023", "JavaScript")
        assert direct is not None
        assert direct["years"] == 4.0
        assert direct["source"] == "date_range"
        assert direct["confidence"] == 0.85

        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text("JavaScript: 2019-2023"))
        js = _find_skill(skills, "JavaScript")
        assert js is not None
        assert js["experience_years"] == 4.0
        assert js["experience_source"] == "date_range"
        assert js["experience_confidence"] == 0.85

    def test_m6_explicit_modifier_statements(self, skill_extractor, exp_extractor):
        from modules.parser import ResumeParser
        cases = [
            ("Two years of professional Python experience.", "Python", 2.0),
            ("Three years of hands-on JavaScript development experience.", "JavaScript", 3.0),
            ("One year of practical experience with Django.", "Django", 1.0),
        ]
        for raw, skill_name, expected in cases:
            direct = exp_extractor.extract_experience(raw, skill_name)
            assert direct is not None and direct["years"] == expected
            assert direct["source"] == "explicit_years"
            assert direct["confidence"] == 0.95

            enriched = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw))
            sk = _find_skill(enriched, skill_name)
            assert sk is not None and sk["experience_years"] == expected
            assert sk["experience_source"] == "explicit_years"
            assert sk["experience_confidence"] == 0.95

        # Negative guard: adjectives/unrelated clause must not bridge to another skill
        unrelated = "Two years of professional experience in Java. Also learned Go recently."
        assert exp_extractor.extract_experience(unrelated, "Go") is None

    def test_m7_headerless_employment_entry_recognized_and_project_isolated(self, skill_extractor):
        from modules.parser import ResumeParser
        headerless_job = (
            "Software Engineer, Acme Corp\n"
            "Jan 2023 - Dec 2023\n"
            "- Built REST APIs in Python and PostgreSQL\n"
        )
        skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(headerless_job))
        for name in ("Python", "PostgreSQL", "REST API"):
            sk = _find_skill(skills, name)
            assert sk is not None
            assert sk["experience_years"] == 1.0
            assert sk["experience_source"] == "headerless_employment"
            assert sk["experience_confidence"] == 0.8

        mixed_headerless = (
            "Software Engineer, Acme Corp\nJan 2023 - Dec 2023\n- Built Python APIs\n\n"
            "Built an AI Chatbot personal project in Flask (2020-2024) for university coursework.\n"
        )
        mixed_skills = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(mixed_headerless))
        assert _find_skill(mixed_skills, "Python")["experience_years"] == 1.0
        assert _find_skill(mixed_skills, "Flask")["experience_years"] is None

    def test_m8_student_ambassador_precedence_and_genuine_internships(self, skill_extractor):
        from modules.parser import ResumeParser

        # Excluded: Student Ambassador for Developer Community under PROFESSIONAL EXPERIENCE
        amb_dev = (
            "PROFESSIONAL EXPERIENCE\nStudent Ambassador for Developer Community\n"
            "Jan 2023 - Dec 2024\n- Taught Python workshops\n"
        )
        s_amb_dev = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(amb_dev))
        assert _find_skill(s_amb_dev, "Python")["experience_years"] is None

        # Excluded: Student Ambassador separated from Developer Community by comma/&
        amb_dev_comma = (
            "PROFESSIONAL EXPERIENCE\nStudent Ambassador, Developer Community\n"
            "Jan 2023 - Dec 2024\n- Taught Python workshops\n"
        )
        s_amb_dev_comma = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(amb_dev_comma))
        assert _find_skill(s_amb_dev_comma, "Python")["experience_years"] is None

        # Excluded: Student Ambassador under ACTIVITIES & without employment evidence
        amb_act = "ACTIVITIES\nMicrosoft Learn Student Ambassador\nJan 2023 - Dec 2024\n- Taught Python workshops\n"
        s_amb_act = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(amb_act))
        assert _find_skill(s_amb_act, "Python")["experience_years"] is None

        amb_no_emp = (
            "PROFESSIONAL EXPERIENCE\nCampus & Student Ambassador\n"
            "Jan 2023 - Dec 2024\n- Hosted Python study jams\n"
        )
        s_amb_no_emp = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(amb_no_emp))
        assert _find_skill(s_amb_no_emp, "Python")["experience_years"] is None

        # Excluded: Internship under EXTRACURRICULAR ACTIVITIES
        ext_intern = "EXTRACURRICULAR ACTIVITIES\nPaid Software Engineering Intern, Delta Co\nJune 2024 - August 2024\n- Built SQL reports\n"
        s_ext = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(ext_intern))
        assert _find_skill(s_ext, "SQL")["experience_years"] is None

        # Counted: Genuine internships under PROFESSIONAL EXPERIENCE / INTERNSHIPS / PRACTICAL EXPERIENCE
        for header in ("PROFESSIONAL EXPERIENCE", "INTERNSHIPS", "PRACTICAL EXPERIENCE"):
            raw = f"{header}\nSoftware Engineering Intern, Acme Corp\nJune 2024 - August 2024\n- Built React UI\n"
            sk = _find_skill(skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(raw)), "React")
            assert sk is not None and sk["experience_years"] == 0.25
            assert sk["experience_source"] == "employment_section"
            assert sk["experience_confidence"] == 0.85

        # Counted: Compound roles joined with '&' after clean_text preserves '&'
        compound_cases = [
            "PROFESSIONAL EXPERIENCE\nStudent Ambassador & Paid Software Intern, Acme Corp\nJune 2024 - August 2024\n- Built Python services\n",
            "PROFESSIONAL EXPERIENCE\nStudent Ambassador & Software Engineering Intern, Beta Inc\nJune 2024 - August 2024\n- Built Python services\n",
            "PROFESSIONAL EXPERIENCE\nSoftware Engineering Intern & Campus Ambassador, Gamma Inc\nJune 2024 - August 2024\n- Built Python services\n",
        ]
        for raw_comp in compound_cases:
            cleaned_comp = ResumeParser.clean_text(raw_comp)
            assert "&" in cleaned_comp
            sk_comp = _find_skill(skill_extractor.extract_skills_with_experience(cleaned_comp), "Python")
            assert sk_comp is not None
            assert sk_comp["experience_years"] == 0.25
            assert sk_comp["experience_source"] == "employment_section"
            assert sk_comp["experience_confidence"] == 0.85

    def test_multi_skill_narrative_clause_bounds(self, skill_extractor, exp_extractor):
        from modules.parser import ResumeParser
        text = "Two years of experience in Python and Django. Also familiar with C++."
        py = exp_extractor.extract_experience(text, "Python")
        dj = exp_extractor.extract_experience(text, "Django")
        cpp = exp_extractor.extract_experience(text, "C++")
        assert py is not None and py["years"] == 2.0 and py["source"] == "explicit_years" and py["confidence"] == 0.95
        assert dj is not None and dj["years"] == 2.0 and dj["source"] == "explicit_years" and dj["confidence"] == 0.95
        assert cpp is None

        enriched = skill_extractor.extract_skills_with_experience(ResumeParser.clean_text(text))
        assert _find_skill(enriched, "Python")["experience_years"] == 2.0
        assert _find_skill(enriched, "Django")["experience_years"] == 2.0
        c_skill = _find_skill(enriched, "C")
        if c_skill is not None:
            assert c_skill["experience_years"] is None

        # Negative guards: verb clauses / separate sentences must not receive duration
        assert exp_extractor.extract_experience("Two years of experience in Python and also familiar with C++.", "C++") is None
        assert exp_extractor.extract_experience("Two years of Python experience, built apps with React", "React") is None

    def test_readiness_weights_and_tiers_unchanged(self, readiness_calc):
        assert readiness_calc.skill_weight == 0.50
        assert readiness_calc.experience_weight == 0.30
        assert readiness_calc.evidence_weight == 0.20
