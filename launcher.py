import os
import sys
import json
import re
import ssl
import shutil
import zipfile
import shlex
import urllib.request
import urllib.parse
import webbrowser
import io
import subprocess
import threading
import tempfile
import hashlib
import http.client
import uuid
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.cookiejar import CookieJar
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import certifi
import minecraft_launcher_lib
from PIL import Image, ImageTk, ImageEnhance

os.environ["SSL_CERT_FILE"] = certifi.where()
os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())

NOM_SERVEUR = "Manille et Mathis"
VERSION_MC = "1.12.2"
VERSION_LAUNCHER = "1.0.36"
URL_PACK_ZIP = "https://worldofdisneycraft.fr/packserveurs.zip"
URL_UPDATE_JSON = "https://api.github.com/repos/mathispeltier08-sketch/launcher-custom/contents/update.json"
URL_UPDATE_JSON_SECOURS = "https://raw.githubusercontent.com/mathispeltier08-sketch/launcher-custom/main/update.json"
URL_EVENEMENT_JSON = "https://raw.githubusercontent.com/mathispeltier08-sketch/launcher-custom/main/evenement.json"
URL_INSCRIPTION = "https://manille.djmathis.fr/user/register"
URL_AZURIOM_AUTH = "https://manille.djmathis.fr/api/auth/authenticate"
URL_AZURIOM_LOGOUT = "https://manille.djmathis.fr/api/auth/logout"
URL_AZURIOM_SKINS = "https://manille.djmathis.fr/api/skin-api/skins"
URL_AZURIOM_SKIN_FACE = "https://manille.djmathis.fr/api/skin-api/avatars/face"
URL_DISTANT_HORIZONS = "https://edge.forgecdn.net/files/9004/743/DistantHorizons-3.3.3-1.12.2-forge.jar"
NOM_DISTANT_HORIZONS = "DistantHorizons-3.3.3-1.12.2-forge.jar"
DOSSIER_NOM = ".manille-et-mathis"


class PageInscriptionAzuriom(HTMLParser):
    def __init__(self):
        super().__init__()
        self.token = None
        self.action = URL_INSCRIPTION

    def handle_starttag(self, tag, attrs):
        attributs = dict(attrs)
        if tag == "form" and attributs.get("method", "").upper() == "POST":
            self.action = urllib.parse.urljoin(
                URL_INSCRIPTION, attributs.get("action") or URL_INSCRIPTION
            )
        elif tag == "input" and attributs.get("name") == "_token":
            self.token = attributs.get("value")


def chemin_ressource(nom):
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, nom)


def obtenir_dossier_jeu():
    base = minecraft_launcher_lib.utils.get_minecraft_directory()
    return os.path.join(os.path.dirname(base), DOSSIER_NOM)


DOSSIER_JEU = obtenir_dossier_jeu()
FICHIER_CONFIG = os.path.join(DOSSIER_JEU, "launcher_config.json")
FICHIER_SESSION_AUTH = os.path.join(DOSSIER_JEU, "config", "manilleauth-session.json")


