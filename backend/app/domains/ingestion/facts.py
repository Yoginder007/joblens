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
        "summary": _summary(work),
        "text_key": text_key(job_text(title, skills, description)),
    }
    return facts, places_of(location, model)


def _summary(work: str) -> str:
    """The first sentences about the work, without headings and bullet points."""
    lines = [line.strip(" •*-–\t") for line in work.split("\n")]
    sentences = [line for line in lines if len(line) > 60 or re.search(r"[.!;]$", line)]
    return clip(" ".join(sentences or lines).strip(), 280)
