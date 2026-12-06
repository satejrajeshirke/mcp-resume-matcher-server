"""Skill taxonomy with aliases, and dictionary-based skill extraction.

Each canonical skill maps to the surface forms recruiters and candidates actually write
("k8s", "Kubernetes"; "sklearn", "scikit-learn"). Matching is on word boundaries, so
"Java" does not match inside "JavaScript".
"""

from __future__ import annotations

import re
from functools import lru_cache

TAXONOMY: dict[str, dict[str, list[str]]] = {
    "Programming Languages": {
        "Python": ["python", "python3"],
        "Java": ["java"],
        "JavaScript": ["javascript", "js", "es6"],
        "TypeScript": ["typescript", "ts"],
        "SQL": ["sql"],
        "Go": ["golang"],
        "C++": ["c++", "cpp"],
        "Rust": ["rust"],
    },
    "AI / LLM": {
        "LangChain": ["langchain"],
        "LangGraph": ["langgraph"],
        "LlamaIndex": ["llamaindex", "llama index", "llama-index"],
        "RAG": ["rag", "retrieval augmented generation", "retrieval-augmented generation"],
        "Agentic AI": ["agentic ai", "ai agents", "agentic", "multi-agent", "multi agent"],
        "LLMs": ["llm", "llms", "large language models", "large language model"],
        "Prompt Engineering": ["prompt engineering"],
        "Tool Calling": ["tool calling", "function calling"],
        "MCP": ["mcp", "model context protocol"],
        "Fine-tuning": ["fine-tuning", "fine tuning", "lora", "qlora", "peft"],
        "OpenAI API": ["openai", "gpt-4", "gpt-4o", "gpt"],
        "Claude API": ["claude", "anthropic"],
        "Gemini API": ["gemini"],
        "Hugging Face": ["hugging face", "huggingface", "transformers"],
        "Embeddings": ["embeddings", "embedding"],
        "Vector Databases": ["vector database", "vector databases", "vector db", "chromadb", "chroma",
                             "pinecone", "qdrant", "weaviate", "milvus", "pgvector", "faiss"],
    },
    "Machine Learning": {
        "Machine Learning": ["machine learning", "ml"],
        "Deep Learning": ["deep learning", "dl", "neural networks"],
        "NLP": ["nlp", "natural language processing"],
        "Computer Vision": ["computer vision", "opencv", "cv"],
        "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
        "PyTorch": ["pytorch", "torch"],
        "TensorFlow": ["tensorflow", "keras"],
        "Pandas": ["pandas"],
        "NumPy": ["numpy"],
        "MLOps": ["mlops", "mlflow", "model monitoring"],
    },
    "Backend": {
        "FastAPI": ["fastapi"],
        "Django": ["django"],
        "Flask": ["flask"],
        "Spring Boot": ["spring boot", "springboot", "spring"],
        "Node.js": ["node.js", "nodejs", "node"],
        "REST APIs": ["rest api", "rest apis", "restful", "rest"],
        "GraphQL": ["graphql"],
        "Microservices": ["microservices", "microservice"],
        "JWT": ["jwt", "oauth", "oauth2"],
    },
    "Data & Databases": {
        "PostgreSQL": ["postgresql", "postgres"],
        "MySQL": ["mysql"],
        "MongoDB": ["mongodb", "mongo"],
        "Redis": ["redis"],
        "SQLite": ["sqlite"],
        "Elasticsearch": ["elasticsearch", "opensearch"],
        "Kafka": ["kafka"],
        "Spark": ["spark", "pyspark"],
    },
    "Cloud & DevOps": {
        "AWS": ["aws", "amazon web services", "ec2", "s3", "lambda", "sagemaker", "bedrock"],
        "GCP": ["gcp", "google cloud", "vertex ai"],
        "Azure": ["azure"],
        "Docker": ["docker", "containerization", "containerized"],
        "Kubernetes": ["kubernetes", "k8s"],
        "CI/CD": ["ci/cd", "github actions", "jenkins", "gitlab ci"],
        "Git": ["git", "github", "gitlab"],
        "Linux": ["linux", "bash"],
        "Terraform": ["terraform"],
    },
    "Frontend": {
        "React": ["react", "react.js", "reactjs", "next.js", "nextjs"],
        "HTML/CSS": ["html", "css", "tailwind"],
    },
    "Practices": {
        "Testing": ["pytest", "unit testing", "unit tests", "testing", "tdd", "junit"],
        "System Design": ["system design", "distributed systems"],
        "Data Structures & Algorithms": ["data structures", "algorithms", "dsa"],
        "OOP": ["oop", "object oriented", "object-oriented"],
    },
}


@lru_cache
def _compiled() -> list[tuple[str, str, re.Pattern[str]]]:
    patterns = []
    for category, skills in TAXONOMY.items():
        for canonical, aliases in skills.items():
            alts = sorted({canonical.lower(), *aliases}, key=len, reverse=True)
            body = "|".join(re.escape(a) for a in alts)
            # Custom boundaries: "c++" and "node.js" end in non-word characters.
            patterns.append((category, canonical, re.compile(rf"(?<![\w+#.])(?:{body})(?![\w+#])", re.I)))
    return patterns


def extract_skills(text: str) -> dict[str, list[str]]:
    """Return {category: [canonical skills]} found in the text."""
    found: dict[str, list[str]] = {}
    for category, canonical, pattern in _compiled():
        if pattern.search(text):
            found.setdefault(category, []).append(canonical)
    return found


def flat_skills(text: str) -> set[str]:
    return {s for skills in extract_skills(text).values() for s in skills}


def category_of(skill: str) -> str | None:
    for category, skills in TAXONOMY.items():
        if skill in skills:
            return category
    return None
