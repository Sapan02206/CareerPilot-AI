"""
Experience Extractor Module
Extracts years of experience for skills from resume text

VERSION: 1.1.0 (Hybrid - Narrative + Structured)
STATUS: Production-ready with known limitations

KNOWN LIMITATIONS (to be addressed in future versions):
1. First Match Wins: Does not prioritize based on context
2. Requirements vs Experience: Cannot distinguish job requirements from actual experience
3. Multiple Mentions: Picks first match rather than strongest/most recent
4. Structured Data: Does not parse experience from structured date fields
   (e.g., start_date/end_date columns). Only extracts from narrative text.

USAGE NOTE:
This extractor works with narrative resume text containing explicit
experience statements like:
- "5 years of Python experience"
- "React developer with 3 years"
- "JavaScript: 2019-2023"

For resumes with structured data (separate date fields), consider:
- Calculating job duration from start_date/end_date fields
- Mapping job duration to skills used in that job
- Using a hybrid approach (text + structured data) - Phase 2

FUTURE ENHANCEMENTS (Phase 2+):
- Context-aware prioritization (distinguish "Requirements:" from "I have")
- Semantic understanding ("started 10 years ago" vs "professional experience")
- Multiple mention ranking (prioritize strongest evidence)
- Confidence-based selection (pick highest confidence match)
- Structured data parsing (start_date/end_date fields)
- Job duration to skill experience mapping
- Hybrid text + structured data extraction

DESIGN NOTES:
- Modular pattern system allows easy addition of new patterns
- Extraction logic separated from pattern matching for future ML integration
- Returns structured data with confidence scores for downstream filtering
"""

import re
from typing import Dict, List, Optional, Tuple
from datetime import datetime

WORD_NUMBERS = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
    'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10
}

MONTH_MAP = {
    'jan': 1, 'january': 1,
    'feb': 2, 'february': 2,
    'mar': 3, 'march': 3,
    'apr': 4, 'april': 4,
    'may': 5,
    'jun': 6, 'june': 6,
    'jul': 7, 'july': 7,
    'aug': 8, 'august': 8,
    'sep': 9, 'sept': 9, 'september': 9,
    'oct': 10, 'october': 10,
    'nov': 11, 'november': 11,
    'dec': 12, 'december': 12
}

ONGOING_WORDS = {'present', 'current', 'now', 'till date', 'to date', 'ongoing'}

EXPERIENCE_SECTION_HEADERS = [
    'work experience & internships', 'work experience and internships',
    'experience & internships', 'experience and internships',
    'work experience', 'professional experience', 'employment history',
    'employment', 'work history', 'internship experience', 'internships',
    'relevant experience', 'practical experience', 'industry experience',
    'career history', 'other experience', 'additional experience',
    'experience', 'internship'
]

STRICT_NON_EXP_SECTION_HEADERS = [
    'education & certifications', 'education and certifications', 'education certifications',
    'education', 'academic background', 'academic qualifications',
    'certifications & awards', 'certifications and awards', 'certifications awards',
    'licenses & certifications', 'licenses and certifications', 'certifications', 'certificates',
    'hackathons & competitions', 'hackathons and competitions', 'hackathons competitions',
    'hackathons', 'hackathon', 'competitions',
    'extracurricular activities', 'extracurriculars', 'extra-curricular activities', 'extra-curricular',
    'student activities', 'campus activities', 'co-curricular activities', 'cocurricular activities',
    'positions of responsibility', 'leadership & activities', 'leadership and activities',
    'leadership experience', 'leadership', 'activities',
    'volunteer experience', 'volunteering',
    'publications', 'references', 'interests',
    'projects & hackathons', 'projects and hackathons',
    'academic & personal projects', 'academic and personal projects',
    'academic projects', 'personal projects',
    'career objective', 'professional summary', 'about me', 'objective'
]

AMBIGUOUS_NON_EXP_HEADERS = [
    'technical skills', 'core competencies', 'core skills', 'key skills', 'skills',
    'key projects', 'technical projects', 'projects',
    'key achievements', 'achievements', 'awards', 'honors',
    'languages', 'summary', 'profile'
]

SUMMARY_SECTION_HEADERS = {'summary', 'professional summary', 'profile', 'about me', 'objective', 'career objective'}

NON_EXP_SECTION_HEADERS = STRICT_NON_EXP_SECTION_HEADERS + AMBIGUOUS_NON_EXP_HEADERS

NON_EMP_ROLE_PATTERN = re.compile(
    r'\b(?:student\s+ambassador|campus\s+ambassador|brand\s+ambassador|'
    r'hackathon(?:\s+(?:participant|winner|finalist|team|project))?|'
    r'(?:student|developer\s+student|college|university)\s+club\s+(?:president|lead|member|secretary|coordinator)|'
    r'club\s+(?:president|lead|member|secretary|coordinator)|'
    r'(?:peer|student|volunteer|program|club|technical|project)?\s*mentor(?:ing)?|mentee|'
    r'extracurricular)\b',
    re.IGNORECASE
)
NON_EMP_CONTEXT_PATTERN = re.compile(
    r'\b(?:personal\s+project|academic\s+project|side\s+project|school\s+project|'
    r'college\s+project|university\s+project|capstone(?:\s+project)?|mini\s+project|'
    r'thesis|dissertation|coursework|homework|assignment|hackathon|competition|'
    r'bootcamp|tutorial|degree|bachelor|master|phd|ph\.d|b\.?tech|m\.?tech|b\.?sc|m\.?sc|'
    r'university|college|gpa|cgpa|certified|certification|certificate|udemy|coursera)\b'
    r'|\bproject\s*:',
    re.IGNORECASE
)
EMP_TITLE_PATTERN = re.compile(
    r'\b(?:intern|internship|software\s+engineer|software\s+developer|'
    r'web\s+developer|backend\s+developer|frontend\s+developer|full[- ]?stack\s+developer|'
    r'data\s+scientist|data\s+engineer|devops\s+engineer|qa\s+engineer|cloud\s+engineer|'
    r'ml\s+engineer|systems?\s+engineer|engineer|developer|architect|analyst|'
    r'programmer|consultant|specialist|sde|swe|tech\s+lead|team\s+lead|'
    r'engineering\s+manager|product\s+manager|administrator)\b',
    re.IGNORECASE
)
INDEPENDENT_EMP_ROLE_PATTERN = re.compile(
    r'\b(?:paid\s+(?:intern|internship|engineer|developer|role|position|job)|'
    r'software\s+engineering\s+intern|engineering\s+intern|full[- ]?time|part[- ]?time|salaried)\b',
    re.IGNORECASE
)
COMPANY_CUE_PATTERN = re.compile(
    r'(?:,|\||\bat\b|\b(?:corp|inc|llc|ltd|co\.|labs|technologies|systems|solutions|studios|pvt|group|global)\b)',
    re.IGNORECASE
)
CLAUSE_STOPWORDS = {
    'i', 'we', 'you', 'they', 'he', 'she', 'it', 'my', 'our', 'your', 'their',
    'was', 'were', 'is', 'are', 'be', 'been', 'have', 'has', 'had', 'do', 'did', 'done',
    'also', 'too', 'still', 'later', 'then', 'while', 'when', 'where', 'which', 'that',
    'who', 'because', 'since', 'although', 'however', 'but', 'yet', 'so', 'not', 'no',
    'never', 'only', 'even', 'familiar', 'proficient', 'skilled', 'knowledge',
    'understanding', 'experience', 'experienced', 'years', 'year', 'yrs', 'yr',
    'months', 'month', 'worked', 'working', 'used', 'using', 'built', 'building',
    'developed', 'developing', 'created', 'creating', 'managed', 'managing',
    'designed', 'designing', 'implemented', 'implementing', 'learned', 'learning',
    'knowing', 'know', 'wrote', 'writing', 'with', 'in', 'for', 'of', 'on', 'at',
    'by', 'from', 'to', 'as', 'into', 'about', 'over', 'other', 'various', 'several',
    'many', 'some', 'all', 'including', 'like', 'such', 'projects', 'project',
    'apps', 'app', 'systems', 'system', 'tools', 'tool', 'personal', 'academic'
}
EXP_ADJECTIVE_MODIFIER = (
    r'(?:(?:professional|hands-on|practical|working|relevant|industry|commercial|'
    r'production|real-world|extensive|solid|strong|proven)\s+){0,2}'
)
PRE_SKILL_LIST_REGEX = (
    r'(?P<pre>(?:(?:[a-z0-9\+\#\.\-]+\s+){0,2}[a-z0-9\+\#\.\-]+'
    r'\s*(?:,\s*(?:and\s+|&\s+)?|\s+and\s+|\s*&\s*)){1,4})'
)
POST_SKILL_LIST_REGEX = (
    r'(?P<post>(?:\s*(?:,\s*(?:and\s+|&\s+)?|\s+and\s+|\s*&\s*)'
    r'(?:[a-z0-9\+\#\.\-]+\s+){0,2}[a-z0-9\+\#\.\-]+){1,4})'
)

