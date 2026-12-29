"""Writes a deck to Google Drive and Docs."""

import base64
import io
import struct
from contextlib import contextmanager
from email.message import EmailMessage
from typing import List, Optional, Tuple

from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

PAGE_WIDTH_PT = 468  # US Letter with one-inch margins


def png_size(image: bytes) -> Tuple[int, int]:
    """Width and height from a PNG header."""
    if image[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Not a PNG image")
    return struct.unpack(">II", image[16:24])


class GoogleFiles:
    def __init__(self, credentials=None, folder_id: Optional[str] = None, http=None):
        auth = {"http": http} if http else {"credentials": credentials}
        self._auth = auth
        self._folder_id = folder_id
        self._drive = build("drive", "v3", cache_discovery=False, **auth)

    def owner_email(self) -> str:
        """The account the credentials belong to. Fails if they are missing or expired."""
        return self._drive.about().get(fields="user(emailAddress)").execute()["user"]["emailAddress"]

    def _upload(self, name: str, data: bytes, mime_type: str) -> str:
        body = {"name": name}
        if self._folder_id:
            body["parents"] = [self._folder_id]
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime_type)
        return self._drive.files().create(body=body, media_body=media, fields="id").execute()["id"]

    def save_pdf(self, name: str, pdf: bytes) -> str:
        return f"https://drive.google.com/file/d/{self._upload(name + '.pdf', pdf, 'application/pdf')}/view"

    @contextmanager
    def _temporary_images(self, images: List[bytes]):
        """Uploads images that Google Docs can fetch, and deletes them afterwards.

        Docs only inserts images from an address that anyone can open. It keeps its own copy,
        so the public files must not outlive the insert, even when it fails.
        """
        ids: List[str] = []
        try:
            for number, image in enumerate(images, start=1):
                file_id = self._upload(f"slide_{number}.png", image, "image/png")
                ids.append(file_id)
                self._drive.permissions().create(fileId=file_id, body={"type": "anyone", "role": "reader"}).execute()
            yield [f"https://drive.google.com/uc?id={file_id}" for file_id in ids]
        finally:
            errors = []
            for file_id in ids:
                try:
                    self._drive.files().delete(fileId=file_id).execute()
                except Exception as error:  # Keep deleting the others.
                    errors.append(error)
            if errors:
                raise RuntimeError(
                    f"{len(errors)} temporary slide images could not be deleted and are still public. "
                    "Delete the slide_*.png files from your Drive."
                ) from errors[0]

    def save_slides(self, name: str, slides: List[bytes]) -> str:
        body = {"name": name, "mimeType": "application/vnd.google-apps.document"}
        if self._folder_id:
            body["parents"] = [self._folder_id]
        document_id = self._drive.files().create(body=body, fields="id").execute()["id"]
        try:
            with self._temporary_images(slides) as addresses:
                docs = build("docs", "v1", cache_discovery=False, **self._auth)
                docs.documents().batchUpdate(
                    documentId=document_id, body={"requests": slide_requests(slides, addresses)}
                ).execute()
        except RuntimeError:
            raise  # The document is complete; only the clean-up failed.
        except Exception:
            self._drive.files().delete(fileId=document_id).execute()  # Do not leave an empty document.
            raise
        return f"https://docs.google.com/document/d/{document_id}/edit"

    def email(self, to: str, subject: str, text: str) -> None:
        message = EmailMessage()
        message["To"], message["Subject"] = to, subject
        message.set_content(text)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        gmail = build("gmail", "v1", cache_discovery=False, **self._auth)
        gmail.users().messages().send(userId="me", body={"raw": raw}).execute()


def slide_requests(slides: List[bytes], addresses: List[str]) -> List[dict]:
    """Docs edits that add each slide under a "Slide N" line, at the slide's own proportions."""
    requests, index = [], 1
    for number, (slide, address) in enumerate(zip(slides, addresses), start=1):
        width, height = png_size(slide)
        label = f"Slide {number}\n"
        requests.append({"insertText": {"location": {"index": index}, "text": label}})
        index += len(label)
        requests.append(
            {
                "insertInlineImage": {
                    "location": {"index": index},
                    "uri": address,
                    "objectSize": {
                        "width": {"magnitude": PAGE_WIDTH_PT, "unit": "PT"},
                        "height": {"magnitude": round(PAGE_WIDTH_PT * height / width, 1), "unit": "PT"},
                    },
                }
            }
        )
        index += 1  # An image counts as one character.
        requests.append({"insertText": {"location": {"index": index}, "text": "\n\n"}})
        index += 2
    return requests
