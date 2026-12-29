"""Uses Google's real client with a fake connection, so request shapes are checked too."""

import json
import struct

import httplib2
import pytest

from roadshow.google_files import GoogleFiles


def png(width, height):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", width, height)


class FakeGoogle:
    """Answers Drive, Docs and Gmail calls and remembers them. `fail` makes matching calls return 500."""

    def __init__(self, fail=None):
        self.calls, self.files, self.created, self.fail = [], set(), 0, fail

    def request(self, uri, method="GET", body=None, headers=None, **_):
        path = uri.split("googleapis.com")[1].split("?")[0]
        self.calls.append((method, path, body))
        if self.fail and self.fail == (method, path.split("/")[-1]):
            return httplib2.Response({"status": 500}), b"{}"
        answer = {}
        if method == "POST" and path.endswith("/files"):
            self.created += 1
            answer = {"id": f"file{self.created}"}
            self.files.add(answer["id"])
        elif method == "DELETE":
            self.files.discard(path.split("/")[-1])
        elif path.endswith("/about"):
            answer = {"user": {"emailAddress": "me@example.test"}}
        return httplib2.Response({"status": 200, "content-type": "application/json"}), json.dumps(answer).encode()

    def sent_to(self, ending):
        return [body for method, path, body in self.calls if path.endswith(ending)]


def test_slides_keep_their_proportions_and_leave_nothing_public():
    google = FakeGoogle()
    link = GoogleFiles(http=google).save_slides("ACME - Roadshow", [png(1600, 900), png(800, 600)])

    assert link == "https://docs.google.com/document/d/file1/edit"
    assert google.files == {"file1"}  # Only the document is left.

    requests = json.loads(google.sent_to(":batchUpdate")[0])["requests"]
    images = [request["insertInlineImage"] for request in requests if "insertInlineImage" in request]
    assert [image["objectSize"]["height"]["magnitude"] for image in images] == [263.2, 351.0]
    assert [image["location"]["index"] for image in images] == [9, 20]


def test_a_failed_insert_leaves_nothing_behind():
    google = FakeGoogle(fail=("POST", "file1:batchUpdate"))
    with pytest.raises(Exception):
        GoogleFiles(http=google).save_slides("ACME - Roadshow", [png(1600, 900)])
    assert google.files == set()


def test_says_so_when_a_public_image_cannot_be_deleted():
    google = FakeGoogle(fail=("DELETE", "file2"))
    with pytest.raises(RuntimeError, match="still public"):
        GoogleFiles(http=google).save_slides("ACME - Roadshow", [png(1600, 900), png(1600, 900)])
    assert google.files == {"file1", "file2"}


def test_pdf_goes_to_the_chosen_folder_and_stays_private():
    google = FakeGoogle()
    link = GoogleFiles(http=google, folder_id="folder9").save_pdf("ACME - Roadshow", b"%PDF-1.7")
    assert link == "https://drive.google.com/file/d/file1/view"
    assert b"folder9" in google.calls[0][2]
    assert not google.sent_to("/permissions")


def test_owner_email():
    assert GoogleFiles(http=FakeGoogle()).owner_email() == "me@example.test"
