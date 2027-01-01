"""
Resume Project Extractor Module
Extracts structured projects from project sections in cleaned resume text.

Extracts:
- title
- description
- skills_used (technologies/skills present in the project block)
- github_url (if present)
- live_url (if present)
- project_url (live_url or github_url fallback for UserProject compatibility)
- category ("Personal", "Academic", or "Professional")
"""

import hashlib
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse


PROJECT_SECTION_HEADERS: List[Tuple[str, str]] = [
    ("personal projects", "Personal"),
    ("personal project", "Personal"),
    ("academic projects", "Academic"),
    ("academic project", "Academic"),
    ("course projects", "Academic"),
    ("course project", "Academic"),
    ("capstone projects", "Academic"),
    ("capstone project", "Academic"),
    ("university projects", "Academic"),
    ("college projects", "Academic"),
    ("professional projects", "Professional"),
    ("professional project", "Professional"),
    ("work projects", "Professional"),
    ("work project", "Professional"),
    ("client projects", "Professional"),
    ("client project", "Professional"),
    ("technical projects", "Personal"),
    ("technical project", "Personal"),
    ("relevant projects", "Personal"),
    ("selected projects", "Personal"),
    ("key projects", "Personal"),
    ("software projects", "Personal"),
    ("web projects", "Personal"),
    ("open source projects", "Personal"),
    ("open-source projects", "Personal"),
    ("projects & portfolio", "Personal"),
    ("projects", "Personal"),
    ("project", "Personal"),
]

NON_PROJECT_HEADERS: List[str] = [
    "work experience & internships",
    "work experience and internships",
    "experience & internships",
    "experience and internships",
    "work experience",
    "professional experience",
    "employment history",
    "work history",
    "employment",
    "internship experience",
    "internships",
    "internship",
    "relevant experience",
    "practical experience",
    "industry experience",
    "career history",
    "experience",
    "education & certifications",
    "education and certifications",
    "academic background",
    "academic qualifications",
    "education",
    "certifications & awards",
    "certifications and awards",
    "licenses & certifications",
    "licenses and certifications",
    "certifications",
    "certificates",
    "licenses",
    "extracurricular activities",
    "extra-curricular activities",
    "extracurriculars",
    "extra-curricular",
    "student activities",
    "campus activities",
    "co-curricular activities",
    "cocurricular activities",
    "positions of responsibility",
    "leadership & activities",
    "leadership and activities",
    "leadership experience",
    "leadership",
    "activities",
    "volunteer experience",
    "volunteering",
    "hackathon & practical experience",
    "hackathon and practical experience",
    "hackathons & competitions",
    "hackathons and competitions",
    "hackathons",
    "hackathon",
    "competitions",
    "technical skills",
    "core competencies",
    "core skills",
    "key skills",
    "project skills",
    "soft skills",
    "skills",
    "key achievements",
    "achievements & awards",
    "achievements and awards",
    "achievements",
    "honors and awards",
    "honors & awards",
    "awards and honors",
    "awards & honors",
    "honors & recognition",
    "honors and recognition",
    "awards",
    "honors",
    "scholarships",
    "patents",
    "relevant coursework",
    "coursework",
    "leadership & communication",
    "leadership and communication",
    "professional summary",
    "career objective",
    "summary",
    "profile",
    "about me",
    "objective",
    "publications",
    "references",
    "interests",
    "languages",
]

# Inline sub-labels inside project entries that must NOT start a new project or end the section
SUB_LABEL_REGEX = re.compile(
    r"^(?:technologies(?:\s+used)?|tech\s*stack|stack|tools(?:\s+used)?|"
    r"skills(?:\s+used)?|built\s+with|made\s+with|environment|frameworks?|"
    r"databases?|description|overview|summary|details|features|"
    r"github(?:\s+(?:url|repo|repository|link))?|repo(?:sitory)?|"
    r"live(?:\s+(?:demo|url|link|site))?|demo(?:\s+(?:url|link))?|"
    r"deployment(?:\s+url)?|deployed(?:\s+at)?|url|links?|website|"
    r"role|category|type|duration|date)\s*:",
    re.IGNORECASE,
)

TECH_LABEL_REGEX = re.compile(
    r"^(?:technologies(?:\s+used)?|tech\s*stack|stack|tools(?:\s+used)?|"
    r"skills(?:\s+used)?|built\s+with|made\s+with|environment|frameworks?)\s*:\s*(.*)$",
    re.IGNORECASE,
)

URL_LABEL_ONLY_REGEX = re.compile(
    r"^(?:github(?:\s+(?:url|repo|repository|link))?|repo(?:sitory)?|"
    r"live(?:\s+(?:demo|url|link|site))?|demo(?:\s+(?:url|link))?|"
    r"deployment(?:\s+url)?|deployed(?:\s+at)?|url|links?|website)\s*:\s*(.*)$",
    re.IGNORECASE,
)

URL_EXTRACT_REGEX = re.compile(
    r"(https?://[^\s\)\],;>\"']+|\b(?:github\.com|gitlab\.com|bitbucket\.org)/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+)",
    re.IGNORECASE,
)

