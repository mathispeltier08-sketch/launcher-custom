import io
import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import launcher


class UpdateCheckTests(unittest.TestCase):
    def setUp(self):
        self.app = launcher.LauncherApp.__new__(launcher.LauncherApp)
        self.app.root = Mock()
        self.app.chargement = Mock()
        self.app.maj_ecran_update = Mock()
        self.app.cle_plateforme_mise_a_jour = Mock(return_value="windows")
        self.app.telecharger_mise_a_jour = Mock()

    def test_new_manifest_is_detected_on_next_check_even_with_a_cache(self):
        serveur = {
            "version": launcher.VERSION_LAUNCHER,
            "downloads": {
                "windows": {
                    "url": "https://example.com/launcher.exe",
                    "sha256": "sha256:abc",
                }
            },
        }
        cache = {}
        requetes = []

        def repondre(requete, **_kwargs):
            requetes.append(requete)
            if requete.full_url not in cache:
                cache[requete.full_url] = json.dumps(serveur).encode("utf-8")
            return io.BytesIO(cache[requete.full_url])

        with patch("launcher.urllib.request.urlopen", side_effect=repondre):
            self.app.verifier_mise_a_jour()
            self.app.telecharger_mise_a_jour.assert_not_called()
            serveur["version"] = "9999.0.0"
            self.app.verifier_mise_a_jour()

        self.app.telecharger_mise_a_jour.assert_called_once_with(
            "9999.0.0", "https://example.com/launcher.exe", "sha256:abc", "windows"
        )
        self.assertNotEqual(requetes[0].full_url, requetes[1].full_url)
        for requete in requetes:
            url = urlsplit(requete.full_url)
            self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", launcher.URL_UPDATE_JSON)
            self.assertEqual(parse_qs(url.query)["ref"], ["main"])
            self.assertTrue(parse_qs(url.query)["check"][0])
            self.assertEqual(requete.get_header("Accept"), "application/vnd.github.raw+json")
            self.assertEqual(requete.get_header("Cache-control"), "no-cache, no-store")

    def test_request_failure_is_shown_to_the_user(self):
        with patch("launcher.urllib.request.urlopen", side_effect=OSError("réseau indisponible")):
            self.app.verifier_mise_a_jour()

        callback = self.app.root.after.call_args.args[1]
        with patch("launcher.messagebox.showerror") as montrer_erreur:
            callback()
        montrer_erreur.assert_called_once_with("Mise à jour", "réseau indisponible")
        self.app.telecharger_mise_a_jour.assert_not_called()


if __name__ == "__main__":
    unittest.main()
