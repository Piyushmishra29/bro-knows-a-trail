#!/usr/bin/env python3
"""Check the documentation (#146). No dependencies, no network, nothing executed from Markdown.

  python3 .github/check_docs.py            # every tracked Markdown file
  python3 .github/check_docs.py FILE...    # only these files (skill checks always run)

Checks:
  - relative links resolve to a file or folder, with exact letter case
  - #section anchors exist in the target file
  - repository paths written in backticks (`db/build.sh`) exist, outside fenced code blocks;
    paths git ignores on purpose (downloads, generated files) are allowed
  - every skill in .claude/skills/<name>/SKILL.md has a name that matches its folder and a description
Remote URLs are not fetched. archive/ is historical and skipped.
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = ("archive/",)
PATH_RE = re.compile(r"^(db|docs|maps|\.github|\.claude)/[A-Za-z0-9_./-]*$")


def exists_exact(rel):
    """True if rel exists with exactly this letter case (macOS and Windows ignore case)."""
    cur = ROOT
    for part in [p for p in rel.split("/") if p not in ("", ".")]:
        if part == "..":
            cur = os.path.dirname(cur); continue
        if not os.path.isdir(cur) or part not in os.listdir(cur):
            return False
        cur = os.path.join(cur, part)
    return True


def ignored(rel):
    """Paths git ignores on purpose (downloads, generated images) are made at run time, not missing."""
    try:
        return subprocess.run(["git", "check-ignore", "-q", "--no-index", rel], cwd=ROOT).returncode == 0
    except OSError:
        return False


def slug(heading):
    h = re.sub(r"<[^>]+>", "", heading).strip().lower()
    h = re.sub(r"[`*_~]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", h)
    h = re.sub(r"[^\w\- ]", "", h)
    return h.replace(" ", "-")


def anchors(path):
    seen, out = {}, set()
    text = open(os.path.join(ROOT, path), encoding="utf-8").read()
    text = re.sub(r"^(```|~~~).*?^\1", "", text, flags=re.S | re.M)
    for h in re.findall(r"^#{1,6}\s+(.+?)\s*#*\s*$", text, re.M):
        s = slug(h); n = seen.get(s, 0); seen[s] = n + 1
        out.add(s if n == 0 else f"{s}-{n}")
    out.update(re.findall(r'<a\s+(?:name|id)="([^"]+)"', text))
    return out


def tracked_markdown():
    try:
        files = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        files = [os.path.relpath(os.path.join(d, f), ROOT) for d, _, fs in os.walk(ROOT) for f in fs if f.endswith(".md")]
    return [f for f in files if not f.startswith(SKIP)]


def check_file(path, errors):
    lines = open(os.path.join(ROOT, path), encoding="utf-8").read().split("\n")
    fence = None
    base = os.path.dirname(path)
    for no, line in enumerate(lines, 1):
        m = re.match(r"^\s*(```|~~~)", line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1)); continue
        if fence:
            continue
        code_free = re.sub(r"`[^`]*`", "", line)
        for target in re.findall(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", code_free):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            file_part, _, anchor = target.partition("#")
            file_part = file_part.split("?")[0]
            rel = os.path.normpath(os.path.join(base, file_part)) if file_part else path
            rel = rel.replace(os.sep, "/")
            if file_part and not exists_exact(rel):
                errors.append(f"{path}:{no}: link target not found (check letter case): {target}")
            elif anchor and rel.endswith(".md") and anchor not in anchors(rel):
                errors.append(f"{path}:{no}: no section #{anchor} in {rel}")
        for code in re.findall(r"`([^`\s]+)`", line):
            code = code.rstrip(".,:;")
            if PATH_RE.match(code) and "*" not in code and not exists_exact(code) and not ignored(code):
                errors.append(f"{path}:{no}: path in backticks not found: {code}")


def check_skills(errors):
    sdir = os.path.join(ROOT, ".claude", "skills")
    if not os.path.isdir(sdir):
        return
    for name in sorted(os.listdir(sdir)):
        f = os.path.join(sdir, name, "SKILL.md")
        rel = f".claude/skills/{name}/SKILL.md"
        if not os.path.isfile(f):
            errors.append(f"{rel}: missing"); continue
        text = open(f, encoding="utf-8").read()
        fm = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        if not fm:
            errors.append(f"{rel}:1: no front matter (--- name / description ---)"); continue
        meta = dict(re.findall(r"^(\w+):\s*(.*)$", fm.group(1), re.M))
        if meta.get("name") != name:
            errors.append(f"{rel}:2: name '{meta.get('name', '')}' does not match its folder '{name}'")
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", meta.get("name", "")):
            errors.append(f"{rel}:2: name must be lowercase letters, digits and hyphens")
        if len(meta.get("description", "").strip()) < 20:
            errors.append(f"{rel}: description missing or too short")


def main(argv):
    files = argv or tracked_markdown()
    errors = []
    for f in files:
        check_file(os.path.relpath(os.path.abspath(f), ROOT).replace(os.sep, "/") if argv else f, errors)
    check_skills(errors)
    for e in errors:
        print(e)
    print(f"{len(files)} Markdown files checked: " + (f"{len(errors)} problem(s)" if errors else "all links, paths and skills OK"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
