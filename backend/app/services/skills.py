"""The skills JobLens knows: one spelling for each, and how to find them in a text.

Jobs and résumés go through the same table, so "K8s" in one and "Kubernetes" in the
other are the same skill. Plain functions without database or network.
"""
import re
from collections.abc import Iterable
from typing import NamedTuple


class _Skill(NamedTuple):
    name: str  # as it is shown and stored
    group: str
    other_names: tuple[str, ...] = ()
    # How to find it in a text, when looking for its names isn't exact enough.
    pattern: str | None = None


_LANGUAGES, _FRAMEWORKS, _DATA, _AI, _CLOUD, _MOBILE, _OTHER = (
    "Languages", "Frameworks", "Data", "AI", "Cloud and infrastructure", "Mobile", "Other",
)

# Everyday words such as "go", "rest" or "react" only count when they are written like
# the technology. Those patterns look at capital letters; plain names don't.
_SKILLS = (
    _Skill("Python", _LANGUAGES, ("py", "python3")),
    _Skill("Java", _LANGUAGES, pattern=r"Java(?! ?[Ss]cript)|JAVA"),
    _Skill("JavaScript", _LANGUAGES, ("js", "java script", "ecmascript", "es6"), r"(?i:javascript|java script|ecmascript)|ES6|(?<!\.)JS"),
    _Skill("TypeScript", _LANGUAGES, ("ts",), r"(?i:typescript)"),
    _Skill("Go", _LANGUAGES, ("golang", "go lang"),
           r"(?i:golang)|(?<!-)G[oO](?![\w-]| (?:[Tt]o|[Ll]ive|[Bb]eyond|[Aa]bove|[Dd]eep|[Ff]urther|[Tt]hrough|[Aa]head|[Oo]n|[Oo]ut|[Bb]ig|[Tt]he|[Ff]or|[Gg]et|[Dd]igit)\b)"),
    _Skill("Rust", _LANGUAGES, pattern=r"Rust|RUST"),
    _Skill("C++", _LANGUAGES, ("cpp", "cplusplus", "c plus plus")),
    _Skill("C# / .NET", _LANGUAGES, ("c#", ".net", "c#/.net", "csharp", "c sharp", "dotnet", "dot net", "asp.net", ".net core"),
           r"C ?#|(?i:csharp|dot ?net)|(?<![\w/])(?:ASP)?\.(?:NET|Net)|ASP\.NET"),
    _Skill("Ruby", _LANGUAGES),
    _Skill("Kotlin", _LANGUAGES),
    _Skill("Swift", _LANGUAGES, pattern=r"Swift(?:UI)?"),
    _Skill("Scala", _LANGUAGES, pattern=r"Scala|SCALA"),
    _Skill("PHP", _LANGUAGES),
    _Skill("Perl", _LANGUAGES),
    _Skill("Dart", _LANGUAGES, pattern=r"Dart"),
    _Skill("Bash", _LANGUAGES, ("shell", "shell scripting", "unix shell"), r"Bash|BASH|(?i:shell script(?:ing|s)?)"),
    _Skill("SQL", _LANGUAGES),
    _Skill("HTML", _LANGUAGES, ("html5",)),
    _Skill("CSS", _LANGUAGES, ("css3", "scss", "sass")),

    _Skill("React", _FRAMEWORKS, ("reactjs", "react.js", "react js"), r"React(?:\.?[Jj][Ss])?|REACT"),
    _Skill("Angular", _FRAMEWORKS, ("angularjs", "angular.js", "angular js")),
    _Skill("Vue", _FRAMEWORKS, ("vuejs", "vue.js", "vue js")),
    _Skill("Next.js", _FRAMEWORKS, ("next", "nextjs", "next js"), r"(?i:next\.? ?js)"),
    _Skill("Node.js", _FRAMEWORKS, ("node", "nodejs", "node js"), r"(?i:node\.? ?js)|Node(?=\s*[/,)&+]| (?:and|or)\b)"),
    _Skill("Express", _FRAMEWORKS, ("expressjs", "express.js"), r"(?i:express\.?js)|(?<!American )Express(?=\s*[/,).;]| (?:and|or)\b)"),
    _Skill("Django", _FRAMEWORKS),
    _Skill("FastAPI", _FRAMEWORKS, ("fast api",)),
    _Skill("Flask", _FRAMEWORKS, pattern=r"Flask"),
    _Skill("Spring Boot", _FRAMEWORKS, ("springboot", "spring-boot")),
    _Skill("Spring", _FRAMEWORKS, ("spring framework", "spring mvc"), r"Spring(?! ?-?[Bb]oot| (?:19|20)\d\d)"),
    _Skill("Hibernate", _FRAMEWORKS, pattern=r"Hibernate"),
    _Skill("Ruby on Rails", _FRAMEWORKS, ("rails", "ror"), r"Rails"),
    _Skill("Laravel", _FRAMEWORKS),
    _Skill("Tailwind", _FRAMEWORKS, ("tailwind css", "tailwindcss")),
    _Skill("GraphQL", _FRAMEWORKS, ("graph ql",)),
    _Skill("REST", _FRAMEWORKS, ("rest api", "rest apis", "restful", "restful api", "restful apis"),
           r"REST(?:[Ff][Uu][Ll]|ful)?|Rest(?:ful)? ?API|(?i:restful)"),
    _Skill("gRPC", _FRAMEWORKS),

    _Skill("PostgreSQL", _DATA, ("postgres", "psql", "postgre", "postgres sql")),
    _Skill("MySQL", _DATA, ("my sql",)),
    _Skill("SQL Server", _DATA, ("mssql", "ms sql", "ms sql server", "t-sql", "microsoft sql server")),
    _Skill("Oracle", _DATA, ("oracle db", "oracle database", "pl/sql", "plsql"), r"Oracle(?= (?:[Dd]ata[Bb]ase|DB|SQL|1\d|2\d)|\s*[,/)])|(?i:pl/?sql)"),
    _Skill("MongoDB", _DATA, ("mongo", "mongo db")),
    _Skill("DynamoDB", _DATA, ("dynamo db", "dynamo")),
    _Skill("Cassandra", _DATA),
    _Skill("Redis", _DATA),
    _Skill("Elasticsearch", _DATA, ("elastic search", "opensearch", "elk")),
    _Skill("Kafka", _DATA, ("apache kafka",)),
    _Skill("RabbitMQ", _DATA, ("rabbit mq",)),
    _Skill("Spark", _DATA, ("apache spark", "pyspark"), r"(?:Py)?Spark(?!s)|SPARK"),
    _Skill("Flink", _DATA, ("apache flink",)),
    _Skill("Hadoop", _DATA, ("hdfs", "mapreduce")),
    _Skill("Hive", _DATA, ("apache hive",), r"Hive(?!M)"),
    _Skill("Airflow", _DATA, ("apache airflow",)),
    _Skill("dbt", _DATA, pattern=r"dbt|DBT"),
    _Skill("Snowflake", _DATA),
    _Skill("Databricks", _DATA),
    _Skill("BigQuery", _DATA, ("big query",)),
    _Skill("Redshift", _DATA, ("amazon redshift",)),
    _Skill("Tableau", _DATA),
    _Skill("Power BI", _DATA, ("powerbi",)),
    _Skill("Pandas", _DATA),
    _Skill("NumPy", _DATA),

    _Skill("Machine Learning", _AI, ("ml",), r"(?i:machine learning)|ML(?!B)"),
    _Skill("Deep Learning", _AI, ("dl", "neural networks"), r"(?i:deep learning|neural networks?)"),
    _Skill("NLP", _AI, ("natural language processing",)),
    _Skill("Computer Vision", _AI),
    _Skill("LLM", _AI, ("llms", "large language models", "large language model")),
    _Skill("Generative AI", _AI, ("genai", "gen ai", "gen-ai")),
    _Skill("RAG", _AI, ("retrieval augmented generation", "retrieval-augmented generation"), r"RAG|(?i:retrieval[- ]augmented generation)"),
    _Skill("LangChain", _AI, ("lang chain", "langgraph")),
    _Skill("PyTorch", _AI, ("torch",), r"(?i:pytorch)"),
    _Skill("TensorFlow", _AI, ("tf",), r"(?i:tensorflow)"),
    _Skill("scikit-learn", _AI, ("sklearn", "scikit learn")),

    _Skill("AWS", _CLOUD, ("amazon web services", "amazon aws")),
    _Skill("GCP", _CLOUD, ("google cloud platform", "google cloud")),
    _Skill("Azure", _CLOUD, ("microsoft azure",)),
    _Skill("Docker", _CLOUD, ("dockerized", "containerization", "containers"), r"(?i:docker(?:ized|ization)?)"),
    _Skill("Kubernetes", _CLOUD, ("k8s", "kube", "eks", "gke", "aks")),
    _Skill("Helm", _CLOUD, pattern=r"Helm"),
    _Skill("Terraform", _CLOUD),
    _Skill("Ansible", _CLOUD),
    _Skill("Jenkins", _CLOUD),
    _Skill("CI/CD", _CLOUD, ("cicd", "ci cd", "ci-cd", "continuous integration", "continuous delivery", "continuous deployment")),
    _Skill("Prometheus", _CLOUD),
    _Skill("Grafana", _CLOUD),
    _Skill("Linux", _CLOUD, ("unix",)),
    _Skill("Git", _CLOUD, ("version control",), r"(?i:git)"),
    _Skill("Microservices", _CLOUD, ("microservice", "micro services", "micro-services")),
    _Skill("Distributed Systems", _CLOUD, ("distributed system", "distributed computing")),

    _Skill("Android", _MOBILE),
    _Skill("iOS", _MOBILE, pattern=r"iOS|IOS"),
    _Skill("Flutter", _MOBILE),
    _Skill("React Native", _MOBILE, ("react-native",)),

    _Skill("Selenium", _OTHER),
    _Skill("Cypress", _OTHER, pattern=r"Cypress"),
    _Skill("Playwright", _OTHER),
    _Skill("Data Structures", _OTHER, ("dsa", "data structures and algorithms", "data structure")),
    _Skill("Algorithms", _OTHER, ("algorithm",), r"(?i:algorithms)"),
    _Skill("System Design", _OTHER, ("systems design",)),
    _Skill("OOP", _OTHER, ("object oriented programming", "object-oriented programming", "object-oriented", "object oriented", "ood")),
    _Skill("Figma", _OTHER),
    _Skill("Salesforce", _OTHER),
    _Skill("SAP", _OTHER, pattern=r"SAP"),
    _Skill("Agile", _OTHER),
    _Skill("Scrum", _OTHER),
)

