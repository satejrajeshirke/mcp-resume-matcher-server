"""MCP server exposing resume parsing and job matching tools to any MCP client
(Claude Desktop, Claude Code, Cursor, VS Code, ...).

Run:  resume-mcp                 (stdio, for desktop clients)
      resume-mcp --http          (streamable HTTP on :8000)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from pydantic import BaseModel, Field
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from resume_mcp.matching import improvement_plan, match
from resume_mcp.parsing import contact_info, months_of_experience, read_resume_file, split_sections
from resume_mcp.skills import TAXONOMY, extract_skills as _extract_skills

mcp = MCPServer(
    name="resume-matcher",
    instructions=(
        "Tools for analysing resumes against job descriptions. Use parse_resume to understand a "
        "candidate, match_resume_to_job for a scored gap analysis, and rank_resumes to compare "
        "several candidates for one role. Scores are explainable: always show the missing skills."
    ),
)


# ------------------------------------------------------------------ helpers
def _allowed_roots() -> list[Path]:
    raw = os.getenv("RESUME_MCP_ALLOWED_DIRS", "")
    return [Path(p).expanduser().resolve() for p in raw.split(os.pathsep) if p.strip()]


def _load(path: str) -> str:
    """Read a resume file, enforcing RESUME_MCP_ALLOWED_DIRS when it is set."""
    resolved = Path(path).expanduser().resolve()
    roots = _allowed_roots()
    if roots and not any(resolved.is_relative_to(r) for r in roots):
        raise ToolError(f"{resolved} is outside RESUME_MCP_ALLOWED_DIRS")
    try:
        return read_resume_file(resolved)
    except (OSError, ValueError) as exc:
        # ToolError messages are shown to the client; other exceptions are hidden as crashes.
        raise ToolError(str(exc)) from exc


def _resume_text(resume_text: str | None, resume_path: str | None) -> str:
    if resume_text and resume_text.strip():
        return resume_text
    if resume_path:
        return _load(resume_path)
    raise ToolError("Provide resume_text or resume_path")


# ------------------------------------------------------------------ schemas
class ResumeProfile(BaseModel):
    sections_found: list[str]
    skills: dict[str, list[str]]
    skill_count: int
    experience_months: int = Field(description="Sum of dated roles in the experience section")
    contact: dict[str, list[str]]
    summary: str | None


class MatchResult(BaseModel):
    score: float = Field(description="0-100")
    verdict: str
    required_coverage: float
    preferred_coverage: float
    text_similarity: float
    matched_required: list[str]
    missing_required: list[str]
    matched_preferred: list[str]
    missing_preferred: list[str]
    extra_resume_skills: list[str]
    improvement_plan: list[str]


class RankedCandidate(BaseModel):
    rank: int
    file: str
    score: float
    verdict: str
    missing_required: list[str]


class Ranking(BaseModel):
    candidates: list[RankedCandidate]
    errors: dict[str, str]


# ------------------------------------------------------------------ tools
@mcp.tool()
def parse_resume(resume_path: str | None = None, resume_text: str | None = None) -> ResumeProfile:
    """Parse a resume (PDF, DOCX, TXT or MD path, or raw text) into sections, categorised
    skills, total months of experience and contact links."""
    text = _resume_text(resume_text, resume_path)
    sections = split_sections(text)
    skills = _extract_skills(text)
    return ResumeProfile(
        sections_found=[s for s in sections if s != "header"],
        skills=skills,
        skill_count=sum(len(v) for v in skills.values()),
        experience_months=months_of_experience(sections.get("experience", "")),
        contact=contact_info(sections.get("header", text[:500])),
        summary=sections.get("summary"),
    )


@mcp.tool()
def extract_skills(text: str) -> dict[str, list[str]]:
    """Extract canonical technical skills from any text (resume, JD, LinkedIn post), grouped by
    category. Aliases are normalised, e.g. k8s -> Kubernetes, sklearn -> scikit-learn."""
    return _extract_skills(text)


@mcp.tool()
def match_resume_to_job(
    job_description: str, resume_path: str | None = None, resume_text: str | None = None
) -> MatchResult:
    """Score a resume against a job description (0-100) with matched and missing required
    and preferred skills, text similarity, and a prioritised improvement plan."""
    report = match(_resume_text(resume_text, resume_path), job_description)
    return MatchResult(**report.to_dict(), improvement_plan=improvement_plan(report))


@mcp.tool()
def rank_resumes(job_description: str, resume_paths: list[str]) -> Ranking:
    """Rank several resume files for one job description, best first. Files that cannot be
    read are reported in `errors` instead of failing the whole call."""
    scored: list[tuple[str, object]] = []
    errors: dict[str, str] = {}
    for path in resume_paths:
        try:
            scored.append((path, match(_load(path), job_description)))
        except Exception as exc:
            errors[path] = f"{type(exc).__name__}: {exc}"
    scored.sort(key=lambda x: x[1].score, reverse=True)
    return Ranking(
        candidates=[
            RankedCandidate(
                rank=i, file=Path(p).name, score=r.score, verdict=r.verdict, missing_required=r.missing_required
            )
            for i, (p, r) in enumerate(scored, start=1)
        ],
        errors=errors,
    )


# ------------------------------------------------------------------ resources & prompts
@mcp.resource("skills://taxonomy", mime_type="application/json")
def skills_taxonomy() -> str:
    """The skill taxonomy (categories, canonical names, aliases) used for extraction."""
    return json.dumps(TAXONOMY, indent=2)


@mcp.prompt()
def tailor_resume(job_title: str, company: str = "the company") -> str:
    """Prompt template: tailor a resume to a role using the server's tools."""
    return (
        f"I am applying for the {job_title} role at {company}. "
        "1) Call parse_resume on my resume. 2) Call match_resume_to_job with the job description "
        "I paste next. 3) Rewrite my summary and top 5 bullets so they use the job's terminology, "
        "but ONLY for skills I actually have; list missing required skills separately as learning goals. "
        "Never invent experience."
    )


def main() -> None:
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
