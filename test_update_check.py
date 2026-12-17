import io
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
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

    def test_api_refusal_falls_back_to_raw_manifest(self):
        manifeste = {
            "version": "9999.0.0",
            "downloads": {
                "windows": {
                    "url": "https://example.com/launcher.exe",
                    "sha256": "sha256:abc",
                }
            },
        }
        for code in (403, 429):
            with self.subTest(code=code):
                self.app.telecharger_mise_a_jour.reset_mock()
                refus = HTTPError(launcher.URL_UPDATE_JSON, code, "Refus", {}, None)
                with patch(
                    "launcher.urllib.request.urlopen",
                    side_effect=[refus, io.BytesIO(json.dumps(manifeste).encode())],
                ) as urlopen:
                    self.app.verifier_mise_a_jour()

                self.assertEqual(urlopen.call_count, 2)
                self.assertEqual(
                    urlopen.call_args_list[1].args[0].full_url,
                    launcher.URL_UPDATE_JSON_SECOURS,
                )
                self.app.telecharger_mise_a_jour.assert_called_once_with(
                    "9999.0.0", "https://example.com/launcher.exe", "sha256:abc", "windows"
                )

    def test_unrelated_http_error_does_not_use_fallback(self):
        erreur = HTTPError(launcher.URL_UPDATE_JSON, 404, "Not Found", {}, None)
        with patch("launcher.urllib.request.urlopen", side_effect=erreur) as urlopen:
            self.app.verifier_mise_a_jour()
        self.assertEqual(urlopen.call_count, 1)
        callback = self.app.root.after.call_args.args[1]
        with patch("launcher.messagebox.showerror") as montrer_erreur:
            callback()
        self.assertIn("404", montrer_erreur.call_args.args[1])

    def test_fallback_failure_is_shown_to_the_user(self):
        refus = HTTPError(launcher.URL_UPDATE_JSON, 429, "Refus", {}, None)
        with patch(
            "launcher.urllib.request.urlopen",
            side_effect=[refus, OSError("secours indisponible")],
        ):
            self.app.verifier_mise_a_jour()
        callback = self.app.root.after.call_args.args[1]
        with patch("launcher.messagebox.showerror") as montrer_erreur:
            callback()
        montrer_erreur.assert_called_once_with("Mise à jour", "secours indisponible")
        self.app.telecharger_mise_a_jour.assert_not_called()


if __name__ == "__main__":
    unittest.main()
