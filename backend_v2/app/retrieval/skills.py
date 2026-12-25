"""Telling whether two names mean the same skill."""

from app.text import plain

# Names on one line mean the same thing. Extend as real documents need it.
ALIASES = (
    ("c++", "cpp"),
    ("c#", "csharp", "c sharp"),
    ("javascript", "js"),
    ("typescript", "ts"),
    ("python", "python3"),
    ("go", "golang"),
    ("postgresql", "postgres", "psql"),
    ("kubernetes", "k8s"),
    ("node.js", "nodejs", "node"),
    ("react", "react.js", "reactjs"),
    ("amazon web services", "aws"),
    ("google cloud platform", "google cloud", "gcp"),
    ("machine learning", "ml"),
    ("ci/cd", "cicd", "ci cd"),
)
_CANONICAL = {name: names[0] for names in ALIASES for name in names}


def canonical(skill: str) -> str:
    name = plain(skill)
    return _CANONICAL.get(name, name)


def same_skill(one: str, other: str) -> bool:
    return canonical(one) == canonical(other)
