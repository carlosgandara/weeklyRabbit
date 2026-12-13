# Weekly Rabbit

Single-user local prototype. Anyone with access to the local server can view and change entries.
Use Python 3.11 or newer. Run in PowerShell from this folder.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m unittest discover -s tests
    .\.venv\Scripts\python.exe app.py

Open http://127.0.0.1:5178/ on this PC. Stop with Ctrl+C. The PC calendar sets the week.
Hours use decimals (0.75 is 45 minutes). Stop the server before copying weekly.db for backup.