MONTH_NAMES = r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
YEAR = r'(?:19\d{2}|20\d{2})'
ONGOING_PATTERN = r'(?:present|current|now|till\s+date|to\s+date|ongoing)'
SEPARATORS = r'(?:\s*(?:-|–|—|to)\s*)'

_p1 = rf'\b({MONTH_NAMES}\.?,?\s+{YEAR}){SEPARATORS}({MONTH_NAMES}\.?,?\s+{YEAR}|{ONGOING_PATTERN})\b'
_p2 = rf'\b(\d{{1,2}}[\/\-]{YEAR}){SEPARATORS}(\d{{1,2}}[\/\-]{YEAR}|{ONGOING_PATTERN})\b'
_p3 = rf'\b({YEAR}[\/\-]\d{{1,2}}){SEPARATORS}({YEAR}[\/\-]\d{{1,2}}|{ONGOING_PATTERN})\b'
_p4 = rf'\b({YEAR}){SEPARATORS}({YEAR}|{ONGOING_PATTERN})\b'

DATE_RANGE_REGEX = re.compile(
    rf'(?P<m_yr>{_p1})|(?P<slash_m>{_p2})|(?P<slash_y>{_p3})|(?P<yr_only>{_p4})',
    re.IGNORECASE
)

_ALL_HEADERS = [(h, 'exp') for h in EXPERIENCE_SECTION_HEADERS] + [(h, 'non_exp') for h in NON_EXP_SECTION_HEADERS]
_ALL_HEADERS.sort(key=lambda x: len(x[0]), reverse=True)
_AMBIGUOUS_HEADER_SET = {h.lower() for h in AMBIGUOUS_NON_EXP_HEADERS}

HEADER_REGEX = re.compile(
    r'(?:^|\n)[ \t]*(?P<header>' + '|'.join(re.escape(h[0]) for h in _ALL_HEADERS) +
    r')[ \t]*(?::(?=[ \t]*(?:\S|\n|$))|(?=[ \t]*[-–—=]*[ \t]*(?:\n|$)))',
    re.IGNORECASE
)


