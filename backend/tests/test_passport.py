"""Blueprint passport : dossier locataire, critères, pièces justificatives."""
import io

import pytest
from PIL import Image, ImageFilter

from tests.pieces import carte_texte, fichier_piece, image_piece, octets


def test_passeport_du_locataire_avec_etapes(client, locataire, entetes):
    reponse = client.get("/api/passport/", headers=entetes(locataire))

    assert reponse.status_code == 200
    corps = reponse.get_json()
    assert corps["trust_level"] == 1
    assert [e["niveau"] for e in corps["etapes"]] == [1, 2, 3, 4]


def test_passeport_reserve_aux_locataires(client, bailleur, entetes):
    assert client.get("/api/passport/", headers=entetes(bailleur)).status_code == 403


def test_preferences_enregistrees(client, locataire, entetes):
    reponse = client.put("/api/passport/preferences", headers=entetes(locataire),
                         json={"budget_min": 500_000, "budget_max": 1_500_000,
                               "quartiers_souhaites": ["Kipé", " Nongo "]})

    assert reponse.status_code == 200
    assert reponse.get_json()["passport"]["quartiers_souhaites"] == ["Kipé", "Nongo"]


def test_preferences_budget_incoherent_refuse(client, locataire, entetes):
    reponse = client.put("/api/passport/preferences", headers=entetes(locataire),
                         json={"budget_min": 3_000_000, "budget_max": 1_000_000})
    assert reponse.status_code == 422


def _deposer(client, locataire, entetes, doc_type, fichier):
    return client.post(f"/api/passport/upload/{doc_type}", headers=entetes(locataire),
                       data={"file": fichier}, content_type="multipart/form-data")


def test_cni_deposee_dans_le_compartiment_prive(client, locataire, entetes, supabase):
    reponse = _deposer(client, locataire, entetes, "cni_recto", fichier_piece("recto.png"))

    assert reponse.status_code == 200
    # Référence interne, jamais une URL publique.
    assert reponse.get_json()["url"].startswith("supabase://documents/")


def test_cni_en_file_seulement_avec_ses_deux_faces(client, admin, locataire, entetes, supabase):
    """Lot A : une CNI à une seule face ne part pas en vérification."""
    _deposer(client, locataire, entetes, "cni_recto", fichier_piece("recto.png"))
    assert locataire.cni_uploaded is False
    assert client.get("/api/admin/cni-pending", headers=entetes(admin)).get_json() == []
    etape = client.get("/api/passport/", headers=entetes(locataire)).get_json()
    identite = next(e for e in etape["etapes"] if e["niveau"] == 2)
    assert identite["en_attente"] is False
    assert identite["detail"] == "Ajoutez le verso de votre CNI pour lancer la vérification"

    _deposer(client, locataire, entetes, "cni_verso", fichier_piece("verso.png"))
    assert locataire.cni_uploaded is True and locataire.cni_verified is False
    assert len(client.get("/api/admin/cni-pending", headers=entetes(admin)).get_json()) == 1

    # Retirer une face la sort de la file.
    client.delete("/api/passport/upload/cni_verso", headers=entetes(locataire))
    assert locataire.cni_uploaded is False


def test_passeport_seul_suffit(client, locataire, entetes, supabase):
    _deposer(client, locataire, entetes, "passport", fichier_piece("passeport.jpg"))
    assert locataire.cni_uploaded is True