_GROUP_OF = {skill.name: skill.group for skill in _SKILLS}
_NAME_OF = {spelling.lower(): skill.name for skill in _SKILLS for spelling in (skill.name, *skill.other_names)}
_MOST_WORDS = max(name.count(" ") + 1 for name in _NAME_OF)
# Whoever lists one of these has the skill. But they are no other names for it: a search
# for "GitLab" means the company.
_ALSO_SHOWS = {"github": "Git", "gitlab": "Git"}


def _in_text(skill: _Skill) -> re.Pattern[str]:
    names = sorted((skill.name, *skill.other_names), key=len, reverse=True)
    names = [name for name in names if len(name) > 2 or name == skill.name]  # "ts" and "ml" are too short to look for
    pattern = skill.pattern or f"(?i:{'|'.join(map(re.escape, names))})"
    # As a whole word: "Go" isn't in "Google", "C" isn't in "C++". ".NET" may follow "ASP".
    return re.compile(rf"(?<![A-Za-z0-9+#])(?:{pattern})(?![A-Za-z0-9+#])")


# With the first letters of each spelling: looking for those is far quicker than the pattern.
_TO_FIND = tuple(
    (skill.name, tuple({name.lower()[:4] for name in (skill.name, *skill.other_names)}), _in_text(skill))
    for skill in _SKILLS
)


