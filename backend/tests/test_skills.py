"""Skills: one spelling for each, and finding them in real texts."""
import pytest

from app.services.skills import extract_skills, group_skills, normalize_skill, normalize_skills


@pytest.mark.parametrize("written, name", [
    ("JS", "JavaScript"), ("Java Script", "JavaScript"), ("k8s", "Kubernetes"), ("nodejs", "Node.js"),
    ("node-js", "Node.js"), ("postgres", "PostgreSQL"), ("golang", "Go"), ("Amazon Web Services", "AWS"),
    ("google cloud platform", "GCP"), ("ml", "Machine Learning"), ("rust", "Rust"),
    ("  Some   New Tool ", "Some New Tool"),  # unknown: as it was written
])
def test_one_spelling(written, name):
    assert normalize_skill(written) == name


def test_each_skill_once_in_the_given_order():
    assert normalize_skills(["JS", "Python", "javascript", "", None, "Java Script"]) == ["JavaScript", "Python"]
    assert normalize_skills(None) == []


@pytest.mark.parametrize("text, skills", [
    ("We use Python, Go and Kubernetes daily.", ["Python", "Go", "Kubernetes"]),
    ("Strong Java and Spring Boot background; AWS a plus.", ["Java", "Spring Boot", "AWS"]),
    ("Golang microservices on GCP.", ["Go", "Microservices", "GCP"]),
    ("JavaScript/TypeScript, React.js, Next.js", ["JavaScript", "TypeScript", "React", "Next.js"]),
    ("C++ or C#", ["C++", "C# / .NET"]),
    # Everyday words
    ("Go to market with Google, good morning, express your interest and excel at work.", []),
    ("We react quickly and spark joy. Rest assured.", []),
    ("", []),
])
def test_finding_skills(text, skills):
    assert extract_skills(text) == skills


def test_the_company_itself_is_no_skill():
    text = "MongoDB is hiring. You know Python and MongoDB."
    assert extract_skills(text, leave_out="MongoDB") == ["Python"]
    assert extract_skills(text) == ["MongoDB", "Python"]


def test_skills_in_groups():
    groups = {group["category"]: group["skills"] for group in group_skills(["Python", "Docker", "Go", "Something"])}
    assert groups["Languages"] == ["Python", "Go"]
    assert groups["Other"] == ["Something"]
