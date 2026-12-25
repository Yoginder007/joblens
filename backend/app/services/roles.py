"""Which kind of engineering work a job title stands for.

A fixed set of roles, so people can pick "Backend" instead of going through hundreds
of titles. Plain functions without database or network.
"""
import re

OTHER = "Other"  # not an engineering job
_GENERAL = "Software Engineering"  # engineering, but the title doesn't say which kind

# In the order the site shows them.
ROLE_CATEGORIES: list[str] = [
    "Backend",
    "Frontend",
    "Full-Stack",
    "Mobile",
    "DevOps / SRE",
    "Data",
    "ML / AI",
    "QA / Testing",
    "Security",
    "Embedded / Systems",
    "Engineering Management",
    "Solutions / Support",
    _GENERAL,
    OTHER,
]


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{pattern})\b")


# People who lead engineers. "Product Manager" and "Development Manager, Sales" are not among them.
_TEAM = (
    r"(?:software|engineering|devops|sre|site reliability|qa|sde|data (?:engineering|science|platform)|machine learning|ml|ai (?:engineering|platform|research)"
    r"|(?:application|information|cloud|product|infrastructure|cyber) security|security engineering|infrastructure|technology"
    r"|(?:application |software |product )?(?<!business )(?<!corporate )(?<!sales )development)"
)
_NOT_THEIRS = r"(?!product|program|project|account|sales|partner|marketing|operations|business|success|supply|event)"
_MANAGEMENT = _words(
    rf"{_TEAM}(?: {_NOT_THEIRS}\w+)? (?:manager|director|head)"
    rf"|(?:manager|director|head|vp|vice president)[,:]? ?-? ?(?:of )?(?:{_NOT_THEIRS}\w+ )?{_TEAM}(?! startups| sales| partner)"
    r"|(?:manager|director|head)\b.{0,40}\bengineering|lead,? engineering|engineering (?:lead|leader|leadership)|tech(?:nical)? lead manager|sdm|(?<!field )(?<!the )cto"
)

# Business jobs, also when they sell or manage technology ("Account Executive, AI").
_BUSINESS = _words(
    r"(?:account|sales|partner|alliances?|collections?|product|program|project|portfolio|marketing|finance|risk|fraud|category|growth"
    r"|community|operations|office|people|talent|hr|legal|compliance|audit|tax|treasury|procurement|vendor|brand|content|events?"
    r"|customer success|customer experience|customer advocacy|relationship|branch|area|regional|territory|channel|facilities|workplace|store"
    r"|delivery|engagement|success|services?|renewals|supply|platform|general|revenue|general|cluster|solutions)"
    r"(?: (?!engineer|software|develop|architect|data|security|devops)\w+)? (?:managers?|executives?|directors?|heads?|leads?|associates?|specialists?|partners?"
    r"|representatives?|coordinators?|officers?|assistants?)"
    r"|(?:cluster|area|regional) head|executive assistant|field cto"
    r"|product (?:owner|marketing|designer|design|management|operations)|designers?|recruiters?|recruiting|sourcer|accountants?|accounting|lawyer|counsel|attorney"
    r"|business (?:analyst|development|operations|partner)|corporate development|financial analyst|sales development|(?:sdr|bdr)|inside sales"
    r"|writers?|editors?|copywriters?|evangelist|advocate|trainers?|teachers?|instructors?|ambassador|receptionist|payroll|underwriter"
)
# Engineers of buildings and machines. Amazon lists those who build and run its data centers
# next to its software jobs.
_BUILDINGS = _words(
    r"data cent(?:er|re)s? (?:engineering )?(?:operations?|facilit(?:y|ies))|dceo|commissioning|construction|facilit(?:y|ies)|colo(?:cation)?"
    r"|(?:civil|mechanical|mech|electrical|hvac|environmental|enviro)(?: \w+){0,2} engineers?"
    r"|(?:chemical|structural|automobile|mining|biomedical|industrial|process|manufacturing|controls(?: systems?)?|control systems?|ict design) engineers?"
)
_SOFTWARE = _words(r"software|developers?|programmers?|sde|security|access|cloud")