def _skill_named(name: str) -> str | None:
    spelling = " ".join(name.lower().split())
    return _NAME_OF.get(spelling) or _NAME_OF.get(" ".join(re.sub(r"[._/\-]", " ", spelling).split()))


def normalize_skill(skill: str) -> str:
    """The one spelling of a skill. An unknown one stays as it was written."""
    written = " ".join(str(skill).split())
    return _skill_named(written) or _ALSO_SHOWS.get(written.lower()) or written


def normalize_skills(skills: Iterable[str] | None) -> list[str]:
    """Each skill once, in its one spelling and in the given order."""
    found: dict[str, str] = {}
    for skill in skills or []:
        if skill and str(skill).strip():
            name = normalize_skill(skill)
            found.setdefault(name.lower(), name)
    return list(found.values())


def extract_skills(text: str, leave_out: str = "") -> list[str]:
    """The known skills in a text, in the order they appear.

    ``leave_out``: the company. Every posting of MongoDB names MongoDB, whatever the job is.
    """
    found = []
    lower = (text or "").lower()
    for name, beginnings, pattern in _TO_FIND:
        if name.lower() == leave_out.lower() or not any(beginning in lower for beginning in beginnings):
            continue
        if match := pattern.search(text):
            found.append((match.start(), name))
    return [name for _, name in sorted(found)]


def split_search(typed: str) -> list[tuple[str, str | None]]:
    """What somebody looks for, cut into single words and names of skills.

    "Senior Spring Boot/k8s role" → [("senior", None), ("spring boot", "Spring Boot"),
    ("k8s", "Kubernetes"), ("role", None)]
    """
    words = []
    for word in re.split(r"[\s,;|()\"“”]+", typed.lower()):
        word = word.rstrip(".:!?")
        words += [word] if _skill_named(word) else word.split("/")  # "CI/CD" stays together
    words = [word for word in words if re.search(r"\w", word)]

    parts = []
    while words:
        for length in range(min(_MOST_WORDS, len(words)), 0, -1):
            name = " ".join(words[:length])
            if skill := _skill_named(name):
                break
        parts.append((name, skill))
        del words[:length]
    return parts


def group_skills(skills: Iterable[str]) -> list[dict]:
    """Skills by kind, in the shape of a résumé profile."""
    groups: dict[str, list[str]] = {}
    for skill in skills:
        groups.setdefault(_GROUP_OF.get(skill, _OTHER), []).append(skill)
    return [{"category": group, "skills": names} for group, names in groups.items()]
