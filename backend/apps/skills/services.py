import re
from django.utils.text import slugify
from .models import CanonicalSkill


SKILL_TAXONOMY: list[tuple[str, str, list[str]]] = [
    # Programming Languages
    ("Python", "language", ["python", "python3", "py"]),
    ("Java", "language", ["java", "java 17", "java 21", "core java"]),
    ("JavaScript", "language", ["javascript", "js", "es6", "ecmascript"]),
    ("TypeScript", "language", ["typescript", "ts"]),
    ("C++", "language", ["c++", "cpp"]),
    ("C", "language", ["c language"]),
    ("Go", "language", ["golang", "go lang"]),
    ("Rust", "language", ["rust"]),
    ("SQL", "language", ["sql", "pl/sql", "tsql"]),
    ("Bash", "language", ["bash", "shell", "shell scripting", "sh"]),
    ("HTML", "language", ["html", "html5"]),
    ("CSS", "language", ["css", "css3"]),
    ("PHP", "language", ["php"]),
    ("Kotlin", "language", ["kotlin"]),
    ("Swift", "language", ["swift"]),
    # Frameworks & Libraries
    ("Django", "framework", ["django", "django rest framework", "drf"]),
    ("FastAPI", "framework", ["fastapi", "fast api"]),
    ("Flask", "framework", ["flask"]),
    ("React", "framework", ["react", "reactjs", "react.js"]),
    ("Next.js", "framework", ["next.js", "nextjs", "next"]),
    ("Node.js", "framework", ["node.js", "nodejs", "node"]),
    ("Express.js", "framework", ["express", "express.js", "expressjs"]),
    ("Spring Boot", "framework", ["spring boot", "springboot", "spring"]),
    ("Tailwind CSS", "framework", ["tailwind", "tailwindcss", "tailwind css"]),
    ("Angular", "framework", ["angular", "angularjs"]),
    ("Vue.js", "framework", ["vue", "vuejs", "vue.js"]),
    ("Celery", "framework", ["celery"]),
    ("Playwright", "framework", ["playwright"]),
    ("Selenium", "framework", ["selenium"]),
    ("GraphQL", "framework", ["graphql"]),
    # Databases
    ("PostgreSQL", "database", ["postgresql", "postgres", "psql", "pgvector"]),
    ("MySQL", "database", ["mysql"]),
    ("SQLite", "database", ["sqlite", "sqlite3"]),
    ("MongoDB", "database", ["mongodb", "mongo"]),
    ("Redis", "database", ["redis"]),
    ("Elasticsearch", "database", ["elasticsearch", "elastic search"]),
    ("DynamoDB", "database", ["dynamodb"]),
    ("Firebase", "database", ["firebase", "firestore"]),
    # Cloud
    ("AWS", "cloud", ["aws", "amazon web services", "ec2", "s3", "lambda", "iam", "rds"]),
    ("Google Cloud", "cloud", ["gcp", "google cloud", "google cloud platform"]),
    ("Azure", "cloud", ["azure", "microsoft azure"]),
    ("Cloudflare", "cloud", ["cloudflare", "cloudflare workers"]),
    ("Vercel", "cloud", ["vercel"]),
    # DevOps
    ("Docker", "devops", ["docker", "docker compose", "docker-compose", "containers"]),
    ("Kubernetes", "devops", ["kubernetes", "k8s"]),
    ("Terraform", "devops", ["terraform"]),
    ("CI/CD", "devops", ["ci/cd", "cicd", "github actions", "gitlab ci", "jenkins"]),
    ("Linux", "devops", ["linux", "ubuntu", "debian", "centos"]),
    ("Nginx", "devops", ["nginx"]),
    ("Ansible", "devops", ["ansible"]),
    ("Prometheus", "devops", ["prometheus"]),
    ("Grafana", "devops", ["grafana"]),
    # Development Tools
    ("Git", "tool", ["git", "github", "gitlab", "bitbucket"]),
    ("REST API", "tool", ["rest", "rest api", "restful", "restful apis", "openapi", "swagger"]),
    ("Postman", "tool", ["postman"]),
    ("VS Code", "tool", ["vs code", "vscode", "visual studio code"]),
    ("Pytest", "tool", ["pytest", "unittest"]),
    ("Jest", "tool", ["jest"]),
    ("Jira", "tool", ["jira"]),
    # AI / ML
    ("Machine Learning", "ai_ml", ["machine learning", "ml"]),
    ("Deep Learning", "ai_ml", ["deep learning", "dl"]),
    ("PyTorch", "ai_ml", ["pytorch"]),
    ("TensorFlow", "ai_ml", ["tensorflow"]),
    ("Scikit-learn", "ai_ml", ["scikit-learn", "sklearn"]),
    ("Pandas", "ai_ml", ["pandas"]),
    ("NumPy", "ai_ml", ["numpy"]),
    ("LangChain", "ai_ml", ["langchain"]),
    ("LLMs", "ai_ml", ["llm", "llms", "large language models", "generative ai", "genai", "rag"]),
    ("NLP", "ai_ml", ["nlp", "natural language processing"]),
    # Core CS
    ("Data Structures & Algorithms", "core_cs", ["dsa", "data structures", "algorithms", "data structures and algorithms"]),
    ("OOP", "core_cs", ["oop", "object oriented programming", "object-oriented programming"]),
    ("DBMS", "core_cs", ["dbms", "database management systems"]),
    ("Operating Systems", "core_cs", ["operating systems", "os"]),
    ("Computer Networks", "core_cs", ["computer networks", "networking", "tcp/ip", "http"]),
    ("System Design", "core_cs", ["system design", "microservices"]),
]

