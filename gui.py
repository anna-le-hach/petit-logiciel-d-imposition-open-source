"""
gui.py : interface pixel art du logiciel d'imposition.

Lancer avec :  python gui.py
Dependances :  pip install pymupdf tkinterdnd2
"""

import base64
import os
import subprocess
import sys
import threading
import traceback

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False

import pymupdf

import engine
import titres_data

try:
    from icone_data import ICONE_PNG_BASE64
except ImportError:
    ICONE_PNG_BASE64 = None

PIQURE = "Piqûre à cheval"
COUSUE = "Reliure cousue"
TYPES_RELIURE = [PIQURE, COUSUE]

PERSO = "Personnalisé"
LABELS_SIGNATURE = [f"{n} pages" for n in engine.TAILLES_SIGNATURE] + [PERSO]
AIDE_CAHIERS = "Feuilles par cahier, dans l'ordre : 4, 5, 4 ou 3x4, 5. Le dernier se répète si besoin."
SIGNATURE_PAR_DEFAUT = "16 pages"

PAPIER_AUTO = "Auto (économe)"
PAPIERS = [PAPIER_AUTO] + list(engine.FORMATS_PAPIER)
TAILLE_REELLE = "Taille réelle"
TAILLE_AJUSTER = "Ajuster à la feuille"
TAILLES = [TAILLE_REELLE, TAILLE_AJUSTER]
MODE_ECO = "Moins de feuilles"
MODE_EX = "Plusieurs exemplaires"
MODES = [MODE_ECO, MODE_EX]

CONSEIL_IMPRESSION = (
    "Imprime à 100 % (surtout pas « ajuster à la page »), en recto verso. "
    "Feuille en paysage : retournement sur le bord court. Feuille en portrait : sur le bord long. "
    "Fais un test sur une feuille avant de tout lancer."
)
CONSEIL_COUSUE = (
    "Pour chaque signature : plie les feuilles une par une et glisse-les les unes dans les autres, "
    "la première feuille imprimée à l'extérieur."
)
CONSEIL_MANUEL = (
    "Recto verso à la main : imprime le PDF des rectos, remets la pile dans le bac "
    "(fais un essai pour trouver le bon sens), puis imprime le PDF des versos."
)

# Palette relevée sur la maquette
# Palette du site (papier crème, encre brune, terracotta)
FOND = "#f4efe6"
BLANC = "#fffaf2"          # panneaux
CREME = FOND
CREME_FONCE = "#efe7da"
CREME_SURVOL = "#e7dccd"
LIGNE = "#d9cfc1"
BRUN = LIGNE               # traits des panneaux
BRUN_FONCE = "#2b2622"
BRUN_CLAIR = "#e7dccd"
NOIR_CARRE = LIGNE
ROSE = "#f3d9cd"
ROSE_SURVOL = "#ecc7b8"
ROSE_BORD = "#c4502b"
ROUGE = "#c4502b"          # accent terracotta
ACCENT = ROUGE
ACCENT_SURVOL = "#d4643e"
SUR_ACCENT = "#ffffff"
TEXTE = "#2b2622"
TEXTE_PALE = "#7c7166"
INACTIF_FOND = "#efe7da"
INACTIF_BORD = "#d9cfc1"
INACTIF_ICONE = "#c9bcad"

# Petites icônes pixel (cases pleines = '#')
ICONES = {
    "coeur": [
        ".##.##.",
        "#######",
        "#######",
        ".#####.",
        "..###..",
        "...#...",
    ],
    "image": [
        ".#.......",
        "###..#...",
        ".#..###..",
        "...#####.",
        "..#######",
        "#########",
    ],
    "sourire": [
        "..#####..",
        ".#.....#.",
        "#.......#",
        "#..#.#..#",
        "#.......#",
        "#.#...#.#",
        "#..###..#",
        ".#.....#.",
        "..#####..",
    ],
    "croix": [
        "##...##",
        "###.###",
        ".#####.",
        "..###..",
        ".#####.",
        "###.###",
        "##...##",
    ],
}

