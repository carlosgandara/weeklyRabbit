"""Normalize only the approved Timer Tracker substitutions."""
from pathlib import Path


def shared_sources(root: Path, reference: bool):
    def read(name):
        return (root / name).read_text(encoding="utf8")

    result = {name: read(name) for name in (
        "requirements.txt", "package.json", "package-lock.json", "static/google-g.svg",
        "static/css/time-report.css", "frontend/google-signin.js",
        "templates/account.html", "templates/profile.html", "templates/profile_security.html")}
    for name in ("auth.py", "config.py", "dashboard_time.py"):
        source = read(name)
        for function in {"auth.py": ["login", "password_error", "password_matches", "hash_password",
                "consume_token", "email_token", "get_login", "record_auth_attempt", "throttle",
                "start_tracker_session", "verified_neon_identity", "policy_error", "logout"],
                "config.py": ["database_uri"], "dashboard_time.py": ["dashboard_zone"]}[name]:
            import ast
            node = next(n for n in ast.parse(source).body if getattr(n, "name", "") == function)
            result[function] = ast.get_source_segment(source, node)
    if reference:
        edits = {
            '"name": "timer-tracker"': '"name": "weekly-rabbit"',
            "happi-google": "weekly-google",
            "block content": "block body",
            "rabbit.svg": "finish-rabbit.png",
            "Time Report &amp; Export": "Goal Report &amp; Export",
            "activities, time logs, and active timer": "goals, schedules, and journal entries",
            'url_for("index")': 'url_for("home")',
            '{% from "_rabbit_scene.html" import rabbit_scene %}': "",
            "{{ rabbit_scene(dialogue=mode in ('Sign in', 'Register')) }}":
                '{% if mode == \'Sign in\' %}{% include "_weekly_team.html" %}{% else %}<img src="/static/finish-rabbit.png" width="105" alt="">{% endif %}',
        }
        for src, dst in {"profile":"accounts.profile","change_password":"accounts.change_password",
                         "delete_profile":"accounts.delete_profile","export_database":"backups.backup",
                         "import_profile":"backups.restore","time_report":"reports.report"}.items():
            edits[f"url_for('{src}'"] = f"url_for('{dst}'"
        for name in result:
            for before, after in edits.items():
                result[name] = result[name].replace(before, after)
    return result