URL_LABELED_SEGMENT_REGEX = re.compile(
    r"\b(?:github(?:\s+(?:url|repo|repository|link))?|gitlab(?:\s+(?:url|repo|repository|link))?|"
    r"bitbucket(?:\s+(?:url|repo|repository|link))?|source(?:\s+code)?|"
    r"live(?:\s+(?:demo|url|link|site|app))?|demo(?:\s+(?:url|link))?|"
    r"deployment(?:\s+url)?|deployed(?:\s+(?:at|url|link))?|"
    r"repo(?:sitory)?|links?|url|website)\s*:\s*"
    r"(?:https?://[^\s\)\],;>\"']+|\b(?:github\.com|gitlab\.com|bitbucket\.org)/[^\s\)\],;>\"']+)",
    re.IGNORECASE,
)

TRAILING_EMPTY_LINK_LABEL_REGEX = re.compile(
    r"(?:[-–—|,/;]\s*)?\b(?:github|gitlab|bitbucket|live(?:\s+(?:demo|link|url|site))?|"
    r"demo|repo(?:sitory)?|deployment|url|links?|website)\s*:?\s*$",
    re.IGNORECASE,
)

REPO_HOST_REGEX = re.compile(r"(?:github\.com|gitlab\.com|bitbucket\.org)/", re.IGNORECASE)

NON_PROJECT_ENTRY_REGEX = re.compile(
    r"\b(?:student\s+ambassador|campus\s+ambassador|brand\s+ambassador|"
    r"bachelor\s+of|master\s+of|b\.?tech|m\.?tech|b\.?sc|m\.?sc|cgpa|gpa|"
    r"certified\s+(?:in|by)|aws\s+certified|coursera\s+certificate|"
    r"honors\s+(?:and|&)\s+awards|awards\s+(?:and|&)\s+honors)\b",
    re.IGNORECASE,
)

AWARD_OR_EVENT_LINE_REGEX = re.compile(
    r"^(?:won\b|secured\b|awarded\b|achieved\b|placed\s+(?:\d|first|second|third)|"
    r"runner[- ]?up\b|\d+(?:st|nd|rd|th)\s+(?:place|position|prize|runner[- ]?up)\b|"
    r"best\s+.{0,40}\baward\b|honors\s+(?:and|&)\s+awards\b|"
    r"hackathon\s+at\b|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{1,2}\s*[-–—]\s*\d{1,2}\b)",
    re.IGNORECASE,
)

TRAILING_LANG_TAG_REGEX = re.compile(
    r"\s*\(\s*(?:python|go|golang|javascript|typescript|java|c\+\+|c#|rust|ruby|php|swift|kotlin)\s*\)\s*$",
    re.IGNORECASE,
)

ENTRY_HEADER_COLON_REGEX = re.compile(
    r"^(?P<head>[^:\n]{2,140}):(?:\s*(?P<tail>.*))?$"
)

ACTION_BULLET_START_REGEX = re.compile(
    r"^(?:built|developed|designed|implemented|created|managed|integrated|"
    r"automated|deployed|configured|engineered|architected|maintained|"
    r"optimized|optimised|improved|reduced|increased|added|supported|"
    r"used|utilized|utilised|handles|allows|enables|provides|features|"
    r"includes|responsible|worked|structured|version\s+controlled|tools\s+using|"
    r"won|secured|awarded|achieved|mentored|guided|led|paired)\b",
    re.IGNORECASE,
)

BUILDER_ROLE_PREFIX_REGEX = re.compile(
    r"^(?:full[- ]?stack\s+|web\s+|software\s+|backend\s+|frontend\s+)?(?:developer|creator|builder)\s*[-–—]+\s*",
    re.IGNORECASE,
)

PROJECT_PRODUCT_CUE_REGEX = re.compile(
    r"\b(?:app|application|platform|portal|website|web\s+app|system|tool|"
    r"dashboard|tracker|bot|engine|project)\b",
    re.IGNORECASE,
)

EMPLOYMENT_ENTITY_OR_ROLE_REGEX = re.compile(
    r"\b(?:intern(?:ship)?|ambassador|coordinator|president|vice\s+president|"
    r"volunteer|director|associate|manager|consultant|analyst|specialist|"
    r"inc\.?|llc|ltd\.?|pvt\.?|corp\.?|corporation|company|university|college|institute|club)\b",
    re.IGNORECASE,
)

WORK_EXPERIENCE_ALLOW_STAGE2 = {
    "work experience & internships",
    "work experience and internships",
    "experience & internships",
    "experience and internships",
    "work experience",
    "professional experience",
    "relevant experience",
    "practical experience",
    "experience",
}

