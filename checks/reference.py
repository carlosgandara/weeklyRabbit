"""Check the staged release against the reviewed comparison."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

REQUIRED = {"Registration", "Login", "Profile", "Navigation", "Database", "Deployment"}


def fingerprint():
    entries = subprocess.check_output(["git", "ls-files", "--stage", "-z"]).split(b"\0")
    return hashlib.sha256(b"\0".join(e for e in entries if not e.endswith(b".md"))).hexdigest()


def validate(review, tree, profile):
    errors = []
    if not re.search(r"Reference revision `timer-tracker@[0-9a-f]{40}`", review):
        errors.append("Missing Timer Tracker reference revision")
    if f"Reviewed tree `{tree}`" not in review:
        errors.append("Review missing or stale for this release tree")
    seen = set()
    for line in review.splitlines():
        if not line.startswith("|") or line.startswith(("| Feature |", "| ---")):
            continue
        fields = [field.strip() for field in line.strip("|").split("|")]
        if len(fields) != 7 or any(x.lower() in {"", "-", "todo", "tbd", "pending"} for x in fields):
            errors.append("Incomplete comparison row")
            continue
        name, source, reused, difference, decision, evidence, test = fields
        if name in seen:
            errors.append(f"Duplicate row for {name}")
        seen.add(name)
        if decision not in {"requested", "approved", "unchanged"}:
            errors.append(f"{name} has an unresolved difference")
        if decision == "unchanged" and difference != "none":
            errors.append(f"{name} declares a difference without approval")
        if decision in {"requested", "approved"} and not evidence.startswith("User "):
            errors.append(f"{name} needs user authorization evidence")
        if not Path(reused).is_file() or not Path(test).is_file() or not test.startswith(("tests/", ".github/workflows/")):
            errors.append(f"{name} needs implementation and test files")
    for name in sorted(REQUIRED - seen):
        errors.append(f"Missing comparison for {name}")
    if re.search(r"""name\s*=\s*["']zone["']|Use device zone""", profile, re.I):
        errors.append("Manual profile time zone is absent from Timer Tracker")
    return errors


if __name__ == "__main__":
    tree = fingerprint()
    if sys.argv[1:] == ["--fingerprint"]:
        print(tree)
        sys.exit(0)
    for name in ("ERROR-SOLUTIONS.md", "docs/error-solutions.md", "REFERENCE-COMPARISON.md"):
        if not Path(name).is_file() or not Path(name).read_text(encoding="utf8").strip():
            sys.exit(f"Missing release evidence in {name}")
    errors = validate(Path("REFERENCE-COMPARISON.md").read_text(encoding="utf8"), tree,
                      Path("templates/you.html").read_text(encoding="utf8"))
    for error in errors:
        print(error)
    sys.exit(int(bool(errors)))
