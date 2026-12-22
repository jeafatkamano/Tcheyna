"""
services/qualite_piece.py — Contrôle de lisibilité des photos de pièces (lot A).

Une photo floue, trop sombre ou prise de trop loin ne peut pas être vérifiée :
elle partait en file d'attente et revenait refusée 48 h plus tard. Elle est
désormais refusée à l'envoi, avec un motif que l'utilisateur peut corriger
tout de suite (reprendre la photo).

Le contrôle est volontairement prudent : il vise ce qu'un humain ne pourrait
pas lire, et laisse passer le doute (une photo floue mais bruitée peut
passer). La décision sur l'authenticité reste celle de l'administrateur. Les
PDF ne sont pas contrôlés (pas de rendu côté serveur).

Mesures, sur une copie en niveaux de gris réduite à 1000 px (même échelle
quelle que soit la résolution du téléphone) :
  • petit côté de l'image d'origine : en dessous, la pièce est illisible ;
  • luminosité et contraste, après rognage des marges uniformes (un scan A4
    blanc avec la carte au milieu est jugé sur la carte, pas sur la page) ;
  • netteté : variance du laplacien sur une grille de 6 × 6 tuiles, moyenne
    des tuiles les plus détaillées. Une carte qui n'occupe qu'une partie de
    la photo, ou un verso de deux lignes, est jugée sur ses zones écrites et
    non diluée par le fond.

Seuils calibrés sur des cartes de synthèse (texte de 26 px pour 1000 px) :
nettes de 500 (carte à 25 % de la largeur d'une photo) à 3 900, floues
(flou gaussien de 2 px et plus) de 1 à 50 ; seuil à 100.
"""
import io

from PIL import Image, ImageChops, ImageFilter, ImageStat, UnidentifiedImageError

from app.services.stockage import (
    PIXELS_MAX_SANS_DRAFT,
    ErreurStockage,
    FichierNonConforme,
    ImageIllisible,
)

COTE_MESURE = 1000
PETIT_COTE_MIN = 500
LUMINOSITE_MIN = 45
LUMINOSITE_MAX = 235
CONTRASTE_MIN_SI_CLAIRE = 25
NETTETE_MIN = 100.0
GRILLE = 6
# Écart à la couleur des bords au-delà duquel un pixel appartient au contenu.
SEUIL_MARGE = 25
# En deçà de cette part de l'image, le « contenu » détecté n'est que du bruit.
PART_CONTENU_MIN = 0.05

# Laplacien 4-voisins, décalé de 128 : le filtre de Pillow écrête à 0–255 et
# laisse le pixel de bord intact (d'où le rognage d'un pixel avant mesure).
LAPLACIEN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)

CONSEIL = ("Posez la pièce à plat près d'une fenêtre, cadrez ses quatre coins, "
           "puis reprenez la photo.")


class PhotoIllisible(ErreurStockage):
    """Photo refusée à l'envoi, avec un motif que l'utilisateur peut corriger."""

    statut = 422

    def __init__(self, code, message):
        super().__init__(f"{message} {CONSEIL}")
        self.code = code


def _gris_reduit(contenu):
    """Petit côté d'origine et copie en gris d'au plus 1000 px de côté.

    PNG et WEBP n'ont pas de décodage réduit : au-delà de 16 Mpx, leur
    décodage complet pèserait des centaines de Mo (instance de 512 Mo).
    `type_reel` les a vérifiés sans les décoder ; ici, ils sont refusés.
    """
    try:
        with Image.open(io.BytesIO(contenu)) as image:
            petit_cote = min(image.size)
            if (image.format not in ("JPEG", "MPO")
                    and image.width * image.height > PIXELS_MAX_SANS_DRAFT):
                raise ImageIllisible("Image trop grande (16 mégapixels maximum en PNG "
                                     "ou WEBP). Envoyez-la en JPG ou en PDF.")
            # JPEG : décodage directement réduit, presque sans mémoire.
            image.draft("L", (COTE_MESURE, COTE_MESURE))
            gris = image.convert("L")
    except ErreurStockage:
        raise
    except (UnidentifiedImageError, OSError, EOFError, ValueError, SyntaxError) as exc:
        # Structure valide (CRC, en-têtes) mais données d'image corrompues.
        raise FichierNonConforme("Le fichier ne correspond pas à son type : l'image est "
                                 "tronquée ou endommagée. Envoyez-la de nouveau.") from exc
    gris.thumbnail((COTE_MESURE, COTE_MESURE))
    return petit_cote, gris


def _sans_marges(gris):
    """L'image privée de ses marges uniformes (fond de scan, page blanche)."""
    bord = int(ImageStat.Stat(gris.crop((0, 0, gris.width, min(4, gris.height)))).median[0])
    ecart = ImageChops.difference(gris, Image.new("L", gris.size, bord))
    cadre = ecart.point(lambda v: 255 if v > SEUIL_MARGE else 0).getbbox()
    if cadre and (cadre[2] - cadre[0]) * (cadre[3] - cadre[1]) >= (
            PART_CONTENU_MIN * gris.width * gris.height):
        return gris.crop(cadre)
    return gris


def _nettete(gris):
    """Moyenne de la variance du laplacien sur le sixième le plus détaillé."""
    filtre = gris.filter(LAPLACIEN)
    filtre = filtre.crop((1, 1, max(2, filtre.width - 1), max(2, filtre.height - 1)))
    largeur, hauteur = filtre.size
    variances = sorted(
        (ImageStat.Stat(filtre.crop((i * largeur // GRILLE, j * hauteur // GRILLE,
                                     (i + 1) * largeur // GRILLE,
                                     (j + 1) * hauteur // GRILLE))).var[0]
         for i in range(GRILLE) for j in range(GRILLE)),
        reverse=True)
    meilleures = variances[:max(1, len(variances) // 6)]
    return sum(meilleures) / len(meilleures)


def mesurer(contenu):
    """Petit côté d'origine, luminosité, contraste et netteté de l'image."""
    petit_cote, gris = _gris_reduit(contenu)
    contenu_utile = ImageStat.Stat(_sans_marges(gris))
    return {
        "petit_cote": petit_cote,
        "luminosite": contenu_utile.mean[0],
        "contraste": contenu_utile.stddev[0],
        "nettete": _nettete(gris),
    }


def controler(fichier, extension):
    """Lève `PhotoIllisible` si la photo d'une pièce ne peut pas être lue.

    Appelé par `stockage.televerser` après la vérification du type réel :
    `extension` est celle du contenu, pas celle déclarée par le client.
    """
    if extension == "pdf":
        return
    contenu = fichier.stream.read()
    fichier.stream.seek(0)
    m = mesurer(contenu)

    if m["petit_cote"] < PETIT_COTE_MIN:
        raise PhotoIllisible("photo_trop_petite",
                             "Photo trop petite : la pièce n'est pas lisible.")
    if m["luminosite"] < LUMINOSITE_MIN:
        raise PhotoIllisible("photo_sombre", "Photo trop sombre.")
    if m["luminosite"] > LUMINOSITE_MAX and m["contraste"] < CONTRASTE_MIN_SI_CLAIRE:
        raise PhotoIllisible("photo_surexposee",
                             "Photo trop claire : un reflet ou le flash efface la pièce.")
    if m["nettete"] < NETTETE_MIN:
        raise PhotoIllisible("photo_floue", "Photo floue.")
