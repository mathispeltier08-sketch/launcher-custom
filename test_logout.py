import io
import http.client
import json
import os
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

import launcher


class LogoutTests(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        self.session = os.path.join(self.dossier.name, "config", "session.json")
        self.app = launcher.LauncherApp.__new__(launcher.LauncherApp)
        self.app.root = Mock()
        self.app.config = {"pseudo": "Player"}
        self.app.access_token = None
        self.app.verrou_session = threading.Lock()
        self.app.generation_session = 0
        self.app.sauvegarder_config = Mock()
        self.app.afficher_bienvenue = Mock()
        self.patch_session = patch("launcher.FICHIER_SESSION_AUTH", self.session)
        self.patch_session.start()
        self.addCleanup(self.patch_session.stop)

    def ecrire_session(self, jeton):
        os.makedirs(os.path.dirname(self.session), exist_ok=True)
        with open(self.session, "w", encoding="utf-8") as session:
            json.dump({"access_token": jeton}, session)

    def test_logout_uses_memory_token_and_clears_local_state_before_thread(self):
        self.ecrire_session("saved-token")
        self.app.access_token = "memory-token"
        with patch("launcher.threading.Thread") as thread:
            self.app.se_deconnecter()

        self.assertFalse(os.path.exists(self.session))
        self.assertIsNone(self.app.access_token)
        self.assertEqual(self.app.config["pseudo"], "")
        self.app.sauvegarder_config.assert_called_once()
        self.app.afficher_bienvenue.assert_called_once()
        self.assertEqual(thread.call_args.kwargs["args"], ("memory-token",))
        self.assertTrue(thread.call_args.kwargs["daemon"])
        thread.return_value.start.assert_called_once()

    def test_logout_reads_saved_token_and_missing_session_skips_request(self):
        self.ecrire_session("saved-token")
        with patch("launcher.threading.Thread") as thread:
            self.app.se_deconnecter()
            self.assertEqual(thread.call_args.kwargs["args"], ("saved-token",))
            thread.reset_mock()
            self.app.se_deconnecter()
            thread.assert_not_called()
        self.assertFalse(os.path.exists(self.session))

    def test_logout_warning_if_local_cleanup_fails(self):
        self.ecrire_session("saved-token")
        self.app.sauvegarder_config.side_effect = OSError("sensitive details")
        with patch("launcher.threading.Thread") as thread, patch(
            "launcher.messagebox.showwarning"
        ) as warning:
            self.app.se_deconnecter()
        self.assertFalse(os.path.exists(self.session))
        self.assertEqual(self.app.config["pseudo"], "")
        self.app.afficher_bienvenue.assert_called_once()
        thread.return_value.start.assert_called_once()
        self.assertNotIn("sensitive details", str(warning.call_args))

    def test_logout_continues_if_session_cannot_be_removed(self):
        self.app.access_token = "memory-token"
        with patch("launcher.os.remove", side_effect=PermissionError("secret")), patch(
            "launcher.threading.Thread"
        ) as thread, patch("launcher.messagebox.showwarning") as warning:
            self.app.se_deconnecter()
        self.assertIsNone(self.app.access_token)
        self.assertEqual(self.app.config["pseudo"], "")
        self.app.sauvegarder_config.assert_called_once()
        self.app.afficher_bienvenue.assert_called_once()
        thread.return_value.start.assert_called_once()
        self.assertIn("supprimer", str(warning.call_args))
        self.assertNotIn("secret", str(warning.call_args))

    def test_unreadable_session_is_removed_without_network_request(self):
        os.makedirs(os.path.dirname(self.session), exist_ok=True)
        with open(self.session, "w", encoding="utf-8") as session:
            session.write("{invalid json")
        with patch("launcher.threading.Thread") as thread, patch(
            "launcher.messagebox.showwarning"
        ) as warning:
            self.app.se_deconnecter()
        self.assertFalse(os.path.exists(self.session))
        thread.assert_not_called()
        self.assertIn("Impossible de lire", str(warning.call_args))

    def test_remote_request_uses_bearer_and_does_not_read_response(self):
        reponse = Mock()
        with patch("launcher.urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value = reponse
            self.app.revoquer_session_azuriom("secret-token")
        requete = urlopen.call_args.args[0]
        self.assertEqual(requete.full_url, launcher.URL_AZURIOM_LOGOUT)
        self.assertEqual(requete.get_method(), "POST")
        self.assertEqual(requete.get_header("Authorization"), "Bearer secret-token")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 15)
        reponse.read.assert_not_called()
        self.app.root.after.assert_not_called()

    def test_remote_failure_schedules_safe_warning(self):
        for erreur in (
            URLError("secret-token"),
            HTTPError(launcher.URL_AZURIOM_LOGOUT, 500, "secret-token", None, None),
            http.client.BadStatusLine("secret-token"),
        ):
            with self.subTest(error=type(erreur).__name__), patch(
                "launcher.urllib.request.urlopen", side_effect=erreur
            ), patch("launcher.messagebox.showwarning") as warning:
                self.app.revoquer_session_azuriom("secret-token")
                callback = self.app.root.after.call_args.args[1]
                callback()
                self.assertNotIn("secret-token", str(warning.call_args))
                self.assertIn("révocation", str(warning.call_args))
            if isinstance(erreur, HTTPError):
                erreur.close()

    def test_pack_sync_does_not_restore_session_after_logout(self):
        self.ecrire_session("saved-token")
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as fichier:
            fichier.writestr("config/example.txt", "example")
        archive.seek(0)
        self.app.maj_statut = Mock()

        def telecharger(*_args, **_kwargs):
            self.app.se_deconnecter()
            return archive

        with patch("launcher.DOSSIER_JEU", self.dossier.name), patch(
            "launcher.urllib.request.urlopen", side_effect=telecharger
        ), patch("launcher.threading.Thread"):
            self.app.synchroniser_pack()
        self.assertFalse(os.path.exists(self.session))


if __name__ == "__main__":
    unittest.main()
