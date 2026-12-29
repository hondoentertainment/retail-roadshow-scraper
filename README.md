# RetailRoadshow Scraper

Saves a RetailRoadshow presentation to your own Google Drive: the PDF when the site offers one, otherwise a Google Doc with every slide.

**Check the terms first.** Roadshow presentations often limit copying and sharing. The tool never accepts a presentation's terms for you: you confirm that you have read and accept them, or it stops.

## Architecture

```
Web page (Vercel)  ->  api/index.py (Vercel)  ->  modal_scraper.py (Modal, runs the browser)  ->  your Google Drive
```

| Path | Purpose |
|------|---------|
| `public/index.html` | Sign-in, form and job progress |
| `api/index.py` | Passes requests to Modal, and job state back |
| `modal_scraper.py` | Modal endpoints and the background job |
| `roadshow/viewer.py` | Reads the site. **The only file to change when the site's layout changes** |
| `roadshow/google_files.py` | Saves to Drive and Docs |
| `roadshow/links.py` | Address and ticker checks |
| `main.py` | Command-line version |

## Safety

- Only `https` pages on `retailroadshow.com` are opened, including after redirects and for PDF links.
- Every web request needs the user's own Google sign-in and saves only to that user's Drive. There is no shared account behind the site.
- Google Docs can only insert images that anyone can open, so slides are public for the moment it takes to insert them. They are deleted straight after, even when the insert fails.

## Setup

1. **Modal backend**

   ```bash
   pip install modal
   modal token new
   modal deploy modal_scraper.py
   ```

2. **Vercel site.** Run `vercel`, then set `MODAL_WEBHOOK_URL` to the webhook address Modal printed. The status address is worked out from it; set `MODAL_STATUS_URL` if yours does not follow the `...-webhook.modal.run` pattern.

3. **Google sign-in.** Follow `.agent/workflows/configure-oauth.md`.

When both change, deploy Modal first and then the site.

## Command line

This uses a service account instead of your sign-in, with a Drive folder shared with that account:

```bash
pip install -r requirements.txt
playwright install chromium
python main.py "https://www.retailroadshow.com/..." --folder FOLDER_ID --accept-terms
```

## Tests

```bash
pip install -r requirements-dev.txt
playwright install chromium
pytest
```

The tests use a local copy of the viewer's structure and stand-ins for Google and Modal, so they send nothing out. They cannot tell you whether the live site has changed its layout.

## License

MIT