class BoutonArrondi(tk.Canvas):
    def __init__(self, parent, texte, commande, largeur=210, hauteur=44,
                 couleur="#2D684F", survol="#3F9271", texte_couleur="#FFFFFF",
                 rayon=18, police=("Segoe UI", 10, "bold")):
        super().__init__(parent, width=largeur, height=hauteur, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self.largeur, self.hauteur, self.rayon = largeur, hauteur, rayon
        self.couleur, self.survol = couleur, survol
        self.texte, self.commande, self.police = texte, commande, police
        self.texte_couleur = texte_couleur
        self.actif = True
        self._dessiner(couleur)
        self.bind("<Enter>", lambda e: self._dessiner(self.survol) if self.actif else None)
        self.bind("<Leave>", lambda e: self._dessiner(self.couleur) if self.actif else None)
        self.bind("<Button-1>", self._clic)

    def _forme(self, couleur):
        w, h, r = self.largeur, self.hauteur, self.rayon
        self.create_rectangle(r, 1, w-r, h-1, fill=couleur, outline="")
        self.create_rectangle(1, r, w-1, h-r, fill=couleur, outline="")
        self.create_oval(1, 1, 2*r, 2*r, fill=couleur, outline="")
        self.create_oval(w-2*r, 1, w-1, 2*r, fill=couleur, outline="")
        self.create_oval(1, h-2*r, 2*r, h-1, fill=couleur, outline="")
        self.create_oval(w-2*r, h-2*r, w-1, h-1, fill=couleur, outline="")

    def _dessiner(self, couleur):
        self.delete("all")
        self._forme(couleur if self.actif else "#3D4D4B")
        self.create_text(self.largeur/2, self.hauteur/2, text=self.texte,
                         fill=self.texte_couleur if self.actif else "#A5B6B0",
                         font=self.police)

    def _clic(self, event=None):
        if self.actif and self.commande:
            self._dessiner("#C38D3C")
            self.after(90, lambda: self._dessiner(self.survol))
            self.commande()

    def configurer(self, texte=None, actif=None):
        if texte is not None:
            self.texte = texte
        if actif is not None:
            self.actif = actif
        self._dessiner(self.couleur)


class LauncherApp:
    def __init__(self, root):
        self.root = root
        self.root.title(NOM_SERVEUR)
        self.root.geometry("1000x640")
        self.root.minsize(860, 560)
        self.root.configure(bg="#0C151D")

        ico = chemin_ressource("icone.ico")
        if os.path.exists(ico):
            try: self.root.iconbitmap(ico)
            except Exception: pass

        self.config = self.charger_config()
        self.access_token = None
        self.verrou_session = threading.Lock()
        self.generation_session = 0
        self.fond_original = None
        self.fond_tk = None
        self.logo_tk = None
        self.avatar_tk = None
        self.skin_actuel_tk = None
        self.bg_interface_label = None
        self.zone_background = None
        self.contenu_background = None
        self.page_active = "jouer"
        self.cible_evenement = None
        self.apres_decompte = None
        self.inscription_en_cours = False
        self.apres_animation_inscription = None

        self.canvas = tk.Canvas(root, bg="#0C151D", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.charger_images()

        self.interface = tk.Frame(self.canvas, bg="#14212A")
        self.fenetre_interface = self.canvas.create_window(0, 0, anchor="nw", window=self.interface)
        self.root.bind("<Configure>", self.redimensionner)

        if self.config.get("pseudo", "").strip():
            self.afficher_interface_connectee()
        else:
            self.afficher_bienvenue()

        self.creer_ecran_chargement()
        self.root.after(250, self.demarrer_verification_mise_a_jour)

    def charger_images(self):
        fond = chemin_ressource("fond_survie_noel.png")
        logo = chemin_ressource("logo.png")
        if os.path.exists(fond):
            image = Image.open(fond).convert("RGB")
            self.fond_original = ImageEnhance.Brightness(image).enhance(0.42)
        if os.path.exists(logo):
            image = Image.open(logo).convert("RGBA")
            image.thumbnail((220, 130), Image.Resampling.LANCZOS)
            self.logo_tk = ImageTk.PhotoImage(image)

    def redimensionner(self, event=None):
        w, h = max(1, self.root.winfo_width()), max(1, self.root.winfo_height())
        self.canvas.itemconfig(self.fenetre_interface, width=w, height=h)
        if self.fond_original:
            ratio = max(w/self.fond_original.width, h/self.fond_original.height)
            taille = (int(self.fond_original.width*ratio), int(self.fond_original.height*ratio))
            img = self.fond_original.resize(taille, Image.Resampling.LANCZOS)
            x, y = max(0, (img.width-w)//2), max(0, (img.height-h)//2)
            img = img.crop((x, y, x+w, y+h))
            self.fond_tk = ImageTk.PhotoImage(img)
            if hasattr(self, "fond_id"):
                self.canvas.itemconfig(self.fond_id, image=self.fond_tk)
            else:
                self.fond_id = self.canvas.create_image(0, 0, anchor="nw", image=self.fond_tk)
                self.canvas.tag_lower(self.fond_id)
            if self.bg_interface_label is not None and self.bg_interface_label.winfo_exists():
                self.bg_interface_label.config(image=self.fond_tk)
            if self.zone_background is not None and self.zone_background.winfo_exists():
                self.zone_background.config(image=self.fond_tk)
            if self.contenu_background is not None and self.contenu_background.winfo_exists():
                self.contenu_background.config(image=self.fond_tk)

    def vider_interface(self):
        if self.apres_decompte:
            try: self.root.after_cancel(self.apres_decompte)
            except Exception: pass
            self.apres_decompte = None
        if self.apres_animation_inscription:
            try: self.root.after_cancel(self.apres_animation_inscription)
            except Exception: pass
            self.apres_animation_inscription = None
        for widget in self.interface.winfo_children():
            widget.destroy()

    def logo(self, parent, pady=(20, 20)):
        if self.logo_tk:
            tk.Label(parent, image=self.logo_tk, bg=parent.cget("bg"), bd=0).pack(pady=pady)

    def afficher_bienvenue(self):
        self.inscription_en_cours = False
        self.vider_interface()
        panneau = tk.Frame(self.interface, bg="#17262D", highlightthickness=1,
                           highlightbackground="#3E6056")
        panneau.place(relx=.5, rely=.5, anchor="center", width=420, height=510)
        self.logo(panneau, (24, 16))
        tk.Label(panneau, text="Connexion à votre compte Manille et Mathis",
                 font=("Segoe UI", 10), bg="#17262D", fg="#C4DAD0").pack(pady=(0, 14))
        tk.Label(panneau, text="PSEUDO OU ADRESSE E-MAIL",
                 font=("Segoe UI", 10, "bold"), bg="#17262D", fg="#FFFFFF",
                 anchor="w").pack(fill="x", padx=54, pady=(0, 5))
        self.entree_pseudo = tk.Entry(panneau, font=("Segoe UI", 13), justify="left",
            bg="#26373B", fg="#FFFFFF", insertbackground="#FFFFFF", relief="flat",
            highlightthickness=1, highlightbackground="#46625B", highlightcolor="#A6C98C")
        self.entree_pseudo.pack(ipady=10, ipadx=12, padx=54, fill="x", pady=(0, 12))
        tk.Label(panneau, text="MOT DE PASSE",
                 font=("Segoe UI", 10, "bold"), bg="#17262D", fg="#FFFFFF",
                 anchor="w").pack(fill="x", padx=54, pady=(0, 5))
        self.entree_mot_de_passe = tk.Entry(panneau, font=("Segoe UI", 13),
            justify="left", show="•", bg="#26373B", fg="#FFFFFF",
            insertbackground="#FFFFFF", relief="flat", highlightthickness=1,
            highlightbackground="#46625B", highlightcolor="#A6C98C")
        self.entree_mot_de_passe.pack(ipady=10, ipadx=12, padx=54, fill="x", pady=(0, 20))
        self.entree_pseudo.bind("<Return>", lambda e: self.entree_mot_de_passe.focus_set())
        self.entree_mot_de_passe.bind("<Return>", lambda e: self.se_connecter())
        BoutonArrondi(panneau, "●  Se connecter", self.se_connecter, largeur=290,
                      couleur="#30745A", survol="#3F9271").pack(pady=(0, 10))
        BoutonArrondi(panneau, "＋  Inscription", self.afficher_inscription,
                      largeur=290, couleur="#26383B", survol="#35564C").pack()

    def afficher_inscription(self):
        self.vider_interface()
        panneau = tk.Frame(
            self.interface, bg="#17262D", highlightthickness=1,
            highlightbackground="#3E6056",
        )
        panneau.place(relx=.5, rely=.5, anchor="center", width=460, height=560)
        self.logo(panneau, (8, 4))
        tk.Label(
            panneau, text="Créer ton compte",
            font=("Segoe UI", 20, "bold"), bg="#17262D", fg="#FFFFFF",
        ).pack(pady=(0, 5))
        self.etiquette_etape_inscription = tk.Label(
            panneau, text="", font=("Segoe UI", 9), bg="#17262D",
            fg="#C4DAD0",
        )
        self.etiquette_etape_inscription.pack()
        self.barre_etape_inscription = tk.Canvas(
            panneau, width=300, height=5, bg="#29423D", highlightthickness=0,
        )
        self.barre_etape_inscription.pack(pady=(8, 10))
        self.barre_etape_inscription_id = (
            self.barre_etape_inscription.create_rectangle(
                0, 0, 100, 5, fill="#A6C98C", outline=""
            )
        )
        self.titre_etape_inscription = tk.Label(
            panneau, text="", font=("Segoe UI", 17, "bold"),
            bg="#17262D", fg="#FFFFFF",
        )
        self.titre_etape_inscription.pack(pady=(0, 8))
        self.zone_etape_inscription = tk.Frame(panneau, bg="#17262D")
        self.zone_etape_inscription.pack(fill="both", expand=True)
        BoutonArrondi(
            panneau, "← Retour à la connexion", self.afficher_bienvenue,
            largeur=290, couleur="#26383B", survol="#35564C",
        ).pack()
        self.pseudo_inscription = ""
        self.mot_de_passe_inscription = ""
        self.skin_inscription_path = None
        self.afficher_etape_inscription(1)

    def afficher_champ_inscription(self, parent, etiquette, masque=None):
        tk.Label(
            parent, text=etiquette.upper(),
            font=("Segoe UI", 9, "bold"), bg="#17262D", fg="#FFFFFF",
        ).pack(anchor="w", pady=(0, 5))
        champ = tk.Entry(
            parent, font=("Segoe UI", 12), show=masque or "",
            bg="#26373B", fg="#FFFFFF", insertbackground="#FFFFFF",
            relief="flat", highlightthickness=1,
            highlightbackground="#46625B", highlightcolor="#A6C98C",
        )
        champ.pack(ipady=8, fill="x", pady=(0, 14))
        return champ

    def afficher_etape_inscription(self, etape):
        if self.apres_animation_inscription:
            try: self.root.after_cancel(self.apres_animation_inscription)
            except Exception: pass
            self.apres_animation_inscription = None
        self.inscription_etape = etape
        self.etiquette_etape_inscription.config(text=f"Étape {etape} sur 4")
        self.barre_etape_inscription.coords(
            self.barre_etape_inscription_id, 0, 0, etape * 75, 5
        )
        for widget in self.zone_etape_inscription.winfo_children():
            widget.destroy()

        contenu = tk.Frame(self.zone_etape_inscription, bg="#17262D")
        contenu.place(relx=.5, x=20, y=0, anchor="n", width=330)
        if etape == 1:
            self.titre_etape_inscription.config(text="Quel est ton pseudo ?")
            self.entree_inscription_pseudo = self.afficher_champ_inscription(
                contenu, "Pseudo (3 à 16 lettres, chiffres ou _)",
            )
            bouton = BoutonArrondi(
                contenu, "Continuer", self.valider_pseudo_inscription,
                largeur=290, couleur="#30745A", survol="#3F9271",
            )
            bouton.pack(pady=(0, 8))
            self.entree_inscription_pseudo.bind(
                "<Return>", lambda e: self.valider_pseudo_inscription()
            )
            self.entree_inscription_pseudo.focus_set()
        elif etape == 2:
            self.titre_etape_inscription.config(
                text=f"Bienvenue, {self.pseudo_inscription} !"
            )
            self.entree_inscription_mot_de_passe = self.afficher_champ_inscription(
                contenu, "Choisis ton mot de passe", "•",
            )
            bouton = BoutonArrondi(
                contenu, "Continuer", self.valider_mot_de_passe_inscription,
                largeur=290, couleur="#30745A", survol="#3F9271",
            )
            bouton.pack(pady=(0, 8))
            BoutonArrondi(
                contenu, "← Modifier le pseudo",
                lambda: self.afficher_etape_inscription(1),
                largeur=290, couleur="#26383B", survol="#35564C",
            ).pack()
            self.entree_inscription_mot_de_passe.bind(
                "<Return>", lambda e: self.valider_mot_de_passe_inscription()
            )
            self.entree_inscription_mot_de_passe.focus_set()
        elif etape == 3:
            self.titre_etape_inscription.config(
                text="Confirme ton mot de passe"
            )
            self.entree_confirmation_mot_de_passe = (
                self.afficher_champ_inscription(
                    contenu, "Retape ton mot de passe", "•",
                )
            )
            BoutonArrondi(
                contenu, "Continuer", self.valider_confirmation_inscription,
                largeur=290, couleur="#30745A", survol="#3F9271",
            ).pack(pady=(0, 8))
            BoutonArrondi(
                contenu, "← Retour au mot de passe",
                lambda: self.afficher_etape_inscription(2),
                largeur=290, couleur="#26383B", survol="#35564C",
            ).pack()
            self.entree_confirmation_mot_de_passe.bind(
                "<Return>", lambda e: self.valider_confirmation_inscription()
            )
            self.entree_confirmation_mot_de_passe.focus_set()
        else:
            self.titre_etape_inscription.config(text="Ajouter un skin ?")
            tk.Label(
                contenu,
                text="Ajoute un skin PNG ou passe cette étape.",
                font=("Segoe UI", 9), bg="#17262D", fg="#C4DAD0",
                wraplength=310, justify="center",
            ).pack(pady=(0, 6))
            selection_skin = tk.Frame(contenu, bg="#17262D")
            selection_skin.pack(fill="x", pady=(0, 8))
            self.apercu_skin_inscription = tk.Label(
                selection_skin, text="",
                bg="#17262D", fg="#C4DAD0",
            )
            self.apercu_skin_inscription.pack(side="left", padx=(4, 10))
            commandes_skin = tk.Frame(selection_skin, bg="#17262D")
            commandes_skin.pack(side="left", fill="x", expand=True)
            self.etiquette_skin_inscription = tk.Label(
                commandes_skin, text="Aucun fichier sélectionné",
                font=("Segoe UI", 9), bg="#17262D", fg="#C4DAD0",
                wraplength=185,
            )
            self.etiquette_skin_inscription.pack(pady=(0, 4))
            BoutonArrondi(
                commandes_skin, "Choisir un skin PNG",
                lambda: self.selectionner_skin_png(
                    "skin_inscription_path",
                    self.etiquette_skin_inscription,
                    self.apercu_skin_inscription,
                    "skin_inscription_apercu_tk",
                ),
                largeur=190, hauteur=40, couleur="#26383B", survol="#35564C",
            ).pack()
            choix_inscription = tk.Frame(contenu, bg="#17262D")
            choix_inscription.pack(pady=(0, 6))
            self.bouton_creer_compte = BoutonArrondi(
                choix_inscription, "Créer avec ce skin",
                lambda: self.soumettre_inscription(avec_skin=True),
                largeur=155, hauteur=40,
                couleur="#30745A", survol="#3F9271",
            )
            self.bouton_creer_compte.pack(side="left", padx=(0, 6))
            self.bouton_creer_compte.configurer(
                actif=bool(self.skin_inscription_path)
            )
            BoutonArrondi(
                choix_inscription, "Passer cette étape",
                lambda: self.soumettre_inscription(avec_skin=False),
                largeur=155, hauteur=40,
                couleur="#26383B", survol="#35564C",
            ).pack(side="left")
            BoutonArrondi(
                contenu, "← Retour à la confirmation",
                lambda: self.afficher_etape_inscription(3),
                largeur=290, hauteur=40, couleur="#26383B", survol="#35564C",
            ).pack()

        self.animer_etape_inscription(contenu)

    def animer_etape_inscription(self, contenu):
        def deplacer(decalage):
            if not contenu.winfo_exists():
                return
            contenu.place_configure(x=decalage)
            if decalage > 0:
                self.apres_animation_inscription = self.root.after(
                    16, lambda: deplacer(max(0, decalage - 4))
                )
            else:
                self.apres_animation_inscription = None

        deplacer(20)

    def valider_pseudo_inscription(self):
        pseudo = self.entree_inscription_pseudo.get().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", pseudo):
            messagebox.showwarning(
                "Inscription",
                "Le pseudo doit contenir 3 à 16 lettres sans accent, chiffres ou tirets bas.",
                parent=self.root,
            )
            return
        self.pseudo_inscription = pseudo
        self.afficher_etape_inscription(2)

    def valider_mot_de_passe_inscription(self):
        mot_de_passe = self.entree_inscription_mot_de_passe.get()
        if not mot_de_passe:
            messagebox.showwarning(
                "Inscription", "Entre un mot de passe.", parent=self.root
            )
            return
        self.mot_de_passe_inscription = mot_de_passe
        self.afficher_etape_inscription(3)

    def valider_confirmation_inscription(self):
        if self.entree_confirmation_mot_de_passe.get() != self.mot_de_passe_inscription:
            messagebox.showwarning(
                "Inscription", "Les mots de passe ne correspondent pas.",
                parent=self.root,
            )
            return
        self.afficher_etape_inscription(4)

    def soumettre_inscription(self, avec_skin=True):
        if self.inscription_en_cours:
            return
        pseudo = self.pseudo_inscription
        mot_de_passe = self.mot_de_passe_inscription
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", pseudo):
            messagebox.showwarning(
                "Inscription",
                "Le pseudo doit contenir 3 à 16 lettres sans accent, chiffres ou tirets bas.",
                parent=self.root,
            )
            return
        if not mot_de_passe:
            messagebox.showwarning(
                "Inscription", "Entre un mot de passe.", parent=self.root
            )
            return
        skin_path = self.skin_inscription_path if avec_skin else None
        if avec_skin and not skin_path:
            messagebox.showwarning(
                "Inscription", "Choisis un skin PNG ou passe cette étape.",
                parent=self.root,
            )
            return

        self.inscription_en_cours = True
        self.bouton_creer_compte.configurer("Création du compte…", actif=False)
        threading.Thread(
            target=self.creer_compte_et_connecter,
            args=(pseudo, mot_de_passe, skin_path),
            daemon=True,
        ).start()

    @staticmethod
    def email_inscription(pseudo):
        return f"{pseudo}@djmathis.fr"

    @staticmethod
    def creer_compte_azuriom(pseudo, mot_de_passe):
        cookies = CookieJar()
        client = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cookies)
        )
        entetes = {
            "Accept": "text/html,application/xhtml+xml",
            "User-Agent": "Manille-et-Mathis-Launcher",
        }
        requete_page = urllib.request.Request(URL_INSCRIPTION, headers=entetes)
        with client.open(requete_page, timeout=20) as reponse:
            page = reponse.read().decode(
                reponse.headers.get_content_charset() or "utf-8", errors="replace"
            )
        formulaire = PageInscriptionAzuriom()
        formulaire.feed(page)
        if not formulaire.token:
            raise RuntimeError(
                "La page d’inscription Azuriom n’a pas fourni de jeton CSRF."
            )

        donnees = urllib.parse.urlencode({
            "_token": formulaire.token,
            "name": pseudo,
            "email": LauncherApp.email_inscription(pseudo),
            "password": mot_de_passe,
            "password_confirmation": mot_de_passe,
        }).encode("utf-8")
        requete = urllib.request.Request(
            formulaire.action,
            data=donnees,
            headers={
                **entetes,
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": URL_INSCRIPTION,
            },
            method="POST",
        )
        # Azuriom must derive the client IP from the HTTPS connection or its
        # trusted proxy headers, not from a spoofable header supplied by the launcher.
        try:
            with client.open(requete, timeout=20) as reponse:
                url_finale = reponse.geturl()
        except urllib.error.HTTPError as erreur:
            if erreur.code not in (301, 302, 303, 307, 308):
                raise RuntimeError(
                    f"Azuriom a refusé l’inscription (HTTP {erreur.code})."
                ) from erreur
            url_finale = erreur.headers.get("Location", formulaire.action)
        if (urllib.parse.urlparse(url_finale).path.rstrip("/")
                == urllib.parse.urlparse(URL_INSCRIPTION).path.rstrip("/")):
            raise RuntimeError(
                "Azuriom a refusé l’inscription. Vérifie que le pseudo est "
                "disponible et que le mot de passe respecte les critères du site."
            )
        return LauncherApp.email_inscription(pseudo)

    def creer_compte_et_connecter(self, pseudo, mot_de_passe, skin_path=None):
        try:
            email = self.creer_compte_azuriom(pseudo, mot_de_passe)
        except Exception as erreur:
            detail = str(erreur)
            self.root.after(
                0, lambda: self.echec_inscription(detail)
            )
            return
        self.authentifier_azuriom(
            email, mot_de_passe, inscription=True, skin_path=skin_path,
            pseudo_inscription=pseudo,
        )

    def echec_inscription(self, detail):
        self.inscription_en_cours = False
        if (hasattr(self, "bouton_creer_compte")
                and self.bouton_creer_compte.winfo_exists()):
            self.bouton_creer_compte.configurer("Réessayer", actif=True)
        messagebox.showerror("Inscription impossible", detail, parent=self.root)

    def se_connecter(self):
        identifiant = self.entree_pseudo.get().strip()
        mot_de_passe = self.entree_mot_de_passe.get()
        if not identifiant or not mot_de_passe:
            messagebox.showwarning("Connexion", "Entrez votre pseudo ou email et votre mot de passe.")
            return
        threading.Thread(
            target=self.authentifier_azuriom,
            args=(identifiant, mot_de_passe, None),
            daemon=True,
        ).start()

    def authentifier_azuriom(
        self, identifiant, mot_de_passe, code_2fa=None, inscription=False,
        skin_path=None, pseudo_inscription=None,
    ):
        try:
            donnees = {"email": identifiant, "password": mot_de_passe}
            if code_2fa:
                donnees["code"] = code_2fa
            corps = json.dumps(donnees).encode("utf-8")
            requete = urllib.request.Request(
                URL_AZURIOM_AUTH,
                data=corps,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "Manille-et-Mathis-Launcher",
                },
                method="POST",
            )
            contexte = ssl.create_default_context(cafile=certifi.where())
            try:
                with urllib.request.urlopen(requete, context=contexte, timeout=15) as reponse:
                    resultat = json.loads(reponse.read().decode("utf-8"))
            except urllib.error.HTTPError as erreur:
                contenu = erreur.read().decode("utf-8", errors="replace")
                try:
                    resultat = json.loads(contenu)
                except Exception:
                    resultat = {"status": "error", "message": "Connexion refusée."}

            if resultat.get("status") == "pending" and (
                resultat.get("reason") == "2fa" or resultat.get("requires2fa")
            ):
                self.root.after(0, lambda: self.demander_code_2fa(identifiant, mot_de_passe))
                return

            pseudo = str(resultat.get("username", "")).strip()
            if not pseudo or resultat.get("status") == "error":
                message = resultat.get("message", "Pseudo ou mot de passe incorrect.")
                raise RuntimeError(message)
            self.access_token = resultat.get("access_token")

            # Le mot de passe n'est jamais enregistré. La réponse AzAuth est déposée
            # temporairement pour le mod client, qui la charge puis supprime le fichier.
            os.makedirs(os.path.dirname(FICHIER_SESSION_AUTH), exist_ok=True)
            with open(FICHIER_SESSION_AUTH, "w", encoding="utf-8") as session:
                json.dump(resultat, session, ensure_ascii=False)
            try:
                os.chmod(FICHIER_SESSION_AUTH, 0o600)
            except OSError:
                pass

            erreur_skin = None
            if inscription and skin_path:
                try:
                    self.televerser_skin_azuriom(
                        skin_path, resultat.get("access_token")
                    )
                except Exception as erreur:
                    erreur_skin = (
                        "Le compte a été créé, mais le skin n’a pas pu être envoyé. "
                        f"Tu pourras réessayer depuis le menu Skin.\n\n{erreur}"
                    )

            self.config["pseudo"] = pseudo
            self.sauvegarder_config()
            def afficher_resultat_connexion():
                self.afficher_interface_connectee()
                if erreur_skin:
                    messagebox.showwarning(
                        "Skin non envoyé", erreur_skin, parent=self.root
                    )
            self.root.after(0, afficher_resultat_connexion)
        except Exception as erreur:
            detail = str(erreur)
            if inscription:
                pseudo = pseudo_inscription or identifiant
                detail = (
                    "Le compte a été créé, mais la connexion automatique a échoué. "
                    f"Essaie de te connecter avec le pseudo {pseudo}.\n\n{detail}"
                )
                self.root.after(
                    0, lambda: self.echec_authentification_inscription(detail)
                )
                return
            self.root.after(
                0, lambda: messagebox.showerror(
                    "Connexion impossible", detail, parent=self.root
                )
            )

    def echec_authentification_inscription(self, detail):
        self.inscription_en_cours = False
        if (hasattr(self, "bouton_creer_compte")
                and self.bouton_creer_compte.winfo_exists()):
            self.bouton_creer_compte.configurer("Compte créé", actif=False)
        messagebox.showerror(
            "Connexion impossible", detail, parent=self.root
        )

    def demander_code_2fa(self, identifiant, mot_de_passe):
        code = simpledialog.askstring(
            "Double authentification",
            "Entrez le code de double authentification :",
            parent=self.root,
        )
        if code:
            threading.Thread(
                target=self.authentifier_azuriom,
                args=(identifiant, mot_de_passe, code.strip()),
                daemon=True,
            ).start()

    def afficher_interface_connectee(self):
        self.inscription_en_cours = False
        self.vider_interface()
        self.interface.configure(bg="#111C24")
        self.bg_interface_label = tk.Label(self.interface, image=self.fond_tk, bg="#111C24", bd=0)
        self.bg_interface_label.place(x=0, y=0, relwidth=1, relheight=1)

        self.sidebar = tk.Frame(self.interface, bg="#17262D", width=245, highlightthickness=1, highlightbackground="#334541")
        self.sidebar.pack_propagate(False)
        self.sidebar.pack(side="left", fill="y")
        self.logo(self.sidebar, (20, 18))

        pseudo = self.config.get("pseudo", "")
        self.profil_frame = tk.Frame(self.sidebar, bg="#17262D")
        self.profil_frame.pack(pady=(0, 18))
        cadre_avatar = tk.Frame(self.profil_frame, bg="#17262D", width=52, height=52)
        cadre_avatar.pack(side="left", padx=(0, 10))
        cadre_avatar.pack_propagate(False)
        self.avatar_label = tk.Label(cadre_avatar, bg="#17262D", bd=0, compound="center")
        self.avatar_label.pack(fill="both", expand=True)
        tk.Label(self.profil_frame, text=pseudo, font=("Segoe UI", 13, "bold"),
                 bg="#17262D", fg="#FFFFFF").pack(side="left")
        threading.Thread(target=self.charger_tete_skin, args=(pseudo,), daemon=True).start()

        BoutonArrondi(self.sidebar, "⌂  Accueil", lambda: self.changer_page("jouer"),
                      couleur="#26383B", survol="#35564C").pack(pady=5)
        BoutonArrondi(self.sidebar, "⚙  Paramètres", lambda: self.changer_page("parametres"),
                      couleur="#26383B", survol="#35564C").pack(pady=5)
        BoutonArrondi(self.sidebar, "🎨  Skin", lambda: self.changer_page("skin"),
                      couleur="#26383B", survol="#35564C").pack(pady=5)
        BoutonArrondi(self.sidebar, "↪  Se déconnecter", self.se_deconnecter,
                      couleur="#26383B", survol="#873F3D").pack(side="bottom", pady=24)

        self.zone_droite = tk.Frame(self.interface, bg="#111C24")
        self.zone_droite.pack(side="left", fill="both", expand=True)
        self.zone_background = tk.Label(self.zone_droite, image=self.fond_tk, bg="#111C24", bd=0)
        self.zone_background.place(x=0, y=0, relwidth=1, relheight=1)
        self.contenu = tk.Frame(self.zone_droite, bg="#111C24", highlightthickness=0)
        self.contenu.pack(fill="both", expand=True, padx=52, pady=(52, 126))

        self.footer = tk.Frame(self.zone_droite, bg="#17262D", height=88)
        self.footer.pack(fill="x", side="bottom")
        self.footer.pack_propagate(False)
        self.label_statut = tk.Label(self.footer, text="", font=("Segoe UI", 9),
                                     bg="#17262D", fg="#C4DAD0")
        self.label_statut.pack(side="left", padx=28)
        self.btn_jouer = BoutonArrondi(self.footer, "▶  Jouer", self.demarrer_lancement,
                                       largeur=220, hauteur=48, couleur="#30745A",
                                       survol="#3F9271", rayon=20,
                                       police=("Segoe UI", 12, "bold"))
        self.btn_jouer.pack(side="right", padx=30, pady=20)
        self.changer_page("jouer")

    def changer_page(self, page):
        self.page_active = page
        for widget in self.contenu.winfo_children():
            widget.destroy()
        self.contenu_background = tk.Label(
            self.contenu, image=self.fond_tk, bg="#111C24", bd=0
        )
        self.contenu_background.place(x=0, y=0, relwidth=1, relheight=1)
        if page == "jouer":
            self.afficher_page_jouer()
        elif page == "parametres":
            self.afficher_page_parametres()
        elif page == "skin":
            self.afficher_page_skin()

    def charger_tete_skin(self, pseudo):
        try:
            nom = urllib.parse.quote(pseudo, safe="")
            url = f"{URL_AZURIOM_SKIN_FACE}/{nom}.png"
            req = urllib.request.Request(
                url, headers={"Accept": "image/png", "User-Agent": "Manille-et-Mathis-Launcher"}
            )
            contexte = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(req, context=contexte, timeout=15) as reponse:
                image = Image.open(io.BytesIO(reponse.read())).convert("RGBA")
            self.root.after(
                0, lambda image=image: self.mettre_a_jour_apercus_skin(image)
            )
        except urllib.error.HTTPError as erreur:
            detail = (
                "L’API de skins Azurium est introuvable (HTTP 404)."
                if erreur.code == 404 else
                f"Azurium n’a pas pu charger le skin (HTTP {erreur.code})."
            )
            self.root.after(0, lambda detail=detail: self.afficher_erreur_chargement_skin(detail))
        except Exception as erreur:
            detail = f"Impossible de charger le skin Azurium : {erreur}"
            self.root.after(0, lambda detail=detail: self.afficher_erreur_chargement_skin(detail))

    def mettre_a_jour_apercus_skin(self, image):
        image_avatar = image.resize((48, 48), Image.Resampling.NEAREST)
        image_page = image.resize((112, 112), Image.Resampling.NEAREST)
        self.avatar_tk = ImageTk.PhotoImage(image_avatar)
        self.skin_actuel_tk = ImageTk.PhotoImage(image_page)
        if hasattr(self, "avatar_label") and self.avatar_label.winfo_exists():
            self.avatar_label.config(image=self.avatar_tk)
        if hasattr(self, "skin_actuel_label") and self.skin_actuel_label.winfo_exists():
            self.skin_actuel_label.config(image=self.skin_actuel_tk, text="")
        if hasattr(self, "skin_statut_label") and self.skin_statut_label.winfo_exists():
            self.skin_statut_label.config(text="Skin Azurium chargé.")

    def afficher_erreur_chargement_skin(self, detail):
        if hasattr(self, "skin_statut_label") and self.skin_statut_label.winfo_exists():
            self.skin_statut_label.config(text=detail)

    @staticmethod
    def valider_skin_png(chemin):
        try:
            if os.path.getsize(chemin) > 2 * 1024 * 1024:
                raise ValueError("Le fichier PNG doit faire moins de 2 Mo.")
            with Image.open(chemin) as image:
                if image.format != "PNG":
                    raise ValueError("Choisis un fichier PNG.")
                if image.size not in ((64, 64), (64, 32)):
                    raise ValueError(
                        "Le skin doit mesurer 64×64 ou 64×32 pixels."
                    )
                image.verify()
        except (OSError, SyntaxError) as erreur:
            raise ValueError("Le fichier sélectionné n’est pas un PNG valide.") from erreur

    def selectionner_skin_png(self, attribut_chemin, etiquette, apercu, attribut_image):
        chemin = filedialog.askopenfilename(
            parent=self.root,
            title="Choisir un skin Minecraft",
            filetypes=(("Skin Minecraft (PNG)", "*.png"),),
        )
        if not chemin:
            return
        try:
            self.valider_skin_png(chemin)
            with Image.open(chemin) as image:
                image = image.convert("RGBA")
                image.thumbnail((220, 70), Image.Resampling.NEAREST)
                photo = ImageTk.PhotoImage(image)
        except (OSError, ValueError) as erreur:
            messagebox.showwarning("Skin invalide", str(erreur), parent=self.root)
            return
        setattr(self, attribut_chemin, chemin)
        setattr(self, attribut_image, photo)
        etiquette.config(text=os.path.basename(chemin))
        apercu.config(image=photo, text="")
        if attribut_chemin == "skin_inscription_path":
            self.bouton_creer_compte.configurer(actif=True)
        elif hasattr(self, "bouton_televerser_skin"):
            self.bouton_televerser_skin.configurer(actif=True)

    def afficher_page_skin(self):
        self.skin_path_selectionne = None
        panneau = tk.Frame(self.contenu, bg="#17262D")
        panneau.place(relx=.5, rely=.5, anchor="center", width=500, height=440)
        tk.Label(
            panneau, text="Skin Azurium", font=("Segoe UI", 22, "bold"),
            bg="#17262D", fg="#FFFFFF",
        ).pack(pady=(16, 8))
        tk.Label(
            panneau, text="Skin actuel",
            font=("Segoe UI", 11, "bold"), bg="#17262D", fg="#C4DAD0",
        ).pack()
        self.skin_actuel_label = tk.Label(
            panneau, image=self.skin_actuel_tk or "",
            text="" if self.skin_actuel_tk else "Chargement du skin…",
            compound="top", bg="#17262D", fg="#C4DAD0",
        )
        self.skin_actuel_label.pack(pady=(4, 4))
        self.skin_statut_label = tk.Label(
            panneau, text="Charge le skin actuel ou sélectionne un fichier PNG.",
            font=("Segoe UI", 9), bg="#17262D", fg="#C4DAD0",
            wraplength=430,
        )
        self.skin_statut_label.pack(pady=(0, 6))
        self.skin_fichier_label = tk.Label(
            panneau, text="Aucun fichier sélectionné",
            font=("Segoe UI", 9), bg="#17262D", fg="#C4DAD0",
        )
        self.skin_fichier_label.pack(pady=(0, 3))
        self.skin_fichier_apercu = tk.Label(panneau, text="", bg="#17262D")
        self.skin_fichier_apercu.pack(pady=(0, 4))
        BoutonArrondi(
            panneau, "Choisir un skin PNG",
            lambda: self.selectionner_skin_png(
                "skin_path_selectionne",
                self.skin_fichier_label,
                self.skin_fichier_apercu,
                "skin_fichier_apercu_tk",
            ),
            largeur=260, couleur="#26383B", survol="#35564C",
        ).pack(pady=(0, 6))
        self.bouton_televerser_skin = BoutonArrondi(
            panneau, "Envoyer sur Azurium", self.envoyer_skin_selectionne,
            largeur=260, couleur="#30745A", survol="#3F9271",
        )
        self.bouton_televerser_skin.pack(pady=(0, 8))
        self.bouton_televerser_skin.configurer(actif=False)
        threading.Thread(
            target=self.charger_tete_skin,
            args=(self.config.get("pseudo", ""),),
            daemon=True,
        ).start()

    def obtenir_jeton_azuriom(self):
        jeton = getattr(self, "access_token", None)
        if jeton:
            return jeton
        try:
            with open(FICHIER_SESSION_AUTH, "r", encoding="utf-8") as session:
                donnees = json.load(session)
                jeton = donnees.get("access_token") if isinstance(donnees, dict) else None
        except (OSError, ValueError):
            jeton = None
        if not jeton:
            raise RuntimeError(
                "Reconnecte-toi au launcher pour envoyer un skin."
            )
        self.access_token = jeton
        return jeton

    def televerser_skin_azuriom(self, chemin, jeton):
        if not jeton:
            raise RuntimeError("La session Azurium n’a pas fourni de jeton valide.")
        self.valider_skin_png(chemin)
        with open(chemin, "rb") as fichier:
            image = fichier.read()
        limite = f"----LauncherSkin{uuid.uuid4().hex}"
        corps = (
            f"--{limite}\r\n"
            'Content-Disposition: form-data; name="access_token"\r\n\r\n'
        ).encode("ascii")
        corps += str(jeton).encode("utf-8")
        corps += (
            f"\r\n--{limite}\r\n"
            'Content-Disposition: form-data; name="skin"; filename="skin.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode("ascii")
        corps += image + f"\r\n--{limite}--\r\n".encode("ascii")
        requete = urllib.request.Request(
            URL_AZURIOM_SKINS,
            data=corps,
            headers={
                "Accept": "application/json",
                "Content-Type": f"multipart/form-data; boundary={limite}",
                "User-Agent": "Manille-et-Mathis-Launcher",
            },
            method="POST",
        )
        contexte = ssl.create_default_context(cafile=certifi.where())
        try:
            with urllib.request.urlopen(
                requete, context=contexte, timeout=30
            ) as reponse:
                contenu = reponse.read()
        except urllib.error.HTTPError as erreur:
            if erreur.code == 404:
                raise RuntimeError(
                    "L’API Skin d’Azurium est introuvable. Vérifie que le plugin "
                    "Skin API est installé et activé."
                ) from erreur
            if erreur.code in (401, 403):
                raise RuntimeError(
                    "La session Azurium a expiré. Reconnecte-toi puis réessaie."
                ) from erreur
            raise RuntimeError(
                f"Azurium a refusé le skin (HTTP {erreur.code})."
            ) from erreur
        if contenu:
            try:
                resultat = json.loads(contenu.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                resultat = {}
            if resultat.get("status") == "error":
                raise RuntimeError("Azurium n’a pas accepté le skin.")

    def envoyer_skin_selectionne(self):
        chemin = self.skin_path_selectionne
        if not chemin:
            return
        self.bouton_televerser_skin.configurer(
            "Envoi en cours…", actif=False
        )
        self.skin_statut_label.config(text="Envoi du skin vers Azurium…")
        threading.Thread(
            target=self._envoyer_skin_en_arriere_plan,
            args=(chemin,),
            daemon=True,
        ).start()

    def _envoyer_skin_en_arriere_plan(self, chemin):
        try:
            self.televerser_skin_azuriom(
                chemin, self.obtenir_jeton_azuriom()
            )
        except Exception as erreur:
            detail = str(erreur)
            self.root.after(0, lambda detail=detail: self._echec_envoi_skin(detail))
            return
        self.root.after(0, self._skin_envoye)

    def _echec_envoi_skin(self, detail):
        if not hasattr(self, "skin_statut_label") or not self.skin_statut_label.winfo_exists():
            return
        self.skin_statut_label.config(text=detail)
        if hasattr(self, "bouton_televerser_skin") and self.bouton_televerser_skin.winfo_exists():
            self.bouton_televerser_skin.configurer(
                "Envoyer sur Azurium", actif=bool(self.skin_path_selectionne)
            )

    def _skin_envoye(self):
        pseudo = self.config.get("pseudo", "")
        if pseudo:
            threading.Thread(
                target=self.charger_tete_skin, args=(pseudo,), daemon=True
            ).start()
        if not hasattr(self, "skin_statut_label") or not self.skin_statut_label.winfo_exists():
            return
        self.skin_path_selectionne = None
        self.skin_fichier_label.config(text="Aucun fichier sélectionné")
        self.skin_fichier_apercu.config(image="", text="")
        self.skin_fichier_apercu_tk = None
        self.bouton_televerser_skin.configurer(
            "Envoyer sur Azurium", actif=False
        )
        self.skin_statut_label.config(text="Skin envoyé sur Azurium.")

    def afficher_page_parametres(self):
        panneau = tk.Frame(self.contenu, bg="#17262D")
        panneau.place(relx=.5, rely=.5, anchor="center", width=430, height=390)
        tk.Label(panneau, text="Paramètres", font=("Segoe UI", 22, "bold"),
                 bg="#17262D", fg="#FFFFFF").pack(pady=(18, 18))
        ram = tk.IntVar(value=self.config.get("ram", 4))
        valeur = tk.Label(panneau, text=f"Mémoire RAM : {ram.get()} Go",
                          font=("Segoe UI", 12, "bold"), bg="#17262D", fg="#C4DAD0")
        valeur.pack()
        tk.Scale(panneau, from_=2, to=16, orient="horizontal", variable=ram,
                 showvalue=False, length=300, bg="#17262D", fg="#FFFFFF",
                 troughcolor="#29423D", highlightthickness=0,
                 activebackground="#30745A",
                 command=lambda v: valeur.config(text=f"Mémoire RAM : {int(float(v))} Go")).pack(pady=12)
        logs = tk.BooleanVar(value=self.config.get("logs", False))
        tk.Checkbutton(panneau, text="Afficher la console de logs", variable=logs,
                       font=("Segoe UI", 10), bg="#17262D", fg="#FFFFFF",
                       selectcolor="#26383B", activebackground="#17262D",
                       activeforeground="#FFFFFF").pack(pady=8)
        def enregistrer():
            self.config.update(ram=ram.get(), logs=logs.get())
            self.sauvegarder_config()
            self.maj_statut("Paramètres enregistrés")
        BoutonArrondi(panneau, "✓  Enregistrer", enregistrer, largeur=220,
                      couleur="#30745A", survol="#3F9271").pack(pady=(12, 8))
        dh_installe = self.config.get("distant_horizons", False)
        texte_dh = "Supprimer Distant Horizons" if dh_installe else "Installer Distant Horizons"
        couleur_dh = "#873F3D" if dh_installe else "#2F7658"
        BoutonArrondi(panneau, texte_dh, self.basculer_distant_horizons, largeur=260,
                      couleur=couleur_dh,
                      survol="#4B936F" if not dh_installe else "#AC5B54").pack(pady=6)
        tk.Label(
            panneau, text=f"Version du launcher : {VERSION_LAUNCHER}",
            font=("Segoe UI", 9), bg="#17262D", fg="#A5B6B0"
        ).pack(pady=(7, 0))

    def chemins_distant_horizons(self):
        cache = os.path.join(DOSSIER_JEU, "mods_optionnels", NOM_DISTANT_HORIZONS)
        mod = os.path.join(DOSSIER_JEU, "mods", NOM_DISTANT_HORIZONS)
        return cache, mod

    def basculer_distant_horizons(self):
        if self.config.get("distant_horizons", False):
            cache, mod = self.chemins_distant_horizons()
            for fichier in (cache, mod):
                try:
                    if os.path.exists(fichier): os.remove(fichier)
                except OSError: pass
            self.config["distant_horizons"] = False
            self.sauvegarder_config()
            self.maj_statut("Distant Horizons supprime")
            self.afficher_page_parametres()
            return
        threading.Thread(target=self.installer_distant_horizons, daemon=True).start()

    def installer_distant_horizons(self):
        try:
            self.maj_statut("Telechargement de Distant Horizons...")
            cache, mod = self.chemins_distant_horizons()
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            os.makedirs(os.path.dirname(mod), exist_ok=True)
            temporaire = cache + ".part"
            requete = urllib.request.Request(URL_DISTANT_HORIZONS,
                headers={"User-Agent": "Manille-et-Mathis-Launcher/1.0"})
            contexte = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(requete, context=contexte, timeout=120) as reponse, open(temporaire, "wb") as sortie:
                shutil.copyfileobj(reponse, sortie)
            if os.path.getsize(temporaire) < 1024 * 1024:
                os.remove(temporaire)
                raise RuntimeError("Le fichier telecharge est invalide.")
            os.replace(temporaire, cache)
            shutil.copy2(cache, mod)
            self.config["distant_horizons"] = True
            self.sauvegarder_config()
            self.maj_statut("Distant Horizons installe")
            self.root.after(0, self.afficher_page_parametres)
            self.root.after(0, lambda: messagebox.showinfo("Distant Horizons", "Installation terminee."))
        except Exception as erreur:
            self.root.after(0, lambda: messagebox.showerror("Distant Horizons", str(erreur)))

    def restaurer_distant_horizons(self):
        if not self.config.get("distant_horizons", False): return
        cache, mod = self.chemins_distant_horizons()
        if os.path.isfile(cache):
            os.makedirs(os.path.dirname(mod), exist_ok=True)
            shutil.copy2(cache, mod)

    def afficher_page_jouer(self):
        # Canvas utilisé pour obtenir du texte sans aucun fond opaque.
        self.canvas_evenement = tk.Canvas(
            self.contenu, bg="#111C24", highlightthickness=0, bd=0
        )
        self.canvas_evenement.place(x=0, y=0, relwidth=1, relheight=1)
        self.image_evenement_id = self.canvas_evenement.create_image(
            0, 0, anchor="nw", image=self.fond_tk
        )
        self.titre_evenement_id = self.canvas_evenement.create_text(
            0, 0, text="Survie de Noël", fill="#D8E9DB",
            font=("Segoe UI", 15)
        )
        self.decompte_evenement_id = self.canvas_evenement.create_text(
            0, 0, text="Chargement…", fill="#FFFFFF",
            font=("Segoe UI", 34, "bold")
        )
        self.date_evenement_id = self.canvas_evenement.create_text(
            0, 0, text="", fill="#C1E1E2", font=("Segoe UI", 11)
        )
        self.canvas_evenement.bind("<Configure>", self.positionner_evenement)
        threading.Thread(target=self.charger_evenement, daemon=True).start()

    def positionner_evenement(self, event=None):
        if not hasattr(self, "canvas_evenement") or not self.canvas_evenement.winfo_exists():
            return
        largeur = max(1, self.canvas_evenement.winfo_width())
        hauteur = max(1, self.canvas_evenement.winfo_height())
        self.canvas_evenement.coords(self.titre_evenement_id, largeur / 2, hauteur * 0.34)
        self.canvas_evenement.coords(self.decompte_evenement_id, largeur / 2, hauteur * 0.50)
        self.canvas_evenement.coords(self.date_evenement_id, largeur / 2, hauteur * 0.64)

    def charger_evenement(self):
        try:
            req = urllib.request.Request(URL_EVENEMENT_JSON, headers={"User-Agent": "Launcher"})
            ctx = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(req, context=ctx, timeout=10) as r:
                data = json.loads(r.read().decode("utf-8"))
            cible = datetime.fromisoformat(data["date_heure"].replace("Z", "+00:00"))
            if cible.tzinfo is None: cible = cible.replace(tzinfo=timezone.utc)
            self.cible_evenement = cible
            texte = str(data.get("texte", ""))
            self.root.after(0, lambda: self.canvas_evenement.itemconfig(
                self.date_evenement_id, text=texte
            ) if self.canvas_evenement.winfo_exists() else None)
            self.root.after(0, self.actualiser_decompte)
        except Exception:
            self.root.after(0, lambda: self.canvas_evenement.itemconfig(
                self.decompte_evenement_id, text="Date indisponible"
            ) if self.canvas_evenement.winfo_exists() else None)

    def actualiser_decompte(self):
        if (not self.cible_evenement or not hasattr(self, "canvas_evenement")
                or not self.canvas_evenement.winfo_exists()):
            return
        reste = self.cible_evenement - datetime.now(timezone.utc)
        secondes = max(0, int(reste.total_seconds()))
        if secondes == 0:
            texte = "La survie est ouverte !"
        else:
            jours, secondes = divmod(secondes, 86400)
            heures, secondes = divmod(secondes, 3600)
            minutes, secondes = divmod(secondes, 60)
            texte = f"{jours:02d}j  {heures:02d}h  {minutes:02d}m  {secondes:02d}s"
        self.canvas_evenement.itemconfig(self.decompte_evenement_id, text=texte)
        self.apres_decompte = self.root.after(1000, self.actualiser_decompte)

    def se_deconnecter(self):
        jeton = getattr(self, "access_token", None)
        erreurs = []
        with self.verrou_session:
            self.generation_session += 1
            if not jeton:
                try:
                    with open(FICHIER_SESSION_AUTH, "r", encoding="utf-8") as session:
                        donnees = json.load(session)
                    if isinstance(donnees, dict):
                        jeton = donnees.get("access_token")
                except FileNotFoundError:
                    pass
                except (OSError, ValueError):
                    erreurs.append("Impossible de lire la session pour révoquer le jeton distant.")
            try:
                os.remove(FICHIER_SESSION_AUTH)
            except FileNotFoundError:
                pass
            except OSError:
                erreurs.append("Impossible de supprimer le fichier de session local.")
        self.config["pseudo"] = ""
        self.access_token = None
        try:
            self.sauvegarder_config()
        except OSError:
            erreurs.append("Impossible d’enregistrer la déconnexion locale.")
        self.afficher_bienvenue()
        if isinstance(jeton, str) and jeton:
            threading.Thread(
                target=self.revoquer_session_azuriom, args=(jeton,), daemon=True
            ).start()
        if erreurs:
            messagebox.showwarning("Déconnexion", "\n".join(erreurs), parent=self.root)

    def revoquer_session_azuriom(self, jeton):
        try:
            requete = urllib.request.Request(
                URL_AZURIOM_LOGOUT,
                data=b"",
                headers={
                    "Authorization": f"Bearer {jeton}",
                    "Accept": "application/json",
                    "User-Agent": "Manille-et-Mathis-Launcher",
                },
                method="POST",
            )
            contexte = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(requete, context=contexte, timeout=15):
                pass
        except (OSError, ValueError, http.client.HTTPException):
            self.root.after(
                0, lambda: messagebox.showwarning(
                    "Déconnexion",
                    "Vous êtes déconnecté du launcher, mais la révocation "
                    "de la session distante a échoué.",
                    parent=self.root,
                )
            )

    def creer_ecran_chargement(self):
        self.chargement = tk.Frame(self.interface, bg="#111C24")
        self.chargement.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.chargement.lift()
        self.label_update = tk.Label(self.chargement, text="Vérification…",
            font=("Segoe UI", 15, "bold"), bg="#17262D", fg="#FFFFFF")
        self.label_update.place(relx=.5, rely=.48, anchor="center")
        self.barre = tk.Canvas(self.chargement, width=320, height=8, bg="#273B3C",
                               highlightthickness=0)
        self.barre.place(relx=.5, rely=.55, anchor="center")
        self.barre_id = self.barre.create_rectangle(0, 0, 0, 8, fill="#30745A", outline="")

    def maj_ecran_update(self, texte, pourcentage=0):
        def f():
            if self.chargement.winfo_exists():
                self.label_update.config(text=texte)
                self.barre.coords(self.barre_id, 0, 0, 3.2*max(0,min(100,pourcentage)), 8)
        self.root.after(0, f)

    @staticmethod
    def comparer_versions(a, b):
        def n(v): return [int(x) for x in str(v).strip().lstrip("vV").split(".")]
        a, b = n(a), n(b); l=max(len(a),len(b)); a += [0]*(l-len(a)); b += [0]*(l-len(b))
        return (a>b)-(a<b)

    @staticmethod
    def sha256(path):
        h=hashlib.sha256()
        with open(path,"rb") as f:
            for bloc in iter(lambda:f.read(1024*1024),b""): h.update(bloc)
        return h.hexdigest().lower()

    def demarrer_verification_mise_a_jour(self):
        threading.Thread(target=self.verifier_mise_a_jour, daemon=True).start()

    @staticmethod
    def cle_plateforme_mise_a_jour():
        if sys.platform == "win32":
            return "windows"
        if sys.platform.startswith("linux"):
            return "linux"
        if sys.platform == "darwin":
            return "macos_intel"
        raise RuntimeError(f"Système non pris en charge : {sys.platform}")

    def verifier_mise_a_jour(self):
        try:
            self.maj_ecran_update("Vérification des mises à jour…", 10)
            parametres = urllib.parse.urlencode({
                "ref": "main",
                "check": uuid.uuid4().hex,
            })
            req = urllib.request.Request(
                f"{URL_UPDATE_JSON}?{parametres}",
                headers={
                    "User-Agent": "Manille-et-Mathis-Launcher",
                    "Accept": "application/vnd.github.raw+json",
                    "Cache-Control": "no-cache, no-store",
                    "Pragma": "no-cache",
                },
            )
            ctx = ssl.create_default_context(cafile=certifi.where())
            try:
                reponse = urllib.request.urlopen(req, context=ctx, timeout=15)
            except urllib.error.HTTPError as erreur:
                if erreur.code not in (403, 429):
                    raise
                erreur.close()
                self.maj_ecran_update("Vérification alternative des mises à jour…", 10)
                req = urllib.request.Request(
                    URL_UPDATE_JSON_SECOURS,
                    headers={
                        "User-Agent": "Manille-et-Mathis-Launcher",
                        "Cache-Control": "no-cache",
                        "Pragma": "no-cache",
                    },
                )
                reponse = urllib.request.urlopen(req, context=ctx, timeout=15)
            with reponse:
                donnees = json.loads(reponse.read().decode("utf-8"))
            version_distante = donnees["version"]
            if self.comparer_versions(VERSION_LAUNCHER, version_distante) < 0:
                cle = self.cle_plateforme_mise_a_jour()
                fichier = donnees.get("downloads", {}).get(cle)
                if not fichier:
                    raise RuntimeError(f"Aucun téléchargement défini pour {cle}.")
                self.telecharger_mise_a_jour(
                    version_distante,
                    fichier["url"],
                    fichier.get("sha256", ""),
                    cle,
                )
            else:
                self.root.after(250, self.chargement.destroy)
        except Exception as erreur:
            detail = str(erreur)
            def afficher_erreur():
                if hasattr(self, "chargement") and self.chargement.winfo_exists():
                    self.chargement.destroy()
                messagebox.showerror("Mise à jour", detail)
            self.root.after(0, afficher_erreur)

    def telecharger_mise_a_jour(self, version, url, hash_attendu, plateforme):
        suffixes = {"windows": ".exe", "linux": ".AppImage", "macos_intel": ".zip"}
        fd, chemin = tempfile.mkstemp(prefix="launcher_update_", suffix=suffixes[plateforme])
        os.close(fd)
        requete = urllib.request.Request(url, headers={"User-Agent": "Manille-et-Mathis-Launcher"})
        contexte = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(requete, context=contexte, timeout=180) as reponse, open(chemin, "wb") as sortie:
            total = int(reponse.headers.get("Content-Length", 0) or 0)
            recu = 0
            while True:
                bloc = reponse.read(262144)
                if not bloc:
                    break
                sortie.write(bloc)
                recu += len(bloc)
                progression = 10 + (70 * recu / total if total else 40)
                self.maj_ecran_update(f"Téléchargement {version}…", progression)
        hash_attendu = str(hash_attendu).lower().removeprefix("sha256:")
        if hash_attendu and self.sha256(chemin) != hash_attendu:
            os.remove(chemin)
            raise RuntimeError("SHA-256 incorrect")
        self.installer_mise_a_jour(chemin, plateforme)

    def installer_mise_a_jour(self, archive, plateforme):
        if plateforme == "windows":
            self.installer_mise_a_jour_windows(archive)
        elif plateforme == "linux":
            self.installer_mise_a_jour_linux(archive)
        elif plateforme == "macos_intel":
            self.installer_mise_a_jour_macos(archive)

    def installer_mise_a_jour_windows(self, setup):
        exe = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ManilleEtMathisLauncher", "launcher.exe")
        script = os.path.join(tempfile.gettempdir(), "maj_launcher.cmd")
        with open(script, "w", encoding="utf-8") as fichier:
            fichier.write("@echo off\r\ntimeout /t 2 /nobreak >nul\r\n")
            fichier.write(f'"{setup}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /SP-\r\n')
            fichier.write(f'timeout /t 1 /nobreak >nul\r\nstart "" "{exe}"\r\ndel /q "{setup}"\r\ndel /q "%~f0"\r\n')
        subprocess.Popen(["cmd", "/c", script], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.root.after(250, self.root.destroy)

    def installer_mise_a_jour_linux(self, archive):
        if not getattr(sys, "frozen", False):
            raise RuntimeError("La mise à jour Linux nécessite la version compilée du launcher.")
        chemin_appimage = os.environ.get("APPIMAGE")
        if not chemin_appimage:
            raise RuntimeError("Impossible de trouver le fichier AppImage à mettre à jour.")
        cible = Path(chemin_appimage).resolve()
        if not cible.is_file():
            raise RuntimeError(f"Fichier AppImage introuvable : {cible}")
        fd, temporaire = tempfile.mkstemp(
            prefix=f".{cible.name}.", suffix=".tmp", dir=str(cible.parent)
        )
        os.close(fd)
        try:
            shutil.copyfile(archive, temporaire)
            os.chmod(temporaire, 0o755)
            os.replace(temporaire, cible)
        finally:
            if os.path.exists(temporaire):
                os.remove(temporaire)

        script = Path(tempfile.gettempdir()) / "maj_launcher_linux.sh"
        script.write_text(
            "#!/bin/sh\nsleep 2\n"
            f"nohup {shlex.quote(str(cible))} >/dev/null 2>&1 &\n"
            f"rm -f -- {shlex.quote(str(archive))}\n"
            f"rm -- {shlex.quote(str(script))}\n",
            encoding="utf-8",
        )
        script.chmod(0o700)
        subprocess.Popen(["/bin/sh", str(script)], start_new_session=True)
        self.root.after(250, self.root.destroy)

    def installer_mise_a_jour_macos(self, archive):
        if not getattr(sys, "frozen", False):
            raise RuntimeError("La mise à jour macOS nécessite l’application compilée.")
        dossier = tempfile.mkdtemp(prefix="launcher_macos_update_")
        with zipfile.ZipFile(archive) as paquet:
            paquet.extractall(dossier)
        applications = list(Path(dossier).rglob("*.app"))
        if not applications:
            raise RuntimeError("Application macOS absente de l’archive.")
        nouvelle_app = applications[0]
        app_actuelle = Path(sys.executable).resolve().parents[2]
        script = Path(tempfile.gettempdir()) / "maj_launcher_macos.sh"
        script.write_text(
            "#!/bin/sh\nsleep 2\n"
            f"rm -rf {shlex.quote(str(app_actuelle))}\n"
            f"mv {shlex.quote(str(nouvelle_app))} {shlex.quote(str(app_actuelle))}\n"
            f"rm -rf {shlex.quote(dossier)} {shlex.quote(archive)}\n"
            f"open {shlex.quote(str(app_actuelle))}\n"
            f"rm -- {shlex.quote(str(script))}\n",
            encoding="utf-8",
        )
        script.chmod(0o700)
        subprocess.Popen(["/bin/sh", str(script)], start_new_session=True)
        self.root.after(250, self.root.destroy)

    def charger_config(self):
        try:
            with open(FICHIER_CONFIG,"r",encoding="utf-8") as f:return json.load(f)
        except Exception:return {"pseudo":"","ram":4,"logs":False,"distant_horizons":False}

    def sauvegarder_config(self):
        os.makedirs(DOSSIER_JEU,exist_ok=True)
        with open(FICHIER_CONFIG,"w",encoding="utf-8") as f:json.dump(self.config,f,indent=2)

    def ouvrir_parametres(self):
        win=tk.Toplevel(self.root); win.title("Paramètres"); win.geometry("360x250"); win.configure(bg="#17262D"); win.grab_set()
        tk.Label(win,text="Mémoire RAM",font=("Segoe UI",13,"bold"),bg="#17262D",fg="white").pack(pady=(24,8))
        ram=tk.IntVar(value=self.config.get("ram",4))
        valeur=tk.Label(win,text=f"{ram.get()} Go",bg="#17262D",fg="#C4DAD0",font=("Segoe UI",11)); valeur.pack()
        tk.Scale(win,from_=2,to=16,orient="horizontal",variable=ram,showvalue=False,length=250,bg="#17262D",troughcolor="#29423D",highlightthickness=0,command=lambda v:valeur.config(text=f"{int(float(v))} Go")).pack(pady=8)
        logs=tk.BooleanVar(value=self.config.get("logs",False))
        tk.Checkbutton(win,text="Afficher la console de logs",variable=logs,bg="#17262D",fg="white",selectcolor="#26383B",activebackground="#17262D").pack(pady=5)
        def save(): self.config.update(ram=ram.get(),logs=logs.get()); self.sauvegarder_config(); win.destroy()
        BoutonArrondi(win,"Enregistrer",save,largeur=190,couleur="#30745A",survol="#3F9271").pack(pady=12)

    def maj_statut(self, texte):
        self.root.after(0,lambda:self.label_statut.config(text=texte) if hasattr(self,"label_statut") and self.label_statut.winfo_exists() else None)

    def synchroniser_pack(self):
        self.maj_statut("Téléchargement du pack…")
        os.makedirs(DOSSIER_JEU, exist_ok=True)
        temp = os.path.join(DOSSIER_JEU, "pack_temp.zip")
        session_auth = None
        with self.verrou_session:
            generation_session = self.generation_session
            if os.path.exists(FICHIER_SESSION_AUTH):
                with open(FICHIER_SESSION_AUTH, "rb") as session:
                    session_auth = session.read()
        req = urllib.request.Request(URL_PACK_ZIP, headers={"User-Agent": "Launcher"})
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, context=ctx) as r, open(temp, "wb") as out:
            shutil.copyfileobj(r, out)
        for dossier in ["mods", "config", "fancymenu_data", "fancymenu_setups"]:
            cible = os.path.join(DOSSIER_JEU, dossier)
            if os.path.exists(cible):
                shutil.rmtree(cible, ignore_errors=True)
        with zipfile.ZipFile(temp) as archive:
            archive.extractall(DOSSIER_JEU)
        os.remove(temp)
        with self.verrou_session:
            if session_auth and generation_session == self.generation_session:
                os.makedirs(os.path.dirname(FICHIER_SESSION_AUTH), exist_ok=True)
                with open(FICHIER_SESSION_AUTH, "wb") as session:
                    session.write(session_auth)

    def demarrer_lancement(self):
        pseudo=self.config.get("pseudo","").strip()
        if not pseudo:
            return
        if not os.path.exists(FICHIER_SESSION_AUTH):
            messagebox.showwarning(
                "Authentification requise",
                "Reconnectez-vous au launcher avant de démarrer le jeu."
            )
            self.se_deconnecter()
            return
        self.btn_jouer.configurer("Préparation…",False)
        threading.Thread(target=self.processus_jeu,args=(pseudo,),daemon=True).start()

    def restaurer_apres_jeu(self):
        self.root.deiconify()
        self.root.lift()
        if hasattr(self, "btn_jouer") and self.btn_jouer.winfo_exists():
            self.btn_jouer.configurer("▶  Jouer", True)
        self.maj_statut("Jeu fermé")

    def processus_jeu(self,pseudo):
        try:
            self.maj_statut("Vérification de Forge…")
            forge=minecraft_launcher_lib.forge.find_forge_version(VERSION_MC)
            if not forge: raise RuntimeError("Forge introuvable")
            version=f"{VERSION_MC}-forge-{forge.split('-',1)[1]}"
            if not os.path.exists(os.path.join(DOSSIER_JEU,"versions",version)):
                minecraft_launcher_lib.forge.install_forge_version(forge,DOSSIER_JEU,callback={"setStatus":self.maj_statut})
            self.synchroniser_pack(); self.maj_statut("Lancement du jeu…")
            opts={"username":pseudo,"uuid":"","token":"","jvmArguments":[f'-Xmx{self.config.get("ram",4)}G','-Xms2G']}
            cmd = minecraft_launcher_lib.command.get_minecraft_command(version, DOSSIER_JEU, opts)
            processus = subprocess.Popen(cmd, cwd=DOSSIER_JEU,
                stdout=None if self.config.get("logs") else subprocess.DEVNULL,
                stderr=None if self.config.get("logs") else subprocess.DEVNULL)
            self.root.after(0, self.root.withdraw)
            processus.wait()
            self.root.after(0, self.restaurer_apres_jeu)
        except Exception as e:
            self.root.after(0,lambda:messagebox.showerror("Erreur",str(e)))
            self.root.after(0,lambda:self.btn_jouer.configurer("Jouer",True))


if __name__ == "__main__":
    root=tk.Tk(); app=LauncherApp(root); root.mainloop()
