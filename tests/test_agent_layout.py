"""One copy of instructions and skills, readable by Claude Code and Codex."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".agents" / "skills"


def test_claude_skills_is_symlink_to_shared_folder():
    link = ROOT / ".claude" / "skills"
    assert link.is_symlink(), ".claude/skills must be a symlink to ../.agents/skills"
    assert os.readlink(link) == "../.agents/skills"
    assert link.resolve() == SKILLS.resolve()


def test_no_legacy_commands_folder():
    assert not (ROOT / ".claude" / "commands").exists()


def test_claude_md_imports_agents_md():
    text = (ROOT / "CLAUDE.md").read_text()
    assert text.splitlines()[0].strip() == "@AGENTS.md"
    assert (ROOT / "AGENTS.md").exists()


def test_every_skill_has_name_and_description():
    skills = sorted(p for p in SKILLS.iterdir() if p.is_dir())
    assert skills, "no skills found"
    for d in skills:
        md = d / "SKILL.md"
        assert md.exists(), f"{d.name}: missing SKILL.md"
        m = re.match(r"^---\n(.*?)\n---\n", md.read_text(), re.S)
        assert m, f"{d.name}: missing frontmatter"
        fm = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
        assert fm.get("name", "").strip() == d.name, f"{d.name}: name must match the folder"
        assert fm.get("description", "").strip(), f"{d.name}: description required"
