# -*- coding: utf-8 -*-
"""
Gestionnaire de documents officiels
===================================
Application de bureau (tkinter, bibliothèque standard uniquement) pour
naviguer dans une bibliothèque de documents classés par hiérarchie :
Autorité -> Directions -> Familles (instructions, directives, guides,
notes) -> Documents.

Fonctionnalités :
  - arbre hiérarchique avec une couleur par type de document,
  - fiche document (titre, date en français, description, aperçu,
    ouverture du fichier local ; le lien éventuel est affiché en texte),
  - recherche en temps réel avec mise en évidence,
  - édition : ajouter / modifier / supprimer des documents,
  - gestion de l'arborescence : créer, renommer, déplacer, supprimer
    des dossiers (le dossier local est créé aussi, l'arborescence
    locale reflète l'arbre),
  - dossier racine des documents configurable.

Lancement :  python gestionnaire.py
Chemins de fichiers relatifs au dossier de l'application (déplaçable).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
import unicodedata
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

DOSSIER_APP = os.path.dirname(os.path.abspath(__file__))
FICHIER_DONNEES = os.path.join(DOSSIER_APP, "documents.json")
FICHIER_CONFIG = os.path.join(DOSSIER_APP, "config.json")
DOSSIER_DOCS_DEFAUT = os.path.join(DOSSIER_APP, "documents")

# Couleur par type de document (selon la famille parente).
# Facile à modifier : changez simplement les codes couleur ici.
COULEURS_TYPES = {
    "instruction": "#008000",   # vert
    "directive": "#0000CC",     # bleu
    "guide": "#CC0000",         # rouge
    "note": "#800080",          # violet
}
COULEUR_DEFAUT = "#333333"

EXTENSIONS_APERCU = (".png", ".jpg", ".jpeg", ".gif", ".ppm")

# Palette de l'interface (thème « clam » personnalisé, multiplateforme).
COULEUR_FOND = "#f4f6f9"
COULEUR_PANNEAU = "#ffffff"
COULEUR_ACCENT = "#2563eb"
COULEUR_ACCENT_FONCE = "#1d4ed8"
COULEUR_TEXTE = "#1f2937"
COULEUR_GRIS = "#6b7280"
COULEUR_BORDURE = "#d7dce3"
COULEUR_SELECTION = "#dbeafe"
POLICE = ("Segoe UI", 10)

MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

FICHIER_EXEMPLE = os.path.join(DOSSIER_APP, "documents.exemple.json")

# Repli minimal si documents.exemple.json est aussi absent.
JSON_EXEMPLE = {
    "id": "autorite",
    "titre": "Autorité de tutelle",
    "type": "dossier",
    "enfants": [
        {
            "id": "direction-exemple",
            "titre": "Direction exemple",
            "type": "dossier",
            "enfants": [
                {"id": "instructions", "titre": "Instructions",
                 "type": "famille", "enfants": []}
            ],
        }
    ],
}


def charger_json_exemple():
    """Charge la base d'exemple complète (documents.exemple.json)."""
    try:
        with open(FICHIER_EXEMPLE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return JSON_EXEMPLE


# ----------------------------------------------------------------------
# Utilitaires données / chemins
# ----------------------------------------------------------------------

def charger_donnees():
    """Charge documents.json ; en cas de problème, propose de restaurer
    la base d'exemple complète (documents.exemple.json)."""
    if not os.path.exists(FICHIER_DONNEES):
        if messagebox.askyesno(
            "Fichier de données introuvable",
            "Le fichier documents.json est introuvable.\n\n"
            "Voulez-vous restaurer la base d'exemple complète\n"
            "(documents.exemple.json) ?"):
            exemple = charger_json_exemple()
            sauvegarder_donnees(exemple)
            return exemple
        return None
    try:
        with open(FICHIER_DONNEES, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        if messagebox.askyesno(
            "Fichier de données corrompu",
            f"documents.json est illisible ({e}).\n\n"
            "Voulez-vous restaurer la base d'exemple complète ?\n"
            "(Le fichier actuel sera renommé en documents.json.bak)"):
            os.replace(FICHIER_DONNEES, FICHIER_DONNEES + ".bak")
            exemple = charger_json_exemple()
            sauvegarder_donnees(exemple)
            return exemple
        return None


def sauvegarder_donnees(racine):
    """Écrit la hiérarchie dans documents.json (indentation lisible) et
    régénère automatiquement index.html si le modèle est présent."""
    with open(FICHIER_DONNEES, "w", encoding="utf-8") as f:
        json.dump(racine, f, ensure_ascii=False, indent=2)
        f.write("\n")
    regenerer_html()


def regenerer_html():
    """Régénère index.html à partir de documents.json + _modele_index.html."""
    modele = os.path.join(DOSSIER_APP, "_modele_index.html")
    if not os.path.exists(modele):
        return
    try:
        with open(FICHIER_DONNEES, "r", encoding="utf-8") as f:
            donnees = f.read()
        with open(modele, "r", encoding="utf-8") as f:
            html = f.read().replace("__DONNEES__", donnees)
        with open(os.path.join(DOSSIER_APP, "index.html"), "w", encoding="utf-8") as f:
            f.write(html)
    except OSError:
        pass


def charger_racine_docs():
    """Dossier local racine des documents (config.json, dossier app par défaut)."""
    try:
        with open(FICHIER_CONFIG, "r", encoding="utf-8") as f:
            return json.load(f).get("racine_documents") or DOSSIER_DOCS_DEFAUT
    except (OSError, json.JSONDecodeError):
        return DOSSIER_DOCS_DEFAUT


def sauvegarder_racine_docs(chemin):
    with open(FICHIER_CONFIG, "w", encoding="utf-8") as f:
        json.dump({"racine_documents": chemin}, f, ensure_ascii=False, indent=2)


def formater_date_fr(date_iso):
    """'2020-11-15' -> '15 novembre 2020'."""
    try:
        d = datetime.strptime(date_iso, "%Y-%m-%d")
        return f"{d.day} {MOIS_FR[d.month - 1]} {d.year}"
    except (ValueError, TypeError):
        return date_iso or "Date inconnue"


def slugifier(titre):
    """'Instructions n°1' -> 'instructions-n-1' (nom de dossier local)."""
    t = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t or "sans-nom"


def trouver_noeud(noeud, id_cible, parent=None):
    """Retourne (noeud, parent) pour un id, sinon None."""
    if noeud.get("id") == id_cible:
        return noeud, parent
    for enfant in noeud.get("enfants", []):
        trouve = trouver_noeud(enfant, id_cible, noeud)
        if trouve:
            return trouve
    return None


def trouver_chaine(racine, id_cible):
    """Liste des nœuds de la racine jusqu'au nœud cible (inclus)."""
    if racine.get("id") == id_cible:
        return [racine]
    for enfant in racine.get("enfants", []):
        chaine = trouver_chaine(enfant, id_cible)
        if chaine:
            return [racine] + chaine
    return []


def compter_documents(noeud):
    if noeud.get("type") == "document":
        return 1
    return sum(compter_documents(e) for e in noeud.get("enfants", []))


def lister_familles(noeud, resultat=None):
    if resultat is None:
        resultat = []
    if noeud.get("type") == "famille":
        resultat.append(noeud)
    for e in noeud.get("enfants", []):
        lister_familles(e, resultat)
    return resultat


def lister_conteneurs(noeud, resultat=None):
    """Tous les nœuds pouvant contenir d'autres nœuds (dossier + famille)."""
    if resultat is None:
        resultat = []
    if noeud.get("type") in ("dossier", "famille"):
        resultat.append(noeud)
    for e in noeud.get("enfants", []):
        lister_conteneurs(e, resultat)
    return resultat


def noeud_correspond(noeud, requete):
    texte = (noeud.get("titre", "") + " " + noeud.get("description", "")).lower()
    return requete in texte


def categorie_de(chaine):
    """Type de document selon la famille parente (instruction/guide/...)."""
    for noeud in reversed(chaine):
        if noeud.get("type") == "famille":
            t = noeud.get("titre", "").lower()
            for cle in COULEURS_TYPES:
                if cle in t:
                    return cle
            return "defaut"
    return "defaut"


def chemin_local_noeud(racine_docs, chaine):
    """Chemin local d'un nœud : racine_docs + slugs des ancêtres."""
    return os.path.join(racine_docs, *[slugifier(n.get("titre", "")) for n in chaine[1:]])


def creer_dossier_local(racine_docs, chaine):
    chemin = chemin_local_noeud(racine_docs, chaine)
    os.makedirs(chemin, exist_ok=True)
    return chemin


def resoudre_fichier(fichier, racine_docs):
    """Retourne le chemin absolu du fichier. Le JSON contient toujours un
    chemin relatif au dossier de l'application ("documents/...") ; on cherche
    d'abord là, puis dans la racine des documents choisie (avec et sans le
    préfixe "documents/")."""
    if not fichier:
        return None
    candidats = [os.path.join(DOSSIER_APP, fichier),
                 os.path.join(racine_docs, fichier)]
    if fichier.startswith("documents/"):
        candidats.append(os.path.join(racine_docs, fichier[len("documents/"):]))
    for chemin in candidats:
        if os.path.isfile(chemin):
            return chemin
    return candidats[0]


def extraire_infos_pdf(chemin):
    """Infos affichables pour un PDF avec la bibliothèque standard seule :
    taille du fichier et nombre de pages estimé (occurrences /Type /Page)."""
    infos = {"taille": "", "pages": None}
    try:
        taille = os.path.getsize(chemin)
        infos["taille"] = f"{taille / 1024:.0f} Ko" if taille < 1024 * 1024 else f"{taille / 1048576:.1f} Mo"
        with open(chemin, "rb") as f:
            contenu = f.read()
        infos["pages"] = len(re.findall(rb"/Type\s*/Page[^s]", contenu)) or None
    except OSError:
        pass
    return infos


def chemin_fichier_json(chaine_famille, nom_fichier):
    """Chemin stocké dans le JSON : toujours relatif au dossier de
    l'application, préfixe "documents/" (chemin stable pour index.html)."""
    relatif = os.path.join(*[slugifier(n.get("titre", "")) for n in chaine_famille[1:]], nom_fichier)
    return os.path.join("documents", relatif).replace(os.sep, "/")


# ----------------------------------------------------------------------
# Classe principale
# ----------------------------------------------------------------------

class GestionnaireDocuments(tk.Tk):
    """Fenêtre principale : arbre à gauche, fiche + aperçu à droite."""

    def __init__(self):
        super().__init__()
        self.title("Gestionnaire de documents officiels")
        self.geometry("1100x650")
        self.minsize(800, 450)

        self.racine = charger_donnees()
        self.racine_docs = charger_racine_docs()
        self.id_selection = None
        self._image_apercu = None  # conserve la référence PhotoImage

        self._configurer_style()
        self._poser_fond()  # image de fond discrète si présente
        self._construire_interface()
        self.remplir_arbre()

    def _poser_fond(self):
        """Image de fond (fond_satellite.png) en arrière-plan, sous les
        panneaux opaques : la lisibilité du texte n'est pas affectée."""
        chemin = os.path.join(DOSSIER_APP, "fond_satellite.png")
        self._image_fond = None
        if not os.path.exists(chemin):
            return
        try:
            self._image_fond = tk.PhotoImage(file=chemin)
            canvas = tk.Canvas(self, highlightthickness=0, bd=0)
            canvas.place(x=0, y=0, relwidth=1, relheight=1)
            canvas.create_image(0, 0, anchor=tk.NW, image=self._image_fond)
            canvas.lower()
        except tk.TclError:
            self._image_fond = None

    def _configurer_style(self):
        """Thème moderne : fond clair, panneaux blancs, boutons accentués."""
        self.configure(bg=COULEUR_FOND)
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", background=COULEUR_FOND, foreground=COULEUR_TEXTE,
                        font=POLICE)
        style.configure("TFrame", background=COULEUR_FOND)
        style.configure("Header.TFrame", background=COULEUR_PANNEAU)
        style.configure("Panel.TFrame", background=COULEUR_PANNEAU)
        style.configure("TLabel", background=COULEUR_FOND, foreground=COULEUR_TEXTE,
                        font=POLICE)
        style.configure("Header.TLabel", background=COULEUR_PANNEAU,
                        foreground=COULEUR_TEXTE)
        style.configure("Titre.TLabel", background=COULEUR_PANNEAU,
                        font=(POLICE[0], 13, "bold"))
        style.configure("SousTitre.TLabel", background=COULEUR_PANNEAU,
                        foreground=COULEUR_GRIS, font=(POLICE[0], 9))
        style.configure("Panel.TLabel", background=COULEUR_PANNEAU)
        style.configure("Gris.TLabel", background=COULEUR_FOND, foreground=COULEUR_GRIS)
        style.configure("TButton", font=POLICE, padding=(10, 5))
        style.configure("Accent.TButton", background=COULEUR_ACCENT,
                        foreground="#ffffff", font=(POLICE[0], 10, "bold"))
        style.map("Accent.TButton", background=[("active", COULEUR_ACCENT_FONCE)])
        style.configure("TEntry", fieldbackground=COULEUR_PANNEAU)
        style.configure("Card.TLabelframe", background=COULEUR_PANNEAU,
                        bordercolor=COULEUR_BORDURE)
        style.configure("Card.TLabelframe.Label", background=COULEUR_PANNEAU,
                        foreground=COULEUR_GRIS, font=(POLICE[0], 9, "bold"))
        style.configure("Treeview", background=COULEUR_PANNEAU,
                        fieldbackground=COULEUR_PANNEAU, foreground=COULEUR_TEXTE,
                        rowheight=26, font=POLICE)
        style.configure("Treeview.Heading", font=(POLICE[0], 10, "bold"),
                        background=COULEUR_FOND, foreground=COULEUR_TEXTE)
        style.map("Treeview", background=[("selected", COULEUR_SELECTION)],
                  foreground=[("selected", COULEUR_TEXTE)])
        style.configure("TPanedwindow", background=COULEUR_FOND)

    # -- interface --------------------------------------------------------

    def _construire_interface(self):
        # Bandeau d'en-tête.
        entete = ttk.Frame(self, style="Header.TFrame", padding=(12, 8))
        entete.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(entete, text="Gestionnaire de documents officiels",
                  style="Titre.TLabel").pack(side=tk.LEFT)
        ttk.Label(entete, text="Bibliothèque réglementaire",
                  style="SousTitre.TLabel").pack(side=tk.LEFT, padx=(12, 0), pady=(6, 0))

        # Barre de recherche + actions.
        barre = ttk.Frame(self, padding=(8, 6))
        barre.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(barre, text="Rechercher :").pack(side=tk.LEFT)
        self.var_recherche = tk.StringVar()
        self.var_recherche.trace_add("write", lambda *_: self.appliquer_recherche())
        entree = ttk.Entry(barre, textvariable=self.var_recherche, width=35)
        entree.pack(side=tk.LEFT, padx=5)
        entree.bind("<Return>", lambda _e: self.appliquer_recherche())
        ttk.Button(barre, text="Réinitialiser",
                   command=self.reinitialiser_recherche).pack(side=tk.LEFT, padx=5)
        self.label_resultats = ttk.Label(barre, text="", style="Gris.TLabel")
        self.label_resultats.pack(side=tk.LEFT, padx=10)
        self.bouton_ajouter = ttk.Button(barre, text="+ Ajouter un document",
                                         style="Accent.TButton",
                                         command=self.formulaire_ajout)
        self.bouton_ajouter.pack(side=tk.RIGHT, padx=3)
        self.bouton_deplacer = ttk.Button(barre, text="Déplacer…",
                                          command=self.deplacer_selection)
        self.bouton_deplacer.pack(side=tk.RIGHT, padx=3)
        self.bouton_supprimer = ttk.Button(barre, text="Supprimer",
                                           command=self.supprimer_selection)
        self.bouton_supprimer.pack(side=tk.RIGHT, padx=3)
        self.bouton_modifier = ttk.Button(barre, text="Modifier",
                                          command=self.formulaire_modification)
        self.bouton_modifier.pack(side=tk.RIGHT, padx=3)
        self._mettre_a_jour_boutons()

        panneaux = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        panneaux.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        cadre_arbre = ttk.Frame(panneaux, style="Panel.TFrame", padding=6)
        self.arbre = ttk.Treeview(cadre_arbre, show="tree")
        self.arbre.tag_configure("dossier", font=("TkDefaultFont", 9, "bold"))
        self.arbre.tag_configure("famille", font=("TkDefaultFont", 9, "bold"),
                                 foreground="#7a4d00")
        self.arbre.tag_configure("trouve", font=("TkDefaultFont", 9, "bold"),
                                 foreground="#b00000")
        for cle, couleur in COULEURS_TYPES.items():
            self.arbre.tag_configure("cat-" + cle, foreground=couleur)
        self.arbre.tag_configure("cat-defaut", foreground=COULEUR_DEFAUT)
        self.arbre.bind("<<TreeviewSelect>>", self.on_selection)
        self.arbre.bind("<Double-1>", self.on_double_clic)
        # Glisser-déposer pour déplacer visuellement un dossier/une famille.
        self.arbre.bind("<ButtonPress-1>", self.on_presse_souris)
        self.arbre.bind("<ButtonRelease-1>", self.on_relache_souris)
        self._item_presse = None
        defil = ttk.Scrollbar(cadre_arbre, orient=tk.VERTICAL, command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=defil.set)
        self.arbre.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        defil.pack(side=tk.RIGHT, fill=tk.Y)
        panneaux.add(cadre_arbre, weight=3)

        self.cadre_fiche = ttk.Frame(panneaux, style="Panel.TFrame", padding=14)
        panneaux.add(self.cadre_fiche, weight=2)

        menu = tk.Menu(self)
        menu_fichier = tk.Menu(menu, tearoff=0)
        menu_fichier.add_command(label="Choisir le dossier racine des documents…",
                                 command=self.choisir_racine_docs)
        menu_fichier.add_command(label="Déplacer toute la bibliothèque vers…",
                                 command=self.deplacer_bibliotheque)
        menu_fichier.add_command(label="Régénérer index.html",
                                 command=lambda: (regenerer_html(),
                                                  messagebox.showinfo("index.html", "index.html régénéré.")))
        menu_fichier.add_command(label="Restaurer la base d'exemple…",
                                 command=self.restaurer_exemple)
        menu_fichier.add_separator()
        menu_fichier.add_command(label="Quitter", command=self.destroy)
        menu.add_cascade(label="Fichier", menu=menu_fichier)
        menu_arb = tk.Menu(menu, tearoff=0)
        menu_arb.add_command(label="Nouvel élément (dossier ou famille)…",
                             command=self.ajouter_conteneur)
        menu_arb.add_command(label="Renommer", command=self.renommer_selection)
        menu_arb.add_command(label="Déplacer vers…", command=self.deplacer_selection)
        menu_arb.add_command(label="Supprimer le dossier/famille", command=self.supprimer_conteneur)
        menu.add_cascade(label="Arborescence", menu=menu_arb)
        self.config(menu=menu)

        self._construire_fiche_vide()

    def _construire_fiche_vide(self):
        for w in self.cadre_fiche.winfo_children():
            w.destroy()
        ttk.Label(self.cadre_fiche,
                  text="Sélectionnez un élément dans l'arbre à gauche.",
                  style="Panel.TLabel", foreground=COULEUR_GRIS,
                  wraplength=380).pack(anchor=tk.NW)

    # -- arbre ------------------------------------------------------------

    def _ids_ouverts(self, parent=""):
        """Ensemble des id des nœuds actuellement dépliés (récursif)."""
        ouverts = set()
        for item in self.arbre.get_children(parent):
            if self.arbre.item(item, "open"):
                ouverts.add(item)
            ouverts |= self._ids_ouverts(item)
        return ouverts

    def remplir_arbre(self, requete=""):
        ouverts = self._ids_ouverts()
        self.arbre.delete(*self.arbre.get_children())
        if self.racine is None:
            return
        compteur = [0]
        self._inserer_noeud("", self.racine, requete, compteur, [self.racine])
        # On rouvre les nœuds qui étaient dépliés (l'arbre garde son état).
        for item in self.arbre.get_children():
            self._rouvrir(item, ouverts)
        if requete:
            n = compteur[0]
            self.label_resultats.config(
                text=f"{n} résultat{'s' if n > 1 else ''}")
        else:
            self.label_resultats.config(text="")
        # On restaure la sélection si le nœud existe encore.
        if self.id_selection and self.arbre.exists(self.id_selection):
            self.arbre.selection_set(self.id_selection)
            self.arbre.see(self.id_selection)

    def _rouvrir(self, item, ouverts):
        if item in ouverts:
            self.arbre.item(item, open=True)
        for enfant in self.arbre.get_children(item):
            self._rouvrir(enfant, ouverts)

    def _inserer_noeud(self, parent, noeud, requete, compteur, chaine):
        correspond = not requete or noeud_correspond(noeud, requete)
        enfants_visibles = [e for e in noeud.get("enfants", [])
                            if self._a_descendant_correspondant(e, requete)]
        if requete and not correspond and not enfants_visibles:
            return
        if requete and correspond:
            compteur[0] += 1
        type_noeud = noeud.get("type", "dossier")
        if type_noeud == "document":
            cle = categorie_de(chaine)
            tags = ("cat-" + cle,)
        else:
            tags = (type_noeud,)
        if requete and correspond:
            tags = tags + ("trouve",)
        item = self.arbre.insert(parent, tk.END, iid=noeud.get("id"),
                                 text=self._icone(noeud) + " " + noeud.get("titre", ""),
                                 tags=tags, open=bool(requete))
        for e in enfants_visibles:
            self._inserer_noeud(item, e, requete, compteur, chaine + [e])

    def _a_descendant_correspondant(self, noeud, requete):
        if not requete:
            return True
        if noeud_correspond(noeud, requete):
            return True
        return any(self._a_descendant_correspondant(e, requete)
                   for e in noeud.get("enfants", []))

    def _icone(self, noeud):
        return {"dossier": "📁", "famille": "🗂", "document": "📄"}.get(
            noeud.get("type"), "•")

    def on_double_clic(self, _event):
        item = self.arbre.focus()
        if item:
            self.arbre.item(item, open=not self.arbre.item(item, "open"))

    def on_presse_souris(self, event):
        self._item_presse = self.arbre.identify_row(event.y)

    def on_relache_souris(self, event):
        """Glisser-déposer : déplace l'élément pressé sous la cible."""
        source, self._item_presse = self._item_presse, None
        cible = self.arbre.identify_row(event.y)
        if not source or not cible or source == cible:
            return
        t_source = trouver_noeud(self.racine, source)
        t_cible = trouver_noeud(self.racine, cible)
        if not t_source or not t_cible:
            return
        ns, ps = t_source
        nc = t_cible[0]
        if ns.get("type") not in ("dossier", "famille"):
            return
        if nc.get("type") not in ("dossier", "famille"):
            return
        if any(n["id"] == ns["id"] for n in trouver_chaine(nc, ns["id"])):
            return  # interdit de déplacer dans son propre sous-arbre
        if not messagebox.askyesno(
                "Déplacer",
                f"Déplacer « {ns.get('titre', '')} » sous « {nc.get('titre', '')} » ?"):
            return
        self._deplacer_noeud(ns, ps, nc)
        self.remplir_arbre(self.var_recherche.get().strip().lower())
        self.on_selection(None)

    def _deplacer_noeud(self, noeud, parent, destination):
        """Déplace un nœud dans l'arbre ET son dossier/fichiers en local."""
        ancien_chemin = chemin_local_noeud(
            self.racine_docs, trouver_chaine(self.racine, noeud["id"]))
        parent["enfants"].remove(noeud)
        destination.setdefault("enfants", []).append(noeud)
        nouveau_chemin = chemin_local_noeud(
            self.racine_docs, trouver_chaine(self.racine, noeud["id"]))
        if os.path.isdir(ancien_chemin) and os.path.abspath(ancien_chemin) != os.path.abspath(nouveau_chemin):
            os.makedirs(os.path.dirname(nouveau_chemin), exist_ok=True)
            try:
                if os.path.exists(nouveau_chemin):
                    for element in os.listdir(ancien_chemin):
                        shutil.move(os.path.join(ancien_chemin, element),
                                    os.path.join(nouveau_chemin, element))
                    os.rmdir(ancien_chemin)
                else:
                    shutil.move(ancien_chemin, nouveau_chemin)
            except OSError as e:
                messagebox.showwarning("Dossier local", f"Déplacement local impossible :\n{e}")
        self._deplacer_fichiers_sous_arbre(noeud)
        sauvegarder_donnees(self.racine)

    def on_selection(self, _event):
        sel = self.arbre.selection()
        if not sel:
            self.id_selection = None
            self._mettre_a_jour_boutons()
            return
        self.id_selection = sel[0]
        trouve = trouver_noeud(self.racine, self.id_selection)
        if trouve:
            self.afficher_fiche(trouve[0])
        self._mettre_a_jour_boutons()

    def _mettre_a_jour_boutons(self):
        """Boutons contextuels : Modifier/Supprimer actifs seulement si un
        document est sélectionné ; Déplacer seulement si dossier/famille."""
        type_sel = None
        if self.id_selection:
            trouve = trouver_noeud(self.racine, self.id_selection)
            if trouve:
                type_sel = trouve[0].get("type")
        est_doc = type_sel == "document"
        est_conteneur = type_sel in ("dossier", "famille")
        self.bouton_modifier.config(state="normal" if est_doc else "disabled")
        self.bouton_supprimer.config(state="normal" if est_doc else "disabled")
        self.bouton_deplacer.config(state="normal" if est_conteneur else "disabled")

    # -- fiche ------------------------------------------------------------

    def afficher_fiche(self, noeud):
        for w in self.cadre_fiche.winfo_children():
            w.destroy()
        self._image_apercu = None
        chaine = trouver_chaine(self.racine, noeud.get("id"))
        if noeud.get("type") == "document":
            self._fiche_document(noeud, chaine)
        else:
            self._fiche_dossier(noeud)

    def _fiche_document(self, noeud, chaine):
        couleur = COULEURS_TYPES.get(categorie_de(chaine), COULEUR_DEFAUT)
        ttk.Label(self.cadre_fiche, text=noeud.get("titre", "Sans titre"),
                  style="Panel.TLabel", font=(POLICE[0], 13, "bold"),
                  foreground=couleur, wraplength=380,
                  justify=tk.LEFT).pack(anchor=tk.NW, pady=(0, 6))
        ttk.Label(self.cadre_fiche,
                  text="Date de parution : " + formater_date_fr(noeud.get("date", "")),
                  style="Panel.TLabel", wraplength=380).pack(anchor=tk.NW, pady=(0, 6))
        ttk.Label(self.cadre_fiche, text=noeud.get("description", ""),
                  style="Panel.TLabel", wraplength=380,
                  justify=tk.LEFT).pack(anchor=tk.NW, pady=(0, 10))

        # Aperçu : image affichée en ligne ; PDF -> fiche PDF (métadonnées)
        # puis ouverture dans le lecteur par défaut (stdlib ne rend pas le PDF).
        chemin = resoudre_fichier(noeud.get("fichier", ""), self.racine_docs)
        ext = os.path.splitext(chemin or "")[1].lower()
        cadre_apercu = ttk.LabelFrame(self.cadre_fiche, text="Aperçu",
                                      style="Card.TLabelframe", padding=8)
        cadre_apercu.pack(anchor=tk.NW, pady=(0, 10), fill=tk.X)
        if chemin and os.path.isfile(chemin) and ext in EXTENSIONS_APERCU:
            try:
                img = tk.PhotoImage(file=chemin)
                facteur = max(1, max(img.width(), img.height()) // 280)
                self._image_apercu = img.subsample(facteur, facteur)
                ttk.Label(cadre_apercu, image=self._image_apercu,
                          background=COULEUR_PANNEAU).pack()
            except tk.TclError:
                ttk.Label(cadre_apercu, text="Aperçu image illisible.",
                          style="Panel.TLabel", wraplength=340).pack(anchor=tk.W)
        elif ext == ".pdf" and chemin and os.path.isfile(chemin):
            infos = extraire_infos_pdf(chemin)
            resume = f"📄 {os.path.basename(chemin)}"
            details = []
            if infos["taille"]:
                details.append(infos["taille"])
            if infos["pages"]:
                details.append(f"~{infos['pages']} page{'s' if infos['pages'] > 1 else ''}")
            if details:
                resume += " — " + ", ".join(details)
            ttk.Label(cadre_apercu, text=resume, style="Panel.TLabel",
                      font=(POLICE[0], 10, "bold"), wraplength=340).pack(anchor=tk.W)
            ttk.Label(cadre_apercu,
                      text="Le rendu des pages n'est pas possible avec la bibliothèque\n"
                           "standard seule : ouvrez le PDF dans votre lecteur habituel.",
                      style="Panel.TLabel", foreground=COULEUR_GRIS,
                      wraplength=340, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 0))
        else:
            ttk.Label(cadre_apercu, text="Pas d'aperçu pour ce fichier.",
                      style="Panel.TLabel", wraplength=340).pack(anchor=tk.W)

        if noeud.get("lien"):
            # Lien affiché en texte brut : l'application n'ouvre aucune URL.
            ttk.Label(self.cadre_fiche, text="Lien : " + noeud["lien"],
                      style="Panel.TLabel", foreground=COULEUR_GRIS,
                      wraplength=380).pack(anchor=tk.NW, pady=(0, 8))
        boutons = ttk.Frame(self.cadre_fiche)
        boutons.pack(anchor=tk.NW)
        ttk.Button(boutons, text="Ouvrir le document", style="Accent.TButton",
                   command=lambda: self.ouvrir_fichier(noeud)).pack(side=tk.LEFT)

    def _fiche_dossier(self, noeud):
        nb = compter_documents(noeud)
        sous = [e for e in noeud.get("enfants", []) if e.get("type") == "famille"]
        lignes = [
            (noeud.get("titre", "Sans titre"), (POLICE[0], 13, "bold")),
            (f"{nb} document{'s' if nb > 1 else ''} contenu{'s' if nb > 1 else ''}", None),
            (f"{len(sous)} sous-famille{'s' if len(sous) > 1 else ''}"
             + (": " + ", ".join(f["titre"] for f in sous) if sous else ""), None),
        ]
        for texte, police in lignes:
            ttk.Label(self.cadre_fiche, text=texte, style="Panel.TLabel",
                      font=police, wraplength=380,
                      justify=tk.LEFT).pack(anchor=tk.NW, pady=3)

    # -- ouverture ----------------------------------------------------------

    def ouvrir_fichier(self, noeud):
        chemin = resoudre_fichier(noeud.get("fichier", ""), self.racine_docs)
        if not noeud.get("fichier"):
            messagebox.showwarning("Aucun fichier", "Ce document n'a pas de fichier associé.")
            return
        if not (chemin and os.path.isfile(chemin)):
            messagebox.showerror("Fichier introuvable",
                                 f"Fichier introuvable :\n{noeud.get('fichier', '')}")
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(chemin)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", chemin])
            else:
                subprocess.Popen(["xdg-open", chemin])
        except OSError as e:
            messagebox.showerror("Erreur d'ouverture",
                                 f"Impossible d'ouvrir le fichier :\n{e}")

    # -- recherche ----------------------------------------------------------

    def appliquer_recherche(self):
        self.remplir_arbre(self.var_recherche.get().strip().lower())

    def reinitialiser_recherche(self):
        self.var_recherche.set("")
        self.remplir_arbre()
        self.id_selection = None
        self._construire_fiche_vide()
        self._mettre_a_jour_boutons()

    # -- dossier racine des documents ---------------------------------------

    def restaurer_exemple(self):
        """Restaure documents.json depuis documents.exemple.json (avec confirmation)."""
        if not os.path.exists(FICHIER_EXEMPLE):
            messagebox.showerror("Base d'exemple introuvable",
                                 "documents.exemple.json est introuvable.")
            return
        if not messagebox.askyesno(
                "Restaurer la base d'exemple",
                "Remplacer documents.json actuel par la base d'exemple complète ?\n"
                "(L'ancien fichier sera renommé en documents.json.bak)"):
            return
        if os.path.exists(FICHIER_DONNEES):
            os.replace(FICHIER_DONNEES, FICHIER_DONNEES + ".bak")
        exemple = charger_json_exemple()
        sauvegarder_donnees(exemple)  # régénère aussi index.html
        self.racine = exemple
        self.id_selection = None
        self.remplir_arbre()
        self._construire_fiche_vide()
        self._mettre_a_jour_boutons()
        messagebox.showinfo("Base restaurée", "La base d'exemple a été restaurée.")

    def choisir_racine_docs(self):
        chemin = filedialog.askdirectory(
            initialdir=self.racine_docs,
            title="Choisir le dossier racine où refléter l'arborescence")
        if not chemin:
            return
        self.racine_docs = chemin
        sauvegarder_racine_docs(chemin)
        # L'arborescence complète est créée immédiatement dans ce dossier.
        for conteneur in lister_conteneurs(self.racine):
            creer_dossier_local(chemin, trouver_chaine(self.racine, conteneur["id"]))
        messagebox.showinfo("Dossier racine",
                            f"Dossier racine des documents :\n{chemin}\n"
                            "L'arborescence y a été recréée.")

    def deplacer_bibliotheque(self):
        """Déplace tout le contenu de la bibliothèque (arborescence + fichiers)
        vers un nouveau dossier racine."""
        chemin = filedialog.askdirectory(
            initialdir=os.path.dirname(self.racine_docs) or DOSSIER_APP,
            title="Nouveau dossier de la bibliothèque (arborescence + fichiers)")
        if not chemin:
            return
        if os.path.abspath(chemin) == os.path.abspath(self.racine_docs):
            return
        if not messagebox.askyesno(
                "Déplacer la bibliothèque",
                f"Déplacer tout le contenu de « {self.racine_docs} »\nvers « {chemin} » ?"):
            return
        os.makedirs(chemin, exist_ok=True)
        try:
            for element in os.listdir(self.racine_docs):
                shutil.move(os.path.join(self.racine_docs, element),
                            os.path.join(chemin, element))
        except OSError as e:
            messagebox.showerror("Déplacement impossible", f"Erreur :\n{e}")
            return
        self.racine_docs = chemin
        sauvegarder_racine_docs(chemin)
        messagebox.showinfo("Bibliothèque déplacée",
                            f"La bibliothèque (arborescence + fichiers) est maintenant dans :\n{chemin}")

    # -- arborescence : créer / renommer / déplacer / supprimer --------------

    def ajouter_conteneur(self):
        """Crée un dossier (niveau intermédiaire) ou une famille (catégorie
        de documents) ; le dossier local correspondant est créé aussi."""
        if self.racine is None:
            return
        conteneurs = lister_conteneurs(self.racine)
        fen = tk.Toplevel(self)
        fen.title("Nouvel élément de l'arborescence")
        fen.transient(self)
        fen.grab_set()
        var_type = tk.StringVar(value="famille")
        ttk.Label(fen, text="Type :").grid(row=0, column=0, padx=8, pady=6, sticky=tk.W)
        ttk.Radiobutton(fen, text="Famille — catégorie de documents "
                                   "(Instructions, Guides, Notes…)",
                        variable=var_type, value="famille").grid(row=0, column=1, sticky=tk.W)
        ttk.Radiobutton(fen, text="Dossier — niveau intermédiaire (ex. une direction)",
                        variable=var_type, value="dossier").grid(row=1, column=1, sticky=tk.W)
        ttk.Label(fen, text="Nom :").grid(row=2, column=0, padx=8, pady=6, sticky=tk.W)
        entree = ttk.Entry(fen, width=40)
        entree.grid(row=2, column=1, padx=8, pady=6)
        ttk.Label(fen, text="Sous :").grid(row=3, column=0, padx=8, pady=6, sticky=tk.W)
        combo = ttk.Combobox(fen, state="readonly", width=37,
                             values=[c.get("titre", "") for c in conteneurs])
        combo.grid(row=3, column=1, padx=8, pady=6)
        combo.current(0)

        def valider():
            titre = entree.get().strip()
            type_noeud = var_type.get()
            if not titre:
                messagebox.showwarning("Nom requis", "Indiquez un nom.", parent=fen)
                return
            parent = conteneurs[combo.current()]
            nouveau = {"id": type_noeud + "-" + datetime.now().strftime("%Y%m%d%H%M%S"),
                       "titre": titre, "type": type_noeud, "enfants": []}
            parent.setdefault("enfants", []).append(nouveau)
            chaine = trouver_chaine(self.racine, nouveau["id"])
            creer_dossier_local(self.racine_docs, chaine)  # dossier local créé aussi
            sauvegarder_donnees(self.racine)
            self.remplir_arbre(self.var_recherche.get().strip().lower())
            fen.destroy()

        ttk.Button(fen, text="Créer", style="Accent.TButton",
                   command=valider).grid(row=4, column=0, pady=10, padx=8)
        ttk.Button(fen, text="Annuler", command=fen.destroy).grid(row=4, column=1, pady=10, sticky=tk.W)

    def renommer_selection(self):
        if not self._selection_conteneur():
            return
        noeud, parent = trouver_noeud(self.racine, self.id_selection)
        ancien = noeud.get("titre", "")
        nouveau = tk.simpledialog.askstring("Renommer", "Nouveau nom :",
                                             initialvalue=ancien, parent=self)
        if not nouveau or nouveau == ancien:
            return
        chaine = trouver_chaine(self.racine, noeud["id"])
        ancien_chemin = chemin_local_noeud(self.racine_docs, chaine)
        noeud["titre"] = nouveau
        chaine = trouver_chaine(self.racine, noeud["id"])
        nouveau_chemin = chemin_local_noeud(self.racine_docs, chaine)
        if os.path.isdir(ancien_chemin) and ancien_chemin != nouveau_chemin:
            try:
                os.rename(ancien_chemin, nouveau_chemin)
            except OSError as e:
                messagebox.showwarning("Dossier local", f"Renommage local impossible :\n{e}")
        sauvegarder_donnees(self.racine)
        self.remplir_arbre(self.var_recherche.get().strip().lower())
        self.on_selection(None)

    def deplacer_selection(self):
        if not self._selection_conteneur():
            return
        noeud, parent = trouver_noeud(self.racine, self.id_selection)
        conteneurs = [c for c in lister_conteneurs(self.racine)
                      if c["id"] != noeud["id"]
                      and noeud["id"] not in [n["id"] for n in trouver_chaine(c, noeud["id"])]]
        if not conteneurs:
            messagebox.showinfo("Déplacer", "Aucune destination possible.")
            return
        fen = tk.Toplevel(self)
        fen.title("Déplacer vers…")
        fen.transient(self)
        fen.grab_set()
        ttk.Label(fen, text=f"Déplacer « {noeud.get('titre', '')} » vers :").pack(padx=10, pady=6)
        combo = ttk.Combobox(fen, state="readonly", width=40,
                             values=[c.get("titre", "") for c in conteneurs])
        combo.pack(padx=10, pady=4)
        combo.current(0)

        def valider():
            destination = conteneurs[combo.current()]
            self._deplacer_noeud(noeud, parent, destination)
            self.remplir_arbre(self.var_recherche.get().strip().lower())
            fen.destroy()

    def _deplacer_fichiers_sous_arbre(self, noeud):
        """Déplace les fichiers des documents d'un sous-arbre vers le dossier
        local correspondant à leur nouvelle position, et met à jour le JSON."""
        for e in noeud.get("enfants", []):
            if e.get("type") == "document" and e.get("fichier"):
                src = resoudre_fichier(e["fichier"], self.racine_docs)
                # Le fichier va dans le dossier de sa famille (pas un sous-dossier
                # portant le nom du document).
                chaine = trouver_chaine(self.racine, e["id"])[:-1]
                nom = os.path.basename(e["fichier"])
                dst_dir = chemin_local_noeud(self.racine_docs, chaine)
                dst = os.path.join(dst_dir, nom)
                if src and os.path.isfile(src) and os.path.abspath(src) != os.path.abspath(dst):
                    try:
                        os.makedirs(dst_dir, exist_ok=True)
                        shutil.move(src, dst)
                    except OSError:
                        pass
                e["fichier"] = chemin_fichier_json(chaine, nom)
            self._deplacer_fichiers_sous_arbre(e)

    def supprimer_conteneur(self):
        if not self._selection_conteneur():
            return
        noeud, parent = trouver_noeud(self.racine, self.id_selection)
        if noeud is self.racine:
            messagebox.showinfo("Suppression", "La racine ne peut pas être supprimée.")
            return
        if not messagebox.askyesno(
                "Confirmer la suppression",
                f"Supprimer « {noeud.get('titre', '')} » et tout son contenu ?"):
            return
        parent["enfants"].remove(noeud)
        chemin = chemin_local_noeud(self.racine_docs, trouver_chaine(self.racine, noeud["id"]) or [noeud])
        if os.path.isdir(chemin):
            try:
                shutil.rmtree(chemin)
            except OSError as e:
                messagebox.showwarning("Dossier local", f"Suppression locale impossible :\n{e}")
        sauvegarder_donnees(self.racine)
        self.id_selection = None
        self.remplir_arbre(self.var_recherche.get().strip().lower())
        self._construire_fiche_vide()
        self._mettre_a_jour_boutons()

    def _selection_conteneur(self):
        if not self.id_selection:
            messagebox.showinfo("Aucune sélection", "Sélectionnez un dossier/famille dans l'arbre.")
            return False
        trouve = trouver_noeud(self.racine, self.id_selection)
        if not trouve or trouve[0].get("type") not in ("dossier", "famille"):
            messagebox.showinfo("Dossier requis", "Cette action concerne les dossiers/familles.")
            return False
        return True

    # -- documents : ajouter / modifier / supprimer ---------------------------

    def formulaire_ajout(self):
        familles = lister_familles(self.racine) if self.racine else []
        if not familles:
            messagebox.showwarning("Aucune famille",
                                   "Créez d'abord une famille (menu Arborescence).")
            return
        self._formulaire(None, familles)

    def formulaire_modification(self):
        if not self.id_selection:
            messagebox.showinfo("Aucune sélection", "Sélectionnez un document dans l'arbre.")
            return
        trouve = trouver_noeud(self.racine, self.id_selection)
        if not trouve or trouve[0].get("type") != "document":
            messagebox.showinfo("Document requis", "Sélectionnez un document à modifier.")
            return
        self._formulaire(trouve[0], lister_familles(self.racine))

    def _formulaire(self, noeud, familles):
        """Formulaire d'ajout / modification d'un document, avec copie du
        fichier choisi dans le dossier local correspondant à la famille."""
        fen = tk.Toplevel(self)
        fen.title("Modifier la fiche" if noeud else "Ajouter un document")
        fen.transient(self)
        fen.grab_set()

        valeurs = {"titre": "", "date": "", "description": "", "fichier": "", "lien": ""}
        if noeud:
            valeurs.update({k: noeud.get(k, "") for k in valeurs})
        champs = {}
        lignes = [("Titre", "titre"), ("Date (AAAA-MM-JJ)", "date"),
                  ("Description", "description"), ("Lien (optionnel)", "lien")]
        for i, (label, cle) in enumerate(lignes):
            ttk.Label(fen, text=label).grid(row=i, column=0, sticky=tk.W, padx=8, pady=4)
            e = ttk.Entry(fen, width=45)
            e.insert(0, valeurs[cle])
            e.grid(row=i, column=1, padx=8, pady=4)
            champs[cle] = e

        # Choix du fichier local à ajouter (copié dans l'arborescence locale).
        ttk.Label(fen, text="Fichier du document").grid(row=4, column=0, sticky=tk.W, padx=8, pady=4)
        ligne_fichier = ttk.Frame(fen)
        ligne_fichier.grid(row=4, column=1, padx=8, pady=4)
        entree_fichier = ttk.Entry(ligne_fichier, width=33)
        entree_fichier.insert(0, valeurs["fichier"])
        entree_fichier.pack(side=tk.LEFT)
        chemin_source = [None]

        def parcourir():
            src = filedialog.askopenfilename(title="Choisir le fichier du document")
            if src:
                chemin_source[0] = src
                entree_fichier.delete(0, tk.END)
                entree_fichier.insert(0, os.path.basename(src))

        ttk.Button(ligne_fichier, text="Parcourir…", command=parcourir).pack(side=tk.LEFT, padx=4)

        ttk.Label(fen, text="Famille parente").grid(row=5, column=0, sticky=tk.W, padx=8, pady=4)
        combo = ttk.Combobox(fen, state="readonly", width=42,
                             values=[f.get("titre", "") for f in familles])
        combo.grid(row=5, column=1, padx=8, pady=4)
        if noeud:
            parent = trouver_noeud(self.racine, noeud["id"])[1]
            if parent is not None:
                combo.set(parent.get("titre", ""))
        else:
            combo.current(0)

        def valider():
            titre = champs["titre"].get().strip()
            date = champs["date"].get().strip()
            if not titre:
                messagebox.showwarning("Champ requis", "Le titre est obligatoire.", parent=fen)
                return
            if date:
                try:
                    datetime.strptime(date, "%Y-%m-%d")
                except ValueError:
                    messagebox.showwarning("Date invalide",
                                           "Format attendu : AAAA-MM-JJ.", parent=fen)
                    return
            index = combo.current()
            if index < 0:
                messagebox.showwarning("Famille requise", "Choisissez une famille.", parent=fen)
                return
            famille = familles[index]
            chaine_famille = trouver_chaine(self.racine, famille["id"])

            # Copie du fichier choisi dans le dossier local de la famille.
            fichier_json = entree_fichier.get().strip()
            if chemin_source[0]:
                nom = os.path.basename(chemin_source[0])
                cible = os.path.join(chemin_local_noeud(self.racine_docs, chaine_famille), nom)
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                shutil.copy2(chemin_source[0], cible)
                fichier_json = chemin_fichier_json(chaine_famille, nom)

            donnees = {"titre": titre, "date": date,
                       "description": champs["description"].get().strip(),
                       "fichier": fichier_json, "lien": champs["lien"].get().strip()}
            # Sécurité : si le fichier indiqué est introuvable mais existe dans
            # le dossier local de la famille courante, on corrige le chemin.
            if donnees["fichier"] and not os.path.isfile(
                    resoudre_fichier(donnees["fichier"], self.racine_docs)):
                nom = os.path.basename(donnees["fichier"])
                candidat = os.path.join(chemin_local_noeud(self.racine_docs, chaine_famille), nom)
                if os.path.isfile(candidat):
                    donnees["fichier"] = chemin_fichier_json(chaine_famille, nom)
            if noeud:
                ancienne_famille = trouver_noeud(self.racine, noeud["id"])[1]
                noeud.update(donnees)
                # Si la famille change, on déplace le fichier local.
                if ancienne_famille is not None and ancienne_famille["id"] != famille["id"] \
                        and noeud.get("fichier"):
                    src = resoudre_fichier(donnees["fichier"], self.racine_docs)
                    if src and os.path.isfile(src):
                        dst_dir = chemin_local_noeud(self.racine_docs, chaine_famille)
                        os.makedirs(dst_dir, exist_ok=True)
                        shutil.move(src, os.path.join(dst_dir, os.path.basename(src)))
                        noeud["fichier"] = chemin_fichier_json(
                            chaine_famille, os.path.basename(src))
            else:
                nouveau = {"id": "doc-" + datetime.now().strftime("%Y%m%d%H%M%S"),
                           "type": "document", "enfants": [], **donnees}
                famille.setdefault("enfants", []).append(nouveau)
                self.id_selection = nouveau["id"]  # le nouveau document reste sélectionné
            sauvegarder_donnees(self.racine)
            self.remplir_arbre(self.var_recherche.get().strip().lower())
            self.on_selection(None)
            fen.destroy()

        ttk.Button(fen, text="Enregistrer", style="Accent.TButton",
                   command=valider).grid(row=6, column=0, pady=10, padx=8)
        ttk.Button(fen, text="Annuler", command=fen.destroy).grid(
            row=6, column=1, pady=10, sticky=tk.W)

    def supprimer_selection(self):
        if not self.id_selection:
            messagebox.showinfo("Aucune sélection", "Sélectionnez un document dans l'arbre.")
            return
        trouve = trouver_noeud(self.racine, self.id_selection)
        if not trouve or trouve[0].get("type") != "document":
            messagebox.showinfo("Document requis", "Sélectionnez un document à supprimer.")
            return
        noeud, parent = trouve
        if not messagebox.askyesno("Confirmer la suppression",
                                   f"Supprimer « {noeud.get('titre', '')} » ?"):
            return
        parent.get("enfants", []).remove(noeud)
        sauvegarder_donnees(self.racine)
        self.id_selection = None
        self.remplir_arbre(self.var_recherche.get().strip().lower())
        self._construire_fiche_vide()
        self._mettre_a_jour_boutons()


if __name__ == "__main__":
    app = GestionnaireDocuments()
    app.mainloop()
