"""
engine.py : moteur d'imposition de Magouille s'impose.

Fonctionne comme l'impression de livret d'un logiciel de mise en page :

- Reliure : piqure a cheval (une seule signature) ou reliure cousue (signatures
  de 4 a 32 pages, ou cahiers personnalises : 4, 5, 4 feuilles...). Pour une signature de P pages, feuille k (k = 1 a l'exterieur) :
      recto : gauche = P - 2k + 2 | droite = 2k - 1
      verso : gauche = 2k         | droite = P - 2k + 1
- Taille reelle : les pages gardent leur format (un livret 10 x 15 cm reste en
  10 x 15 cm). Le logiciel cherche la feuille (A4 ou A3) et l'orientation
  qui gaspillent le moins de papier, et pose plusieurs planches par feuille
  quand elles tiennent.
- Plusieurs planches par feuille, deux facons :
    "economie"     : moins de feuilles. Les planches d'UN livret sont reparties
                     sur la feuille, on coupe la pile puis on empile les tas.
    "exemplaires"  : chaque feuille porte la meme planche en plusieurs
                     exemplaires, on obtient plusieurs livrets d'un coup.
- Fond perdu, espace entre les pages, compensation de chasse (decalage des
  pages interieures vers le pli), marge de l'imprimante, traits de coupe,
  reperes, recto verso a la main (deux PDF : rectos et versos).

Toutes les mesures sont en mm, sauf dans le PDF (points).
"""

import math
import re
from collections import Counter

import pymupdf

FORMATS_PAPIER = {"A4": (210, 297), "A3": (297, 420)}
AUTO = "auto"
ECONOMIE = "economie"
EXEMPLAIRES = "exemplaires"

TAILLES_SIGNATURE = [4, 8, 12, 16, 20, 24, 28, 32]

MM_TO_PT = 72 / 25.4
PT_TO_MM = 25.4 / 72

# Place reservee autour du bloc de planches pour les traits de coupe et les reperes.
MARGE_MARQUES_MM = 7

_EPS = 0.01  # tolerance en mm pour "ca tient"


def _pt(mm):
    return mm * MM_TO_PT


# ------------------------------------------------------------------ lecture

def lire_pdf(chemin: str) -> dict:
    """Nombre de pages, format de page (zone de coupe) et fond perdu present dans le PDF."""
    doc = pymupdf.open(chemin)
    try:
        if doc.page_count == 0:
            raise ValueError("Ce PDF ne contient aucune page")
        p = doc[0]
        coupe, perdu = _boites(p)
        tailles = set()
        for page in doc:
            c, _ = _boites(page)
            tailles.add((round(c.width * PT_TO_MM), round(c.height * PT_TO_MM)))
        return {
            "n_pages": doc.page_count,
            "largeur_mm": coupe.width * PT_TO_MM,
            "hauteur_mm": coupe.height * PT_TO_MM,
            "fond_perdu_mm": perdu,
            "tailles_variees": len(tailles) > 1,
        }
    finally:
        doc.close()


def _boites(page):
    """(zone de coupe en coordonnees de page, fond perdu disponible en mm)."""
    if page.rotation:
        return page.rect, 0.0
    coupe = page.trimbox & page.rect
    perdu = page.bleedbox & page.rect
    if coupe.is_empty:
        return page.rect, 0.0
    marge = min(coupe.x0 - perdu.x0, coupe.y0 - perdu.y0, perdu.x1 - coupe.x1, perdu.y1 - coupe.y1)
    return coupe, max(0.0, marge * PT_TO_MM)


def pages_choisies(texte: str, n_pages: int) -> list:
    """
    "toutes" ou "" : toutes les pages. Sinon par exemple "1-8, 10, 12-20".
    Retourne la liste des numeros de page (1..n), dans l'ordre donne.
    """
    t = (texte or "").strip().lower()
    if t in ("", "tout", "toutes", "toutes les pages"):
        return list(range(1, n_pages + 1))
    pages = []
    for morceau in re.split(r"[,;]", t):
        morceau = morceau.strip()
        if not morceau:
            continue
        m = re.fullmatch(r"(\d+)\s*(?:-|a|à)\s*(\d+)", morceau)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
        elif morceau.isdigit():
            a = b = int(morceau)
        else:
            raise ValueError(f"Pages : je ne comprends pas « {morceau} » (exemple : 1-8, 10)")
        if not (1 <= a <= n_pages and 1 <= b <= n_pages):
            raise ValueError(f"Pages : le PDF va de 1 à {n_pages}")
        pas = 1 if b >= a else -1
        pages.extend(range(a, b + pas, pas))
    if not pages:
        raise ValueError("Pages : aucune page choisie")
    return pages


