# -*- coding: utf-8 -*-
"""
Gestionnaire de documents officiels
===================================
Petite application de bureau (tkinter, bibliothèque standard uniquement)
pour naviguer dans une bibliothèque de documents classés par hiérarchie :
Autorité -> Directions -> Familles (instructions, directives, guides,
notes) -> Documents.

Lancement :  python gestionnaire.py
Les données sont dans documents.json (chemins de fichiers relatifs au
dossier de l'application, le dossier reste donc déplaçable sur clé USB).
"""

import json
import os
import subprocess
import sys
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import messagebox, ttk

# Dossier de l'application (là où se trouve ce script) : tous les
# chemins de documents y sont relatifs.
DOSSIER_APP = os.path.dirname(os.path.abspath(__file__))
FICHIER_DONNEES = os.path.join(DOSSIER_APP, "documents.json")

MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

# Exemple minimal proposé si documents.json est absent ou corrompu.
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
                {
                    "id": "instructions",
                    "titre": "Instructions",
                    "type": "famille",
                    "enfants": [],
                }
            ],
        }
    ],
}


# ----------------------------------------------------------------------
# Fonctions utilitaires sur les données (indépendantes de l'interface)
# ----------------------------------------------------------------------

def charger_donnees():
    """Charge documents.json. En cas de problème, propose de repartir
    du JSON d'exemple. Retourne la racine ou None."""
    if not os.path.exists(FICHIER_DONNEES):
        if messagebox.askyesno(
            "Fichier de données introuvable",
            "Le fichier documents.json est introuvable.\n\n"
            "Voulez-vous repartir du JSON d'exemple ?",
        ):
            sauvegarder_donnees(JSON_EXEMPLE)
            return JSON_EXEMPLE
        return None
    try:
        with open(FICHIER_DONNEES, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        if messagebox.askyesno(
            "Fichier de données corrompu",
            f"documents.json est illisible ({e}).\n\n"
            "Voulez-vous repartir du JSON d'exemple ?\n"
            "(Le fichier actuel sera renommé en documents.json.bak)",
        ):
            os.replace(FICHIER_DONNEES, FICHIER_DONNEES + ".bak")
            sauvegarder_donnees(JSON_EXEMPLE)
            return JSON_EXEMPLE
        return None


def sauvegarder_donnees(racine):
    """Écrit la hiérarchie dans documents.json avec une indentation lisible."""
    with open(FICHIER_DONNEES, "w", encoding="utf-8") as f:
        json.dump(racine, f, ensure_ascii=False, indent=2)
        f.write("\n")


def formater_date_fr(date_iso):
    """Convertit '2020-11-15' en '15 novembre 2020'."""
    try:
        d = datetime.strptime(date_iso, "%Y-%m-%d")
        return f"{d.day} {MOIS_FR[d.month - 1]} {d.year}"
    except (ValueError, TypeError):
        return date_iso or "Date inconnue"


def trouver_noeud(noeud, id_cible, parent=None):
    """Recherche récursive d'un nœud par son id.
    Retourne le tuple (noeud, parent)."""
    if noeud.get("id") == id_cible:
        return noeud, parent
    for enfant in noeud.get("enfants", []):
        trouve = trouver_noeud(enfant, id_cible, noeud)
        if trouve:
            return trouve
    return None


def compter_documents(noeud):
    """Nombre de documents contenus dans un nœud (récursif)."""
    if noeud.get("type") == "document":
        return 1
    return sum(compter_documents(e) for e in noeud.get("enfants", []))


def lister_familles(noeud, resultat=None):
    """Liste toutes les familles (nœuds de type 'famille') de l'arbre."""
    if resultat is None:
        resultat = []
    if noeud.get("type") == "famille":
        resultat.append(noeud)
    for enfant in noeud.get("enfants", []):
        lister_familles(enfant, resultat)
    return resultat


def noeud_correspond(noeud, requete):
    """Vrai si le titre ou la description contient la requête."""
    texte = (noeud.get("titre", "") + " " + noeud.get("description", "")).lower()
    return requete in texte


# ----------------------------------------------------------------------
# Classe principale de l'application
# ----------------------------------------------------------------------

class GestionnaireDocuments(tk.Tk):
    """Fenêtre principale : arbre à gauche, fiche du document à droite."""

    def __init__(self):
        super().__init__()
        self.title("Gestionnaire de documents officiels")
        self.geometry("1100x650")
        self.minsize(800, 450)

        self.racine = charger_donnees()
        self.id_selection = None

        self._construire_interface()
        self.remplir_arbre()

    # -- construction de l'interface ------------------------------------

    def _construire_interface(self):
        # Barre de recherche en haut.
        barre = ttk.Frame(self, padding=6)
        barre.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(barre, text="Rechercher :").pack(side=tk.LEFT)
        self.var_recherche = tk.StringVar()
        self.var_recherche.trace_add("write", lambda *_: self.appliquer_recherche())
        entree = ttk.Entry(barre, textvariable=self.var_recherche, width=40)
        entree.pack(side=tk.LEFT, padx=5)
        entree.bind("<Return>", lambda _e: self.appliquer_recherche())
        ttk.Button(barre, text="Réinitialiser",
                   command=self.reinitialiser_recherche).pack(side=tk.LEFT, padx=5)
        self.label_resultats = ttk.Label(barre, text="")
        self.label_resultats.pack(side=tk.LEFT, padx=10)

        # Deux panneaux : arbre à gauche, fiche à droite.
        panneaux = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        panneaux.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        cadre_arbre = ttk.Frame(panneaux)
        self.arbre = ttk.Treeview(cadre_arbre, show="tree")
        self.arbre.tag_configure("dossier", font=("TkDefaultFont", 9, "bold"))
        self.arbre.tag_configure("famille", foreground="#7a4d00")
        self.arbre.tag_configure("document", foreground="#003366")
        self.arbre.tag_configure("trouve", font=("TkDefaultFont", 9, "bold"),
                                 foreground="#b00000")
        self.arbre.bind("<<TreeviewSelect>>", self.on_selection)
        self.arbre.bind("<Double-1>", self.on_double_clic)
        barre_defil = ttk.Scrollbar(cadre_arbre, orient=tk.VERTICAL,
                                   command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=barre_defil.set)
        self.arbre.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        barre_defil.pack(side=tk.RIGHT, fill=tk.Y)
        panneaux.add(cadre_arbre, weight=3)

        self.cadre_fiche = ttk.Frame(panneaux, padding=12)
        panneaux.add(self.cadre_fiche, weight=2)

        # Menu d'édition.
        menu = tk.Menu(self)
        menu_fichier = tk.Menu(menu, tearoff=0)
        menu_fichier.add_command(label="Ajouter un document",
                                 command=self.formulaire_ajout)
        menu_fichier.add_command(label="Modifier la fiche",
                                 command=self.formulaire_modification)
        menu_fichier.add_command(label="Supprimer",
                                 command=self.supprimer_selection)
        menu_fichier.add_separator()
        menu_fichier.add_command(label="Quitter", command=self.destroy)
        menu.add_cascade(label="Édition", menu=menu_fichier)
        self.config(menu=menu)

        self._construire_fiche_vide()

    def _construire_fiche_vide(self):
        for widget in self.cadre_fiche.winfo_children():
            widget.destroy()
        ttk.Label(self.cadre_fiche,
                  text="Sélectionnez un document dans l'arbre\nà gauche pour afficher sa fiche.",
                  wraplength=380, justify=tk.LEFT).pack(anchor=tk.NW)

    # -- arbre ------------------------------------------------------------

    def remplir_arbre(self, requete=""):
        """Reconstruit l'arbre. Si requete est non vide, ne garde que les
        nœuds correspondants et leurs parents, et surligne les résultats."""
        self.arbre.delete(*self.arbre.get_children())
        if self.racine is None:
            return
        compteur = [0]
        self._inserer_noeud("", self.racine, requete, compteur)
        if requete:
            n = compteur[0]
            self.label_resultats.config(
                text=f"{n} résultat{'s' if n > 1 else ''} trouvé{'s' if n > 1 else ''}")
        else:
            self.label_resultats.config(text="")

    def _inserer_noeud(self, parent, noeud, requete, compteur):
        """Insère un nœud et ses enfants visibles selon le filtre."""
        correspond = not requete or noeud_correspond(noeud, requete)
        enfants_visibles = []
        for enfant in noeud.get("enfants", []):
            if self._a_descendant_correspondant(enfant, requete):
                enfants_visibles.append(enfant)
        if requete and not correspond and not enfants_visibles:
            return None
        if requete and correspond:
            compteur[0] += 1
        etiquette = self._icone(noeud) + " " + noeud.get("titre", "Sans titre")
        tags = (noeud.get("type", "dossier"),)
        if requete and correspond:
            tags = tags + ("trouve",)
        item = self.arbre.insert(parent, tk.END, iid=noeud.get("id"),
                                 text=etiquette, tags=tags, open=bool(requete))
        for enfant in enfants_visibles:
            self._inserer_noeud(item, enfant, requete, compteur)
        return item

    def _a_descendant_correspondant(self, noeud, requete):
        """Vrai si le nœud ou l'un de ses descendants correspond."""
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
        """Double-clic : replie/déplie le nœud cliqué."""
        item = self.arbre.focus()
        if item:
            self.arbre.item(item, open=not self.arbre.item(item, "open"))

    def on_selection(self, _event):
        selection = self.arbre.selection()
        if not selection:
            return
        self.id_selection = selection[0]
        trouve = trouver_noeud(self.racine, self.id_selection)
        if trouve:
            self.afficher_fiche(trouve[0])

    # -- panneau droit : fiche -------------------------------------------

    def afficher_fiche(self, noeud):
        for widget in self.cadre_fiche.winfo_children():
            widget.destroy()
        if noeud.get("type") == "document":
            self._fiche_document(noeud)
        else:
            self._fiche_dossier(noeud)

    def _fiche_document(self, noeud):
        ttk.Label(self.cadre_fiche, text=noeud.get("titre", "Sans titre"),
                  font=("TkDefaultFont", 13, "bold"), wraplength=380,
                  justify=tk.LEFT).pack(anchor=tk.NW, pady=(0, 6))
        ttk.Label(self.cadre_fiche,
                  text="Date de parution : " + formater_date_fr(noeud.get("date", "")),
                  wraplength=380).pack(anchor=tk.NW, pady=(0, 6))
        ttk.Label(self.cadre_fiche, text=noeud.get("description", ""),
                  wraplength=380, justify=tk.LEFT).pack(anchor=tk.NW, pady=(0, 12))

        boutons = ttk.Frame(self.cadre_fiche)
        boutons.pack(anchor=tk.NW)
        ttk.Button(boutons, text="Ouvrir le document",
                   command=lambda: self.ouvrir_fichier(noeud)).pack(side=tk.LEFT, padx=(0, 8))
        if noeud.get("lien"):
            ttk.Button(boutons, text="Ouvrir le lien",
                       command=lambda: self.ouvrir_lien(noeud)).pack(side=tk.LEFT)

    def _fiche_dossier(self, noeud):
        nb_docs = compter_documents(noeud)
        sous_familles = [e for e in noeud.get("enfants", [])
                         if e.get("type") == "famille"]
        lignes = [
            (noeud.get("titre", "Sans titre"), ("TkDefaultFont", 13, "bold")),
            (f"{nb_docs} document{'s' if nb_docs > 1 else ''} contenu"
             f"{'s' if nb_docs > 1 else ''}", None),
            (f"{len(sous_familles)} sous-famille{'s' if len(sous_familles) > 1 else ''}"
             + (": " + ", ".join(f["titre"] for f in sous_familles)
                if sous_familles else ""), None),
        ]
        for texte, police in lignes:
            ttk.Label(self.cadre_fiche, text=texte, font=police,
                      wraplength=380, justify=tk.LEFT).pack(anchor=tk.NW, pady=3)

    # -- ouverture de fichiers / liens ------------------------------------

    def ouvrir_fichier(self, noeud):
        chemin = noeud.get("fichier", "")
        if not chemin:
            messagebox.showwarning("Aucun fichier",
                                   "Ce document n'a pas de fichier associé.")
            return
        chemin_complet = os.path.join(DOSSIER_APP, chemin)
        if not os.path.isfile(chemin_complet):
            messagebox.showerror(
                "Fichier introuvable",
                f"Le fichier suivant est introuvable :\n{chemin}")
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(chemin_complet)  # noqa: S606 - ouverture volontaire
            elif sys.platform == "darwin":
                subprocess.Popen(["open", chemin_complet])
            else:
                subprocess.Popen(["xdg-open", chemin_complet])
        except OSError as e:
            messagebox.showerror("Erreur d'ouverture",
                                 f"Impossible d'ouvrir le fichier :\n{e}")

    def ouvrir_lien(self, noeud):
        lien = noeud.get("lien", "")
        if lien:
            webbrowser.open(lien)

    # -- recherche ----------------------------------------------------------

    def appliquer_recherche(self):
        requete = self.var_recherche.get().strip().lower()
        self.remplir_arbre(requete)

    def reinitialiser_recherche(self):
        self.var_recherche.set("")
        self.remplir_arbre()
        self.id_selection = None
        self._construire_fiche_vide()

    # -- édition ------------------------------------------------------------

    def formulaire_ajout(self):
        familles = lister_familles(self.racine) if self.racine else []
        if not familles:
            messagebox.showwarning("Aucune famille",
                                   "Créez d'abord une famille dans documents.json.")
            return
        self._formulaire(None, familles)

    def formulaire_modification(self):
        if not self.id_selection:
            messagebox.showinfo("Aucune sélection",
                                "Sélectionnez d'abord un document dans l'arbre.")
            return
        trouve = trouver_noeud(self.racine, self.id_selection)
        if not trouve or trouve[0].get("type") != "document":
            messagebox.showinfo("Document requis",
                                "La modification ne concerne que les documents.")
            return
        familles = lister_familles(self.racine)
        self._formulaire(trouve[0], familles)

    def _formulaire(self, noeud, familles):
        """Petit formulaire d'ajout / modification d'un document."""
        fenetre = tk.Toplevel(self)
        titre_fen = "Modifier la fiche" if noeud else "Ajouter un document"
        fenetre.title(titre_fen)
        fenetre.transient(self)
        fenetre.grab_set()

        valeurs = {
            "titre": noeud.get("titre", "") if noeud else "",
            "date": noeud.get("date", "") if noeud else "",
            "description": noeud.get("description", "") if noeud else "",
            "fichier": noeud.get("fichier", "") if noeud else "",
            "lien": noeud.get("lien", "") if noeud else "",
        }
        champs = {}
        lignes = [("Titre", "titre"), ("Date (AAAA-MM-JJ)", "date"),
                  ("Description", "description"), ("Fichier (chemin relatif)", "fichier"),
                  ("Lien (optionnel)", "lien")]
        for i, (label, cle) in enumerate(lignes):
            ttk.Label(fenetre, text=label).grid(row=i, column=0, sticky=tk.W, padx=8, pady=4)
            entree = ttk.Entry(fenetre, width=45)
            entree.insert(0, valeurs[cle])
            entree.grid(row=i, column=1, padx=8, pady=4)
            champs[cle] = entree

        ttk.Label(fenetre, text="Famille parente").grid(row=len(lignes), column=0,
                                                        sticky=tk.W, padx=8, pady=4)
        combo = ttk.Combobox(fenetre, state="readonly", width=42,
                             values=[f.get("titre", "") for f in familles])
        combo.grid(row=len(lignes), column=1, padx=8, pady=4)
        famille_choisie = None
        if noeud:
            parent = trouver_noeud(self.racine, noeud["id"])[1]
            if parent is not None:
                combo.set(parent.get("titre", ""))
                famille_choisie = parent
        else:
            combo.current(0)
            famille_choisie = familles[0]

        def valider():
            titre = champs["titre"].get().strip()
            date = champs["date"].get().strip()
            if not titre:
                messagebox.showwarning("Champ requis", "Le titre est obligatoire.",
                                       parent=fenetre)
                return
            if date:
                try:
                    datetime.strptime(date, "%Y-%m-%d")
                except ValueError:
                    messagebox.showwarning(
                        "Date invalide",
                        "La date doit être au format AAAA-MM-JJ (ex. 2024-05-01).",
                        parent=fenetre)
                    return
            index = combo.current()
            if index < 0:
                messagebox.showwarning("Famille requise",
                                       "Choisissez une famille parente.", parent=fenetre)
                return
            famille = familles[index]
            donnees = {
                "titre": titre,
                "date": date,
                "description": champs["description"].get().strip(),
                "fichier": champs["fichier"].get().strip(),
                "lien": champs["lien"].get().strip(),
            }
            if noeud:
                noeud.update(donnees)
            else:
                nouveau = {
                    "id": "doc-" + datetime.now().strftime("%Y%m%d%H%M%S"),
                    "type": "document",
                    "enfants": [],
                    **donnees,
                }
                famille.setdefault("enfants", []).append(nouveau)
            sauvegarder_donnees(self.racine)
            self.remplir_arbre(self.var_recherche.get().strip().lower())
            self.on_selection(None)
            fenetre.destroy()

        ttk.Button(fenetre, text="Enregistrer", command=valider).grid(
            row=len(lignes) + 1, column=0, columnspan=2, pady=10)

    def supprimer_selection(self):
        if not self.id_selection:
            messagebox.showinfo("Aucune sélection",
                                "Sélectionnez d'abord un document dans l'arbre.")
            return
        trouve = trouver_noeud(self.racine, self.id_selection)
        if not trouve or trouve[0].get("type") != "document":
            messagebox.showinfo("Document requis",
                                "Seuls les documents peuvent être supprimés.")
            return
        noeud, parent = trouve
        if not messagebox.askyesno(
                "Confirmer la suppression",
                f"Supprimer définitivement « {noeud.get('titre', '')} » ?"):
            return
        parent.get("enfants", []).remove(noeud)
        sauvegarder_donnees(self.racine)
        self.id_selection = None
        self.remplir_arbre(self.var_recherche.get().strip().lower())
        self._construire_fiche_vide()


if __name__ == "__main__":
    app = GestionnaireDocuments()
    app.mainloop()
