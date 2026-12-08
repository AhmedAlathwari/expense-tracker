# Expense Tracker

A university project for tracking personal and family expenses. This phase sets up the project structure and Python environment.

## Windows setup

Use Python 3.10 or newer. Run these commands in PowerShell from the project folder.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

## Expense editing

- `GET /expenses/<expense_id>/edit` opens the prefilled form. Cancel returns to the homepage without saving.
- `POST /expenses/<expense_id>/edit` validates and saves changes. Successful edits redirect to the homepage. Invalid fields return HTTP 400 and missing expenses return HTTP 404.
