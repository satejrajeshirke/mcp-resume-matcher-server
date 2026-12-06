# Resume Matcher MCP Server

![CI](https://github.com/satejrajeshirke/mcp-resume-matcher-server/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![MCP](https://img.shields.io/badge/Model%20Context%20Protocol-2.x-6E56CF)

A **Model Context Protocol (MCP) server** that gives AI assistants such as Claude Desktop, Claude Code, Cursor and VS Code tools for **resume parsing, skill extraction and explainable resume-to-job matching**.

Ask your assistant *"How well does my resume fit this job, and what am I missing?"*. It calls these tools and answers with a 0-100 score, the matched and missing skills, and a prioritised improvement plan, instead of guessing.

## Tools

| Tool | What it does |
|---|---|
| `parse_resume` | PDF, DOCX, TXT or MD resume → sections, categorised skills, months of experience (overlapping roles merged), contact links |
| `extract_skills` | Any text → canonical skills by category, with 164 aliases for 66 skills normalised (`k8s` → Kubernetes, `sklearn` → scikit-learn) |
| `match_resume_to_job` | Score 0-100 with required and preferred skill coverage, TF-IDF similarity, missing skills and an improvement plan |
| `rank_resumes` | Rank many resume files for one job (recruiter view). Unreadable files are reported, not fatal. |

The server also exposes a **resource**, `skills://taxonomy`, and a **prompt**, `tailor_resume`, which walks the assistant through tailoring a resume without inventing experience.

## How the score works

The score is a weighted sum of signals you can inspect:

```
score = 100 × ( 0.55 × required-skill coverage
              + 0.15 × preferred-skill coverage      ← skills after "Nice to have:" / "Preferred:"
              + 0.30 × TF-IDF cosine similarity )    ← unigrams + bigrams, rescaled
```

Every component and every missing skill is returned, so the assistant can explain the number.

Skill matching uses word-boundary-aware patterns, so `Java` never matches inside `JavaScript`, and `C++` and `Node.js` are handled.

## Install

```bash
git clone https://github.com/satejrajeshirke/mcp-resume-matcher-server
cd mcp-resume-matcher-server
pip install -e .
```

### Claude Desktop

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "resume-matcher": {
      "command": "resume-mcp",
      "env": { "RESUME_MCP_ALLOWED_DIRS": "/Users/you/Documents/resumes" }
    }
  }
}
```

### Claude Code

```bash
claude mcp add resume-matcher -- resume-mcp
```

### Remote, over streamable HTTP

```bash
resume-mcp --http        # serves MCP on http://localhost:8000/mcp
```

## Security

`RESUME_MCP_ALLOWED_DIRS` (paths separated by `:` on Linux and macOS, `;` on Windows) restricts which folders the file tools may read. Set it whenever the server is exposed to untrusted prompts. Expected failures such as a missing file or a blocked path are returned as MCP tool errors with a clear message, and unexpected crashes are not leaked to the client.

## Try it

`examples/` contains a sample resume and job description:

```
> parse_resume(resume_path="examples/sample_resume.md")
> match_resume_to_job(resume_path="examples/sample_resume.md",
                      job_description=<contents of examples/job_description.md>)
```

## Tests

```bash
pip install -e . pytest
pytest -q
```

The tests cover alias normalisation, section splitting, experience-date maths, the scoring logic, path restrictions, and every tool called through the real MCP server, including an end-to-end session over stdio.

## Project layout

```
resume_mcp/skills.py    Taxonomy and alias-aware extraction
resume_mcp/parsing.py   File reading, sections, experience months, contacts
resume_mcp/matching.py  Explainable scoring and improvement plan
resume_mcp/server.py    MCP tools, resource and prompt (MCP Python SDK 2.x)
```

## License

MIT
