---
description: Test the Modal scraper locally
---
# Test Modal Locally

Run the Modal scraper function locally for testing.

## Prerequisites
- Modal CLI authenticated
- Python 3.11 with modal installed

## Run the Tests

```powershell
pip install -r requirements-dev.txt
playwright install chromium
pytest
```

## Run a Real Job

You need a Google OAuth access token with the scopes in `configure-oauth.md`. Only add `--accept-terms` after you have read the presentation's terms.

```powershell
& "C:\Users\kyle\AppData\Local\Programs\Python\Python311\Scripts\modal.exe" run modal_scraper.py::scrape_roadshow --url "URL" --access-token "TOKEN" --accept-terms
```

## Check Logs

View recent logs in Modal dashboard: https://modal.com/apps
