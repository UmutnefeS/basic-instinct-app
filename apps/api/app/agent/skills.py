"""Skill-as-prompt loader. Skills are short Markdown guides adapted from Hermes skills.
They only tell the model how to use Basic's own tools; they run no code and
give no terminal or file access."""
import os

DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "skills"))


def _names():
    try:
        return sorted(f[:-3] for f in os.listdir(DIR) if f.endswith(".md"))
    except OSError:
        return []


def skill_list(db=None, user_id="", **_):
    out = []
    for n in _names():
        with open(os.path.join(DIR, n + ".md"), encoding="utf-8") as fh:
            fh.readline()
            out.append({"name": n, "summary": fh.readline().strip()[:160]})
    return {"skills": out}


def skill_load(db=None, user_id="", name="", **_):
    n = (name or "").strip().lower()
    if n not in _names():
        return {"error": "bilinmeyen skill", "available": _names()}
    with open(os.path.join(DIR, n + ".md"), encoding="utf-8") as fh:
        return {"name": n, "guide": fh.read()[:4000]}
