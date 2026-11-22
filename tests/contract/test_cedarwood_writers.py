"""What cedarwoodcommon writes or answers must pass the spec/v1 schemas."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support
from support import SCHEMAS
from cedarwoodcommon import apps as A
from cedarwoodcommon import files as F
from cedarwoodcommon import localapi as L
import schemacheck

REGISTRY = schemacheck.Registry(SCHEMAS)


class WritersTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def assertValid(self, obj, ref):
        self.assertEqual(REGISTRY.errors(obj, ref), [], obj)

    def test_app_json(self):
        p = A.write_app_json(self.dir / "Org", "Org", "0.1.0", 1763740800, writes=["deleted"], account_nsid="12345678@N00",
                             dashboard_url="http://localhost:8766", dashboard_item_url="http://localhost:8766/item/{id}")
        self.assertValid(F.read_json(p)[0], "app.schema.json#")
        p = A.write_app_json(self.dir / "FlickrSync", "FlickrSync", "0.1.0", 1763740800, local=True)
        self.assertValid(F.read_json(p)[0], "app.schema.json#")

    def test_status_json(self):
        for kw in [{}, {"busy_vols": ["5A1B-3C2D", "9C2E-11F0"], "heavy": True, "on_battery_pause": True}]:
            pub = A.StatusPublisher(self.dir / "FlickrSync", "FlickrSync", api_port=8765)
            pub.publish(1763741320, **kw)
            self.assertValid(F.read_json(pub.path)[0], "status.schema.json#")

    def test_pairing_answers_and_errors(self):
        con = sqlite3.connect(":memory:")
        try:
            perms = L.Permissions(["check", "upload"])
            book = L.PairingBook(L.PairedApps(con), perms)
            req = {"app": "LocalPhotoApp", "name": "Local photo app", "version": "0.1.0", "wants": ["check", "upload"]}
            self.assertValid(req, "api.schema.json#/$defs/pair_request")
            answer = book.request(req, "LocalPhotoApp", 1)
            self.assertValid(answer, "api.schema.json#/$defs/pair_response")
            self.assertValid(book.poll(answer["pairing_id"], "LocalPhotoApp", 2), "api.schema.json#/$defs/pair_poll_response")
            book.approve(answer["pairing_id"], ["check"], 3)
            self.assertValid(book.poll(answer["pairing_id"], "LocalPhotoApp", 4), "api.schema.json#/$defs/pair_poll_response")
            self.assertValid(book.poll(answer["pairing_id"], "LocalPhotoApp", 5), "api.schema.json#/$defs/pair_poll_response")
            second = book.request(dict(req, app="Other"), "Other", 6)["pairing_id"]
            book.deny(second, 7)
            self.assertValid(book.poll(second, "Other", 8), "api.schema.json#/$defs/pair_poll_response")
        finally:
            con.close()
        for err in [L.bad_request("x"), L.unauthorized(), L.not_allowed("x"), L.slow_down(5),
                    L.ApiError(409, "not_ready", "Setup isn't finished"), L.ApiError(413, "too_many_files", "x")]:
            self.assertValid(err.body(), "api.schema.json#/$defs/error")


if __name__ == "__main__":
    unittest.main()
