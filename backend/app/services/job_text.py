"""Facts from the text of a posting.

Plain functions without database or network. Nothing is guessed: what a posting
doesn't say stays None, and the site shows it as "not stated".
"""
import html
import re
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any

# Long enough for a full posting; it only guards against runaway pages.
MAX_DESCRIPTION = 12_000


def strip_html(text: str | None) -> str:
    """HTML (or entity-escaped HTML, as Greenhouse sends it) → readable text."""
    text = html.unescape(text or "")
    text = re.sub(r"<li[^>]*>\s*", "\n• ", text)
    text = re.sub(r"<br\s*/?>|</(?:p|div|h[1-6]|ul|ol)>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    # Escaped HTML carries doubly-escaped entities (&amp;nbsp;) — decode the rest.
    text = html.unescape(text).replace("\xa0", " ").replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clip(text: str, length: int = MAX_DESCRIPTION) -> str:
    """Cut on a word boundary, with an ellipsis when something was left out."""
    if len(text) <= length:
        return text
    return text[: length - 1].rsplit(None, 1)[0].rstrip(" ,;:•") + "…"


# ── Required experience ──────────────────────────────────────────────────────

_NUMBER_WORDS = {
    word: str(number) for number, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve".split(), start=1
    )
} | {"fifteen": "15"}
_NUMBER_WORD = re.compile(rf"\b({'|'.join(_NUMBER_WORDS)})\b(?=[\s+(-]*(?:\w+[\s)+-]+){{0,3}}?(?:years?|yrs?)\b)")
_MONTHS_TO_YEARS = re.compile(r"\b\d+\+?\s*months?\s*(?:-|–|—|to)\s*(?=\d)")

# "5 years", "2.5 yrs", "3-6 years", "five (5)+ years", "8 to 10 years". Of a range only
# the lower end counts: that is what the company asks for.
_YEARS = re.compile(
    r"(?<![\d.,$₹€£/-])(\d{1,2})(?:\.\d+)?\s*(?:\(\d{1,2}\))?\s*\+?\s*"
    r"(?:(?:-|–|—|to)\s*\d{1,2}(?:\.\d+)?\s*\+?\s*)?"
    r"(?:plus|or more|full|minimum)?\s*(?:years?|yrs?|yoe)\b"
    r"(?!-old|\s*(?:old|of age|ago|back|degree|college|diploma|program|course|in business|in a row|from now))"
    # In India a degree is often "15 years full time education".
    r"(?!(?:\(s\))?[\s'’]*(?:(?:of|full|time|regular|formal|continuous|academic)[\s-]+)*(?:education|schooling|stud(?:y|ies))\b)"
)
# Said about a period or an age: "in the last 5 years", "in over 20 years", "every 2 years".
_A_PERIOD = re.compile(
    r"\b(?:last|past|next|first|every|within|until|aged?(?: of)?|after|since|for (?:over|more than|nearly|almost)"
    r"|in(?: (?:just|over|under|about|less than))?)\s+$"
)
_ABOUT_THE_COMPANY = re.compile(r"\b(?:combined|collective(?:ly)?|founded|founders|anniversary|vest(?:s|ing)?|warranty|bond)\b")
_WE = re.compile(r"\b(?:we|we've|our|us)\b")
_EXPERIENCE = re.compile(r"experience|\bexp\b|\byoe\b|expertise|background|track record|hands[- ]on|professional|industry")
_OF_SOMETHING = re.compile(r"[\s'’+)]*(?:of|in|as|with|work|or|post|relevant|building|leading|managing|total)")
# More than 15 years are nearly always the company's own history, unless clearly asked for.
_CLEARLY_ASKED = re.compile(r"^\W*•|\d\s*\+|\b(?:you|candidates?|must|minimum|at least|requires?|required)\b")
_AT_MOST = re.compile(r"\b(?:up to|less than|under|maximum(?: of)?|max\.?)\s*~?\s*$")
_OPTIONAL = r"(?:preferred|preferably|nice[- ]to[- ]have|good[- ]to[- ]have|bonus|desired|desirable|ideally|a plus)"
_OPTIONAL_HEADING = re.compile(rf"\b{_OPTIONAL}\b")
_OPTIONAL_SENTENCE = re.compile(rf"\W*{_OPTIONAL}\b|[^,;(]*\byears?\b[^,;(]*\b{_OPTIONAL}\W*$")
_ENTRY_LEVEL = re.compile(r"\b(?:intern|internship|freshers?|trainee|apprentice|new grad|campus)\b")


