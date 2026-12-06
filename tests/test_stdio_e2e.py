"""End-to-end: launch the server as a subprocess and talk to it with the official MCP client."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def _session_roundtrip() -> tuple[set[str], dict]:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "resume_mcp.server"], cwd=str(ROOT)
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            result = await session.call_tool("extract_skills", {"text": "FastAPI on k8s with LangGraph"})
            missing = await session.call_tool("parse_resume", {"resume_path": "does-not-exist.pdf"})
            assert missing.is_error and "No such file" in missing.content[0].text
            return tools, result.structured_content


def test_stdio_session():
    tools, skills = asyncio.run(asyncio.wait_for(_session_roundtrip(), timeout=60))
    assert "match_resume_to_job" in tools
    assert skills["Backend"] == ["FastAPI"]
    assert "Kubernetes" in skills["Cloud & DevOps"] and "LangGraph" in skills["AI / LLM"]
