try:
    import pypdf as _pdf_lib
    _PYPDF_ATTR = "pypdf"
except ImportError:
    import PyPDF2 as _pdf_lib   # type: ignore[no-redef]
    _PYPDF_ATTR = "PyPDF2"
import docx
import re
from typing import Dict, List, Optional
from modules.project_extractor import ResumeProjectExtractor

_project_extractor = ResumeProjectExtractor()

class ResumeParser:
    """Extract and clean text from resume documents"""
    
    @staticmethod
    def extract_text(file_path: str) -> Optional[str]:
        """
        Extract text from PDF or DOCX file
        
        Args:
            file_path: Path to the resume file
            
        Returns:
            Extracted text or None if extraction fails
        """
        try:
            if file_path.lower().endswith('.pdf'):
                return ResumeParser._extract_from_pdf(file_path)
            elif file_path.lower().endswith('.docx'):
                return ResumeParser._extract_from_docx(file_path)
            else:
                raise ValueError("Unsupported file format")
        except Exception as e:
            print(f"Error extracting text: {e}")
            return None
    
    @staticmethod
    def _extract_from_pdf(file_path: str) -> str:
        """Extract text from PDF file using pypdf (with PyPDF2 fallback)."""
        text = ""
        with open(file_path, 'rb') as file:
            pdf_reader = _pdf_lib.PdfReader(file)
            for page in pdf_reader.pages:
                text += page.extract_text() + "\n"
        return text
    
    @staticmethod
    def _extract_from_docx(file_path: str) -> str:
        """Extract text from DOCX file"""
        doc = docx.Document(file_path)
        text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
        return text
    
    @staticmethod
    def clean_text(text: str, preserve_newlines: bool = True) -> str:
        """
        Clean and normalize extracted text
        
        Args:
            text: Raw extracted text
            preserve_newlines: Whether to preserve line structure for section/job extraction
            
        Returns:
            Cleaned text
        """
        if not text:
            return ""

        # Normalize Unicode dashes/minus to ASCII hyphen for consistent date & range parsing
        text = re.sub(r'[\u2013\u2014\u2212]', '-', text)

        # Preserve bullet dots when OCR/PDF extraction turns a date-range dash into '•' / '·'
        _date_tok = (
            r'(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|'
            r'Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
            r'\.?,?\s+(?:19|20)\d{2}|\d{1,2}[\/\-](?:19|20)\d{2}|(?:19|20)\d{2}[\/\-]\d{1,2}|(?:19|20)\d{2})'
        )
        _end_tok = rf'(?:{_date_tok}|present|current|now|till\s+date|to\s+date|ongoing)'
        text = re.sub(
            rf'({_date_tok})[ \t]*[•·▪◦‣⦾⦿●○■□]+[ \t]*({_end_tok})\b',
            r'\1 - \2',
            text,
            flags=re.IGNORECASE,
        )

        # Normalize common PDF/DOCX/Markdown line-start bullet markers to '- '
        text = re.sub(r'(?m)^[ \t]*(?:[•·▪◦‣⦾⦿●○■□►▸➤➢]+|\*)[ \t]+', '- ', text)
        text = re.sub(r'(?m)^[ \t]*[•·▪◦‣⦾⦿●○■□►▸➤➢]+[ \t]*', '- ', text)
        # Replace any remaining inline bullet symbols with spaces so adjacent words do not merge
        text = re.sub(r'[•·▪◦‣⦾⦿●○■□►▸➤➢]+', ' ', text)

        # Remove special characters but keep alphanumeric, whitespace (including \n),
        # common punctuation (.,-+/#@:()&), and preserve line structure
        text = re.sub(r'[^\w\s\.\,\-\+\#\/\@\:\(\)\&]', '', text)

        if preserve_newlines:
            # Normalize carriage returns and horizontal whitespace on each line
            text = text.replace('\r', '')
            text = re.sub(r'[ \t\f\v]+', ' ', text)
            lines = [line.strip() for line in text.split('\n')]
            # Collapse excessive empty lines (more than 1 consecutive empty line)
            cleaned_lines = []
            empty_count = 0
            for line in lines:
                if not line:
                    empty_count += 1
                    if empty_count <= 1:
                        cleaned_lines.append('')
                else:
                    empty_count = 0
                    cleaned_lines.append(line)
            return '\n'.join(cleaned_lines).strip()
        else:
            text = re.sub(r'\s+', ' ', text)
            text = text.replace('\n', ' ')
            return text.strip()
    
    @staticmethod
    def extract_sections(text: str) -> dict:
        """
        Extract common resume sections (optional enhancement)
        
        Args:
            text: Cleaned resume text
            
        Returns:
            Dictionary with section names and content
        """
        sections = {}
        
        # Common section headers
        section_patterns = {
            'education': r'education|academic|qualification',
            'experience': r'experience|employment|work history',
            'skills': r'skills|technical skills|competencies',
            'projects': r'projects|portfolio',
            'certifications': r'certifications|certificates|licenses'
        }
        
        text_lower = text.lower()
        
        for section_name, pattern in section_patterns.items():
            match = re.search(pattern, text_lower)
            if match:
                sections[section_name] = True
        
        return sections

    @staticmethod
    def extract_projects(text: str, skill_extractor=None) -> List[Dict]:
        """Extract structured project candidates from cleaned resume text."""
        return _project_extractor.extract_projects(text, skill_extractor=skill_extractor)