TECH_TOKEN_CASE_MAP = {
    "html": "HTML",
    "css": "CSS",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "express.js": "Express.js",
    "expressjs": "Express.js",
    "react": "React",
    "react.js": "React.js",
    "next.js": "Next.js",
    "mongodb": "MongoDB",
    "nodemailer": "Nodemailer",
    "git": "Git",
    "github": "GitHub",
    "gitlab": "GitLab",
    "api": "API",
    "apis": "APIs",
    "rest": "REST",
    "sql": "SQL",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "python": "Python",
    "flask": "Flask",
    "django": "Django",
    "docker": "Docker",
    "aws": "AWS",
    "ui": "UI",
    "ux": "UX",
}

DATE_TAG_REGEX = re.compile(
    r"\(\s*(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\.?,?\s+)?(?:19|20)\d{2}(?:\s*[-–—to]+\s*(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|"
    r"Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\.?,?\s+)?(?:(?:19|20)\d{2}|present|current|now|ongoing))?\s*\)",
    re.IGNORECASE,
)

TRAILING_DATE_REGEX = re.compile(
    r"(?:[-–—|]\s*)?(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\.?,?\s+)?(?:19|20)\d{2}\s*[-–—to]+\s*(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|"
    r"Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\.?,?\s+)?(?:(?:19|20)\d{2}|present|current|now|ongoing)\s*$",
    re.IGNORECASE,
)

AMBIGUOUS_INLINE_NON_PROJECT = {
    "skills", "technical skills", "core skills", "key skills", "achievements",
    "summary", "profile", "languages", "interests",
}