# ------------------------------------------------------------------ livret

MAX_FEUILLES_CAHIER = 20


def cahiers_perso(texte: str) -> list:
    """
    Cahiers personnalises, en nombre de FEUILLES par cahier.
    "4, 5, 4" : trois cahiers de 4, 5 et 4 feuilles. "3x4, 5" : trois de 4 puis un de 5.
    """
    res = []
    for morceau in re.split(r"[,;+]", (texte or "").strip().lower()):
        morceau = morceau.replace(" ", "")
        if not morceau:
            continue
        m = re.fullmatch(r"(?:(\d+)[x×*])?(\d+)", morceau)
        if not m:
            raise ValueError(f"Cahiers : je ne comprends pas « {morceau} » (exemple : 4, 5, 4 ou 3x4)")
        fois, feuilles = int(m.group(1) or 1), int(m.group(2))
        if not 1 <= feuilles <= MAX_FEUILLES_CAHIER:
            raise ValueError(f"Cahiers : de 1 à {MAX_FEUILLES_CAHIER} feuilles par cahier")
        if not 1 <= fois <= 200:
            raise ValueError("Cahiers : trop de répétitions")
        res.extend([feuilles] * fois)
    if not res:
        raise ValueError("Cahiers : indique le nombre de feuilles de chaque cahier (exemple : 4, 5, 4)")
    return res


def decouper_en_signatures(n_pages: int, taille_signature=None) -> list:
    """
    Tailles des signatures (en pages).
    None : une seule signature (piqure a cheval).
    Un entier : signatures de cette taille en pages, la derniere reduite au necessaire.
    Une liste : cahiers personnalises, en feuilles par cahier. S'ils ne suffisent pas,
    le dernier est repete (et le tout dernier reduit au necessaire). S'il y en a trop,
    les cahiers vides sont retires et les pages en plus restent blanches.
    """
    if n_pages < 1:
        raise ValueError("Aucune page a imposer")
    n_total = math.ceil(n_pages / 4) * 4
    if taille_signature is None:
        return [n_total]
    if isinstance(taille_signature, (list, tuple)):
        tailles = [4 * f for f in taille_signature]
        if not tailles or min(tailles) < 4:
            raise ValueError("Cahiers personnalisés invalides")
        while sum(tailles) < n_total:
            tailles.append(min(tailles[-1], n_total - sum(tailles)))
        while len(tailles) > 1 and sum(tailles[:-1]) >= n_total:
            tailles.pop()  # un cahier entierement blanc ne sert a rien
        return tailles
    if taille_signature not in TAILLES_SIGNATURE:
        raise ValueError(f"Taille de signature inconnue : {taille_signature}")
    tailles, restant = [], n_total
    while restant > 0:
        s = min(taille_signature, restant)
        tailles.append(s)
        restant -= s
    return tailles


def plan(n_pages: int, taille_signature=None) -> dict:
    """Le livret sans la feuille d'impression."""
    tailles = decouper_en_signatures(n_pages, taille_signature)
    n_total = sum(tailles)
    return {
        "tailles": tailles,
        "repartition": dict(Counter(tailles)),
        "n_signatures": len(tailles),
        "n_planches": n_total // 4,  # feuilles du livret, une fois coupees
        "n_pages_total": n_total,
        "n_blanches": n_total - n_pages,
    }


