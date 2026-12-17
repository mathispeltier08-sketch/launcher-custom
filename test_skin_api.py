import io
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request
from urllib.error import HTTPError

import launcher
from PIL import Image


class SkinApiTests(unittest.TestCase):
    def creer_skin(self, dimensions=(64, 64)):
        fichier = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        chemin = fichier.name
        fichier.close()
        Image.new("RGBA", dimensions, (120, 80, 60, 255)).save(chemin, "PNG")
        self.addCleanup(lambda: os.path.exists(chemin) and os.remove(chemin))
        return chemin

    def test_skin_png_accepts_supported_layouts(self):
        for dimensions in ((64, 64), (64, 32)):
            with self.subTest(dimensions=dimensions):
                launcher.LauncherApp.valider_skin_png(
                    self.creer_skin(dimensions)
                )

    def test_skin_png_rejects_unsupported_dimensions(self):
        chemin = self.creer_skin((32, 32))
        with self.assertRaisesRegex(ValueError, "64×64 ou 64×32"):
            launcher.LauncherApp.valider_skin_png(chemin)

    def test_upload_sends_token_and_png_as_multipart(self):
        chemin = self.creer_skin()

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"status":"success"}'

        app = launcher.LauncherApp.__new__(launcher.LauncherApp)
        with open(chemin, "rb") as fichier:
            png = fichier.read()
        with patch(
            "launcher.urllib.request.urlopen", return_value=FakeResponse()
        ) as urlopen:
            app.televerser_skin_azuriom(chemin, "test-access-token")

        requete = urlopen.call_args.args[0]
        self.assertEqual(requete.full_url, launcher.URL_AZURIOM_SKINS)
        self.assertEqual(requete.get_method(), "POST")
        self.assertIn(b'name="access_token"\r\n\r\ntest-access-token', requete.data)
        self.assertIn(b'name="skin"; filename="skin.png"', requete.data)
        self.assertIn(b"Content-Type: image/png\r\n\r\n" + png, requete.data)
        self.assertNotIn("test-access-token", requete.full_url)

    def test_upload_rejects_missing_token_before_network_call(self):
        app = launcher.LauncherApp.__new__(launcher.LauncherApp)
        with patch("launcher.urllib.request.urlopen") as urlopen:
            with self.assertRaisesRegex(RuntimeError, "jeton valide"):
                app.televerser_skin_azuriom("missing.png", None)
        urlopen.assert_not_called()

    def test_upload_explains_when_skin_api_is_unavailable(self):
        chemin = self.creer_skin()
        erreur = HTTPError(
            launcher.URL_AZURIOM_SKINS, 404, "Not Found", None, io.BytesIO()
        )
        app = launcher.LauncherApp.__new__(launcher.LauncherApp)
        with patch("launcher.urllib.request.urlopen", side_effect=erreur):
            with self.assertRaisesRegex(RuntimeError, "plugin Skin API"):
                app.televerser_skin_azuriom(chemin, "test-access-token")

    def test_avatar_fetch_uses_azurium_and_schedules_tk_update(self):
        image_buffer = io.BytesIO()
        Image.new("RGBA", (8, 8), (120, 80, 60, 255)).save(image_buffer, "PNG")

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return image_buffer.getvalue()

        class FakeRoot:
            def after(self, delay, callback):
                self.delay = delay
                self.callback = callback

        app = launcher.LauncherApp.__new__(launcher.LauncherApp)
        app.root = FakeRoot()
        app.received_image = None
        app.mettre_a_jour_apercus_skin = lambda image: setattr(
            app, "received_image", image
        )
        with patch(
            "launcher.urllib.request.urlopen", return_value=FakeResponse()
        ) as urlopen:
            app.charger_tete_skin("Test Player")

        requete = urlopen.call_args.args[0]
        self.assertIsInstance(requete, Request)
        self.assertEqual(
            requete.full_url,
            f"{launcher.URL_AZURIOM_SKIN_FACE}/Test%20Player.png",
        )
        self.assertEqual(app.root.delay, 0)
        self.assertIsNone(app.received_image)
        app.root.callback()
        self.assertEqual(app.received_image.size, (8, 8))


if __name__ == "__main__":
    unittest.main()