# Boutons : nom -> (icône, boîte)
BOUTONS = {
    "coeur": ("coeur", (490, 164, 538, 212)),
    "image": ("image", (546, 164, 594, 212)),
    "sourire": ("sourire", (490, 220, 538, 268)),
    "croix": ("croix", (546, 220, 594, 268)),
}
COCHE = [
    "......#",
    ".....##",
    "#...##.",
    "##.##..",
    ".###...",
    "..#....",
]
# Cases à cocher : nom -> (x, y du centre, libellé, largeur de la zone cliquable)
CASES = {
    "coupe": (66, 448, "Traits de coupe", 200),
    "reperes": (300, 448, "Repères d'impression", 270),
    "manuel": (66, 486, "Rectos et versos séparés (recto verso à la main)", 500),
}
INDICES = {
    "coeur": "Ouvrir le dossier du dernier PDF",
    "image": "Choisir un PDF",
    "sourire": "Conseils d'impression",
    "croix": "Supprimer le PDF ajouté",
}
# Champs en mm : nom -> (libellé, y, valeur par défaut, maximum, aide)
CHAMPS = {
    "fond_perdu": ("Fond perdu", 262, "0", 20,
                   "Fond perdu : déjà lu dans ton PDF s'il en a un."),
    "espace": ("Espace entre pages", 296, "0", 30,
               "Espace entre les deux pages d'une planche (0 pour un pli simple)."),
    "chasse": ("Chasse (pli)", 330, "0", 10,
               "Décale les pages du centre vers le pli. Environ épaisseur du papier × feuilles ÷ 2."),
    "marge": ("Marge imprimante", 364, "0", 30,
              "Bord où ton imprimante n'imprime pas (souvent 3 à 5 mm). 0 pour une presse."),
}
AIDE_PAGES = "Pages à imposer : « toutes », ou par exemple 1-12, 15"
BARRE = (150, 554, 594, 646)
ZONE = (46, 46, 478, 276)
SCHEMA = (632, 388, 876, 544)
LARGEUR, HAUTEUR = 940, 702


def _dans(boite, x, y):
    return boite[0] <= x <= boite[2] and boite[1] <= y <= boite[3]


def _police(*noms):
    dispo = set(tkfont.families())
    for nom in noms:
        if nom in dispo:
            return nom
    return tkfont.nametofont("TkDefaultFont").actual("family")


def _rect_arrondi(c, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
           x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)


def _pl(n, mot):
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _mm(v):
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


