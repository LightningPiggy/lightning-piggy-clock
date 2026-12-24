"""Store publishing tests. No network or BadgeHub account needed."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, call

import package
from scripts import badgehub as hub


class BadgeHubTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("builtins.print"))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        path = self.folder / hub.PACKAGE
        package.build(path)
        self.digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (self.folder / "SHA256SUMS").write_text(f"{self.digest}  {hub.PACKAGE}\n")
        self.version = json.loads((package.APP / "MANIFEST.JSON").read_text())["version"]
        self.tag = "v" + self.version
        self.meta, self.files = hub.release(self.folder, self.tag)
        self.live = {
            "version": {
                "app_metadata": self.meta,
                "files": [
                    {"full_path": name, "sha256": hashlib.sha256(data).hexdigest()}
                    for name, data in self.files.items()
                ],
            }
        }
        self.empty = {"version": {"files": []}}

    def test_only_upload_verified_release(self):
        self.assertEqual(self.files[hub.ICON], (package.APP / hub.ICON).read_bytes())
        self.assertEqual(self.meta["application"][0]["executable"], hub.PACKAGE)
        self.assertEqual(self.meta["badges"], ["mpos_api_0"])
        with self.assertRaisesRegex(ValueError, "version"):
            hub.release(self.folder, "v0.0.0")
        (self.folder / hub.PACKAGE).write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "checksum"):
            hub.release(self.folder, self.tag)

    @patch("scripts.badgehub.time.sleep")
    @patch("scripts.badgehub.request")
    def test_first_publication_and_delayed_visibility(self, request, sleep):
        request.side_effect = [None, self.empty, None, None, None, self.live, None, None, self.live]
        hub.publish(self.meta, self.files)
        self.assertEqual(
            request.call_args_list,
            [
                call("GET", ""),
                call("GET", "/draft"),
                *[call("POST", "/draft/files/" + k, v, file=k) for k, v in self.files.items()],
                call("PATCH", "/draft/metadata", self.meta),
                call("GET", "/draft"),
                call("PATCH", "/publish"),
                call("GET", ""),
                call("GET", ""),
            ],
        )

    @patch("scripts.badgehub.request")
    def test_duplicate_and_rollback_protection(self, request):
        request.return_value = self.live
        hub.publish(self.meta, self.files)
        request.assert_called_once_with("GET", "")
        with self.assertRaisesRegex(ValueError, "different contents"):
            hub.matches(self.live, self.version, "0" * 64)
        with self.assertRaisesRegex(ValueError, "newer"):
            hub.matches(self.live, "0.0.0", self.digest)

    @patch("scripts.badgehub.request")
    def test_unrelated_or_corrupt_draft_stops_publication(self, request):
        request.side_effect = [None, {"version": {"files": [{"full_path": "other.mpk"}]}}]
        with self.assertRaisesRegex(ValueError, "unexpected files"):
            hub.publish(self.meta, self.files)
        request.side_effect = [None, self.empty, None, None, None, self.empty]
        with self.assertRaisesRegex(ValueError, "checksum"):
            hub.publish(self.meta, self.files)
        self.assertNotIn(call("PATCH", "/publish"), request.call_args_list)

    @patch("scripts.badgehub.http.client.HTTPSConnection")
    def test_no_credentials_on_public_requests_or_redirects(self, connect):
        conn = connect.return_value
        response = conn.getresponse.return_value
        response.status = 404
        self.assertIsNone(hub.request("GET", ""))
        self.assertNotIn("badgehub-api-token", conn.request.call_args.kwargs["headers"])
        response.status = 302
        with patch.dict(hub.os.environ, {"BADGEHUB_API_TOKEN": "test-only"}):
            with self.assertRaisesRegex(RuntimeError, "302"):
                hub.request("POST", "/draft/files/icon.png", b"data", file="icon.png")
        self.assertEqual(conn.request.call_count, 2)
        args = conn.request.call_args.kwargs
        self.assertEqual(args["headers"]["badgehub-api-token"], "test-only")
        self.assertIn(b'name="file"; filename="icon.png"', args["body"])
