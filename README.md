# Magouille s'impose (imposition de livrets, piqûre à cheval et reliure cousue)

Glisse un PDF, choisis la reliure, génère. Magouille s'impose garde la taille réelle des pages et cherche tout seul la feuille d'impression qui gâche le moins de papier.

## Ce que ça fait

- Type de reliure :
  - Piqûre à cheval : tout le livret en un seul cahier, feuilles imbriquées, pliées une fois
  - Reliure cousue : le livre est découpé en signatures de 4, 8, 12, 16, 20, 24, 28 ou 32 pages (la dernière est réduite au strict nécessaire)
  - Personnalisé : tu choisis le nombre de feuilles de chaque cahier, par exemple 4, 5, 4 ou 3x4, 5. S'il n'y en a pas assez, le dernier se répète (et le tout dernier est réduit au nécessaire)
- Pages : toutes, ou une sélection (par exemple 1-12, 15). Pages blanches ajoutées à la fin seulement pour arriver à un multiple de 4
- Taille réelle : un livret de 10 × 15 cm reste en 10 × 15 cm. Le format de page est lu dans le PDF (zone de coupe)
- Papier automatique : A4 ou A3, en portrait ou en paysage, choisi pour gâcher le moins de papier. Tu peux aussi forcer un format
- Plusieurs planches par feuille quand elles tiennent, au choix :
  - Moins de feuilles : les planches d'un même livret sont réparties sur la feuille. Coupe la pile, empile les tas dans l'ordre (tas 1 dessus), et c'est prêt
  - Plusieurs exemplaires : la même planche plusieurs fois par feuille, pour faire plusieurs livrets d'un coup
- Ajuster à la feuille : une planche par feuille, agrandie ou réduite pour remplir le papier
- Si ça ne tient sur aucune feuille, les pages sont réduites le moins possible (avec un message)
- Fond perdu : lu dans le PDF (BleedBox) et réglable
- Espace entre les pages, en mm (0 pour un pli simple)
- Compensation de chasse : les feuilles du centre sont décalées vers le pli (la valeur est le décalage de la feuille la plus au centre, les autres sont décalées en proportion)
- Marge de l'imprimante : la zone où ton imprimante n'imprime pas
- Traits de coupe et de pli, repères d'impression (dans les coins)
- Rectos et versos séparés : deux PDF pour imprimer le recto verso à la main
- Le panneau de droite montre la feuille choisie, les planches, le nombre de feuilles et le sens de retournement

L'ordre des pages de chaque signature suit le tableau de référence (vérifié pour 4, 8, 12, 16, 20, 24 et 32 pages).

## L'interface

- Grand panneau blanc : dépose le PDF dessus (ou clique), il affiche le nom, le format, le nombre de pages et le calcul du livret
- Panneau de droite : papier, taille, plusieurs par feuille, fond perdu, espace, chasse, marge, et le plan de la feuille
- L'oiseau est posé sur les boutons roses, sans cadre. Carré du bas à gauche : aperçu de la première page
- Les quatre boutons roses : le cœur ouvre le dossier du dernier PDF généré, la montagne choisit un PDF, le sourire donne les conseils d'impression, la croix réinitialise
- La grande barre du bas génère le PDF imposé. Quand tu survoles un petit bouton, elle affiche son nom

## Lancer

    pip install pymupdf tkinterdnd2
    python gui.py

## Fabriquer l'appli à double-cliquer

À la main, sur ton ordi :

    python -m pip install -r requirements.txt pyinstaller pillow
    python -m PyInstaller magouille_s_impose.spec --noconfirm

Le résultat est dans `dist/` (`Magouille.exe` sur Windows, `Magouille.app` sur Mac, `Magouille` sur Linux).

Sur GitHub, pour tous les systèmes d'un coup : onglet Actions, « Construire l'appli », Run workflow. Pour publier une version, crée une Release avec un tag `v1.2` (par exemple) : GitHub construit tout et accroche les fichiers à la Release.

## Installer

- Windows : lance le `.exe`. Si « Windows a protégé votre ordinateur » s'affiche, clique sur « Informations complémentaires » puis « Exécuter quand même ».
- Mac : dézippe, glisse l'appli dans Applications, puis clic droit sur l'appli, Ouvrir, et encore Ouvrir (l'appli n'est pas signée par Apple).
- Linux : décompresse le `.tar.gz` et lance `Magouille`.

## Imprimer

Recto verso, à 100 % (surtout pas « ajuster à la page »). Feuille en paysage : retournement sur le bord court. Feuille en portrait : bord long. Le logiciel te dit lequel. Fais un test sur une feuille avant de tout lancer.
En reliure cousue, plie les feuilles d'une signature et glisse-les les unes dans les autres, la première feuille imprimée à l'extérieur.

## Étapes suivantes

Idées : repères de signature pour la couture (marques au dos des cahiers), formats de papier personnalisés.

## Fichiers

- `engine.py` : le moteur (signatures, séquence des pages, assemblage du PDF)
- `gui.py` : l'interface
- `icone_data.py` : l'oiseau, rangé dans le code
- `magouille_s_impose.spec` : la recette pour fabriquer l'appli sur chaque système