class ExperienceExtractor:
    """Extract years of experience for skills from resume text"""

    def __init__(self):
        """Initialize experience extractor with patterns"""
        self.patterns = self._build_patterns()

    def _build_patterns(self) -> List[Dict]:
        """
        Build regex patterns for experience extraction

        Returns:
            List of pattern dictionaries with regex and extraction logic
        """
        NUM_OR_WORD = r'(?P<num>\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)'
        INT_START = r'(?P<r_start>\d+|one|two|three|four|five|six|seven|eight|nine|ten)'
        INT_END = r'(?P<r_end>\d+|one|two|three|four|five|six|seven|eight|nine|ten)'
        M_NUM_OR_WORD = r'(?P<m_val>\d+|one|two|three|four|five|six|seven|eight|nine|ten)'
        MOD = EXP_ADJECTIVE_MODIFIER
        PRE = f'(?:{PRE_SKILL_LIST_REGEX})?'
        POST = f'(?:{POST_SKILL_LIST_REGEX})?'

        return [
            # Pattern 1: "X-Y years [skill]" (range) - CHECK THIS FIRST
            {
                'pattern': rf'{INT_START}\s*-\s*{INT_END}\s*years?\s+(?:of\s+)?{MOD}(?:experience\s+)?(?:in\s+|with\s+)?{MOD}{PRE}{{skill}}',
                'type': 'year_range',
                'confidence': 0.9
            },
            # Pattern 2: "X years of [professional/practical] [experience in/with] [skill1 and skill2]"
            {
                'pattern': rf'{NUM_OR_WORD}\s*(?:\+)?\s*years?\s+(?:of\s+)?{MOD}(?:experience\s+)?(?:in\s+|with\s+)?{MOD}{PRE}{{skill}}',
                'type': 'explicit_years',
                'confidence': 0.95
            },
            # Pattern 3: "[skill] (X years)" or "[skill] - X years"
            {
                'pattern': rf'{PRE}{{skill}}{POST}\s*[\(\-]\s*{NUM_OR_WORD}\s*(?:\+)?\s*years?',
                'type': 'explicit_years',
                'confidence': 0.95
            },
            # Pattern 4: "[skill] developer/engineer with X+ years"
            {
                'pattern': rf'{PRE}{{skill}}\s+(?:developer|engineer|specialist)?\s*with\s+{NUM_OR_WORD}\s*\+?\s*years?',
                'type': 'explicit_years',
                'confidence': 0.95
            },
            # Pattern 5: "X+ years [skill]" or "X+ years of [skill]"
            {
                'pattern': rf'{NUM_OR_WORD}\s*\+\s*years?\s+(?:of\s+)?{MOD}{PRE}{{skill}}',
                'type': 'explicit_years_plus',
                'confidence': 0.9
            },
            # Pattern 6: "[skill]: YYYY-YYYY" or "[skill] (YYYY-YYYY)" or "[skill] YYYY-YYYY"
            {
                'pattern': r'{skill}\s*[\:\(]?\s*(?P<y_start>\d{4})\s*[\-–—]\s*(?P<y_end>\d{4}|present|current|now|till\s+date|ongoing)',
                'type': 'date_range',
                'confidence': 0.85
            },
            # Pattern 6b: "[skill] Developer/Engineer: YYYY-YYYY"
            {
                'pattern': r'{skill}\s+(?:developer|engineer|specialist|analyst)?\s*[\:\(]\s*(?P<y_start>\d{4})\s*[\-–—]\s*(?P<y_end>\d{4}|present|current|now|till\s+date|ongoing)',
                'type': 'date_range',
                'confidence': 0.85
            },
            # Pattern 7: "X months of [skill]" or "worked with [skill] for X months"
            {
                'pattern': rf'(?:worked\s+with\s+)?{PRE}{{skill}}{POST}\s+for\s+{M_NUM_OR_WORD}\s*months?',
                'type': 'months',
                'confidence': 0.9
            },
            # Pattern 8: "X months of [skill]"
            {
                'pattern': rf'{M_NUM_OR_WORD}\s*months?\s+(?:of\s+)?{MOD}(?:experience\s+)?(?:in\s+|with\s+)?{MOD}{PRE}{{skill}}',
                'type': 'months',
                'confidence': 0.9
            },
            # Pattern 8b: "[skill] over X months" or "using [skill] over X months"
            {
                'pattern': rf'(?:using\s+)?{PRE}{{skill}}{POST}\s+over\s+{M_NUM_OR_WORD}\s*months?',
                'type': 'months',
                'confidence': 0.85
            },
            # Pattern 8c: "X yrs" abbreviated format
            {
                'pattern': rf'{NUM_OR_WORD}\s*yrs?\s+(?:of\s+)?{MOD}(?:experience\s+)?(?:in\s+|with\s+)?{MOD}{PRE}{{skill}}',
                'type': 'explicit_years',
                'confidence': 0.9
            },
            # Pattern 8d: "[skill]: X yrs" abbreviated with colon
            {
                'pattern': rf'{{skill}}\s*[\:\-]\s*{NUM_OR_WORD}\s*yrs?',
                'type': 'explicit_years',
                'confidence': 0.9
            },
            # Pattern 9: "[skill] for X years"
            {
                'pattern': rf'{PRE}{{skill}}{POST}\s+for\s+{NUM_OR_WORD}\s*(?:\+)?\s*years?',
                'type': 'explicit_years',
                'confidence': 0.95
            },
            # Pattern 10: "Senior/Expert [skill]" (implies 5+ years)
            {
                'pattern': r'(?:senior|expert|lead)\s+{skill}',
                'type': 'seniority_implied',
                'confidence': 0.6
            },
        ]

    def _parse_num_or_word(self, val_str: str) -> float:
        """Parse numeric string or written number word into float."""
        clean = val_str.lower().strip()
        if clean in WORD_NUMBERS:
            return float(WORD_NUMBERS[clean])
        return float(clean)

    def _skill_regex_fragment(self, skill_lower: str) -> str:
        """Build a word/symbol-boundary regex fragment for a skill term."""
        if skill_lower in ('rest api', 'rest apis', 'restful api', 'restful apis'):
            return r'\b(?:rest\s+apis?|restful\s+apis?|web\s+apis?)\b'
        start_b = r'\b' if (skill_lower[0].isalnum() or skill_lower[0] == '_') else r'(?<!\w)'
        end_b = r'\b' if (skill_lower[-1].isalnum() or skill_lower[-1] == '_') else r'(?!\w)'
        return start_b + re.escape(skill_lower) + end_b

    def _is_valid_skill_list(self, raw: str) -> bool:
        """Validate that captured conjunction bridge text represents only skill names."""
        if not raw or any(ch in raw for ch in ('.', ';', '!', '?', '\n')):
            return False
        parts = re.split(r'\s*(?:,\s*(?:and\s+|&\s+)?|\band\b|&)\s*', raw.strip(), flags=re.IGNORECASE)
        parts = [p.strip() for p in parts if p.strip()]
        if not parts or len(parts) > 5:
            return False
        for part in parts:
            words = part.split()
            if not words or len(words) > 3:
                return False
            for w in words:
                clean_w = w.strip('.,:;()').lower()
                if clean_w in CLAUSE_STOPWORDS:
                    return False
        return True

    def _get_enclosing_entry(self, text: str, start: int, end: int) -> str:
        """Return the enclosing blank-line-delimited paragraph/entry containing [start, end]."""
        blocks = list(re.finditer(r'(?:^|\n\s*\n)(?P<body>[\s\S]*?)(?=\n\s*\n|$)', text))
        for b in blocks:
            if b.start('body') <= start and end <= b.end('body'):
                return b.group('body')
        return text

    def _is_valid_date_range_context(self, text: str, match: re.Match,
                                     require_concise: bool = False) -> bool:
        """Verify inline YYYY-YYYY date_range match is not inside project/academic prose."""
        entry = self._get_enclosing_entry(text, match.start(), match.end())
        if NON_EMP_CONTEXT_PATTERN.search(entry) or NON_EMP_ROLE_PATTERN.search(entry):
            return False

        if require_concise:
            line_start = text.rfind('\n', 0, match.start()) + 1
            line_end = text.find('\n', match.end())
            if line_end == -1:
                line_end = len(text)
            line = text[line_start:line_end].strip()
            prefix = text[line_start:match.start()].strip()
            if len(line) > 65 or len(prefix.split()) > 3:
                return False
            if re.search(r'\b(?:built|created|developed|designed|implemented|completed|studied|learned|made|wrote|project)\b', line, re.IGNORECASE):
                return False

        return True

    def extract_experience(self, text: str, skill: str,
                           reference_date: Optional[datetime] = None,
                           include_seniority: bool = True,
                           allow_date_range: bool = True,
                           require_concise_date_range: bool = False) -> Optional[Dict]:
        """
        Extract years of experience for a specific skill

        Args:
            text: Resume text (cleaned)
            skill: Skill name to search for
            reference_date: Optional reference date for dynamic duration calculations
            include_seniority: Whether to infer 5.0y from Senior/Lead/Expert wording
            allow_date_range: Whether to match inline YYYY-YYYY narrative date ranges
            require_concise_date_range: Require inline date ranges to appear as standalone concise skill-date lines

        Returns:
            Dictionary with experience data or None if not found
            {
                'skill': str,
                'years': float,
                'confidence': float,
                'context': str,
                'source': str
            }
        """
        if not text or not skill:
            return None

        text_lower = text.lower()
        skill_lower = skill.lower().strip()
        if not skill_lower:
            return None

        skill_fragment = self._skill_regex_fragment(skill_lower)

        # Try each pattern
        for pattern_dict in self.patterns:
            p_type = pattern_dict['type']
            if p_type == 'seniority_implied' and not include_seniority:
                continue
            if p_type == 'date_range' and not allow_date_range:
                continue

            # Replace {skill} placeholder with boundary-safe skill fragment
            pattern = pattern_dict['pattern'].replace('{skill}', skill_fragment)

            for match in re.finditer(pattern, text_lower, re.IGNORECASE):
                gd = match.groupdict()
                if gd.get('pre') and not self._is_valid_skill_list(gd['pre']):
                    continue
                if gd.get('post') and not self._is_valid_skill_list(gd['post']):
                    continue
                if p_type == 'date_range' and not self._is_valid_date_range_context(
                    text, match, require_concise=require_concise_date_range
                ):
                    continue

                # Extract years based on pattern type
                years = self._extract_years_from_match(
                    match,
                    p_type,
                    reference_date=reference_date
                )

                if years is not None:
                    # Get context (surrounding text)
                    context = self._get_context(text, match.start(), match.end())

                    return {
                        'skill': skill,
                        'years': years,
                        'confidence': pattern_dict['confidence'],
                        'context': context,
                        'source': p_type
                    }

        return None

    def _extract_years_from_match(self, match: re.Match, pattern_type: str, reference_date: Optional[datetime] = None) -> Optional[float]:
        """
        Extract years value from regex match based on pattern type

        Args:
            match: Regex match object
            pattern_type: Type of pattern matched
            reference_date: Optional reference date for dynamic duration calculations

        Returns:
            Years as float or None
        """
        try:
            gd = match.groupdict()
            if pattern_type == 'explicit_years' or pattern_type == 'explicit_years_plus':
                # Single number or word: "3 years", "two years"
                return self._parse_num_or_word(gd['num'])

            elif pattern_type == 'year_range':
                # Range: "2-3 years", "one-two years" → average
                start = self._parse_num_or_word(gd['r_start'])
                end = self._parse_num_or_word(gd['r_end'])
                return round((start + end) / 2, 1)

            elif pattern_type == 'date_range':
                # Date range: "2019-2023" or "2024-Present"
                start_year = int(gd['y_start'])
                end_str = gd['y_end']

                clean_end = re.sub(r'\s+', ' ', end_str.lower().strip())
                if clean_end in ONGOING_WORDS:
                    ref = reference_date or datetime.now()
                    s_coord = self._month_coord(start_year, 1)
                    e_coord = self._month_coord(ref.year, ref.month)
                    if e_coord >= s_coord:
                        return round((e_coord - s_coord + 1) / 12.0, 2)
                    return None
                else:
                    end_year = int(end_str)
                    years = end_year - start_year
                    return float(years) if years > 0 else None

            elif pattern_type == 'months':
                # Months: "18 months" → 1.5 years
                months = self._parse_num_or_word(gd['m_val'])
                return round(months / 12, 1)

            elif pattern_type == 'seniority_implied':
                # Senior/Expert implies 5+ years
                return 5.0

        except (ValueError, IndexError, KeyError):
            return None

        return None

    def _get_context(self, text: str, start: int, end: int, window: int = 50) -> str:
        """
        Get surrounding context for the match

        Args:
            text: Full text
            start: Match start position
            end: Match end position
            window: Characters to include before/after

        Returns:
            Context string
        """
        context_start = max(0, start - window)
        context_end = min(len(text), end + window)
        context = text[context_start:context_end].strip()

        # Clean up context
        context = ' '.join(context.split())

        return context

    def extract_all_experiences(self, text: str, skills: List[str], reference_date: Optional[datetime] = None) -> List[Dict]:
        """
        Extract experience for all skills in the list

        Args:
            text: Resume text
            skills: List of skill names
            reference_date: Optional reference date for dynamic duration calculations

        Returns:
            List of experience dictionaries
        """
        experiences = []

        for skill in skills:
            exp = self.extract_experience(text, skill, reference_date=reference_date)
            if exp:
                experiences.append(exp)

        return experiences

    def get_total_experience(self, experiences: List[Dict]) -> float:
        """
        Calculate total years of experience (max of all skills)

        Args:
            experiences: List of experience dictionaries

        Returns:
            Maximum years of experience
        """
        if not experiences:
            return 0.0

        return max(exp['years'] for exp in experiences)

    def get_average_experience(self, experiences: List[Dict]) -> float:
        """
        Calculate average years of experience across all skills

        Args:
            experiences: List of experience dictionaries

        Returns:
            Average years of experience
        """
        if not experiences:
            return 0.0

        total = sum(exp['years'] for exp in experiences)
        return round(total / len(experiences), 1)

    # ========================================================================
    # STRUCTURED DATA SUPPORT (v1.1.0) - Hybrid Approach
    # ========================================================================

    def _parse_date_to_month_coord(self, date_str: str) -> Optional[Tuple[int, int, bool]]:
        """
        Parse a single date string into (year, month, has_month) with strict 1..12 month validation.
        """
        if not date_str or not isinstance(date_str, str):
            return None

        cleaned = date_str.strip()
        if not cleaned:
            return None

        # Year-only: "2019"
        if cleaned.isdigit() and len(cleaned) == 4:
            year = int(cleaned)
            if 1900 <= year <= 2100:
                return (year, 1, False)
            return None

        # YYYY-MM or YYYY/MM or YYYY-MM-DD
        m_ym = re.match(r'^(\d{4})[\/\-](\d{1,2})(?:[\/\-]\d{1,2})?$', cleaned)
        if m_ym:
            year, month = int(m_ym.group(1)), int(m_ym.group(2))
            if 1900 <= year <= 2100 and 1 <= month <= 12:
                return (year, month, True)
            return None

        # MM/YYYY or MM-YYYY
        m_my = re.match(r'^(\d{1,2})[\/\-](\d{4})$', cleaned)
        if m_my:
            month, year = int(m_my.group(1)), int(m_my.group(2))
            if 1900 <= year <= 2100 and 1 <= month <= 12:
                return (year, month, True)
            return None

        # Month-name Year: "Nov 2019", "November 2019", "Nov. 2019", "Nov, 2019"
        m_name = re.match(rf'^({MONTH_NAMES})\.?,?\s+(\d{{4}})$', cleaned, re.IGNORECASE)
        if m_name:
            month = self._parse_month(m_name.group(1))
            year = int(m_name.group(2))
            if month and 1900 <= year <= 2100:
                return (year, month, True)
            return None

        # Fallback to dateutil for full date strings like "Nov 15, 2019"
        try:
            from dateutil import parser as date_parser
            dt = date_parser.parse(cleaned, fuzzy=False)
            if 1900 <= dt.year <= 2100 and 1 <= dt.month <= 12:
                return (dt.year, dt.month, True)
        except (ValueError, TypeError, OverflowError):
            return None

        return None

    def extract_experience_from_dates(self, start_date: str, end_date: str,
                                      reference_date: Optional[datetime] = None) -> Optional[float]:
        """
        Calculate years of experience from job start and end dates using discrete month coordinates.

        Uses inclusive month counts (e_coord - s_coord + 1) when month granularity is available,
        and calendar year differences ((e_y - s_y) * 12 months, None if same year) for year-only pairs.

        VERSION: 1.3.0 (Unified Discrete Month Coordinates & Dynamic Reference Date)

        Args:
            start_date: Start date string (e.g., "Nov 2019", "2019-11", "11/2019")
            end_date: End date string (e.g., "Dec 2023", "Till Date", "Present", "2023-12")
            reference_date: Optional reference date for dynamic duration calculations

        Returns:
            Years of experience as float (rounded to 2 decimal places), or None if parsing fails

        Examples:
            >>> extractor = ExperienceExtractor()
            >>> extractor.extract_experience_from_dates("June 2024", "August 2024")
            0.25  # 3 inclusive months
            >>> extractor.extract_experience_from_dates("Nov 2019", "Dec 2023")
            4.17  # 50 inclusive months
        """
        ref = reference_date or datetime.now()

        start_parsed = self._parse_date_to_month_coord(start_date)
        if not start_parsed:
            return None
        s_y, s_m, s_has_month = start_parsed
        s_coord = self._month_coord(s_y, s_m)

        if not end_date or not isinstance(end_date, str) or not end_date.strip():
            return None

        clean_end = re.sub(r'\s+', ' ', end_date.lower().strip())
        if clean_end in ONGOING_WORDS:
            e_coord = self._month_coord(ref.year, ref.month)
            months = e_coord - s_coord + 1
            return round(months / 12.0, 2) if months > 0 else None

        end_parsed = self._parse_date_to_month_coord(end_date)
        if not end_parsed:
            return None
        e_y, e_m, e_has_month = end_parsed

        if not s_has_month and not e_has_month:
            # Year-only convention: e_y > s_y yields (e_y - s_y) * 12 months; same-year returns None
            if e_y <= s_y:
                return None
            months = (e_y - s_y) * 12
            return round(months / 12.0, 2)

        e_coord = self._month_coord(e_y, e_m)
        months = e_coord - s_coord + 1
        return round(months / 12.0, 2) if months > 0 else None

    def _parse_date_flexible(self, date_str: str) -> Optional[datetime]:
        """
        Flexibly parse various date formats

        Handles formats like:
        - "Nov 2019", "November 2019"
        - "2019-11", "2019/11"
        - "11/2019", "11-2019"
        - "2019"

        Args:
            date_str: Date string to parse

        Returns:
            datetime object or None if parsing fails
        """
        parsed = self._parse_date_to_month_coord(date_str)
        if parsed:
            y, m, _ = parsed
            return datetime(y, m, 1)
        return None

    def extract_experience_from_job_history(self, jobs: List[Dict],
                                            reference_date: Optional[datetime] = None) -> Dict[str, float]:
        """
        Extract experience from structured job history without double-counting overlapping jobs.

        VERSION: 1.3.0 (Discrete Month Interval Union)

        Args:
            jobs: List of job dictionaries with 'start_date' and 'end_date' keys
            reference_date: Optional reference date for dynamic duration calculations

        Returns:
            Dictionary mapping skills to total years of experience
        """
        ref = reference_date or datetime.now()
        skill_intervals: Dict[str, List[Tuple[int, int]]] = {}

        for job in jobs:
            start_date = job.get('start_date')
            end_date = job.get('end_date')
            if not start_date or not end_date:
                continue

            start_parsed = self._parse_date_to_month_coord(start_date)
            if not start_parsed:
                continue
            s_y, s_m, s_has_month = start_parsed
            s_coord = self._month_coord(s_y, s_m)

            clean_end = re.sub(r'\s+', ' ', str(end_date).lower().strip())
            if clean_end in ONGOING_WORDS:
                e_coord = self._month_coord(ref.year, ref.month)
            else:
                end_parsed = self._parse_date_to_month_coord(str(end_date))
                if not end_parsed:
                    continue
                e_y, e_m, e_has_month = end_parsed
                if not s_has_month and not e_has_month:
                    if e_y <= s_y:
                        continue
                    e_coord = s_coord + (e_y - s_y) * 12 - 1
                else:
                    e_coord = self._month_coord(e_y, e_m)

            if e_coord < s_coord:
                continue

            interval = (s_coord, e_coord)
            for skill in job.get('skills', []):
                skill_intervals.setdefault(skill, []).append(interval)

        results: Dict[str, float] = {}
        for skill, intervals in skill_intervals.items():
            merged = self._merge_intervals(intervals)
            total_months = sum(e - s + 1 for s, e in merged)
            if total_months > 0:
                results[skill] = round(total_months / 12.0, 2)
        return results

    def extract_experience_hybrid(self, text: str, skill: str,
                                  start_date: Optional[str] = None,
                                  end_date: Optional[str] = None,
                                  reference_date: Optional[datetime] = None,
                                  include_seniority: bool = True,
                                  allow_date_range: bool = True,
                                  require_concise_date_range: bool = False) -> Optional[Dict]:
        """
        Hybrid extraction: Try narrative text first, fall back to structured dates

        This is the recommended method for maximum coverage of resume formats.

        VERSION: 1.3.0 (Hybrid Approach with Dynamic Reference Date & Seniority Control)

        Args:
            text: Resume narrative text
            skill: Skill name to search for
            start_date: Optional job start date (for structured data fallback)
            end_date: Optional job end date (for structured data fallback)
            reference_date: Optional reference date for dynamic duration calculations
            include_seniority: Whether to infer years from Senior/Lead/Expert wording
            allow_date_range: Whether to match inline YYYY-YYYY narrative date ranges
            require_concise_date_range: Require inline date ranges to be standalone concise skill-date lines

        Returns:
            Experience dictionary with years, confidence, context, source
        """
        # Try narrative extraction first (higher confidence)
        narrative_result = self.extract_experience(
            text,
            skill,
            reference_date=reference_date,
            include_seniority=include_seniority,
            allow_date_range=allow_date_range,
            require_concise_date_range=require_concise_date_range
        )

        if narrative_result:
            return narrative_result

        # Fall back to structured dates if available
        if start_date and end_date:
            years = self.extract_experience_from_dates(start_date, end_date, reference_date=reference_date)

            if years:
                return {
                    'skill': skill,
                    'years': years,
                    'confidence': 0.75,  # Lower confidence for inferred experience
                    'context': f"Job duration: {start_date} to {end_date}",
                    'source': 'structured_dates'
                }

        return None

    # ========================================================================
    # SECTION-AWARE EXPERIENCE EXTRACTION (Fix 4)
    # ========================================================================

    def _month_coord(self, year: int, month: int) -> int:
        """Map (year, month 1..12) to discrete month coordinate."""
        return year * 12 + (month - 1)

    def _parse_month(self, m_str: str) -> Optional[int]:
        """Parse month name or abbreviation to month number 1..12."""
        clean = m_str.strip().lower().rstrip('.,')
        return MONTH_MAP.get(clean)

    def _parse_single_date_range(self, match: re.Match,
                                 reference_date: Optional[datetime] = None) -> Optional[Tuple[int, int]]:
        """
        Parse a matched date range into discrete month coordinate interval [start, end].

        Conventions:
        - Month-level ranges (e.g. June 2024 - August 2024): inclusive month count
          [m_start, m_end], duration = (m_end - m_start + 1) months.
        - Year-only ranges (e.g. 2022 - 2024): calendar-year span mapped to
          (e_y - s_y) * 12 months ([Jan s_y, Dec (e_y - 1)]) when e_y > s_y.
          Same-year year-only spans (e.g. 2024 - 2024) lack month precision and return None.
        - Numeric slash/dash months are strictly validated between 1 and 12.
        """
        ref = reference_date or datetime.now()
        gd = match.groupdict()

        if gd.get('m_yr'):
            m_groups = [g for g in match.groups() if g is not None]
            start_str = m_groups[1]
            end_str = m_groups[2]

            parts = start_str.strip().split()
            s_m = self._parse_month(parts[0])
            s_y = int(parts[1])
            if not s_m:
                return None
            s_coord = self._month_coord(s_y, s_m)

            clean_end = re.sub(r'\s+', ' ', end_str.strip().lower())
            if clean_end in ONGOING_WORDS:
                e_coord = self._month_coord(ref.year, ref.month)
            else:
                e_parts = end_str.strip().split()
                e_m = self._parse_month(e_parts[0])
                e_y = int(e_parts[1])
                if not e_m:
                    return None
                e_coord = self._month_coord(e_y, e_m)

            if e_coord >= s_coord:
                return (s_coord, e_coord)

        elif gd.get('slash_m'):
            m_groups = [g for g in match.groups() if g is not None]
            start_str = m_groups[1]
            end_str = m_groups[2]

            sm_str, sy_str = re.split(r'[\/\-]', start_str)
            sm, sy = int(sm_str), int(sy_str)
            if not (1 <= sm <= 12):
                return None
            s_coord = self._month_coord(sy, sm)

            clean_end = re.sub(r'\s+', ' ', end_str.strip().lower())
            if clean_end in ONGOING_WORDS:
                e_coord = self._month_coord(ref.year, ref.month)
            else:
                em_str, ey_str = re.split(r'[\/\-]', end_str)
                em, ey = int(em_str), int(ey_str)
                if not (1 <= em <= 12):
                    return None
                e_coord = self._month_coord(ey, em)
            if e_coord >= s_coord:
                return (s_coord, e_coord)

        elif gd.get('slash_y'):
            m_groups = [g for g in match.groups() if g is not None]
            start_str = m_groups[1]
            end_str = m_groups[2]

            sy_str, sm_str = re.split(r'[\/\-]', start_str)
            sy, sm = int(sy_str), int(sm_str)
            if not (1 <= sm <= 12):
                return None
            s_coord = self._month_coord(sy, sm)

            clean_end = re.sub(r'\s+', ' ', end_str.strip().lower())
            if clean_end in ONGOING_WORDS:
                e_coord = self._month_coord(ref.year, ref.month)
            else:
                ey_str, em_str = re.split(r'[\/\-]', end_str)
                ey, em = int(ey_str), int(em_str)
                if not (1 <= em <= 12):
                    return None
                e_coord = self._month_coord(ey, em)
            if e_coord >= s_coord:
                return (s_coord, e_coord)

        elif gd.get('yr_only'):
            m_groups = [g for g in match.groups() if g is not None]
            start_str = m_groups[1]
            end_str = m_groups[2]

            s_y = int(start_str)
            clean_end = re.sub(r'\s+', ' ', end_str.strip().lower())
            if clean_end in ONGOING_WORDS:
                s_coord = self._month_coord(s_y, 1)
                e_coord = self._month_coord(ref.year, ref.month)
            else:
                e_y = int(end_str)
                if e_y > s_y:
                    s_coord = self._month_coord(s_y, 1)
                    months = (e_y - s_y) * 12
                    e_coord = s_coord + months - 1
                else:
                    # Same-year year-only (e.g. 2024 - 2024) or reversed: unquantified without months
                    return None
            if e_coord >= s_coord:
                return (s_coord, e_coord)

        return None

    def _merge_intervals(self, intervals: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """
        Merge overlapping and contiguous month coordinate intervals using disjoint interval union.
        """
        if not intervals:
            return []
        sorted_int = sorted(intervals, key=lambda x: (x[0], x[1]))
        merged = [sorted_int[0]]
        for s, e in sorted_int[1:]:
            prev_s, prev_e = merged[-1]
            if s <= prev_e + 1:
                merged[-1] = (prev_s, max(prev_e, e))
            else:
                merged.append((s, e))
        return merged

    def _skill_matches_text(self, skill: str, text: str,
                           aliases: Optional[List[str]] = None) -> bool:
        """Check if skill (or its known aliases) is explicitly mentioned in job text."""
        t_lower = text.lower()
        candidates = [skill.lower().strip()]
        if aliases:
            candidates.extend(a.lower().strip() for a in aliases if a)

        for term in candidates:
            if not term:
                continue
            if term in ('rest api', 'rest apis', 'restful api', 'restful apis'):
                pattern = r'\b(?:rest\s+apis?|restful\s+apis?|web\s+apis?)\b'
            else:
                pattern = self._skill_regex_fragment(term)
            if re.search(pattern, t_lower):
                return True
        return False

    def _is_responsibility_bullet_date(self, sec_text: str, dm: re.Match) -> bool:
        """Return True when a matched date range appears mid-sentence inside a responsibility bullet."""
        line_start = sec_text.rfind('\n', 0, dm.start()) + 1
        line_end = sec_text.find('\n', dm.start())
        if line_end == -1:
            line_end = len(sec_text)

        line_prefix = sec_text[line_start:dm.start()]
        line_stripped = sec_text[line_start:line_end].lstrip()

        if line_stripped.startswith(('-', '*', '•', '–', '+')):
            prefix_after_bullet = re.sub(r'^[\s\-*•–+]+', '', line_prefix)
            if not prefix_after_bullet:
                return False
            if dm.start() > 0 and sec_text[dm.start() - 1] == '(':
                return False
            if re.search(r'[|:,]\s*$', line_prefix):
                return False
            return True

        # Also guard against unbulleted prose like "Migrated 2020 to 2022 legacy Python services"
        if dm.groupdict().get('yr_only') and 'to' in dm.group(0).lower():
            if re.search(
                r'(?:migrated|updated|upgraded|maintained|supported|refactored|archived|historical|between|records|services|data)\s+(?:from\s+)?$',
                line_prefix,
                re.IGNORECASE
            ):
                return True

        return False

    def _extract_entry_header_lines(self, job_text: str, dm: re.Match) -> List[str]:
        """Extract non-bullet header lines up to and including the entry's date line."""
        lines = job_text.splitlines()
        header_lines = []
        date_str = dm.group(0)
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            # Allow a bulleted company/role heading at line start (e.g. '- Aerial Sensing', '- IEEE ...')
            # while stopping on actual responsibility bullets if any appear before the date.
            if stripped.startswith(('-', '*', '•', '–', '+')) and date_str not in stripped:
                inner = re.sub(r'^[\-\*•–+\s]+', '', stripped)
                if header_lines or re.match(
                    r'^(?:developed|built|created|designed|implemented|worked|paired|'
                    r'mentored|guided|managed|led|integrated|architected|automated|'
                    r'deployed|configured|maintained|analyzed|analysed|improved|reduced)\b',
                    inner,
                    re.IGNORECASE,
                ):
                    break
            header_lines.append(stripped)
            if date_str in stripped:
                break
        return header_lines

    def _is_non_employment_entry(self, job_text: str, dm: re.Match) -> bool:
        """
        Check if an entry's header/title lines represent a non-employment role
        (e.g., Student Ambassador, Campus Ambassador, Hackathon participant).
        Student/Campus Ambassador takes precedence unless independent employment evidence exists.
        """
        header_lines = self._extract_entry_header_lines(job_text, dm)
        header_blob = " ".join(header_lines) if header_lines else ""
        if not header_blob:
            return False

        if NON_EMP_ROLE_PATTERN.search(header_blob):
            # Strip parenthetical/community program qualifiers so phrases like
            # "(IAMPro Internship Program)" or "for Developer Community" do not trigger
            # employment overrides on Mentor or Student Ambassador entries.
            cleaned_header = re.sub(
                r'\([^)]*\b(?:program|fellowship|cohort|initiative|club|society|chapter|community)\b[^)]*\)',
                '',
                header_blob,
                flags=re.IGNORECASE
            )
            cleaned_header = re.sub(
                r'\b(?:for|of)\s+(?:the\s+)?[\w\s\-]*?\b(?:community|club|society|chapter|program|network|developers?)\b',
                '',
                cleaned_header,
                flags=re.IGNORECASE
            )
            if INDEPENDENT_EMP_ROLE_PATTERN.search(cleaned_header):
                return False
            role_segments = re.split(r'\s*(?:&|\/|\||,)\s*', cleaned_header)
            for seg in role_segments:
                if (
                    seg
                    and EMP_TITLE_PATTERN.search(seg)
                    and not NON_EMP_ROLE_PATTERN.search(seg)
                    and not re.search(r'\b(?:community|club|society|chapter|network)\b', seg, re.IGNORECASE)
                ):
                    return False
            return True
        return False

    def _has_sufficient_headerless_employment_evidence(self, job_text: str, dm: re.Match) -> bool:
        """
        Verify whether a headerless entry has sufficient structured employment cues
        and no project/academic/non-employment markers.
        """
        if NON_EMP_CONTEXT_PATTERN.search(job_text):
            return False
        if self._is_non_employment_entry(job_text, dm):
            return False

        header_lines = self._extract_entry_header_lines(job_text, dm)
        if not header_lines or len(header_lines) > 3:
            return False

        header_blob = " ".join(header_lines)
        if len(header_blob.split()) > 16:
            return False
        if re.match(
            r'^(?:built|created|developed|designed|implemented|completed|i\s+|we\s+|my\s+|a\s+personal|an\s+academic)\b',
            header_blob,
            re.IGNORECASE
        ):
            return False
        if not EMP_TITLE_PATTERN.search(header_blob):
            return False

        has_bullets = any(l.strip().startswith(('-', '*', '•', '–', '+')) for l in job_text.splitlines())
        has_company = bool(COMPANY_CUE_PATTERN.search(header_blob)) or len(header_lines) >= 2
        return has_bullets or has_company

    def _split_jobs_in_section(self, sec_text: str) -> List[Tuple[re.Match, str]]:
        """
        Split an employment section into individual job chunks and their date matches.
        """
        raw_matches = list(DATE_RANGE_REGEX.finditer(sec_text))
        date_matches = [dm for dm in raw_matches if not self._is_responsibility_bullet_date(sec_text, dm)]
        if not date_matches:
            return []
        if len(date_matches) == 1:
            return [(date_matches[0], sec_text)]

        lines = sec_text.splitlines(keepends=True)
        line_starts = []
        curr = 0
        for l in lines:
            line_starts.append(curr)
            curr += len(l)

        def get_line_idx(char_pos: int) -> int:
            for idx, start in enumerate(line_starts):
                if start <= char_pos < start + len(lines[idx]):
                    return idx
            return len(lines) - 1

        dm_line_indices = [get_line_idx(dm.start()) for dm in date_matches]

        job_start_lines = [0]
        for i in range(1, len(date_matches)):
            prev_dm_line = dm_line_indices[i-1]
            curr_dm_line = dm_line_indices[i]

            # Scan backwards from curr_dm_line - 1 towards prev_dm_line + 1
            blank_idx = None
            for l_idx in range(curr_dm_line - 1, prev_dm_line, -1):
                if not lines[l_idx].strip():
                    blank_idx = l_idx + 1
                    break
            if blank_idx is not None:
                job_start_lines.append(blank_idx)
            else:
                def _is_resp_bullet(line_text: str, idx: int) -> bool:
                    st = line_text.strip()
                    if re.match(r'^o[ \t]+[A-Z]', st):
                        return True
                    if st.startswith(('-', '*', '•', '–', '+')):
                        # A '- Company / Org' line within 2 lines above the next job's date
                        # belongs to the next job unless it starts with a past-tense verb.
                        inner = re.sub(r'^[\-\*•–+\s]+', '', st)
                        if (
                            (curr_dm_line - idx) <= 2
                            and len(inner.split()) <= 10
                            and not re.match(
                                r'^(?:developed|built|created|designed|implemented|worked|paired|'
                                r'mentored|guided|managed|led|integrated|architected|automated|'
                                r'deployed|configured|maintained|analyzed|analysed|improved|reduced)\b',
                                inner,
                                re.IGNORECASE,
                            )
                        ):
                            return False
                        return True
                    return False

                boundary_idx = curr_dm_line
                for l_idx in range(curr_dm_line - 1, prev_dm_line, -1):
                    if _is_resp_bullet(lines[l_idx], l_idx):
                        boundary_idx = l_idx + 1
                        break
                    else:
                        boundary_idx = l_idx
                job_start_lines.append(boundary_idx)

        jobs = []
        for i in range(len(date_matches)):
            start_line = job_start_lines[i]
            end_line = job_start_lines[i+1] if i + 1 < len(job_start_lines) else len(lines)
            chunk_text = "".join(lines[start_line:end_line])
            jobs.append((date_matches[i], chunk_text))

        return jobs

    def extract_qualifying_sections(self, text: str) -> Tuple[List[str], List[str], bool]:
        """
        Segment resume text into (exp_sections, summary_sections, has_headers).

        Distinguishes top-level resume section headers from inline job sub-labels
        (such as Achievements:, Skills:, Projects: inside an employment block) and
        strictly separates non-employment sections (Education, Projects, Hackathons, etc.).
        """
        header_lookup = {h.lower(): cat for h, cat in _ALL_HEADERS}
        raw_matches = list(HEADER_REGEX.finditer(text))
        if not raw_matches:
            return [], [], False

        def is_preceded_by_blank(pos: int) -> bool:
            line_start = text.rfind('\n', 0, pos) + 1
            if text[pos:pos + 1] == '\n':
                line_start = pos + 1
            if line_start == 0:
                return True
            prev_end = line_start - 1
            prev_start = text.rfind('\n', 0, prev_end) + 1
            return text[prev_start:prev_end].strip() == ''

        # Filter out sub-labels appearing inside an active employment section
        effective_headers: List[Tuple[re.Match, str, str]] = []
        currently_in_exp = False
        exp_was_upper = False

        for m in raw_matches:
            h_raw = m.group('header').strip()
            h_name = h_raw.lower()
            cat = header_lookup.get(h_name, 'non_exp')

            if cat == 'non_exp' and currently_in_exp and h_name in _AMBIGUOUS_HEADER_SET:
                preceded_blank = is_preceded_by_blank(m.start())
                is_upper = h_raw.isupper()
                if exp_was_upper and not is_upper:
                    # Mixed-case sub-label (e.g. Achievements:, Skills:) inside an ALL-CAPS section
                    continue
                if not preceded_blank and not is_upper:
                    # Inline/attached sub-label inside a Title-Case job block
                    continue

            effective_headers.append((m, h_name, cat))
            if cat == 'exp':
                currently_in_exp = True
                exp_was_upper = h_raw.isupper()
            else:
                currently_in_exp = False
                exp_was_upper = False

        if not effective_headers:
            return [], [], False

        exp_sections: List[str] = []
        summary_sections: List[str] = []

        # Include preamble before the first header only if it does not look like a non-exp list
        first_start = effective_headers[0][0].start()
        if first_start > 0:
            preamble = text[:first_start].strip()
            if preamble:
                summary_sections.append(preamble)

        for i, (m, h_name, cat) in enumerate(effective_headers):
            sec_start = m.end()
            sec_end = effective_headers[i + 1][0].start() if i + 1 < len(effective_headers) else len(text)
            sec_slice = text[sec_start:sec_end]
            if cat == 'exp':
                exp_sections.append(sec_slice)
            elif h_name in SUMMARY_SECTION_HEADERS:
                summary_sections.append(sec_slice)

        return exp_sections, summary_sections, True

    def _aggregate_job_intervals(
        self,
        jobs: List[Tuple[re.Match, str]],
        skills: List[str],
        reference_date: Optional[datetime],
        skill_variations: Optional[Dict[str, List[str]]],
        source: str,
        confidence: float,
        context_label: str,
        require_headerless_evidence: bool = False
    ) -> Dict[str, Dict]:
        """Accumulate and merge disjoint month intervals per skill across filtered job chunks."""
        variations_lookup: Dict[str, List[str]] = {}
        if skill_variations:
            for canonical, variants in skill_variations.items():
                variations_lookup[canonical.lower()] = variants

        skill_intervals: Dict[str, List[Tuple[int, int]]] = {s: [] for s in skills}

        for dm, job_text in jobs:
            if require_headerless_evidence:
                if not self._has_sufficient_headerless_employment_evidence(job_text, dm):
                    continue
            elif self._is_non_employment_entry(job_text, dm):
                continue

            interval = self._parse_single_date_range(dm, reference_date=reference_date)
            if not interval:
                continue

            for skill in skills:
                aliases = variations_lookup.get(skill.lower())
                if self._skill_matches_text(skill, job_text, aliases=aliases):
                    skill_intervals[skill].append(interval)

        results: Dict[str, Dict] = {}
        for skill, intervals in skill_intervals.items():
            if intervals:
                merged = self._merge_intervals(intervals)
                total_months = sum(e - s + 1 for s, e in merged)
                years = round(total_months / 12.0, 2)
                if years > 0:
                    results[skill] = {
                        'skill': skill,
                        'years': years,
                        'confidence': confidence,
                        'context': f"{context_label}: {years} years",
                        'source': source
                    }

        return results

    def extract_experience_from_sections(self, text: str, skills: List[str],
                                         reference_date: Optional[datetime] = None,
                                         skill_variations: Optional[Dict[str, List[str]]] = None) -> Dict[str, Dict]:
        """
        Extract experience from structured employment sections in resume text.

        Delimits employment sections from non-employment sections (Education, Projects, Hackathons, etc.),
        identifies individual roles, maps dates to discrete month coordinates, associates skills
        only with the jobs where they appear, and merges intervals with zero double-counting.
        """
        exp_sections, _, _ = self.extract_qualifying_sections(text)

        if not exp_sections:
            return {}

        all_jobs: List[Tuple[re.Match, str]] = []
        for sec_text in exp_sections:
            all_jobs.extend(self._split_jobs_in_section(sec_text))

        if not all_jobs:
            return {}

        return self._aggregate_job_intervals(
            all_jobs,
            skills,
            reference_date=reference_date,
            skill_variations=skill_variations,
            source='employment_section',
            confidence=0.85,
            context_label='Employment experience',
            require_headerless_evidence=False
        )

    def extract_experience_from_headerless_entries(self, text: str, skills: List[str],
                                                   reference_date: Optional[datetime] = None,
                                                   skill_variations: Optional[Dict[str, List[str]]] = None) -> Dict[str, Dict]:
        """
        Extract experience from headerless employment entries when explicit structural
        employment evidence (job title + company/bullets + date range) is present and
        non-employment project/academic markers are absent.
        """
        jobs = self._split_jobs_in_section(text)
        if not jobs:
            return {}

        return self._aggregate_job_intervals(
            jobs,
            skills,
            reference_date=reference_date,
            skill_variations=skill_variations,
            source='headerless_employment',
            confidence=0.8,
            context_label='Headerless employment experience',
            require_headerless_evidence=True
        )


# Example usage and testing
if __name__ == '__main__':
    # Test the extractor
    extractor = ExperienceExtractor()

    test_cases = [
        ("I have 3 years of Python experience", "Python", 3.0),
        ("React developer with 5+ years", "React", 5.0),
        ("Django (2 years)", "Django", 2.0),
        ("Worked with Node.js for 18 months", "Node.js", 1.5),
        ("JavaScript: 2019-2023", "JavaScript", 4.0),
        ("Senior Python Developer", "Python", 5.0),
        ("2-3 years experience in AWS", "AWS", 2.5),
        ("two years of Python experience", "Python", 2.0),
    ]

    print("=" * 60)
    print("EXPERIENCE EXTRACTOR - TEST CASES")
    print("=" * 60)

    passed = 0
    failed = 0

    for text, skill, expected in test_cases:
        result = extractor.extract_experience(text, skill)

        if result and result['years'] == expected:
            print(f"[PASS]: '{text}' -> {result['years']} years")
            passed += 1
        else:
            actual = result['years'] if result else None
            print(f"[FAIL]: '{text}' -> Expected {expected}, Got {actual}")
            if result:
                print(f"   Source: {result['source']}, Confidence: {result['confidence']}")
            failed += 1

    print("=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)