def sequence_signature(taille: int) -> list:
    """((recto_gauche, recto_droite), (verso_gauche, verso_droite)) par feuille, 1..taille."""
    if taille % 4 != 0 or taille < 4:
        raise ValueError("Une signature a un nombre de pages multiple de 4")
    return [((taille - 2 * k + 2, 2 * k - 1), (2 * k, taille - 2 * k + 1))
            for k in range(1, taille // 4 + 1)]


def planches(n_pages: int, taille_signature=None) -> list:
    """
    Toutes les planches du livret, dans l'ordre. Chaque planche :
    {"recto": (g, d), "verso": (g, d), "rang": k, "n_rang": n}
    avec des numeros de position 1..n_total (au dela de n_pages : page blanche),
    k = 0 pour la feuille exterieure de sa signature, n = nombre de feuilles de la signature.
    """
    res, decalage = [], 0
    for taille in decouper_en_signatures(n_pages, taille_signature):
        seq = sequence_signature(taille)
        for k, (recto, verso) in enumerate(seq):
            res.append({
                "recto": tuple(decalage + x for x in recto),
                "verso": tuple(decalage + x for x in verso),
                "rang": k, "n_rang": len(seq),
            })
        decalage += taille
    return res


# ------------------------------------------------------------------ feuille

def disposition(page_mm, n_planches, papier=AUTO, taille_reelle=True, mode=ECONOMIE,
                fond_perdu=0.0, espace=0.0, marge_imprimante=0.0, marques=False) -> dict:
    """
    Choisit la feuille, son orientation, le nombre de planches par feuille et leur place.
    page_mm : (largeur, hauteur) d'une page finie.
    Ne lit aucun PDF : sert aussi a l'apercu de l'interface.
    """
    pw, ph = page_mm
    if pw <= 0 or ph <= 0:
        raise ValueError("Format de page invalide")
    for nom, v in (("Le fond perdu", fond_perdu), ("L'espace entre les pages", espace),
                   ("La marge de l'imprimante", marge_imprimante)):
        if v < 0:
            raise ValueError(f"{nom} ne peut pas être négatif")
    if papier != AUTO and papier not in FORMATS_PAPIER:
        raise ValueError(f"Papier inconnu : {papier}")
    if mode not in (ECONOMIE, EXEMPLAIRES):
        raise ValueError(f"Mode inconnu : {mode}")

    b = fond_perdu
    fw = 2 * pw + espace + 2 * b          # planche avec son fond perdu
    fh = ph + 2 * b
    marge = marge_imprimante + (MARGE_MARQUES_MM if marques else 0)
    noms = list(FORMATS_PAPIER) if papier == AUTO else [papier]

    candidats = []
    for nom in noms:
        a, c = FORMATS_PAPIER[nom]
        for orient, (sw, sh) in (("paysage", (c, a)), ("portrait", (a, c))):
            aw, ah = sw - 2 * marge, sh - 2 * marge
            if aw <= 0 or ah <= 0:
                continue
            k_max = min(aw / fw, ah / fh)
            cols = int((aw + _EPS) // fw)
            rows = int((ah + _EPS) // fh)
            candidats.append({"papier": nom, "orientation": orient, "feuille_mm": (sw, sh),
                              "cols": cols, "rows": rows, "k_max": k_max})

    reduit = False
    choix = None
    if taille_reelle:
        bons = [c for c in candidats if c["cols"] * c["rows"] > 0]
        if bons:
            def score(c):
                n = c["cols"] * c["rows"]
                aire = c["feuille_mm"][0] * c["feuille_mm"][1]
                if mode == ECONOMIE:
                    return (round(math.ceil(n_planches / n) * aire, 0), aire)
                return (-round(n * fw * fh / aire, 3), aire)
            choix = dict(min(bons, key=score))
            choix["k"] = 1.0
        else:
            reduit = True
    if choix is None:
        if taille_reelle:      # rien ne tient : on reduit le moins possible
            meilleur = max(candidats, key=lambda c: (round(c["k_max"], 4), -c["feuille_mm"][0]))
        else:                  # ajuster a la feuille : le meilleur sens pour chaque papier,
            par_papier = {}    # puis (en auto) le papier qui demande le moins de zoom
            for c in candidats:
                if c["papier"] not in par_papier or c["k_max"] > par_papier[c["papier"]]["k_max"]:
                    par_papier[c["papier"]] = c
            meilleur = min(par_papier.values(),
                           key=lambda c: (abs(math.log(c["k_max"])), c["feuille_mm"][0]))
        choix = dict(meilleur)
        choix.update(cols=1, rows=1, k=min(meilleur["k_max"], 1.0) if taille_reelle else meilleur["k_max"])

    sw, sh = choix["feuille_mm"]
    k, cols, rows = choix["k"], choix["cols"], choix["rows"]
    n = cols * rows
    n_feuilles = math.ceil(n_planches / n) if mode == ECONOMIE else n_planches
    bw, bh = cols * fw * k, rows * fh * k
    x0, y0 = (sw - bw) / 2, (sh - bh) / 2
    emplacements = [(x0 + col * fw * k, y0 + row * fh * k) for row in range(rows) for col in range(cols)]
    return {
        "papier": choix["papier"], "orientation": choix["orientation"], "feuille_mm": (sw, sh),
        "cols": cols, "rows": rows, "n_par_feuille": n, "echelle": k, "reduit": reduit,
        "n_feuilles": n_feuilles, "mode": mode,
        "n_exemplaires": n if mode == EXEMPLAIRES else 1,
        "planche_mm": (fw * k, fh * k), "emplacements": emplacements,
        "bloc_mm": (x0, y0, x0 + bw, y0 + bh),
        "efficacite": n * (2 * pw * ph) * k * k / (sw * sh),
        "retournement": "court" if choix["orientation"] == "paysage" else "long",
        "page_mm": (pw, ph), "fond_perdu": b, "espace": espace,
    }


def lignes_de_coupe(d: dict):
    """(x des coupes, x des plis, y des coupes) sur la feuille, en mm."""
    k, b, e = d["echelle"], d["fond_perdu"], d["espace"]
    pw, ph = d["page_mm"]
    xs, plis, ys = set(), set(), set()
    for (x, y) in d["emplacements"]:
        xs.add(round(x + b * k, 4))
        xs.add(round(x + (b + 2 * pw + e) * k, 4))
        if e > 0:
            xs.add(round(x + (b + pw) * k, 4))
            xs.add(round(x + (b + pw + e) * k, 4))
        else:
            plis.add(round(x + (b + pw) * k, 4))
        ys.add(round(y + b * k, 4))
        ys.add(round(y + (b + ph) * k, 4))
    return sorted(xs), sorted(plis), sorted(ys)


def _dessiner_marques(page, d, traits_coupe, reperes, marge_imprimante):
    P = pymupdf.Point
    sw, sh = d["feuille_mm"]
    bx0, by0, bx1, by1 = d["bloc_mm"]
    forme = page.new_shape()
    if traits_coupe:
        xs, plis, ys = lignes_de_coupe(d)
        dec, lg, lg_pli = 1.0, 5.0, 3.5
        for x, longueur in [(x, lg) for x in xs] + [(x, lg_pli) for x in plis]:
            forme.draw_line(P(_pt(x), _pt(by0 - dec)), P(_pt(x), _pt(by0 - dec - longueur)))
            forme.draw_line(P(_pt(x), _pt(by1 + dec)), P(_pt(x), _pt(by1 + dec + longueur)))
        for y in ys:
            forme.draw_line(P(_pt(bx0 - dec), _pt(y)), P(_pt(bx0 - dec - lg), _pt(y)))
            forme.draw_line(P(_pt(bx1 + dec), _pt(y)), P(_pt(bx1 + dec + lg), _pt(y)))
    if reperes:
        c = marge_imprimante + 3
        rayon, bras = 1.6, 2.6
        for cx, cy in ((c, c), (sw - c, c), (c, sh - c), (sw - c, sh - c)):
            forme.draw_circle(P(_pt(cx), _pt(cy)), _pt(rayon))
            forme.draw_line(P(_pt(cx - bras), _pt(cy)), P(_pt(cx + bras), _pt(cy)))
            forme.draw_line(P(_pt(cx), _pt(cy - bras)), P(_pt(cx), _pt(cy + bras)))
    forme.finish(width=0.3, color=(0, 0, 0), fill=None)
    forme.commit()


def _poser_page(page, src, numero_src, x_coupe, y_coupe, cote, d, decal_chasse, fp_dispo):
    """
    Pose une page source dans sa case. x_coupe, y_coupe : coin haut gauche de la zone de coupe
    (mm sur la feuille). cote : "g" (pli a droite) ou "d" (pli a gauche).
    """
    k, b, e = d["echelle"], d["fond_perdu"], d["espace"]
    pw, ph = d["page_mm"]
    s_page = src[numero_src - 1]
    coupe, _ = _boites(s_page)
    # la source peut avoir une autre taille que la premiere page : on l'adapte a la case
    ks = min(pw * MM_TO_PT / coupe.width, ph * MM_TO_PT / coupe.height)
    fp = min(b, fp_dispo)                 # on ne montre que le fond perdu qui existe
    interieur = min(fp, e / 2)            # fond perdu cote pli seulement s'il y a un espace
    s = decal_chasse                      # en mm sur la feuille
    if cote == "g":
        gauche, droite = fp, interieur
    else:
        gauche, droite = interieur, fp
    # zone source (pt), etendue par le fond perdu, puis raccourcie cote pli par la chasse
    def mm_src(v):
        return v * MM_TO_PT / ks
    clip = pymupdf.Rect(coupe.x0 - mm_src(gauche), coupe.y0 - mm_src(fp),
                        coupe.x1 + mm_src(droite), coupe.y1 + mm_src(fp))
    cible = pymupdf.Rect(_pt(x_coupe - gauche * k), _pt(y_coupe - fp * k),
                         _pt(x_coupe + (pw + droite) * k), _pt(y_coupe + (ph + fp) * k))
    if s > 0:
        if cote == "g":   # le contenu glisse vers la droite (le pli)
            clip.x1 -= mm_src(s / k)
            cible.x0 += _pt(s)
        else:
            clip.x0 += mm_src(s / k)
            cible.x1 -= _pt(s)
    # garder les proportions de la source (le clip et la cible ont le meme rapport)
    page.show_pdf_page(cible, src, numero_src - 1, clip=clip, keep_proportion=False)


def impose(input_path: str, output_path: str, taille_signature=None, pages="",
           papier=AUTO, taille_reelle=True, mode=ECONOMIE, fond_perdu=0.0, espace=0.0,
           chasse=0.0, marge_imprimante=0.0, traits_coupe=False, reperes=False,
           recto_verso_manuel=False, progress_callback=None) -> dict:
    """
    Impose le PDF. Sortie : recto, verso, recto, verso... (ou deux PDF si recto_verso_manuel).
    chasse : decalage (mm) de la feuille la plus interieure de chaque signature vers le pli ;
    les autres feuilles sont decalees en proportion.
    Retourne le plan, la disposition et les fichiers ecrits.
    """
    if chasse < 0:
        raise ValueError("La compensation de chasse ne peut pas être négative")
    info = lire_pdf(input_path)
    liste = pages_choisies(pages, info["n_pages"])
    n = len(liste)
    p = plan(n, taille_signature)
    pl = planches(n, taille_signature)
    d = disposition((info["largeur_mm"], info["hauteur_mm"]), len(pl), papier, taille_reelle, mode,
                    fond_perdu, espace, marge_imprimante, traits_coupe or reperes)
    pw, ph = d["page_mm"]
    k, b, e = d["echelle"], d["fond_perdu"], d["espace"]
    sw, sh = d["feuille_mm"]
    cols, npf = d["cols"], d["n_par_feuille"]

    # quelle planche va ou : feuilles[i][j] = index de planche (ou None) pour l'emplacement j
    if mode == ECONOMIE:
        nf = d["n_feuilles"]
        feuilles = [[(j * nf + i) if j * nf + i < len(pl) else None for j in range(npf)]
                    for i in range(nf)]
    else:
        feuilles = [[i] * npf for i in range(len(pl))]

    src = pymupdf.open(input_path)
    rectos, versos = pymupdf.open(), pymupdf.open()
    try:
        fp_dispo = info["fond_perdu_mm"]
        for contenu in feuilles:
            faces = []
            for face in ("recto", "verso"):
                page = (rectos if face == "recto" else versos).new_page(width=_pt(sw), height=_pt(sh))
                for j, idx in enumerate(contenu):
                    if idx is None:
                        continue
                    row, col = divmod(j, cols)
                    if face == "verso":       # la feuille se retourne : les colonnes s'inversent
                        col = cols - 1 - col
                    x, y = d["emplacements"][row * cols + col]
                    planche = pl[idx]
                    n_rang = planche["n_rang"]
                    decal = chasse * planche["rang"] / (n_rang - 1) if n_rang > 1 else 0.0
                    decal = min(decal, pw * k / 2)
                    for cote, pos in zip(("g", "d"), planche[face]):
                        if pos > n:
                            continue          # page blanche de complement
                        xc = x + b * k + (0 if cote == "g" else (pw + e) * k)
                        _poser_page(page, src, liste[pos - 1], xc, y + b * k, cote, d, decal, fp_dispo)
                if traits_coupe or reperes:
                    _dessiner_marques(page, d, traits_coupe, reperes, marge_imprimante)
                faces.append(page)

        fichiers = []
        if recto_verso_manuel:
            base = output_path[:-4] if output_path.lower().endswith(".pdf") else output_path
            for doc, suffixe in ((rectos, "_1-rectos.pdf"), (versos, "_2-versos.pdf")):
                doc.save(base + suffixe, garbage=3, deflate=True)
                fichiers.append(base + suffixe)
        else:
            out = pymupdf.open()
            for i in range(rectos.page_count):
                out.insert_pdf(rectos, from_page=i, to_page=i)
                out.insert_pdf(versos, from_page=i, to_page=i)
            out.save(output_path, garbage=3, deflate=True)
            out.close()
            fichiers.append(output_path)
        n_faces = rectos.page_count * 2
    finally:
        src.close()
        rectos.close()
        versos.close()

    if progress_callback:
        progress_callback(f"{d['n_feuilles']} feuille(s) {d['papier']}, {n_faces} faces")
    return {**p, **d, "n_faces": n_faces, "fichiers": fichiers, "n_pages_choisies": n,
            "fond_perdu_dispo": info["fond_perdu_mm"]}
