import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import macos_journey_delivery as delivery
import macos_sign as sign


class PrivateJourney(unittest.TestCase):
    def test_only_the_exact_live_first_attempt_can_receive_an_update(self):
        repo={"full_name":delivery.macos_candidate.VALIDATION_REPO,"private":True}
        row=dict(repository=repo,head_repository=repo,event="push",path=".github/workflows/macos-release-journey.yml",
                 head_branch="validation/macos-release-ui-66",head_sha="a"*40,run_attempt=1,status="in_progress")
        self.assertTrue(delivery.journey_matches(row,"a"*40,66))
        for change in ({"status":"completed"},{"event":"pull_request"},{"run_attempt":2},{"head_sha":"b"*40},
                       {"head_branch":"ci/macos-validation"},{"repository":dict(repo,private=False)},
                       {"head_repository":{"full_name":"other/fork"}},{"path":".github/workflows/other.yml"}):
            self.assertFalse(delivery.journey_matches(dict(row,**change),"a"*40,66))

    def test_signer_binds_the_synthetic_private_image_to_the_authentication_commitment(self):
        with TemporaryDirectory() as td:
            root=Path(td); proof="a"*64
            key=Ed25519PrivateKey.generate()
            image=root/"WeekGlacier-private-arm64-0.22.19.dmg";image.write_bytes(b"synthetic image")
            out=root/"appcast.xml"
            with patch.object(sign,"signing_key",return_value=key):
                sign.write_journey_feed(out,proof,image,"0.22.19",68,sign.public(key))
                with self.assertRaises(ValueError):
                    sign.write_journey_feed(out,"https://example.org",image,"0.22.19",68,sign.public(key))
            body,footer=out.read_bytes().split(b"<!-- sparkle-signatures:\n")
            key.public_key().verify(base64.b64decode(footer.splitlines()[0].split(b": ")[1]),body)
            item=ET.fromstring(body).find("./channel/item/enclosure")
            self.assertEqual(item.get("url"),"https://cloud.viliana.cn/_weekglacier-macos-preview/"+proof[:32]+"/WeekGlacier.dmg")
            signature=item.get("{"+sign.NS+"}edSignature")
            key.public_key().verify(base64.b64decode(signature),image.read_bytes())