def normalize_project_title(title: str) -> str:
    """Normalize a project title for case/punctuation-insensitive deduplication."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", (title or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class ResumeProjectExtractor:
    """Extract structured project candidates from uploaded resume text."""

    def __init__(self) -> None:
        self._project_headers = sorted(PROJECT_SECTION_HEADERS, key=lambda x: len(x[0]), reverse=True)
        self._non_project_headers = sorted(NON_PROJECT_HEADERS, key=len, reverse=True)

        proj_alt = "|".join(re.escape(h[0]) for h in self._project_headers)
        non_proj_alt = "|".join(re.escape(h) for h in self._non_project_headers)

        self._header_line_regex = re.compile(
            rf"^[ \t]*(?P<header>{proj_alt}|{non_proj_alt})[ \t]*(?::(?P<after>.*)|[-–—=]*[ \t]*)$",
            re.IGNORECASE,
        )
        self._proj_header_map = {h.lower(): cat for h, cat in self._project_headers}
        self._non_proj_set = {h.lower() for h in self._non_project_headers}

    def extract_projects(self, text: str, skill_extractor=None) -> List[Dict]:
        """
        Extract project entries from project sections in cleaned resume text.

        Returns empty list when no project section or qualifying project exists.
        """
        if not text or not isinstance(text, str):
            return []

        sections = self._extract_project_sections(text)
        extracted: List[Dict] = []
        seen_norm_titles = set()
        for section_cat, sec_text in sections:
            blocks = self._split_project_blocks(sec_text)
            for block_lines in blocks:
                parsed = self._parse_project_block(
                    block_lines,
                    default_category=section_cat,
                    skill_extractor=skill_extractor,
                )
                if not parsed:
                    continue
                norm = normalize_project_title(parsed["title"])
                if not norm or norm in seen_norm_titles:
                    continue
                seen_norm_titles.add(norm)
                extracted.append(parsed)

        # Stage 2: Extract explicitly formatted project entries located outside formal project sections
        # (e.g. Canva / multi-column PDFs where projects appear under Work Experience or at top of extracted text).
        fallback_blocks = self._extract_headerless_project_blocks(text)
        for block_lines in fallback_blocks:
            parsed = self._parse_project_block(
                block_lines,
                default_category="Personal",
                skill_extractor=skill_extractor,
            )
            if not parsed:
                continue
            norm = normalize_project_title(parsed["title"])
            if not norm or norm in seen_norm_titles:
                continue
            seen_norm_titles.add(norm)
            extracted.append(parsed)

        return extracted

    def _match_header_line(self, stripped_line: str) -> Optional[re.Match]:
        """Match section header line, tolerating PDF single-letter kerning gaps like 'W ORK EXPERIENCE'."""
        m = self._header_line_regex.match(stripped_line)
        if m:
            return m
        de_kerned = re.sub(r"\b([A-Za-z])\s+([A-Za-z]{2,})\b", r"\1\2", stripped_line)
        if de_kerned != stripped_line:
            return self._header_line_regex.match(de_kerned)
        return None

    def _extract_project_sections(self, text: str) -> List[Tuple[str, str]]:
        """Return list of (default_category, section_body_text) slices."""
        lines = text.splitlines()
        sections: List[Tuple[str, str]] = []
        current_cat: Optional[str] = None
        current_lines: List[str] = []

        for idx, raw_line in enumerate(lines):
            stripped = raw_line.strip()
            match = self._match_header_line(stripped)
            if match:
                h_raw = match.group("header").strip()
                h_lower = h_raw.lower()
                after = (match.group("after") or "").strip()

                # Do not end an active project block on inline sub-labels like "Skills: ..."
                if h_lower in self._proj_header_map:
                    # Only start a project section if standalone header (or nothing/colon-only after)
                    if not after or h_raw.isupper():
                        if current_cat is not None:
                            sections.append((current_cat, "\n".join(current_lines)))
                        current_cat = self._proj_header_map[h_lower]
                        current_lines = [after] if after else []
                        continue

                elif h_lower in self._non_proj_set:
                    prev_blank = (idx == 0) or (lines[idx - 1].strip() == "")
                    is_inline_ambig = (
                        current_cat is not None
                        and after
                        and not h_raw.isupper()
                        and (not prev_blank or h_lower in AMBIGUOUS_INLINE_NON_PROJECT)
                    )
                    if not is_inline_ambig:
                        if current_cat is not None:
                            sections.append((current_cat, "\n".join(current_lines)))
                            current_cat = None
                            current_lines = []
                        continue

            if current_cat is not None:
                current_lines.append(raw_line)

        if current_cat is not None and current_lines:
            sections.append((current_cat, "\n".join(current_lines)))

        return sections

    def _split_project_blocks(self, sec_text: str) -> List[List[str]]:
        """Split a projects section into individual project line blocks."""
        lines = sec_text.splitlines()
        blocks: List[List[str]] = []
        current: List[str] = []
        saw_blank = False

        def has_body_content(blk: List[str]) -> bool:
            if len(blk) <= 1:
                return False
            return True

        def looks_like_bullet(s: str) -> bool:
            return s.startswith(("- ", "* ", "• ", "– ")) or s in ("-", "*")

        def is_project_entry_bullet(s: str) -> bool:
            """Return True when a bullet itself begins a new top-level project ('- Name (Tech): desc')."""
            if not looks_like_bullet(s):
                return False
            inner = re.sub(r"^(?:[-*•–]+)\s*", "", s).strip()
            if not inner or SUB_LABEL_REGEX.match(inner):
                return False
            if NON_PROJECT_ENTRY_REGEX.search(inner) or AWARD_OR_EVENT_LINE_REGEX.match(inner):
                return False
            if re.match(r"^(?:https?://|github\.com/|www\.)", inner, re.IGNORECASE):
                return False
            m_col = ENTRY_HEADER_COLON_REGEX.match(inner)
            if not m_col:
                return False
            head = m_col.group("head").strip()
            if not head or len(head.split()) > 16 or head.endswith("."):
                return False
            if ACTION_BULLET_START_REGEX.match(head):
                return False
            if re.match(r"^(?:https?|ftp|mailto)$", head, re.IGNORECASE):
                return False
            return True

        def looks_like_new_title(s: str) -> bool:
            if is_project_entry_bullet(s):
                return True
            if looks_like_bullet(s) or SUB_LABEL_REGEX.match(s):
                return False
            if re.match(r"^(?:https?://|github\.com/|www\.)", s, re.IGNORECASE):
                return False
            if AWARD_OR_EVENT_LINE_REGEX.match(s):
                return False
            if s and s[0].islower():
                return False
            # Numbered project header e.g. "1. School Tracking App"
            if re.match(r"^\d+[\.\)]\s+\S+", s):
                return True
            # Reject prose sentences starting with resume action/feature verbs
            if re.match(
                r"^(?:built|developed|designed|implemented|created|managed|integrated|"
                r"automated|deployed|configured|engineered|architected|maintained|"
                r"optimized|optimised|improved|reduced|increased|added|supported|"
                r"used|utilized|utilised|handles|allows|enables|provides|features|"
                r"includes|responsible|worked|won|secured|awarded|this|it|the)\b",
                s,
                re.IGNORECASE,
            ):
                return False
            # Prose lines ending with a period are descriptions unless explicitly tagged as a project
            if s.endswith(".") and not re.search(r"\b(?:personal|academic|professional|client)\s+project\b", s, re.IGNORECASE):
                return False
            words = s.split()
            return len(words) <= 14

        skip_non_project = False
        for raw in lines:
            stripped = raw.strip()
            if not stripped:
                saw_blank = True
                skip_non_project = False
                continue

            # Stop the current project block immediately on non-project entry headings (e.g. Student Ambassador)
            if NON_PROJECT_ENTRY_REGEX.search(stripped) and not re.search(r"\bproject\b", stripped, re.IGNORECASE):
                if current:
                    blocks.append(current)
                    current = []
                skip_non_project = True
                saw_blank = False
                continue

            if skip_non_project:
                if looks_like_new_title(stripped) and not NON_PROJECT_ENTRY_REGEX.search(stripped):
                    skip_non_project = False
                    current = [stripped]
                    saw_blank = False
                continue

            if not current:
                current.append(stripped)
                saw_blank = False
                continue

            is_bullet = looks_like_bullet(stripped)
            is_entry_bullet = is_project_entry_bullet(stripped)
            is_sub = bool(SUB_LABEL_REGEX.match(stripped))
            prev_line = current[-1]

            # Start a new block whenever a top-level bulleted project header appears
            if is_entry_bullet:
                blocks.append(current)
                current = [stripped]
                saw_blank = False
                continue

            # If current[0] is a top-level bulleted project entry, wrapped non-bullet lines are body/description
            if len(current) == 1 and is_project_entry_bullet(current[0]) and not is_bullet:
                current.append(stripped)
                saw_blank = False
                continue

            # Continuation of wrapped detail bullet line (only when prev_line is a detail bullet, not header)
            if (
                not saw_blank
                and looks_like_bullet(prev_line)
                and not is_project_entry_bullet(prev_line)
                and not is_bullet
                and not is_sub
                and stripped
                and (stripped[0].islower() or (not prev_line.endswith(".") and len(stripped.split()) > 12))
            ):
                current[-1] = prev_line + " " + stripped
                continue

            if saw_blank:
                # Blank line after title-only line before bullets/body belongs to same project
                if not has_body_content(current) and (
                    is_bullet or is_sub or re.match(r"^(?:https?://|github\.com/)", stripped, re.IGNORECASE)
                    or stripped[0].islower() or stripped.endswith(".")
                ):
                    current.append(stripped)
                elif looks_like_new_title(stripped) or len(current) >= 2:
                    if len(current) == 1 and not re.search(r"[-–—|]|personal|academic|project", stripped, re.IGNORECASE) and stripped.endswith("."):
                        current.append(stripped)
                    else:
                        blocks.append(current)
                        current = [stripped]
                else:
                    current.append(stripped)
                saw_blank = False
                continue

            # No blank line between projects: split after bullet/sublabel/URL OR explicit numbered project
            is_numbered = bool(re.match(r"^\d+[\.\)]\s+\S+", stripped))
            prev_was_detail = (
                looks_like_bullet(prev_line)
                or bool(SUB_LABEL_REGEX.match(prev_line))
                or bool(URL_EXTRACT_REGEX.search(prev_line))
            )
            if (is_numbered or prev_was_detail) and looks_like_new_title(stripped):
                blocks.append(current)
                current = [stripped]
            else:
                current.append(stripped)

        if current:
            blocks.append(current)

        return blocks

    def _is_explicit_headerless_project_candidate(self, stripped: str, following_lines: List[str]) -> bool:
        """
        Strict check for standalone/mixed-section project titles outside a 'Projects' heading.
        Prevents employment history, internships, certifications, or student ambassador roles from matching.
        """
        if not stripped or len(stripped.split()) > 14 or stripped[0].islower():
            return False
        if stripped.startswith(("- ", "* ", "• ", "– ")) or SUB_LABEL_REGEX.match(stripped):
            return False
        if re.match(r"^(?:https?://|github\.com/|www\.)", stripped, re.IGNORECASE):
            return False
        if NON_PROJECT_ENTRY_REGEX.search(stripped):
            return False

        has_explicit_proj_tag = bool(
            re.search(r"\b(?:personal|academic|course|capstone|side|independent)\s+project\b", stripped, re.IGNORECASE)
        )
        if EMPLOYMENT_ENTITY_OR_ROLE_REGEX.search(stripped) and not has_explicit_proj_tag:
            return False
        if (DATE_TAG_REGEX.search(stripped) or TRAILING_DATE_REGEX.search(stripped)) and not has_explicit_proj_tag:
            return False

        # Reject if next line is an employment date range (e.g. "Jan 2022 - Dec 2023")
        for nxt in following_lines[:1]:
            ns = nxt.strip()
            if ns and (TRAILING_DATE_REGEX.search(ns) or re.match(r"^(?:19|20)\d{2}\s*[-–—]\s*(?:(?:19|20)\d{2}|present|current)$", ns, re.IGNORECASE)):
                if not has_explicit_proj_tag:
                    return False

        if has_explicit_proj_tag:
            return True

        if BUILDER_ROLE_PREFIX_REGEX.match(stripped):
            if PROJECT_PRODUCT_CUE_REGEX.search(stripped):
                return True
            body_preview = " ".join(x.strip() for x in following_lines[:2] if x.strip())
            if re.search(
                r"\b(?:developed|built|created|designed)\s+(?:a|an|the)\s+(?:[\w\-.]+\s+){0,4}"
                r"(?:app|application|platform|portal|website|web\s+app|system|tool|dashboard|tracker|project)\b",
                body_preview,
                re.IGNORECASE,
            ):
                return True

        return False

    def _extract_headerless_project_blocks(self, text: str) -> List[List[str]]:
        """Scan unsectioned/Work-Experience lines for explicitly marked project blocks."""
        lines = text.splitlines()
        blocks: List[List[str]] = []
        current: List[str] = []
        in_project_section = False
        in_blocked_section = False

        for idx, raw_line in enumerate(lines):
            stripped = raw_line.strip()
            match = self._match_header_line(stripped)
            if match:
                h_lower = match.group("header").strip().lower()
                after = (match.group("after") or "").strip()
                if h_lower in self._proj_header_map and (not after or match.group("header").strip().isupper()):
                    if current:
                        blocks.append(current)
                        current = []
                    in_project_section = True
                    in_blocked_section = False
                    continue
                if h_lower in self._non_proj_set:
                    prev_blank = (idx == 0) or (lines[idx - 1].strip() == "")
                    is_inline_ambig = (
                        bool(after)
                        and not match.group("header").strip().isupper()
                        and (not prev_blank or h_lower in AMBIGUOUS_INLINE_NON_PROJECT)
                    )
                    if not is_inline_ambig:
                        if current:
                            blocks.append(current)
                            current = []
                        in_project_section = False
                        in_blocked_section = h_lower not in WORK_EXPERIENCE_ALLOW_STAGE2
                        continue

            if in_project_section or in_blocked_section:
                continue

            if not stripped:
                if current and len(current) >= 2:
                    blocks.append(current)
                    current = []
                continue

            if self._is_explicit_headerless_project_candidate(stripped, lines[idx + 1 : idx + 3]):
                if current:
                    blocks.append(current)
                current = [stripped]
                continue

            if current:
                # Non-project entry headings or employment date spans terminate the block immediately
                if NON_PROJECT_ENTRY_REGEX.search(stripped) and not re.search(r"\bproject\b", stripped, re.IGNORECASE):
                    blocks.append(current)
                    current = []
                    continue
                if TRAILING_DATE_REGEX.search(stripped) or re.match(
                    r"^(?:19|20)\d{2}\s*[-–—]\s*(?:(?:19|20)\d{2}|present|current)$",
                    stripped,
                    re.IGNORECASE,
                ):
                    blocks.append(current)
                    current = []
                    continue
                current.append(stripped)

        if current:
            blocks.append(current)

        return blocks

    def _parse_project_block(
        self,
        block_lines: List[str],
        default_category: str,
        skill_extractor=None,
    ) -> Optional[Dict]:
        """Parse a single project's lines into structured metadata."""
        if not block_lines:
            return None

        full_text = "\n".join(block_lines)

        # Reject obvious non-project items (e.g. Student Ambassador or degree headers)
        if NON_PROJECT_ENTRY_REGEX.search(block_lines[0]) and not re.search(r"\bproject\b", block_lines[0], re.IGNORECASE):
            return None

        # 1. Extract URLs across the whole project block
        github_url, live_url = self._extract_urls(full_text)
        project_url = live_url or github_url

        # 2. Extract category
        category = self._detect_category(block_lines[0], full_text, default_category)

        # 3. Split optional inline description after header colon ("Project (Tech): description...")
        raw_title_line = block_lines[0]
        inline_desc = ""
        header_candidate = re.sub(r"^(?:[-*•–]\s+|\d+[\.\)]\s+)", "", raw_title_line).strip()
        if (
            not SUB_LABEL_REGEX.match(header_candidate)
            and not re.match(r"^project(?:\s+\d+)?\s*:", header_candidate, re.IGNORECASE)
        ):
            m_col = ENTRY_HEADER_COLON_REGEX.match(header_candidate)
            if m_col:
                head_part = m_col.group("head").strip()
                tail_part = (m_col.group("tail") or "").strip()
                if (
                    head_part
                    and not re.match(r"^(?:https?|ftp|mailto)$", head_part, re.IGNORECASE)
                    and len(head_part.split()) <= 16
                    and not head_part.endswith(".")
                ):
                    raw_title_line = head_part
                    inline_desc = tail_part

        title = self._clean_title(raw_title_line)
        if not title or len(title) < 2:
            return None

        # Reject non-project headings, award lines, pure date spans, or single-token city labels
        norm_title = normalize_project_title(title)
        if (
            norm_title in self._non_proj_set
            or AWARD_OR_EVENT_LINE_REGEX.match(title)
            or DATE_TAG_REGEX.fullmatch(f"({title})")
        ):
            return None
        if len(title.split()) == 1 and re.search(
            r"^\s*(?:won|secured|awarded)\b", "\n".join(block_lines[1:]), re.IGNORECASE
        ):
            return None

        # 4. Clean text for skill extraction (strip URLs and labeled link prefixes like "GitHub: https://...")
        skills_text = self._strip_url_segments(full_text)
        skills_used: List[str] = []
        if skill_extractor is not None and skills_text:
            skills_used = skill_extractor.extract_skills(skills_text)

        body_for_desc = ([inline_desc] if inline_desc else []) + block_lines[1:]
        description = self._extract_description(body_for_desc)

        has_explicit_tag = bool(
            re.search(r"\b(?:personal|academic|professional|client)\s+project\b", block_lines[0], re.IGNORECASE)
        )
        if not description and not skills_used and not project_url and not has_explicit_tag:
            return None

        # Guard against award/hackathon prose slipping through without genuine project evidence
        if re.match(r"^(?:won|secured|awarded|achieved)\b", description, re.IGNORECASE) and not skills_used and not has_explicit_tag:
            return None

        norm_id = hashlib.sha256(normalize_project_title(title).encode("utf-8")).hexdigest()[:12]

        return {
            "id": norm_id,
            "title": title,
            "description": description,
            "skills_used": skills_used,
            "github_url": github_url,
            "live_url": live_url,
            "project_url": project_url,
            "category": category,
            "status": "pending",
        }

    def _extract_urls(self, text: str) -> Tuple[Optional[str], Optional[str]]:
        """Extract first repository URL (GitHub/GitLab/Bitbucket repo, never a profile link) and live URL."""
        github_url: Optional[str] = None
        live_url: Optional[str] = None

        for m in URL_EXTRACT_REGEX.finditer(text):
            raw_url = m.group(1).rstrip(".,;:)")
            if not raw_url.lower().startswith(("http://", "https://")):
                raw_url = "https://" + raw_url

            parsed = urlparse(raw_url)
            host = (parsed.netloc or "").lower()
            path_segments = [seg for seg in (parsed.path or "").split("/") if seg]

            if host in (
                "github.com", "www.github.com",
                "gitlab.com", "www.gitlab.com",
                "bitbucket.org", "www.bitbucket.org",
            ):
                # Require owner/repo (2+ path segments); ignore general profile URLs like github.com/username
                if len(path_segments) < 2:
                    continue
                if github_url is None:
                    github_url = raw_url
            else:
                if live_url is None:
                    live_url = raw_url

        return github_url, live_url

    def _detect_category(self, title_line: str, full_text: str, default_category: str) -> str:
        """Classify project as Personal, Academic, or Professional without misclassifying app names."""
        scope = title_line + "\n" + full_text
        if re.search(
            r"\b(?:academic\s+project|course\s+project|coursework|capstone(?:\s+project)?|"
            r"thesis|dissertation|university\s+project|college\s+project|school\s+project|"
            r"semester\s+project|final\s+year\s+project|class\s+project)\b"
            r"|\(\s*academic\s*\)",
            scope,
            re.IGNORECASE,
        ):
            return "Academic"
        if re.search(
            r"\b(?:professional\s+project|client\s+project|company\s+project|"
            r"commercial\s+project|enterprise\s+project|production\s+project|"
            r"work\s+project|freelance\s+project|internship\s+project)\b"
            r"|\(\s*professional\s*\)",
            scope,
            re.IGNORECASE,
        ):
            return "Professional"
        if re.search(
            r"\b(?:personal\s+project|side\s+project|self[- ]?initiated|hobby\s+project|"
            r"independent\s+project)\b|\(\s*personal\s*\)",
            scope,
            re.IGNORECASE,
        ):
            return "Personal"
        return default_category if default_category in ("Personal", "Academic", "Professional") else "Personal"

    def _clean_title(self, raw_title: str) -> str:
        """Strip numbering, URLs, date ranges, and category markers from a project title line."""
        t = raw_title.strip()
        # Strip leading bullet or numbering ("1. ", "1) ", "- ")
        t = re.sub(r"^(?:[-*•–]\s+|\d+[\.\)]\s+)", "", t).strip()
        # Strip leading "Project:" / "Project 1:" and optional builder prefix like "Developer -"
        t = re.sub(r"^project(?:\s+\d+)?\s*:\s*", "", t, flags=re.IGNORECASE).strip()
        t = BUILDER_ROLE_PREFIX_REGEX.sub("", t).strip()
        # Remove URLs from title line
        t = URL_EXTRACT_REGEX.sub("", t)
        # Remove trailing link keywords left behind like "GitHub Live" or "(GitHub)"
        t = re.sub(r"\(\s*(?:github|live|demo|repo|repository|link)\s*\)", "", t, flags=re.IGNORECASE)
        t = re.sub(r"(?:[-–—|:]\s*)?\b(?:github|live\s*demo|live\s*link|live|demo|repo)\s*:?\s*$", "", t, flags=re.IGNORECASE)
        # Remove date tags and trailing date spans
        t = DATE_TAG_REGEX.sub("", t)
        t = TRAILING_DATE_REGEX.sub("", t)
        # Remove category markers such as "— Personal Project", "(Personal Project)", "- Academic Project"
        t = re.sub(
            r"\s*\(\s*(?:personal|academic|course|capstone|professional|client|work|side)"
            r"(?:\s+project)?\s*\)\s*",
            " ",
            t,
            flags=re.IGNORECASE,
        )
        t = re.sub(
            r"\s*(?:[-–—|:]\s*)?(?:personal|academic|course|capstone|professional|client|work|side)"
            r"\s+project\s*$",
            "",
            t,
            flags=re.IGNORECASE,
        )
        # Remove inline Tech Stack suffix if placed after a pipe or "Tech Stack:" on title line
        t = re.sub(r"\s+(?:tech\s*stack|technologies|built\s+with)\s*:.*$", "", t, flags=re.IGNORECASE)
        # Strip concise single-language parenthetical tags like "(Go)", "(Python)", "(TypeScript)", "(JavaScript)"
        t = TRAILING_LANG_TAG_REGEX.sub("", t).strip()
        # Clean stray separators at start/end
        t = re.sub(r"[\s\-–—|:]+$", "", t)
        t = re.sub(r"^[\s\-–—|:]+", "", t)
        t = re.sub(r"\s{2,}", " ", t).strip()
        if t.isupper() and len(t.split()) >= 2:
            t = self._smart_title_case(t)
        return t

    def _smart_title_case(self, text: str) -> str:
        """Convert ALL-CAPS headings cleanly without altering punctuation/acronyms."""
        keep_upper = {"API", "AI", "ML", "UI", "UX", "CLI", "SQL", "CMS", "CRM", "LMS", "ERP", "SAAS", "IOT", "PDF"}
        minor_words = {"and", "or", "of", "for", "with", "in", "to", "a", "an", "the", "on", "at"}

        def fix_word(match: re.Match) -> str:
            word = match.group(0)
            up = word.upper()
            if up in keep_upper:
                return "SaaS" if up == "SAAS" else ("IoT" if up == "IOT" else up)
            low = word.lower()
            if match.start() > 0 and low in minor_words:
                return low
            return low.capitalize()

        return re.sub(r"[A-Za-z0-9]+", fix_word, text)

    def _sentence_case_all_caps(self, desc: str) -> str:
        """Convert purely uppercase resume descriptions into readable sentence case preserving tech names."""
        lowered = desc.lower()
        # Capitalize start of text and start of each sentence
        sentence_cased = re.sub(
            r"(?:^|(?<=[.!?]\s))([a-z])",
            lambda m: m.group(1).upper(),
            lowered,
        )
        for token, canonical in TECH_TOKEN_CASE_MAP.items():
            sentence_cased = re.sub(
                rf"(?<![A-Za-z0-9]){re.escape(token)}(?![A-Za-z0-9])",
                canonical,
                sentence_cased,
                flags=re.IGNORECASE,
            )
        return sentence_cased

    def _strip_url_segments(self, text: str) -> str:
        """Remove URLs and labeled link clauses (e.g., 'GitHub: https://... | Live: https://...') from text."""
        cleaned_lines: List[str] = []
        for raw_line in text.splitlines():
            line = URL_LABELED_SEGMENT_REGEX.sub("", raw_line)
            line = URL_EXTRACT_REGEX.sub("", line)
            # Clean empty parentheses and trailing orphaned link labels/separators
            line = re.sub(r"\(\s*[,|/\-–—:;]*\s*\)", "", line)
            line = re.sub(r"^\s*[-*•–]+\s*", lambda m: m.group(0), line)
            stripped_check = re.sub(r"^[-*•–\s]+", "", line).strip(" -|:,;/")
            if stripped_check and URL_LABEL_ONLY_REGEX.match(stripped_check):
                rest = TRAILING_EMPTY_LINK_LABEL_REGEX.sub("", URL_LABEL_ONLY_REGEX.match(stripped_check).group(1)).strip(" -|:,;/")
                if not rest:
                    continue
            if stripped_check:
                cleaned_lines.append(line)
        return "\n".join(cleaned_lines)

    def _extract_description(self, body_lines: List[str]) -> str:
        """Assemble concise project description excluding pure URL/tech-tag-only lines."""
        parts: List[str] = []
        for raw in body_lines:
            line = raw.strip()
            if not line:
                continue
            # Strip leading bullet marker
            line = re.sub(r"^(?:[-*•–]+)\s*", "", line).strip()
            if not line:
                continue

            # Skip pure "Technologies: ..." / "Tech Stack: ..." label lines
            if TECH_LABEL_REGEX.match(line):
                continue

            # Strip labeled URL segments ("GitHub: https://... | Live: https://...") and bare URLs
            had_url = bool(URL_LABELED_SEGMENT_REGEX.search(line) or URL_EXTRACT_REGEX.search(line))
            line = URL_LABELED_SEGMENT_REGEX.sub("", line)
            line = URL_EXTRACT_REGEX.sub("", line)
            line = re.sub(r"\(\s*[,|/\-–—:;]*\s*\)", "", line)
            line = line.strip(" -|:,;/" if had_url else " -|:;/")
            if not line:
                continue

            # Skip any leftover pure link-label line (e.g. "GitHub:" or "Live Demo:")
            if URL_LABEL_ONLY_REGEX.match(line):
                rem = URL_LABEL_ONLY_REGEX.match(line).group(1)
                rem = TRAILING_EMPTY_LINK_LABEL_REGEX.sub("", rem).strip(" -|:,;/")
                if not rem:
                    continue

            # Strip optional "Description:" prefix
            line = re.sub(r"^(?:description|overview|summary|details)\s*:\s*", "", line, flags=re.IGNORECASE).strip()
            line = re.sub(r"\s{2,}", " ", line).strip(" -|:,;/" if had_url else " -|:;/")
            # Re-append trailing period if stripped only whitespace, preserve punctuation in prose
            if line:
                parts.append(line)

        desc = " ".join(parts).strip()
        if desc and desc.isupper():
            desc = self._sentence_case_all_caps(desc)
        if len(desc) > 500:
            desc = desc[:497].rsplit(" ", 1)[0] + "..."
        return desc
