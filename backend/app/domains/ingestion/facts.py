"""Everything the site filters and compares by, read from the posting itself."""
import re

from app.services.embedding import job_text, text_key
from app.services.job_text import about_the_work, clip, job_type, required_years, work_model
from app.services.places import places_of
from app.services.roles import classify_role
from app.services.skills import extract_skills


def read_facts(
    title: str, company: str, description: str, location: str | None,
    stated_model: str | None = None, stated_type: str | None = None,
) -> tuple[dict, list[str]]:
    """(columns of a job, its places). ``stated_…`` are the source's own words, if it has any."""
    work = about_the_work(description)
    after_title = re.search(r"[-–(\[|,].*", title)  # "Backend Engineer (Remote)"
    model = work_model(stated_model, location, after_title and after_title[0], text=description)
    skills = extract_skills(f"{title}\n{work}", leave_out=company)
    facts = {
        "role_category": classify_role(title),
        "technical_skills": skills,
        "required_experience_years": required_years(title, description),
        "work_model": model,
        "job_type": job_type(stated_type, title),
        "summary": _summary(description, work),
        "text_key": text_key(job_text(title, skills, description)),
    }
    return facts, places_of(location, model)


_REQUIREMENTS = re.compile(
    r"[\W_]*(?:requirements|(?:basic |minimum |required |key )?qualifications|who you are|you have|must[- ]have"
    r"|what we(?:['’]re| are) looking for)", re.I,
)
# Accenture's ads all start with the same words. Only the skill tells them apart.
_SAME_WORDS = re.compile(r"^\W*project role\s*:.{2,80}?project role description\s*:\s*", re.I)
_MUST_HAVE = re.compile(r"\bmust have skills\s*:\s*(?!\s|na\b)(.{2,80}?)\s*(?:\bgood to have\b|\bminimum\b|\n|$)", re.I)


def _summary(description: str, work: str) -> str:
    """The first sentences about the work, without headings and bullet points."""
    before = description[: description.find(work)].strip()
    if _REQUIREMENTS.match(work) and len(before) >= 150:  # then that part says what the job is
        work = before
    lines = [line.strip(" •*-–\t") for line in _SAME_WORDS.sub("", work).split("\n")]
    sentences = [line for line in lines if len(line) > 60 or re.search(r"[.!;]$", line)]
    text = " ".join(sentences or lines).strip()
    if skill := _MUST_HAVE.search(description):
        text = f"Must have skills: {skill[1]}. {text}"
    return clip(text, 280)
