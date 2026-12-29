"""Curated skill taxonomy, categories, and synonym normalization mappings."""

from __future__ import annotations

from typing import Any

SKILL_TAXONOMY: list[dict[str, Any]] = [
    # Programming & Languages
    {"code": "SK_PYTHON", "name": "Python", "category": "Programming Languages", "aliases": ["python3", "py"]},
    {"code": "SK_JS", "name": "JavaScript", "category": "Programming Languages", "aliases": ["js", "ecmascript", "es6"]},
    {"code": "SK_TS", "name": "TypeScript", "category": "Programming Languages", "aliases": ["ts"]},
    {"code": "SK_JAVA", "name": "Java", "category": "Programming Languages", "aliases": ["core java", "java 17", "java 21"]},
    {"code": "SK_CPP", "name": "C++", "category": "Programming Languages", "aliases": ["cpp", "cplusplus"]},
    {"code": "SK_SQL", "name": "SQL", "category": "Databases", "aliases": ["structured query language", "t-sql", "pl/sql"]},
    # Databases
    {"code": "SK_POSTGRES", "name": "PostgreSQL", "category": "Databases", "aliases": ["postgres", "psql", "pg"]},
    {"code": "SK_MONGO", "name": "MongoDB", "category": "Databases", "aliases": ["mongo"]},
    {"code": "SK_REDIS", "name": "Redis", "category": "Databases", "aliases": []},
    # Frameworks & Web
    {"code": "SK_REACT", "name": "React", "category": "Frameworks", "aliases": ["reactjs", "react.js"]},
    {"code": "SK_NODE", "name": "Node.js", "category": "Frameworks", "aliases": ["nodejs", "node"]},
    {"code": "SK_FASTAPI", "name": "FastAPI", "category": "Frameworks", "aliases": ["fast api"]},
    {"code": "SK_DJANGO", "name": "Django", "category": "Frameworks", "aliases": []},
    {"code": "SK_SPARK", "name": "Apache Spark", "category": "Frameworks", "aliases": ["spark", "pyspark"]},
    {"code": "SK_AIRFLOW", "name": "Airflow", "category": "Frameworks", "aliases": ["apache airflow"]},
    {"code": "SK_PANDAS", "name": "Pandas", "category": "Frameworks", "aliases": []},
    # Cloud & DevOps
    {"code": "SK_AWS", "name": "AWS", "category": "Cloud Technologies", "aliases": ["amazon web services"]},
    {"code": "SK_AZURE", "name": "Azure", "category": "Cloud Technologies", "aliases": ["microsoft azure"]},
    {"code": "SK_GCP", "name": "GCP", "category": "Cloud Technologies", "aliases": ["google cloud", "google cloud platform"]},
    {"code": "SK_DOCKER", "name": "Docker", "category": "Cloud Technologies", "aliases": ["containerization", "containers"]},
    {"code": "SK_K8S", "name": "Kubernetes", "category": "Cloud Technologies", "aliases": ["k8s"]},
    {"code": "SK_TERRAFORM", "name": "Terraform", "category": "Cloud Technologies", "aliases": ["iac", "infrastructure as code"]},
    {"code": "SK_CICD", "name": "CI/CD", "category": "Cloud Technologies", "aliases": ["cicd", "github actions", "jenkins"]},
    {"code": "SK_LINUX", "name": "Linux", "category": "Technical Skills", "aliases": ["unix", "ubuntu"]},
    {"code": "SK_GIT", "name": "Git", "category": "Technical Skills", "aliases": ["github", "version control"]},
    {"code": "SK_REST", "name": "REST APIs", "category": "Technical Skills", "aliases": ["rest api", "restful", "restful apis"]},
    {"code": "SK_ETL", "name": "ETL", "category": "Technical Skills", "aliases": ["data pipelines", "elt"]},
    {"code": "SK_MONITOR", "name": "Monitoring", "category": "Cloud Technologies", "aliases": ["observability", "prometheus", "grafana"]},
    # AI & ML
    {"code": "SK_ML", "name": "Machine Learning", "category": "AI & Machine Learning", "aliases": ["ml", "predictive modeling"]},
    {"code": "SK_DL", "name": "Deep Learning", "category": "AI & Machine Learning", "aliases": ["dl", "neural networks"]},
    {"code": "SK_PYTORCH", "name": "PyTorch", "category": "AI & Machine Learning", "aliases": ["torch"]},
    {"code": "SK_TF", "name": "TensorFlow", "category": "AI & Machine Learning", "aliases": ["keras"]},
    {"code": "SK_GENAI", "name": "Generative AI", "category": "AI & Machine Learning", "aliases": ["genai", "llms", "llm", "large language models", "rag"]},
    {"code": "SK_NLP", "name": "NLP", "category": "AI & Machine Learning", "aliases": ["natural language processing"]},
    {"code": "SK_CV", "name": "Computer Vision", "category": "AI & Machine Learning", "aliases": ["opencv", "image recognition"]},
    {"code": "SK_MLOPS", "name": "MLOps", "category": "AI & Machine Learning", "aliases": ["ml ops", "model deployment"]},
    {"code": "SK_STATS", "name": "Statistics", "category": "AI & Machine Learning", "aliases": ["statistical modeling", "probability"]},
    {"code": "SK_AB", "name": "A/B Testing", "category": "AI & Machine Learning", "aliases": ["experimentation", "hypothesis testing"]},
    # Security
    {"code": "SK_CYBER", "name": "Cybersecurity", "category": "Technical Skills", "aliases": ["infosec", "information security"]},
    {"code": "SK_NETSEC", "name": "Network Security", "category": "Technical Skills", "aliases": ["firewalls", "ids/ips"]},
    {"code": "SK_SIEM", "name": "SIEM", "category": "Technical Skills", "aliases": ["splunk", "sentinel"]},
    {"code": "SK_CLOUDSEC", "name": "Cloud Security", "category": "Cloud Technologies", "aliases": ["iam", "devsecops"]},
    {"code": "SK_RISK", "name": "Risk Assessment", "category": "Professional Skills", "aliases": ["risk analysis", "risk modeling"]},
    # Domain Skills
    {"code": "SK_FINMOD", "name": "Financial Modeling", "category": "Domain Skills", "aliases": ["dcf", "valuation"]},
    {"code": "SK_EXCEL", "name": "Excel", "category": "Technical Skills", "aliases": ["microsoft excel", "spreadsheets"]},
    {"code": "SK_PBI", "name": "Power BI", "category": "Technical Skills", "aliases": ["powerbi", "tableau", "bi tools"]},
    {"code": "SK_DATAVIZ", "name": "Data Visualization", "category": "Technical Skills", "aliases": ["plotly", "matplotlib", "dashboards"]},
    {"code": "SK_BIOINFO", "name": "Bioinformatics", "category": "Domain Skills", "aliases": ["genomics", "clinical data"]},
    {"code": "SK_SOLAR", "name": "Solar PV Design", "category": "Domain Skills", "aliases": ["solar pv", "photovoltaics"]},
    {"code": "SK_ELEC", "name": "Electrical Engineering", "category": "Domain Skills", "aliases": ["power systems"]},
    {"code": "SK_AUTOCAD", "name": "AutoCAD", "category": "Domain Skills", "aliases": ["cad"]},
    {"code": "SK_ENERGY", "name": "Energy Modeling", "category": "Domain Skills", "aliases": ["grid modeling"]},
    {"code": "SK_ROS", "name": "ROS", "category": "Domain Skills", "aliases": ["robot operating system", "ros2"]},
    {"code": "SK_CTRL", "name": "Control Systems", "category": "Domain Skills", "aliases": ["pid control"]},
    {"code": "SK_EMBED", "name": "Embedded Systems", "category": "Domain Skills", "aliases": ["microcontrollers", "firmware"]},
    {"code": "SK_PLC", "name": "PLC", "category": "Domain Skills", "aliases": ["scada"]},
    {"code": "SK_SC", "name": "Supply Chain Analytics", "category": "Domain Skills", "aliases": ["logistics optimization"]},
    {"code": "SK_FORECAST", "name": "Demand Forecasting", "category": "Domain Skills", "aliases": ["time series", "forecasting"]},
    {"code": "SK_DATAENTRY", "name": "Data Entry", "category": "Domain Skills", "aliases": ["clerical entry", "typing"]},
    {"code": "SK_CUSTSUP", "name": "Customer Support", "category": "Professional Skills", "aliases": ["ticket handling", "helpdesk"]},
    {"code": "SK_DOC", "name": "Documentation", "category": "Professional Skills", "aliases": ["technical writing"]},
    {"code": "SK_DA", "name": "Data Analysis", "category": "Technical Skills", "aliases": ["analytics", "data analytics"]},
    {"code": "SK_RESEARCH", "name": "Research", "category": "Professional Skills", "aliases": ["literature review", "r&d"]},
    # Soft / Professional Skills
    {"code": "SK_COMM", "name": "Communication", "category": "Soft Skills", "aliases": ["stakeholder communication", "presentation"]},
    {"code": "SK_PM", "name": "Project Management", "category": "Professional Skills", "aliases": ["agile", "scrum"]},
]

# Build reverse lookup mapping normalized aliases -> canonical skill name
SKILL_ALIAS_MAP: dict[str, str] = {}
for item in SKILL_TAXONOMY:
    SKILL_ALIAS_MAP[item["name"].lower()] = item["name"]
    SKILL_ALIAS_MAP[item["code"].lower()] = item["name"]
    for alias in item.get("aliases", []):
        SKILL_ALIAS_MAP[alias.lower()] = item["name"]


def normalize_skill_name(raw_skill: str) -> str:
    """Normalize synonym expressions such as JS->JavaScript, Postgres->PostgreSQL, ML->Machine Learning."""
    key = raw_skill.strip().lower()
    return SKILL_ALIAS_MAP.get(key, raw_skill.strip())