@pytest.mark.parametrize("image, code", [
    pytest.param(ImageFilter.GaussianBlur(6), "photo_floue", id="floue"),
    pytest.param(lambda im: im.point(lambda v: v // 6), "photo_sombre", id="sombre"),
    pytest.param(lambda im: im.point(lambda v: min(255, v + 200)), "photo_surexposee",
                 id="surexposee"),
    pytest.param(lambda im: im.resize((300, 200)), "photo_trop_petite", id="petite"),
])
def test_photo_illisible_refusee_a_l_envoi(client, locataire, entetes, supabase, image, code):
    source = Image.open(io.BytesIO(image_piece("PNG")))
    alteree = source.filter(image) if isinstance(image, ImageFilter.Filter) else image(source)
    flux = io.BytesIO()
    alteree.save(flux, "PNG")
    flux.seek(0)

    reponse = _deposer(client, locataire, entetes, "cni_recto", (flux, "recto.png"))

    assert reponse.status_code == 422
    [detail] = reponse.get_json()["details"]
    assert (detail["champ"], detail["code"]) == ("file", code)
    assert detail["message"] == reponse.get_json()["error"]
    assert "reprenez la photo" in reponse.get_json()["error"]
    # Rien n'est stocké ni compté.
    assert locataire.passport is None or locataire.passport.cni_recto_url is None
    assert supabase.televersements == []


def test_pdf_non_controle(client, locataire, entetes, supabase):
    pdf = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
           b"2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
    reponse = _deposer(client, locataire, entetes, "passport", (io.BytesIO(pdf), "passeport.pdf"))
    assert reponse.status_code == 200


def test_type_de_piece_inconnu_refuse(client, locataire, entetes, fichier_image):
    reponse = client.post("/api/passport/upload/selfie", headers=entetes(locataire),
                          data={"file": fichier_image()}, content_type="multipart/form-data")
    assert reponse.status_code == 400


def test_admin_voit_le_passeport_complet(client, admin, locataire, entetes):
    reponse = client.get(f"/api/passport/{locataire.id}", headers=entetes(admin))

    assert reponse.status_code == 200
    assert reponse.get_json()["revenu_mensuel"] == 6_000_000


def test_vue_bailleur_sans_donnees_financieres(client, bailleur, match, locataire, entetes):
    reponse = client.get(f"/api/passport/{locataire.id}", headers=entetes(bailleur))

    assert reponse.status_code == 200
    assert "revenu_mensuel" not in reponse.get_json()


def test_un_locataire_ne_lit_pas_le_passeport_d_un_autre(client, fabrique, locataire, entetes):
    # 404 et non 403 (lot 1.6) : la réponse ne confirme pas l'existence du
    # dossier à qui n'a pas le droit de le lire.
    autre = fabrique.locataire()
    assert client.get(f"/api/passport/{autre.id}", headers=entetes(locataire)).status_code == 404


def _photo_de_carte(part_largeur):
    """Carte posée au milieu d'une photo portrait sur une table veinée."""
    from PIL import ImageDraw
    fond = Image.new("RGB", (1200, 1600), (120, 100, 80))
    trait = ImageDraw.Draw(fond)
    for y in range(0, 1600, 40):
        trait.line([(0, y), (1200, y + 20)], fill=(110, 92, 74), width=3)
    largeur = int(1200 * part_largeur)
    carte = carte_texte().resize((largeur, int(largeur * 630 / 1000)))
    fond.paste(carte, ((1200 - largeur) // 2, (1600 - carte.height) // 2))
    return fond


def _scan_a4(carte):
    page = Image.new("RGB", (2480, 3508), (252, 252, 252))
    page.paste(carte.resize((860, 540)), (800, 1400))
    return page


@pytest.mark.parametrize("image", [
    pytest.param(lambda: carte_texte(), id="carte-nette"),
    pytest.param(lambda: carte_texte(lignes=2, encre=(110, 110, 110)), id="verso-peu-charge"),
    pytest.param(lambda: _photo_de_carte(0.35), id="carte-a-35pc-de-la-photo"),
    pytest.param(lambda: _photo_de_carte(0.25), id="carte-a-25pc-de-la-photo"),
    pytest.param(lambda: _scan_a4(carte_texte()), id="scan-a4-blanc"),
])
def test_photo_lisible_acceptee(client, locataire, entetes, supabase, image):
    """Pas de faux refus : une pièce lisible, même mal cadrée, est acceptée."""
    flux = io.BytesIO(octets(image(), "JPEG"))
    reponse = _deposer(client, locataire, entetes, "cni_recto", (flux, "recto.jpg"))
    assert reponse.status_code == 200, reponse.get_json()


def test_carte_floue_refusee(client, locataire, entetes, supabase):
    floue = carte_texte().filter(ImageFilter.GaussianBlur(2))
    flux = io.BytesIO(octets(floue, "JPEG"))
    reponse = _deposer(client, locataire, entetes, "cni_recto", (flux, "recto.jpg"))
    assert reponse.status_code == 422
    assert reponse.get_json()["details"][0]["code"] == "photo_floue"


def test_png_geant_refuse_sans_decodage(client, locataire, entetes, supabase, monkeypatch):
    # Seuil abaissé : un vrai PNG de 16 Mpx serait lent à fabriquer.
    from app.services import qualite_piece
    monkeypatch.setattr(qualite_piece, "PIXELS_MAX_SANS_DRAFT", 100_000)
    decodages = []
    monkeypatch.setattr(Image.Image, "convert",
                        lambda self, *a, **k: decodages.append(1) or self)

    reponse = _deposer(client, locataire, entetes, "cni_recto", fichier_piece("recto.png"))

    assert reponse.status_code == 422
    assert "16 mégapixels" in reponse.get_json()["error"]
    assert decodages == [] and supabase.televersements == []


def test_png_aux_donnees_corrompues_refuse_en_422(client, locataire, entetes, supabase):
    """CRC recalculés : la structure passe `verify`, seul le décodage échoue."""
    import struct
    import zlib
    brut = image_piece("PNG")
    debut = brut.index(b"IDAT") - 4
    longueur = struct.unpack(">I", brut[debut:debut + 4])[0]
    donnees = bytearray(brut[debut + 8:debut + 8 + longueur])
    donnees[2:40] = b"\xff" * 38  # flux zlib invalide
    bloc = b"IDAT" + bytes(donnees)
    corrompu = (brut[:debut] + struct.pack(">I", longueur) + bloc
                + struct.pack(">I", zlib.crc32(bloc)) + brut[debut + 12 + longueur:])

    reponse = _deposer(client, locataire, entetes, "cni_recto",
                       (io.BytesIO(corrompu), "recto.png"))

    assert reponse.status_code == 422
    assert supabase.televersements == []


def test_message_d_envoi_d_une_face_seule(client, locataire, entetes, supabase):
    reponse = _deposer(client, locataire, entetes, "cni_recto", fichier_piece("recto.png"))
    assert reponse.get_json()["message"] == (
        "Document reçu. Ajoutez le verso de votre CNI pour lancer la vérification.")
    reponse = _deposer(client, locataire, entetes, "cni_verso", fichier_piece("verso.png"))
    assert reponse.get_json()["message"] == "Document téléversé. Il sera vérifié sous 48 h."