def required_years(title: str, text: str) -> int | None:
    """The years of experience a posting asks for, or None when it doesn't say.

    Several numbers: the highest one is the total ("8+ years … 2 of them with React").
    What would only be nice to have counts when the posting names nothing else.
    """
    asked: list[int] = []
    nice_to_have: list[int] = []
    optional_section = False
    for line in f"{title}\n{text}".lower().split("\n"):
        line = _MONTHS_TO_YEARS.sub("0-", _NUMBER_WORD.sub(lambda m: _NUMBER_WORDS[m[1]], line.strip()))
        if not _YEARS.search(line):
            if line and len(line) <= 80 and not line.startswith(("•", "-", "*")):  # looks like a heading
                optional_section = bool(_OPTIONAL_HEADING.search(line))
            continue
        for sentence in re.split(r"(?<=[.;!?])\s+", line):
            told = _EXPERIENCE.search(sentence)
            if _ABOUT_THE_COMPANY.search(sentence) or (_WE.search(sentence) and not told):
                continue
            optional = optional_section or _OPTIONAL_SENTENCE.match(sentence)
            for years in _YEARS.finditer(sentence):
                before = sentence[: years.start()]
                if _A_PERIOD.search(before) or not (told or line in title.lower() or _OF_SOMETHING.match(sentence[years.end():])):
                    continue
                number = 0 if _AT_MOST.search(before) else int(years[1])
                if number <= 15 or (number <= 20 and _CLEARLY_ASKED.search(sentence)):
                    (nice_to_have if optional else asked).append(number)
    asked = asked or nice_to_have
    if asked:
        return max(asked)
    return 0 if _ENTRY_LEVEL.search(title.lower()) else None


# ── What the source says in its own fields ───────────────────────────────────

_WORK_MODELS = (
    ("hybrid", re.compile(r"\bhybrid\b|\bflexible workplace\b")),
    ("remote", re.compile(r"\bremote(?:ly)?\b|\bwork from home\b|\bwfh\b|\banywhere\b")),
    ("on-site", re.compile(r"\bon[- ]?site\b|\bin[- ]?office\b|\bwork from office\b|\bwfo\b|\bin[- ]person\b")),
)
# "Work mode: Hybrid", "Location: Pune (Remote)", "This is a hybrid role", and the tag that
# companies add for LinkedIn: "#LI-Hybrid", also written "#LI_Hybrid" or "#Linkedin_Hybrid".
_STATED_IN_TEXT = re.compile(
    r"(?:\b(?:work(?:place|ing)?\s*(?:mode|model|type|arrangement|location)|job type|location|mode)\s*[:\-–—]\s*[^\n.]{0,60}"
    r"|\bthis (?:is an?|role is an?|position is an?|role is|position is)\s+(?:\w+[\s-]+){0,2}?"
    r"(?:hybrid|remote|on[- ]?site|in[- ]office)\b"
    r"|#\s?(?:li|linkedin)\s?[-_]\s?(?:hybrid|remote|on[- ]?site)\b)"
)


def work_model(*stated: str | None, text: str = "") -> str | None:
    """remote, hybrid or on-site. None when neither the source's fields nor the text say so."""
    for said in (*stated, *_STATED_IN_TEXT.findall(text.lower())):
        for name, pattern in _WORK_MODELS:
            if said and pattern.search(said.lower().replace("_", " ")):
                return name
    return None