ALIAS_LOOKUP: dict[str, tuple[str, str]] = {}
for canonical_name, category, aliases in SKILL_TAXONOMY:
    ALIAS_LOOKUP[canonical_name.lower()] = (canonical_name, category)
    for alias in aliases:
        ALIAS_LOOKUP[alias.lower()] = (canonical_name, category)


ROLE_EXPANSION_RULES: list[tuple[set[str], list[str]]] = [
    ({"Python", "Django", "FastAPI", "Flask", "SQL", "PostgreSQL", "REST API"}, [
        "Python Developer",
        "Backend Developer",
        "Software Engineer",
        "Software Developer",
        "Junior Software Engineer",
        "Associate Software Engineer",
        "Graduate Engineer Trainee",
    ]),
    ({"JavaScript", "TypeScript", "React", "Next.js", "HTML", "CSS", "Tailwind CSS"}, [
        "Frontend Developer",
        "Full-Stack Developer",
        "Software Developer",
        "Software Engineer",
        "Junior Software Engineer",
    ]),
    ({"Node.js", "Express.js", "MongoDB", "PostgreSQL", "React"}, [
        "Full-Stack Developer",
        "Backend Developer",
        "Software Engineer",
    ]),
    ({"Docker", "Kubernetes", "AWS", "Google Cloud", "Azure", "Linux", "CI/CD", "Terraform"}, [
        "DevOps Engineer",
        "Cloud Engineer",
        "Cloud Support Engineer",
        "Technical Support Engineer",
        "Site Reliability Engineer",
        "Graduate Engineer Trainee",
    ]),
    ({"Machine Learning", "PyTorch", "TensorFlow", "Scikit-learn", "LLMs", "NLP", "Pandas"}, [
        "AI Software Engineer",
        "ML Engineer",
        "Junior AI Engineer",
        "Python Developer",
        "Data Analyst",
    ]),
    ({"Java", "Spring Boot", "C++", "Data Structures & Algorithms", "SQL"}, [
        "Software Engineer",
        "Associate Software Engineer",
        "Graduate Engineer Trainee",
        "Junior Software Engineer",
        "Software Developer",
    ]),
]


def normalize_skill(raw: str) -> tuple[str, str]:
    """Return (canonical_name, category) without fabricating unmentioned skills."""
    cleaned = re.sub(r"\s+", " ", (raw or "").strip())
    if not cleaned:
        return "", "other"
    lowered = cleaned.lower()
    if lowered in ALIAS_LOOKUP:
        return ALIAS_LOOKUP[lowered]
    return cleaned, "other"


def extract_skills_from_text(text: str) -> list[tuple[str, str]]:
    """Extract known taxonomy skills explicitly present in text using boundary matching."""
    if not text:
        return []
    found: dict[str, str] = {}
    lower_text = f" {text.lower()} "
    for canonical_name, category, aliases in SKILL_TAXONOMY:
        candidates = [canonical_name.lower(), *aliases]
        for term in candidates:
            if len(term) <= 1 and term not in {"c"}:
                continue
            escaped = re.escape(term)
            if term in {"c++", "c"}:
                pattern = rf"(?<![a-z0-9_+#]){escaped}(?![a-z0-9_+#])"
            else:
                pattern = rf"(?<![a-z0-9_]){escaped}(?![a-z0-9_])"
            if re.search(pattern, lower_text):
                found[canonical_name] = category
                break
    return sorted(found.items(), key=lambda item: item[0].lower())


def expand_related_roles(skills: list[str], preferred_roles: list[str] | None = None) -> list[str]:
    """Expand candidate skills into related entry-level engineering roles."""
    skill_set = {normalize_skill(s)[0] for s in skills if s}
    roles: list[str] = []
    seen: set[str] = set()

    def _add(role_name: str):
        key = role_name.strip().lower()
        if key and key not in seen:
            seen.add(key)
            roles.append(role_name.strip())

    for r in preferred_roles or []:
        _add(r)

    for trigger_skills, mapped_roles in ROLE_EXPANSION_RULES:
        if skill_set & trigger_skills:
            for r in mapped_roles:
                _add(r)

    for fallback in [
        "Software Engineer",
        "Software Developer",
        "Graduate Engineer Trainee",
        "Associate Software Engineer",
        "Junior Software Engineer",
    ]:
        _add(fallback)
    return roles


def ensure_default_taxonomy():
    for name, category, aliases in SKILL_TAXONOMY:
        CanonicalSkill.objects.get_or_create(
            slug=slugify(name) or name.lower().replace("+", "plus"),
            defaults={"name": name, "category": category, "aliases": aliases},
        )
