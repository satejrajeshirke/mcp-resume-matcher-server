import asyncio
from datetime import date
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from resume_mcp.matching import match, split_job_description
from resume_mcp.parsing import contact_info, months_of_experience, read_resume_file, split_sections
from resume_mcp.server import mcp
from resume_mcp.skills import extract_skills, flat_skills

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
RESUME = EXAMPLES / "sample_resume.md"
JD = (EXAMPLES / "job_description.md").read_text(encoding="utf-8")


def call(tool: str, **args):
    result = asyncio.run(mcp.call_tool(tool, args))
    assert not result.is_error, result.content
    return result.structured_content


# ------------------------------------------------------------------ skills
def test_aliases_are_normalised():
    skills = flat_skills("Deployed on k8s; models in sklearn; used Postgres and GH github actions")
    assert {"Kubernetes", "scikit-learn", "PostgreSQL", "CI/CD", "Git"} <= skills


def test_java_does_not_match_javascript():
    skills = flat_skills("JavaScript and TypeScript developer")
    assert "Java" not in skills and "JavaScript" in skills


def test_cpp_and_nodejs_symbols():
    skills = flat_skills("Wrote C++ services and node.js workers")
    assert {"C++", "Node.js"} <= skills


def test_skills_grouped_by_category():
    assert extract_skills("FastAPI and RAG")["Backend"] == ["FastAPI"]


# ------------------------------------------------------------------ parsing
def test_split_sections():
    sections = split_sections(RESUME.read_text(encoding="utf-8"))
    assert {"summary", "skills", "experience", "projects", "education"} <= set(sections)


def test_months_of_experience_merges_and_clips():
    text = "Jan 2025 - Jun 2025\nAug 2025 - Present\nMar 2025 - Apr 2025 (overlap)"
    # Jan-Jun 2025 = 6 months, Aug 2025-Dec 2026 = 17 months
    assert months_of_experience(text, today=date(2026, 12, 6)) == 23


def test_future_end_date_clipped_to_today():
    assert months_of_experience("Apr 2026 – Oct 2027", today=date(2026, 6, 15)) == 3


def test_contact_info():
    info = contact_info("a.b@example.com | +91 98765 43210 | github.com/someone")
    assert info["emails"] == ["a.b@example.com"]
    assert info["links"] == ["github.com/someone"] and len(info["phones"]) == 1


def test_unsupported_file(tmp_path):
    f = tmp_path / "resume.png"
    f.write_bytes(b"x")
    with pytest.raises(ValueError, match="Unsupported"):
        read_resume_file(f)


# ------------------------------------------------------------------ matching
def test_jd_split_on_nice_to_have():
    req, pref = split_job_description(JD)
    assert "Kubernetes" in req and "LoRA" in pref and "LoRA" not in req


def test_match_report_is_explainable():
    report = match(RESUME.read_text(encoding="utf-8"), JD)
    assert "Kubernetes" in report.missing_required
    assert {"FastAPI", "LangChain", "RAG", "PostgreSQL"} <= set(report.matched_required)
    assert "MCP" in report.missing_preferred
    assert 40 < report.score < 95


def test_perfect_and_empty_matches_are_ordered():
    strong = match("Python FastAPI LangChain RAG Docker AWS", "Python FastAPI LangChain RAG Docker AWS")
    weak = match("Graphic designer: Photoshop, Illustrator", "Python FastAPI LangChain RAG Docker AWS")
    assert strong.score > 90 and weak.score < 20


# ------------------------------------------------------------------ MCP server
def test_server_exposes_tools_resource_and_prompt():
    tools = {t.name for t in asyncio.run(mcp.list_tools())}
    assert tools == {"parse_resume", "extract_skills", "match_resume_to_job", "rank_resumes"}
    resources = asyncio.run(mcp.list_resources())
    assert str(resources[0].uri) == "skills://taxonomy"
    assert [p.name for p in asyncio.run(mcp.list_prompts())] == ["tailor_resume"]


def test_tool_parse_resume_from_file():
    out = call("parse_resume", resume_path=str(RESUME))
    assert out["experience_months"] >= 6
    assert "FastAPI" in out["skills"]["Backend"]
    assert out["contact"]["emails"] == ["priya.sharma@example.com"]


def test_tool_match_includes_improvement_plan():
    out = call("match_resume_to_job", job_description=JD, resume_path=str(RESUME))
    assert any("Kubernetes" in tip and tip.startswith("[high]") for tip in out["improvement_plan"])


def test_tool_rank_resumes_reports_bad_files(tmp_path):
    weak = tmp_path / "weak.txt"
    weak.write_text("Sales manager with CRM experience")
    out = call("rank_resumes", job_description=JD, resume_paths=[str(weak), str(RESUME), "missing.pdf"])
    assert [c["file"] for c in out["candidates"]] == ["sample_resume.md", "weak.txt"]
    assert "missing.pdf" in out["errors"]


def test_allowed_dirs_blocks_outside_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("RESUME_MCP_ALLOWED_DIRS", str(tmp_path))
    with pytest.raises(ToolError, match="outside RESUME_MCP_ALLOWED_DIRS"):
        asyncio.run(mcp.call_tool("parse_resume", {"resume_path": str(RESUME)}))


def test_tool_requires_some_input():
    with pytest.raises(ToolError, match="Provide resume_text or resume_path"):
        asyncio.run(mcp.call_tool("parse_resume", {}))