def job_type(stated: str | None, title: str = "") -> str | None:
    """The source's own words in our four. Only an intern in the title is inferred."""
    said = re.sub(r"[\s_]+", "-", (stated or "").strip().lower())
    if "intern" in said or re.search(r"\b(?:intern|internship)\b", title, re.I):
        return "internship"
    if any(word in said for word in ("contract", "temporary", "fixed-term")):
        return "contract"
    if "part-time" in said:
        return "part-time"
    if "full-time" in said or said == "permanent":
        return "full-time"
    return None


def posted_date(raw: Any, zone: tzinfo = timezone.utc) -> datetime | None:
    """A source's publish date as an aware UTC datetime, or None if unusable.

    Accepts ISO strings (Greenhouse, Adzuna, Apify), epoch seconds/milliseconds
    (Lever) and "December 24, 2026" (Amazon). Relative text ("30+ days ago") and
    future dates return None — unknown beats a made-up date.

    ``zone`` is for dates that don't name theirs.
    """
    if not raw or isinstance(raw, bool):
        return None
    try:
        if isinstance(raw, (int, float)):
            parsed = datetime.fromtimestamp(raw / 1000 if raw > 1e11 else raw, tz=timezone.utc)
        else:
            text = str(raw).strip()
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                parsed = datetime.strptime(text, "%B %d, %Y")
        parsed = (parsed if parsed.tzinfo else parsed.replace(tzinfo=zone)).astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    # Where it is tomorrow already, a date can be some hours ahead. That job came in just now.
    now = datetime.now(timezone.utc)
    return min(parsed, now) if parsed < now + timedelta(days=1) else None


# ── The part about the work ──────────────────────────────────────────────────

_WORK_HEADING = re.compile(
    r"^[\W_]*(?:"
    r"what (?:you(?:['’]ll| will)|we(?:['’]re| are) looking for|you can expect)"
    r"|(?:about |in )?(?:the|this|your) (?:role|job|opportunity|position|work)\b"
    r"|(?:role|job|position) (?:overview|summary|description|purpose|profile)|job duties"
    r"|(?:key |core |main |primary |roles? (?:and|&) |your )?responsibilit"
    r"|requirements|(?:basic |minimum |required |key )?qualifications|who you are|you will|you have|must[- ]have"
    r"|as an? [^.\n]{3,60},? you"
    r")",
    re.I | re.M,
)


# What closes a posting: benefits, the company again, legal texts about the application.
_CLOSING_HEADING = re.compile(
    r"^[\W_]*(?:"
    r"(?:our |your |the )?(?:benefits|perks|compensation|pay range|salary range|total rewards|equal)\b"
    r"|what (?:we offer|you(?:['’]ll| will) (?:get|receive|love))|why (?:join|work|you|choose|us)\b|life at\b"
    r"|about (?!the (?:role|job|team|position)|this|you|our team)[^\n]{2,30}$"
    r"|(?:our )?commitment to|diversity|inclusion|accommodations?\b|(?:applicant|candidate|global data)[^\n]{0,30}(?:privacy|notice)"
    r"|privacy|compliance\b|additional information|how to apply|disclaimer|please note|important notice|interview process"
    r")"
    r"|^[^\n]{0,80}\b(?:is an equal (?:opportunity|employment)|equal[- ]opportunity employer|is committed to (?:fostering|providing|building|creating|equal|a diverse|diversity))",
    re.I | re.M,
)


def about_the_work(text: str) -> str:
    """The part of a posting about the work itself.

    Every posting of a company starts with the same introduction and ends with the same
    benefits and legal texts ("we may use machine learning in hiring"). They say nothing
    about this job, so skills and comparisons leave them out.
    """
    start = _WORK_HEADING.search(text)
    begin = start.start() if start and len(text) - start.start() >= 200 else 0
    closing = _CLOSING_HEADING.search(text, begin + 600)
    return text[begin : closing.start() if closing else None].strip()
