import os
import unicodedata

def _normalize_text(text: str) -> str:
    """Remove accents and clean encoding artifacts (like )."""
    if not text:
        return ""
    cleaned = text.replace("", "")
    nfd_form = unicodedata.normalize("NFD", cleaned)
    return "".join(c for c in nfd_form if unicodedata.category(c) != "Mn")

def detect_content_type(file_path: str, text_content: str | None = None) -> str:
    """Detect content type from file name and content text using pedagogical keywords.
    
    Keywords matching rules:
    - 'qcm' -> 'qcm'
    - 'tp', 'travaux pratiques', 'atelier', 'lab' -> 'tp'
    - 'td', 'travaux dirigés', 'travaux diriges' -> 'td'
    - 'examen', 'exam', 'controle', 'contrôle', 'evaluation', 'évaluation' -> 'exam'
    - 'exercice', 'exercise', 'exo' -> 'exercise'
    - 'cours', 'slides', 'chapitre', 'lecture' -> 'course'
    - Default is 'course'
    """
    file_name = _normalize_text(os.path.basename(file_path).lower())
    
    # 1. Vérification par nom de fichier
    if "qcm" in file_name:
        return "qcm"
    
    if any(k in file_name for k in ["tp", "travaux pratiques", "travaux-pratiques", "travaux_pratiques", "atelier", "lab"]):
        return "tp"
        
    if any(k in file_name for k in ["td", "travaux diriges", "travaux-diriges", "travaux_diriges"]):
        return "td"
        
    if any(k in file_name for k in ["examen", "exam", "controle", "evaluation", "rattrapage"]):
        return "exam"
        
    if any(k in file_name for k in ["exercice", "exercise", "exo"]):
        return "exercise"
        
    if any(k in file_name for k in ["cours", "slides", "chapitre", "lecture"]):
        return "course"
        
    # 2. Vérification par le contenu textuel (les 2000 premiers caractères) en cas d'ambiguïté
    if text_content:
        sample = _normalize_text(text_content[:2000].lower())
        
        if any(k in sample for k in ["qcm", "choix multiples", "choix multiple", "cocher la", "questionnaire"]):
            return "qcm"
            
        if any(k in sample for k in ["travaux pratiques", "compte rendu", "manipulation", "materiel requis", "atelier", "laboratoire"]):
            return "tp"
            
        if any(k in sample for k in ["travaux diriges", "fiche de td", "fiche td", "serie d'exercices", "serie d'exercice"]):
            return "td"
            
        if any(k in sample for k in ["examen", "controle", "evaluation", "rattrapage", "note :"]):
            return "exam"
            
        if any(k in sample for k in ["exercice", "exercise", "exo"]):
            return "exercise"
            
        if any(k in sample for k in ["cours", "slides", "chapitre", "sommaire", "introduction"]):
            return "course"
            
    # Default fallback
    return "course"