# The word that decides what the work is. Tried in this order on the title up to the first
# comma or dash, then on all of it: "Frontend Engineer, Data Platform" is Frontend.
_KINDS: list[tuple[str, re.Pattern[str]]] = [
    ("QA / Testing", _words(
        r"qa|qe|sdet|sdit|quality (?:assurance|engineer(?:ing)?|analyst)|test(?:ing)? (?:engineer|lead|analyst|architect|automation)"
        r"|in(?: \w+)? test|automation (?:engineer|tester)|testers?|software test"
    )),
    ("Mobile", _words(r"android|ios|mobile|flutter|react native|swift|kotlin (?:engineer|developer)")),
    ("Full-Stack", _words(r"full[ -]?stack|mern|mean")),
    ("Frontend", _words(
        r"front[ -]?end|ui|web (?:developer|engineer)"
        r"|(?:react(?:\.?js)?|angular(?:js)?|vue(?:\.?js)?|javascript|typescript) (?:\w+ )?(?:developer|engineer)"
    )),
    ("Backend", _words(r"back[ -]?end|server[ -]?side")),
    ("Security", _words(
        r"security|appsec|devsecops|infosec|cyber ?security|cyber|penetration|pentester|vulnerability|soc|threat|cryptograph\w+"
        r"|identity and access"
    )),
    ("ML / AI", _words(
        r"machine[ -]?learning|ml|mle|mlops|ai|artificial intelligence|deep learning|data scien\w+|applied scien\w+|computer vision|nlp|llms?"
        r"|gen ?ai|generative ai|research (?:scientist|engineer)"
    )),
    ("Data", _words(r"data(?! cent(?:er|re))|big data|etl|analytics|bi|business intelligence|databases?|dba|snowflake|databricks|spark|hadoop")),
    ("DevOps / SRE", _words(
        r"devops|sre|(?:site )?reliability|platform (?:software )?engineer(?:ing)?|infra(?:structure)?|data cent(?:er|re)|cloud|kubernetes|linux|systems? admin\w*"
        r"|sysadmin|network\w*|release engineer|build engineer|production engineer|observability|terraform"
    )),
    ("Embedded / Systems", _words(
        r"embedded|firmware|kernel|rtos|silicon|hardware|fpga|vlsi|asic|bsp|device drivers?|compilers?|systems software|robotics"
    )),
    ("Backend", _words(
        r"(?:java|j2ee|spring(?: boot)?|python|django|golang|go|node(?:\.?js)?|ruby(?: on rails)?|rails|php|laravel|dot ?net|scala|rust|elixir|api"
        r"|microservices)(?:[ /]\w+){0,2} (?:developer|engineer|programmer|sde)"
    )),
    ("Backend", re.compile(r"(?:\.net|c#|c\+\+)(?:[ /]\w+){0,2} (?:developer|engineer)")),
]
# These name a job even without "engineer" or "developer".
_PROFESSION = _words(
    r"data scien\w+|applied scien\w+|research scientist|machine learning|data (?:analyst|engineering|architect|insights)|business intelligence|dba"
    r"|database admin\w*|qa|sdet|testers?|test (?:lead|analyst|architect)|quality (?:assurance|analyst)|devops|sre|site reliability|systems? admin\w*"
    r"|sysadmin|(?:network|cloud|linux) admin\w*|(?:security|infosec|soc|threat|cyber ?security) (?:analyst|researcher|specialist|consultant|architect|lead)|pentester"
)

# "Software Engineer - Java": with a language like these, the work is on the server.
_SERVER_LANGUAGE = re.compile(r"\b(?:java|j2ee|spring|python|golang|php|ruby|dot ?net|node(?:\.?js)?)\b|c#|\. ?net\b")

# Helping customers with the technology. A clear kind of work wins over it: "Data Solutions Architect" is Data.
_SOLUTIONS = _words(
    r"(?:solutions?|support|sales|customer(?: \w+)?|field|implementation|integrations?|technical (?:services?|account|enablement)"
    r"|professional services|forward deployed|deployment|onboarding|escalation|pre-?sales|delivery|partner|demo)"
    r"(?: \w+){0,2} (?:engineers?|engineering|architects?|architecture)"
    r"|technical support|tech support|technical consultant"
)

# Any other engineer or developer.
_ENGINEER = _words(
    r"software|sde[ -]?(?:\d|i+)?|swe|s?mts|(?:member of )?technical staff|programmers?|engineers?|engineering|developers?|coder|tech(?:nical)? lead"
    r"|(?:software|solutions?|technical|tech|systems?|enterprise|cloud|data|security|applications?|java|infrastructure|network|platform|principal"
    r"|staff|success|salesforce|sap|observability|consulting) architects?"
)


def classify_role(title: str | None) -> str:
    """The role a job title stands for, or "Other" when it isn't an engineering job."""
    title = re.sub(r"\s+", " ", (title or "").lower().replace("&", " and ").replace("fullstack", "full stack")).strip()
    # "Frontend Engineer, Data Platform", "SDE II - Payments", "Engineer (Security)"
    main = re.split(r"\s*(?:[,|;:(\[–—]| - |- | -)\s*", title, maxsplit=1)[0] or title
    if _BUSINESS.search(main) or (_BUILDINGS.search(main) and not _SOFTWARE.search(main)):
        return OTHER
    if _MANAGEMENT.search(title):
        return "Engineering Management"
    is_engineer = _ENGINEER.search(title)
    if not (is_engineer or _PROFESSION.search(title) or _SOLUTIONS.search(title)):
        return OTHER
    for part in dict.fromkeys((main, title)):
        solutions = _SOLUTIONS.search(part)
        for role, pattern in _KINDS:
            if pattern.search(part) and not (solutions and role in ("DevOps / SRE", "Security")):
                return role
        if solutions:
            return "Solutions / Support"
    return "Backend" if _SERVER_LANGUAGE.search(title) else _GENERAL


def taxonomy_order(values: list[str]) -> list[str]:
    """Role names in the order the site shows them."""
    rank = {role: place for place, role in enumerate(ROLE_CATEGORIES)}
    return sorted(values, key=lambda role: (rank.get(role, len(rank)), role))
