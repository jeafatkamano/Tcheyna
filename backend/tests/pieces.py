"""Images de pièces d'identité lisibles pour les tests (lot A).

Une image unie de 8 px est désormais refusée à l'envoi d'une pièce (trop
petite, sans aucun détail : `services/qualite_piece.py`). Ces images ont la
taille d'une photo de téléphone réduite et des traits fins, donc une netteté
élevée, avec une teinte tirée du nom pour que deux pièces diffèrent.
"""
import hashlib
import io

from PIL import Image, ImageDraw

TAILLE = (800, 520)


def image_piece(format_="PNG", nom="cni.png", taille=TAILLE):
    """Octets d'une image de pièce lisible au format Pillow `format_`.

    Un quadrillage fin (traits nets, comme du texte) plutôt qu'un bruit
    aléatoire : quelques Ko au lieu d'un Mo, sous le seuil où le client de
    test écrit l'envoi dans un fichier temporaire.
    """
    octets = hashlib.sha256(nom.encode()).digest()
    fond = tuple(150 + b % 80 for b in octets[:3])
    image = Image.new("RGB", taille, fond)
    trait = ImageDraw.Draw(image)
    pas = 6 + octets[3] % 4
    for x in range(0, taille[0], pas):
        trait.line([(x, 0), (x, taille[1])], fill=(40, 40, 40))
    for y in range(0, taille[1], pas * 2):
        trait.line([(0, y), (taille[0], y)], fill=(40, 40, 40))
    flux = io.BytesIO()
    image.save(flux, format_)
    return flux.getvalue()


def fichier_piece(nom="cni.png"):
    """Tuple (flux, nom) pour un envoi multipart."""
    format_ = {"jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP"}.get(
        nom.rsplit(".", 1)[-1].lower(), "PNG")
    return (io.BytesIO(image_piece(format_, nom)), nom)


def carte_texte(lignes=12, encre=(30, 30, 30), taille=(1000, 630)):
    """Carte de synthèse avec du texte, plus proche d'une vraie pièce."""
    from PIL import ImageFont
    image = Image.new("RGB", taille, (225, 220, 205))
    trait = ImageDraw.Draw(image)
    try:
        police = ImageFont.truetype("DejaVuSans.ttf", 26)
    except OSError:
        police = ImageFont.load_default(26)
    trait.rectangle((20, 20, taille[0] - 20, taille[1] - 20), outline=(90, 90, 90), width=3)
    for i in range(lignes):
        trait.text((330, 120 + i * 38), f"NOM PRENOM {i} 12/03/1998 CONAKRY",
                   fill=encre, font=police)
    return image


def octets(image, format_="PNG"):
    flux = io.BytesIO()
    image.save(flux, format_)
    return flux.getvalue()
