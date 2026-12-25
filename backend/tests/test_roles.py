"""Which kind of engineering job a title stands for."""
import pytest

from app.services.roles import classify_role, taxonomy_order


@pytest.mark.parametrize("title, expected", [
    # Specific disciplines
    ("Senior Backend Engineer", "Backend"),
    ("Software Engineer - Backend (Payments)", "Backend"),
    ("Java Developer", "Backend"),
    ("Frontend Engineer, Design Systems", "Frontend"),
    ("React Developer", "Frontend"),
    ("Full Stack Developer (React/Node)", "Full-Stack"),
    ("Fullstack Engineer", "Full-Stack"),
    ("Android Engineer", "Mobile"),
    ("iOS Developer", "Mobile"),
    ("Site Reliability Engineer II", "DevOps / SRE"),
    ("DevOps Engineer", "DevOps / SRE"),
    ("Platform Engineer, Kubernetes", "DevOps / SRE"),
    ("Data Engineer - Analytics Platform", "Data"),
    ("Senior Data Analyst", "Data"),
    ("Machine Learning Engineer", "ML / AI"),
    ("Data Scientist, Recommendations", "ML / AI"),
    ("Application Security Engineer", "Security"),
    ("SDET II", "QA / Testing"),
    ("QA Automation Engineer", "QA / Testing"),
    ("Embedded Software Engineer", "Embedded / Systems"),
    ("Firmware Engineer", "Embedded / Systems"),
    # Whoever leads a team is a manager, whatever the team builds
    ("Engineering Manager, Frontend", "Engineering Management"),
    ("Software Development Manager", "Engineering Management"),
    ("Director of Engineering", "Engineering Management"),
    # General SE bucket
    ("Software Development Engineer II, Alexa Devices", "Software Engineering"),
    ("SDE 1", "Software Engineering"),
    ("Member of Technical Staff", "Software Engineering"),
    ("Solutions Architect, AWS", "Solutions / Support"),
    ("Technical Support Engineer", "Solutions / Support"),
    # They sound like engineering, or like something else, but aren't
    ("Senior Product Marketing Lead", "Other"),
    ("Talent Acquisition Partner", "Other"),
    ("", "Other"),
    (None, "Other"),
])
def test_classify_role(title, expected):
    assert classify_role(title) == expected


def test_roles_are_shown_in_a_fixed_order():
    assert taxonomy_order(["Other", "Backend", "ML / AI", "Frontend"]) == ["Backend", "Frontend", "ML / AI", "Other"]
    assert taxonomy_order(["Zzz", "Backend"]) == ["Backend", "Zzz"]
