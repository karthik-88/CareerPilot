import re


# Add supported resume terms and their spelling variants here. Variants map
# back to a single canonical name so extraction and matching stay consistent.
SKILL_DICTIONARY = {
    "Python": (),
    "Java": (),
    "C#": (),
    "SQL": (),
    "FastAPI": (),
    "Django": (),
    "Flask": (),
    "REST API": ("REST APIs",),
    "ASP.NET Core": (),
    "Angular": (),
    "React": (),
    "JavaScript": (),
    "TypeScript": (),
    "Machine Learning": (),
    "Deep Learning": (),
    "NLP": (),
    "Generative AI": (),
    "LLM": ("LLMs",),
    "RAG": (),
    "TensorFlow": (),
    "PyTorch": (),
    "Git": (),
    "Docker": (),
    "AWS": (),
}


def _skill_pattern(skill: str) -> re.Pattern[str]:
    words = skill.split()
    literal = r"\s+".join(re.escape(word) for word in words)
    return re.compile(
        rf"(?<![A-Za-z0-9]){literal}(?![A-Za-z0-9])",
        re.IGNORECASE,
    )


_SKILL_PATTERNS = {
    canonical: tuple(
        _skill_pattern(term)
        for term in (canonical, *variants)
    )
    for canonical, variants in SKILL_DICTIONARY.items()
}
_CANONICAL_SKILLS = {
    " ".join(term.casefold().split()): canonical
    for canonical, variants in SKILL_DICTIONARY.items()
    for term in (canonical, *variants)
}


def canonicalize_skill(skill: str) -> str:
    normalized = " ".join(skill.casefold().split())
    return _CANONICAL_SKILLS.get(normalized, skill.strip())


def extract_skills(resume_text: str) -> list[str]:
    if not isinstance(resume_text, str):
        raise ValueError("Resume text must be a string.")

    return [
        canonical
        for canonical, patterns in _SKILL_PATTERNS.items()
        if any(pattern.search(resume_text) for pattern in patterns)
    ]
