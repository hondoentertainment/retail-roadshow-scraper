"""Saves one presentation from the command line with a Google service account.

python main.py https://www.retailroadshow.com/... --folder DRIVE_FOLDER_ID --accept-terms
"""

import argparse
import sys

from google.oauth2 import service_account

from roadshow.google_files import GoogleFiles
from roadshow.job import save_presentation
from roadshow.links import check_presentation_url

SCOPES = ["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/documents"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", help="the presentation's address")
    parser.add_argument("--folder", required=True, help="ID of a Drive folder shared with the service account")
    parser.add_argument("--credentials", default="credentials.json", help="service account file (default: %(default)s)")
    parser.add_argument(
        "--accept-terms",
        action="store_true",
        help="you have read the presentation's terms, accept them, and may keep a copy",
    )
    args = parser.parse_args()

    try:
        check_presentation_url(args.url)
    except ValueError as error:
        parser.error(str(error))

    credentials = service_account.Credentials.from_service_account_file(args.credentials, scopes=SCOPES)
    try:
        result = save_presentation(args.url, GoogleFiles(credentials, args.folder), args.accept_terms)
    except Exception as error:
        print(f"Failed: {error}", file=sys.stderr)
        return 1
    print(f"Saved {result['ticker']}: {result['link']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
