"""Resume to job-description matching.

Final score (0-100) blends three explainable signals:

* required-skill coverage   (55%): skills in the JD's requirements section that the resume has
* preferred-skill coverage  (15%): "nice to have" skills
* text similarity           (30%): TF-IDF cosine similarity of the full texts (unigrams + bigrams)

Each part is returned separately, so the score is never a black box.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from resume_mcp.skills import category_of, flat_skills

_PREFERRED_HEADER_RE = re.compile(
    r"(nice[\s-]to[\s-]have|preferred|bonus|good[\s-]to[\s-]have|plus points?)\s*:?", re.I
)
WEIGHTS = {"required": 0.55, "preferred": 0.15, "similarity": 0.30}


@dataclass
class MatchReport:
    score: float
    verdict: str
    required_coverage: float
    preferred_coverage: float
    text_similarity: float
    matched_required: list[str]
    missing_required: list[str]
    matched_preferred: list[str]
    missing_preferred: list[str]
    extra_resume_skills: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def split_job_description(jd: str) -> tuple[str, str]:
    """Return (required_text, preferred_text). Everything after a 'nice to have' header is preferred."""
    m = _PREFERRED_HEADER_RE.search(jd)
    if not m:
        return jd, ""
    return jd[: m.start()], jd[m.start() :]


def text_similarity(a: str, b: str) -> float:
    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    try:
        m = vec.fit_transform([a, b])
    except ValueError:  # empty vocabulary
        return 0.0
    return float(cosine_similarity(m[0], m[1])[0, 0])


def _verdict(score: float) -> str:
    if score >= 75:
        return "strong match"
    if score >= 55:
        return "good match"
    if score >= 35:
        return "partial match"
    return "weak match"


def match(resume_text: str, job_description: str) -> MatchReport:
    resume_skills = flat_skills(resume_text)
    req_text, pref_text = split_job_description(job_description)
    required = flat_skills(req_text)
    preferred = flat_skills(pref_text) - required

    req_cov = len(required & resume_skills) / len(required) if required else 1.0
    pref_cov = len(preferred & resume_skills) / len(preferred) if preferred else 1.0
    # Raw TF-IDF cosine between a resume and a JD rarely exceeds ~0.5; rescale so 0.5 -> 1.0.
    sim = text_similarity(resume_text, job_description)
    sim_scaled = min(sim / 0.5, 1.0)

    score = 100 * (
        WEIGHTS["required"] * req_cov + WEIGHTS["preferred"] * pref_cov + WEIGHTS["similarity"] * sim_scaled
    )
    jd_skills = required | preferred
    return MatchReport(
        score=round(score, 1),
        verdict=_verdict(score),
        required_coverage=round(req_cov, 3),
        preferred_coverage=round(pref_cov, 3),
        text_similarity=round(sim, 3),
        matched_required=sorted(required & resume_skills),
        missing_required=sorted(required - resume_skills),
        matched_preferred=sorted(preferred & resume_skills),
        missing_preferred=sorted(preferred - resume_skills),
        extra_resume_skills=sorted(resume_skills - jd_skills),
    )


def improvement_plan(report: MatchReport) -> list[str]:
    """Concrete, prioritised next steps from a match report."""
    tips: list[str] = []
    for skill in report.missing_required:
        cat = category_of(skill) or "skills"
        tips.append(
            f"[high] '{skill}' is required ({cat}). If you have used it, name it explicitly in a project "
            f"or experience bullet; if not, build a small project that uses it."
        )
    for skill in report.missing_preferred:
        tips.append(f"[medium] '{skill}' is a nice-to-have. Mention it if you have any real exposure.")
    if report.text_similarity < 0.15:
        tips.append(
            "[medium] Wording overlap with the job description is low. Mirror the JD's terminology in "
            "your summary and bullets, where it is truthful."
        )
    if not tips:
        tips.append("[info] No gaps found against this job description. Focus on quantified impact in bullets.")
    return tips
