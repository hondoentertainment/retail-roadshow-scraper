"""Modal backend. Deploy with: modal deploy modal_scraper.py

Every request uses the signed-in user's own Google token, so it can only write to that
user's Drive. There is no shared account to fall back on.
"""

import modal

app = modal.App("roadshow-scraper")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install_from_requirements("requirements.txt")
    .pip_install("fastapi")
    .run_commands("playwright install --with-deps chromium")
    .add_local_python_source("roadshow")
)


def _files(access_token: str, folder_id=None):
    from google.oauth2.credentials import Credentials
    from roadshow.google_files import GoogleFiles

    return GoogleFiles(Credentials(token=access_token), folder_id)


@app.function(image=image, timeout=600)
def scrape_roadshow(url: str, access_token: str, drive_folder_id: str = "", accept_terms: bool = False) -> dict:
    from roadshow.job import save_presentation

    files = _files(access_token, drive_folder_id or None)
    try:
        result = {"status": "success", **save_presentation(url, files, accept_terms)}
    except Exception as error:
        print(f"Job failed: {type(error).__name__}: {error}")
        return {"status": "error", "error": str(error)}

    try:
        files.email(
            files.owner_email(),
            f"Roadshow saved: {result['ticker']}",
            f"Your presentation is in Google Drive:\n{result['link']}\n",
        )
        result["email_sent"] = True
    except Exception as error:  # The file is saved; the page still shows the link.
        print(f"Email failed: {type(error).__name__}")
        result["email_sent"] = False
    return result


@app.function(image=image)
@modal.fastapi_endpoint(method="POST")
def webhook(data: dict) -> dict:
    """Checks a request and starts a job. Returns {"status": "queued", "job_id"}."""
    from fastapi import HTTPException
    from roadshow.links import check_presentation_url

    try:
        url = check_presentation_url(data.get("url"))
    except ValueError as error:
        raise HTTPException(400, str(error))
    token = data.get("access_token")
    if not isinstance(token, str) or not token:
        raise HTTPException(401, "Sign in with Google first.")
    try:
        _files(token).owner_email()
    except Exception:
        raise HTTPException(401, "Your Google sign-in has expired. Sign in again.")

    job = scrape_roadshow.spawn(url, token, str(data.get("drive_folder_id") or ""), data.get("accept_terms") is True)
    return {"status": "queued", "job_id": job.object_id}


@app.function(image=image)
@modal.fastapi_endpoint(method="GET")
def status(job_id: str) -> dict:
    """Returns {"status": "running"}, or the finished job's result."""
    from fastapi import HTTPException

    try:
        return modal.FunctionCall.from_id(job_id).get(timeout=0)
    except TimeoutError:
        return {"status": "running"}
    except modal.exception.NotFoundError:
        raise HTTPException(404, "No such job.")
    except Exception as error:
        print(f"Job {job_id} did not finish: {type(error).__name__}")
        return {"status": "error", "error": "The job stopped before it finished."}