class App:
    def __init__(self, root):
        self.root = root
        root.title("Magouille s'impose")
        root.resizable(False, False)

        if ICONE_PNG_BASE64:
            try:
                self._icone = tk.PhotoImage(data=ICONE_PNG_BASE64)  # garder une référence
                root.iconphoto(True, self._icone)
            except tk.TclError:
                pass

        self.police = _police("Segoe UI", "Helvetica Neue", "Helvetica", "DejaVu Sans")
        self.info_pdf = None
        self.fichier = None
        self.dernier_pdf = None
        self.en_cours = False
        self.survol = None
        self.aide = None
        self.statut = "Dépose un PDF pour commencer."
        self.dispo = None

        self.type_reliure = tk.StringVar(value=PIQURE)
        self.signature = tk.StringVar(value=SIGNATURE_PAR_DEFAUT)
        self.cahiers = tk.StringVar(value="4, 4")
        self.pages = tk.StringVar(value="toutes")
        self.papier = tk.StringVar(value=PAPIER_AUTO)
        self.taille = tk.StringVar(value=TAILLE_REELLE)
        self.mode = tk.StringVar(value=MODE_ECO)
        self.coches = {"coupe": False, "reperes": False, "manuel": False}
        self.champs = {nom: tk.StringVar(value=v[2]) for nom, v in CHAMPS.items()}

        self._construire()
        self._tout_maj()

        for var in [self.type_reliure, self.signature, self.cahiers, self.pages, self.papier, self.taille, self.mode,
                    *self.champs.values()]:
            var.trace_add("write", lambda *a: self._tout_maj())

    # ------------------------------------------------------------ construction

    def _f(self, taille, gras=False):
        return (self.police, taille, "bold") if gras else (self.police, taille)

    def _image(self, donnees):
        try:
            return tk.PhotoImage(master=self.root, data=donnees)
        except Exception:
            return None  # l'appli continue avec un titre en texte

    def _entree(self, var, **kw):
        return tk.Entry(self.root, textvariable=var, justify="center", font=self._f(11), bg=BLANC,
                        fg=TEXTE, relief="flat", highlightthickness=1, highlightbackground=LIGNE,
                        highlightcolor=ACCENT, disabledbackground=INACTIF_FOND,
                        disabledforeground=TEXTE_PALE, insertbackground=TEXTE, **kw)

    def _aide_sur(self, widget, texte):
        widget.bind("<Enter>", lambda e: self._montrer_aide(texte), add="+")
        widget.bind("<Leave>", lambda e: self._montrer_aide(None), add="+")
        if isinstance(widget, tk.Entry):
            widget.bind("<FocusIn>", lambda e: self._montrer_aide(texte), add="+")
            widget.bind("<FocusOut>", lambda e: self._montrer_aide(None), add="+")

    def _montrer_aide(self, texte):
        self.aide = texte
        self._peindre()

    def _construire(self):
        c = tk.Canvas(self.root, width=LARGEUR, height=HAUTEUR, bg=FOND, highlightthickness=0)
        c.pack()
        self.c = c

        # Fenêtre crème avec petite ombre

        # Grand panneau blanc (dépôt du PDF + infos)
        _rect_arrondi(c, *ZONE, 14, fill=BLANC, outline=LIGNE)
        self._img_glisse = self._image(titres_data.GLISSE)
        self._img_gen_on = self._image(titres_data.GENERER_ON)
        self._img_gen_off = self._image(titres_data.GENERER_OFF)
        self._img_gen_survol = self._image(titres_data.GENERER_SURVOL)
        if self._img_glisse:
            self.t_vide = c.create_image(262, 161, image=self._img_glisse)
        else:
            self.t_vide = c.create_text(262, 161, text="Glisse ton PDF ici\n(ou clique pour parcourir)",
                                        font=self._f(14, True), fill=TEXTE_PALE, justify="center")
        self.t_nom = c.create_text(66, 62, anchor="nw", text="", font=self._f(15, True), fill=TEXTE)
        self.t_pages = c.create_text(66, 98, anchor="nw", text="", font=self._f(11), fill=TEXTE_PALE,
                                     width=400)
        self.t_info = c.create_text(66, 130, anchor="nw", text="", font=self._f(11), fill=TEXTE, width=396)

        # Petits boutons roses
        self.b_rect, self.b_pix = {}, {}
        for nom, (icone, (x0, y0, x1, y1)) in BOUTONS.items():
            self.b_rect[nom] = _rect_arrondi(c, x0, y0, x1, y1, 10, fill=ROSE, outline="")
            bitmap = ICONES[icone]
            cell = 3
            w, h = len(bitmap[0]) * cell, len(bitmap) * cell
            ox, oy = (x0 + x1) // 2 - w // 2, (y0 + y1) // 2 - h // 2
            ids = []
            for j, ligne in enumerate(bitmap):
                for i, ch in enumerate(ligne):
                    if ch == "#":
                        ids.append(c.create_rectangle(ox + i * cell, oy + j * cell,
                                                      ox + (i + 1) * cell, oy + (j + 1) * cell,
                                                      fill=ROUGE, outline=""))
            self.b_pix[nom] = ids

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Pixel.TCombobox", fieldbackground=BLANC, background=ROSE, foreground=TEXTE,
                        bordercolor=LIGNE, lightcolor=BLANC, darkcolor=BLANC, arrowcolor=ACCENT,
                        padding=5)
        style.map("Pixel.TCombobox",
                  fieldbackground=[("readonly", BLANC), ("disabled", INACTIF_FOND)],
                  foreground=[("disabled", TEXTE_PALE)],
                  background=[("disabled", INACTIF_FOND)],
                  selectbackground=[("readonly", BLANC)],
                  selectforeground=[("readonly", TEXTE)])
        self.root.option_add("*TCombobox*Listbox.font", self._f(11))
        self.root.option_add("*TCombobox*Listbox.background", BLANC)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXTE)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ROSE)
        self.root.option_add("*TCombobox*Listbox.selectForeground", TEXTE)

        def combo(var, valeurs):
            return ttk.Combobox(self.root, textvariable=var, values=valeurs, state="readonly",
                                style="Pixel.TCombobox", font=self._f(11))

        # Panneau du livret
        _rect_arrondi(c, 46, 292, 594, 540, 14, fill=BLANC, outline=LIGNE)
        self.labels_reglages = []
        for texte, y in (("Type de reliure :", 320), ("Format de signature :", 362), ("Pages :", 404)):
            self.labels_reglages.append(c.create_text(66, y, anchor="w", text=texte,
                                                      font=self._f(11, True), fill=TEXTE))
        self.combo_reliure = combo(self.type_reliure, TYPES_RELIURE)
        c.create_window(290, 320, window=self.combo_reliure, width=284, anchor="w")
        self.combo_signature = combo(self.signature, LABELS_SIGNATURE)
        self.w_signature = c.create_window(290, 362, window=self.combo_signature, width=284, anchor="w")
        self.champ_cahiers = self._entree(self.cahiers)
        self.w_cahiers = c.create_window(574, 362, window=self.champ_cahiers, width=132, height=30,
                                         anchor="e", state="hidden")
        self._aide_sur(self.champ_cahiers, AIDE_CAHIERS)
        self._aide_sur(self.combo_signature, "Personnalisé : choisis toi-même le nombre de feuilles de chaque cahier.")
        self.champ_pages = self._entree(self.pages)
        c.create_window(290, 404, window=self.champ_pages, width=284, height=30, anchor="w")
        self._aide_sur(self.champ_pages, AIDE_PAGES)

        # Cases à cocher
        self.case_rect, self.case_pix = {}, {}
        for nom, (x, y, texte, _) in CASES.items():
            self.case_rect[nom] = _rect_arrondi(c, x, y - 12, x + 24, y + 12, 6, fill=BLANC,
                                                outline=LIGNE)
            ids = []
            ox, oy = x + 12 - 10, y - 9
            for j, ligne in enumerate(COCHE):
                for i, ch in enumerate(ligne):
                    if ch == "#":
                        ids.append(c.create_rectangle(ox + i * 3, oy + j * 3, ox + i * 3 + 3, oy + j * 3 + 3,
                                                      fill=SUR_ACCENT, outline="", state="hidden"))
            self.case_pix[nom] = ids
            c.create_text(x + 36, y, anchor="w", text=texte, font=self._f(11), fill=TEXTE)
        self.t_marques = c.create_text(66, 520, anchor="w", text="", font=self._f(9), fill=TEXTE_PALE,
                                       width=510)

        # Panneau de la feuille d'impression (à droite)
        _rect_arrondi(c, 614, 46, LARGEUR - 46, 646, 14, fill=BLANC, outline=LIGNE)
        for texte, y in (("Papier :", 66), ("Taille des pages :", 128), ("Plusieurs par feuille :", 190)):
            c.create_text(632, y, anchor="w", text=texte, font=self._f(11, True), fill=TEXTE)
        self.combo_papier = combo(self.papier, PAPIERS)
        c.create_window(632, 92, window=self.combo_papier, width=244, anchor="w")
        self.combo_taille = combo(self.taille, TAILLES)
        c.create_window(632, 154, window=self.combo_taille, width=244, anchor="w")
        self.combo_mode = combo(self.mode, MODES)
        c.create_window(632, 216, window=self.combo_mode, width=244, anchor="w")
        self._aide_sur(self.combo_papier, "Auto : choisit A4 ou A3 et le sens qui gâchent le moins.")
        self._aide_sur(self.combo_mode, "À couper : un seul livret, moins de feuilles. "
                                        "Exemplaires : plusieurs livrets identiques.")
        self.t_mm_labels = {}
        self.entrees = {}
        for nom, (texte, y, _, _, aide) in CHAMPS.items():
            self.t_mm_labels[nom] = c.create_text(632, y, anchor="w", text=texte, font=self._f(10, True),
                                                  fill=TEXTE)
            e = self._entree(self.champs[nom])
            c.create_window(796, y, window=e, width=50, height=26, anchor="w")
            c.create_text(852, y, anchor="w", text="mm", font=self._f(10, True), fill=TEXTE_PALE)
            self._aide_sur(e, aide)
            self.entrees[nom] = e
        _rect_arrondi(c, *SCHEMA, 10, fill=CREME_FONCE, outline="")
        self.t_feuille = c.create_text(632, 552, anchor="nw", text="", font=self._f(9), fill=TEXTE, width=246)

        # Carré de l'aperçu (première page)
        _rect_arrondi(c, 46, 554, 138, 646, 14, fill=BLANC, outline=LIGNE)
        self.i_apercu = c.create_image(92, 600, state="hidden")
        self._apercu = None

        # Barre du bas : bouton Générer + statut
        self.r_barre = _rect_arrondi(c, *BARRE, 14, fill=ACCENT, outline="")
        self.titres_images = all((self._img_gen_on, self._img_gen_off, self._img_gen_survol))
        if self.titres_images:
            self.t_barre1 = c.create_image(372, 584, image=self._img_gen_off)
        else:
            self.t_barre1 = c.create_text(372, 584, text="Générer le PDF imposé", font=self._f(16, True),
                                          fill=TEXTE_PALE)
        self.t_barre2 = c.create_text(372, 620, text="", font=self._f(10), fill=TEXTE_PALE, width=430,
                                      justify="center")

        # L'oiseau, debout sur les boutons roses (créé en dernier pour passer devant)
        if ICONE_PNG_BASE64:
            try:
                self._oiseau = tk.PhotoImage(master=self.root, data=ICONE_PNG_BASE64).zoom(2)
                c.create_image(438, 14, image=self._oiseau, anchor="nw")
            except tk.TclError:
                pass

        # Souris et glisser-déposer
        c.bind("<Motion>", self._bouger)
        c.bind("<Leave>", lambda e: self._survoler(None))
        c.bind("<Button-1>", self._cliquer)
        if HAS_DND:
            c.drop_target_register(DND_FILES)
            c.dnd_bind("<<Drop>>", self._deposer)
        else:
            pass  # sans glisser-déposer, un clic sur le panneau ouvre le choix du fichier

    # ------------------------------------------------------------------ valeurs

    def _nombre(self, nom):
        """Valeur d'un champ en mm, ou None si elle est invalide."""
        try:
            v = float(self.champs[nom].get().replace(",", ".").strip() or "0")
        except ValueError:
            return None
        return v if 0 <= v <= CHAMPS[nom][3] else None

    def _taille_signature(self):
        if self.type_reliure.get() != COUSUE:
            return None
        if self.signature.get() == PERSO:
            return engine.cahiers_perso(self.cahiers.get())
        return int(self.signature.get().split()[0])

    def _reglages(self):
        """Tous les réglages pour le moteur. Lève ValueError avec un message lisible."""
        valeurs = {}
        for nom, (texte, _, _, maxi, _) in CHAMPS.items():
            v = self._nombre(nom)
            if v is None:
                raise ValueError(f"{texte} : entre un nombre en mm, de 0 à {maxi}.")
            valeurs[nom] = v
        papier = self.papier.get()
        return {
            "taille_signature": self._taille_signature(),
            "pages": self.pages.get(),
            "papier": engine.AUTO if papier == PAPIER_AUTO else papier,
            "taille_reelle": self.taille.get() == TAILLE_REELLE,
            "mode": engine.EXEMPLAIRES if self.mode.get() == MODE_EX else engine.ECONOMIE,
            "fond_perdu": valeurs["fond_perdu"],
            "espace": valeurs["espace"],
            "chasse": valeurs["chasse"],
            "marge_imprimante": valeurs["marge"],
            "traits_coupe": self.coches["coupe"],
            "reperes": self.coches["reperes"],
            "recto_verso_manuel": self.coches["manuel"],
        }

    # ------------------------------------------------------------------ etats

    def _actif(self, nom):
        if nom == "coeur":
            return self.dernier_pdf is not None
        if nom in ("croix", "generer"):
            return self.fichier is not None and not self.en_cours
        if nom in ("image", "zone") or nom.startswith("case_"):
            return not self.en_cours
        return True  # sourire

    def _zone_sous(self, x, y):
        for nom, (_, boite) in BOUTONS.items():
            if _dans(boite, x, y):
                return nom
        for nom, (cx, cy, _, larg) in CASES.items():
            if _dans((cx, cy - 14, cx + larg, cy + 14), x, y):
                return "case_" + nom
        if _dans(BARRE, x, y):
            return "generer"
        if _dans(ZONE, x, y):
            return "zone"
        return None

    def _bouger(self, e):
        self._survoler(self._zone_sous(e.x, e.y))

    def _survoler(self, nom):
        if nom != self.survol:
            self.survol = nom
            self._peindre()
        self.c.config(cursor="hand2" if nom and self._actif(nom) else "")

    def _peindre(self):
        c = self.c
        for nom in BOUTONS:
            actif = self._actif(nom)
            survol = actif and self.survol == nom
            if not actif:
                fond, bord, icone = INACTIF_FOND, INACTIF_BORD, INACTIF_ICONE
            else:
                fond, bord, icone = (ROSE_SURVOL if survol else ROSE), "", ACCENT
            c.itemconfig(self.b_rect[nom], fill=fond, outline=bord)
            for i in self.b_pix[nom]:
                c.itemconfig(i, fill=icone)

        for nom in CASES:
            coche = self.coches[nom]
            survol = self.survol == "case_" + nom
            c.itemconfig(self.case_rect[nom], fill=ACCENT if coche else (ROSE if survol else BLANC),
                         outline=ACCENT if coche or survol else LIGNE)
            for i in self.case_pix[nom]:
                c.itemconfig(i, state="normal" if coche else "hidden")

        actif = self._actif("generer")
        c.itemconfig(self.r_barre, fill=(ACCENT_SURVOL if actif and self.survol == "generer"
                                         else ACCENT if actif else INACTIF_FOND))
        survol_gen = actif and self.survol == "generer"
        if self.titres_images:
            c.itemconfig(self.t_barre1, image=(self._img_gen_survol if survol_gen
                                               else self._img_gen_on if actif else self._img_gen_off))
        else:
            c.itemconfig(self.t_barre1, fill=SUR_ACCENT if actif else TEXTE_PALE)
        c.itemconfig(self.t_barre2, fill="#fbe9e1" if actif else TEXTE_PALE)
        indice = INDICES.get(self.survol) if self.survol in BOUTONS else None
        c.itemconfig(self.t_barre2, text=indice or self.aide or self.statut)

    def _definir_statut(self, texte):
        self.statut = texte
        self._peindre()

    def _tout_maj(self):
        cousue = self.type_reliure.get() == COUSUE
        self.combo_signature.state(["!disabled"] if cousue else ["disabled"])
        perso = cousue and self.signature.get() == PERSO
        self.c.itemconfig(self.w_signature, width=144 if perso else 284)
        self.c.itemconfig(self.w_cahiers, state="normal" if perso else "hidden")
        self.c.itemconfig(self.labels_reglages[1], fill=TEXTE if cousue else TEXTE_PALE)
        ajuster = self.taille.get() == TAILLE_AJUSTER
        self.combo_mode.state(["disabled"] if ajuster else ["!disabled"])
        self._maj_info()
        self._peindre()

    def _maj_info(self):
        c = self.c
        c.delete("schema")
        self.dispo = None
        if not self.info_pdf:
            c.itemconfig(self.t_vide, state="normal")
            for t in (self.t_nom, self.t_pages, self.t_info, self.t_feuille, self.t_marques):
                c.itemconfig(t, text="")
            self._dessiner_schema(None)
            return
        c.itemconfig(self.t_vide, state="hidden")
        info = self.info_pdf
        nom = os.path.basename(self.fichier)
        c.itemconfig(self.t_nom, text=nom if len(nom) <= 34 else nom[:31] + "...")
        texte_pages = (f"{info['n_pages']} pages, {_mm(info['largeur_mm'] / 10)} × "
                       f"{_mm(info['hauteur_mm'] / 10)} cm")
        if info["fond_perdu_mm"] >= 0.5:
            texte_pages += f", fond perdu {_mm(info['fond_perdu_mm'])} mm"
        c.itemconfig(self.t_pages, text=texte_pages)

        try:
            r = self._reglages()
            liste = engine.pages_choisies(r["pages"], info["n_pages"])
            p = engine.plan(len(liste), r["taille_signature"])
            d = engine.disposition((info["largeur_mm"], info["hauteur_mm"]), p["n_planches"], r["papier"],
                                   r["taille_reelle"], r["mode"], r["fond_perdu"], r["espace"],
                                   r["marge_imprimante"], r["traits_coupe"] or r["reperes"])
        except ValueError as e:
            c.itemconfig(self.t_info, text="")
            c.itemconfig(self.t_feuille, text="")
            c.itemconfig(self.t_marques, text=str(e), fill=ROUGE)
            self._dessiner_schema(None)
            return
        self.dispo = d

        choisies = "" if len(liste) == info["n_pages"] else f"{len(liste)} pages choisies. "
        if r["taille_signature"] is None:
            texte = f"{choisies}Un livret de {p['n_planches']} feuille(s) imbriquées, pliées au centre."
        else:
            if isinstance(r["taille_signature"], list):
                detail = " + ".join(str(t // 4) for t in p["tailles"])
                texte = (f"{choisies}{_pl(p['n_signatures'], 'cahier')} ({detail} feuilles), "
                         f"{_pl(p['n_planches'], 'feuille')} en tout.")
            else:
                detail = ", ".join(f"{n} de {t} pages" for t, n in sorted(p["repartition"].items(), reverse=True))
                texte = f"{choisies}{p['n_signatures']} signature(s) ({detail}), {p['n_planches']} feuille(s) pliées."
        if p["n_blanches"]:
            texte += (f"\n\n{p['n_blanches']} page(s) blanche(s) ajoutée(s) à la fin "
                      f"pour arriver à {p['n_pages_total']} pages (multiple de 4).")
        if info["tailles_variees"]:
            texte += "\n\nAttention : les pages n'ont pas toutes le même format."
        c.itemconfig(self.t_info, text=texte)

        orient = d["orientation"]
        lignes = [f"{d['papier']} {orient}, {_pl(d['n_par_feuille'], 'planche')} par feuille",
                  f"{_pl(d['n_feuilles'], 'feuille')} à imprimer",
                  f"Papier utilisé à {round(d['efficacite'] * 100)} %"]
        if d["n_exemplaires"] > 1:
            lignes.append(f"{d['n_exemplaires']} livrets par tirage")
        lignes.append(f"Recto verso : bord {d['retournement']}")
        c.itemconfig(self.t_feuille, text="\n".join(lignes))

        alertes = []
        if d["reduit"]:
            alertes.append(f"Trop grand pour la feuille : pages réduites à {round(d['echelle'] * 100)} %.")
        elif not r["taille_reelle"] and abs(d["echelle"] - 1) > 0.0005:
            alertes.append(f"Pages à {round(d['echelle'] * 100)} % pour remplir la feuille.")
        if r["fond_perdu"] > info["fond_perdu_mm"] + 0.05:
            alertes.append(f"Ton PDF n'a que {_mm(info['fond_perdu_mm'])} mm de fond perdu, le reste sera blanc.")
        c.itemconfig(self.t_marques, text=" ".join(alertes), fill=ROUGE if d["reduit"] else TEXTE_PALE)
        self._dessiner_schema(d)

    def _dessiner_schema(self, d):
        """Petit plan de la feuille : où vont les planches."""
        c = self.c
        x0, y0, x1, y1 = SCHEMA
        if d is None:
            c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="La feuille\napparaîtra ici",
                          font=self._f(10), fill=TEXTE_PALE, justify="center", tags="schema")
            return
        sw, sh = d["feuille_mm"]
        z = min((x1 - x0 - 16) / sw, (y1 - y0 - 16) / sh)
        ox, oy = (x0 + x1 - sw * z) / 2, (y0 + y1 - sh * z) / 2
        c.create_rectangle(ox + 3, oy + 3, ox + sw * z + 3, oy + sh * z + 3, fill=LIGNE, outline="",
                           tags="schema")
        c.create_rectangle(ox, oy, ox + sw * z, oy + sh * z, fill="#ffffff", outline=LIGNE, tags="schema")
        pw, ph = d["page_mm"]
        k, b, e = d["echelle"], d["fond_perdu"], d["espace"]
        fw, fh = d["planche_mm"]
        for j, (x, y) in enumerate(d["emplacements"]):
            px, py = ox + x * z, oy + y * z
            if b:
                c.create_rectangle(px, py, px + fw * z, py + fh * z, fill=ROSE, outline="", tags="schema")
            for cote in (0, 1):
                gx = px + (b + cote * (pw + e)) * k * z
                c.create_rectangle(gx, py + b * k * z, gx + pw * k * z, py + (b + ph) * k * z,
                                   fill=CREME_FONCE, outline=TEXTE_PALE, tags="schema")
            if d["n_par_feuille"] > 1:
                etiquette = f"tas {j + 1}" if d["mode"] == engine.ECONOMIE else "×"
                t = c.create_text(px + fw * z / 2, py + fh * z / 2, text=etiquette, font=self._f(9, True),
                                  fill=TEXTE, tags="schema")
                bx0, by0, bx1, by1 = c.bbox(t)
                fond = c.create_rectangle(bx0 - 2, by0, bx1 + 2, by1, fill=BLANC, outline="", tags="schema")
                c.tag_raise(t, fond)

    # ---------------------------------------------------------------- actions

    def _cliquer(self, e):
        nom = self._zone_sous(e.x, e.y)
        if not nom or not self._actif(nom):
            return
        if nom.startswith("case_"):
            cle = nom[5:]
            self.coches[cle] = not self.coches[cle]
            self._tout_maj()
            return
        {"coeur": self._ouvrir_dossier, "image": self._choisir, "zone": self._choisir,
         "sourire": self._conseils, "croix": self._reinitialiser, "generer": self._generer}[nom]()

    def _deposer(self, event):
        chemins = self.root.tk.splitlist(event.data)
        if chemins and not self.en_cours:
            self._charger(chemins[0])

    def _choisir(self):
        chemin = filedialog.askopenfilename(title="Choisir un PDF", filetypes=[("PDF", "*.pdf")])
        if chemin:
            self._charger(chemin)

    def _charger(self, chemin):
        if not chemin.lower().endswith(".pdf") or not os.path.isfile(chemin):
            messagebox.showerror("Fichier invalide", "Merci de choisir un fichier PDF.")
            return
        try:
            info = engine.lire_pdf(chemin)
            doc = pymupdf.open(chemin)
            r = doc[0].rect
            zoom = min(84 / r.width, 84 / r.height)
            png = doc[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
            doc.close()
        except Exception as e:
            messagebox.showerror("Erreur de lecture", f"Impossible d'ouvrir ce PDF :\n{e}")
            return

        self.fichier, self.info_pdf = chemin, info
        nouveau = tk.PhotoImage(data=base64.b64encode(png))
        self.c.itemconfig(self.i_apercu, image=nouveau, state="normal")
        self._apercu = nouveau  # garder une référence (sinon l'image disparaît)
        self.pages.set("toutes")
        fp = info["fond_perdu_mm"]
        self.champs["fond_perdu"].set(_mm(round(fp * 2) / 2) if fp >= 0.5 else "0")
        self._tout_maj()
        self._definir_statut("Prêt.")

    def _reinitialiser(self):
        self.fichier, self.info_pdf = None, None
        self.c.itemconfig(self.i_apercu, image="", state="hidden")
        self._apercu = None
        self._tout_maj()
        self._definir_statut("Dépose un PDF pour commencer.")

    def _conseils(self):
        messagebox.showinfo("Conseils d'impression",
                            f"{CONSEIL_IMPRESSION}\n\n{CONSEIL_COUSUE}\n\n{CONSEIL_MANUEL}")

    def _ouvrir_dossier(self):
        if not self.dernier_pdf:
            return
        dossier = os.path.dirname(self.dernier_pdf)
        try:
            if sys.platform.startswith("win"):
                os.startfile(dossier)
            elif sys.platform == "darwin":
                subprocess.run(["open", dossier], check=False)
            else:
                subprocess.run(["xdg-open", dossier], check=False)
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'ouvrir le dossier :\n{e}")

    def _generer(self):
        if not self.fichier:
            return
        try:
            reglages = self._reglages()
            engine.pages_choisies(reglages["pages"], self.info_pdf["n_pages"])
        except ValueError as e:
            messagebox.showerror("Réglage invalide", str(e))
            return
        cousue = reglages["taille_signature"] is not None
        nom = os.path.splitext(os.path.basename(self.fichier))[0] + ("_cousue" if cousue else "_piqure") + ".pdf"
        sortie = filedialog.asksaveasfilename(title="Enregistrer le PDF imposé sous...",
                                              initialfile=nom, defaultextension=".pdf",
                                              filetypes=[("PDF", "*.pdf")])
        if not sortie:
            return

        entree = self.fichier
        self.en_cours = True
        self._definir_statut("Génération en cours...")

        def travail():
            try:
                res = engine.impose(entree, sortie, **reglages)
                self.root.after(0, self._succes, res, cousue)
            except Exception as e:
                traceback.print_exc()
                self.root.after(0, self._echec, str(e))

        threading.Thread(target=travail, daemon=True).start()

    def _succes(self, res, cousue):
        self.en_cours = False
        self.dernier_pdf = res["fichiers"][0]
        self._definir_statut("Terminé. Le cœur ouvre le dossier.")
        message = (f"{res['n_feuilles']} feuille(s) {res['papier']} en {res['orientation']}, "
                   f"{res['n_par_feuille']} planche(s) par feuille.\n\n" + "\n".join(res["fichiers"]))
        message += (f"\n\nImprime à 100 % (pas « ajuster à la page »). Recto verso : retournement sur le "
                    f"bord {res['retournement']}.")
        if res["n_par_feuille"] > 1 and res["mode"] == engine.ECONOMIE:
            message += ("\n\nCoupe la pile le long des traits. Puis empile les tas dans l'ordre "
                        "(tas 1 dessus, puis tas 2...) : tu retrouves les feuilles du livret dans l'ordre.")
        elif res["n_exemplaires"] > 1:
            message += f"\n\nChaque tirage donne {res['n_exemplaires']} livrets : coupe la pile le long des traits."
        if cousue:
            message += f"\n\n{CONSEIL_COUSUE}"
        if len(res["fichiers"]) > 1:
            message += f"\n\n{CONSEIL_MANUEL}"
        if res["reduit"]:
            message += (f"\n\nAttention : pour tenir sur la feuille, les pages sont réduites à "
                        f"{round(res['echelle'] * 100)} %.")
        messagebox.showinfo("Terminé", message)

    def _echec(self, message):
        self.en_cours = False
        self._definir_statut("Erreur pendant la génération.")
        messagebox.showerror("Erreur", message)


def main():
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
