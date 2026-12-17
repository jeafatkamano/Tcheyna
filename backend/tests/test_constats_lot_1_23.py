"""Lot 1.23 : constats 1 à 4 de la spécification (§4.2)."""
import pytest

from app import db
from app.models import Match, Payment, Verification

# ─── Constat 1 : désactivation d'un compte par un admin ──────

def _desactiver(client, admin, entetes, user, actif=False):
    return client.put(f"/api/admin/users/{user.id}/statut", headers=entetes(admin),
                      json={"is_active": actif})


def test_desactivation_par_admin_retire_les_annonces_en_ligne(client, fabrique, admin,
                                                              bailleur, entetes):
    en_ligne = fabrique.annonce(bailleur)
    conclue = fabrique.annonce(bailleur, status="matched")
    deja_retiree = fabrique.annonce(bailleur, status="closed", is_visible=False)
    autre = fabrique.annonce()

    assert _desactiver(client, admin, entetes, bailleur).status_code == 200

    assert (en_ligne.status, en_ligne.is_visible) == ("closed", False)
    assert conclue.status == "matched"
    assert (deja_retiree.status, deja_retiree.is_visible) == ("closed", False)
    assert (autre.status, autre.is_visible) == ("active", True)
    journal = Verification.query.filter_by(objet="annonce", decision="compte_desactive").all()
    assert [(v.cible_id, v.acteur_id) for v in journal] == [(en_ligne.id, admin.id)]


def test_annonce_d_un_compte_desactive_absente_de_la_recherche(client, fabrique, admin,
                                                              bailleur, entetes):
    annonce = fabrique.annonce(bailleur)
    _desactiver(client, admin, entetes, bailleur)

    ids = [a["id"] for a in client.get("/api/listings/").get_json()["listings"]]
    assert annonce.id not in ids


def test_desactivation_par_admin_laisse_les_candidatures(client, fabrique, admin, bailleur,
                                                         locataire, entetes):
    annonce = fabrique.annonce(bailleur)
    candidature = fabrique.match(locataire, annonce, status="accepted")

    _desactiver(client, admin, entetes, bailleur)

    assert db.session.get(Match, candidature.id).status == "accepted"


def test_reactivation_ne_remet_pas_les_annonces_en_ligne(client, fabrique, admin, bailleur,
                                                        entetes):
    annonce = fabrique.annonce(bailleur)
    _desactiver(client, admin, entetes, bailleur)
    assert _desactiver(client, admin, entetes, bailleur, actif=True).status_code == 200

    assert (annonce.status, annonce.is_visible) == ("closed", False)


def test_candidature_refusee_si_le_bailleur_est_desactive(client, fabrique, bailleur,
                                                         locataire, entetes):
    # Compte désactivé avant le lot 1.23 : son annonce est restée en ligne.
    annonce = fabrique.annonce(bailleur)
    bailleur.is_active = False
    db.session.commit()

    reponse = client.post("/api/matches/", headers=entetes(locataire),
                          json={"listing_id": annonce.id})

    assert reponse.status_code == 400
    assert Match.query.count() == 0


def test_temoin_candidature_acceptee_si_le_bailleur_est_actif(client, fabrique, bailleur,
                                                             locataire, entetes):
    annonce = fabrique.annonce(bailleur)
    reponse = client.post("/api/matches/", headers=entetes(locataire),
                          json={"listing_id": annonce.id})
    assert reponse.status_code == 201


# ─── Constat 2 : certification hors examen ───────────────────

def test_certification_refusee_hors_examen(client, fabrique, admin, entetes):
    for statut in ("none", "certified", "rejected"):
        annonce = fabrique.annonce(certification_status=statut)
        for corps in ({"approuve": True}, {"approuve": False, "motif": "Titre illisible"}):
            reponse = client.put(f"/api/admin/certifier/{annonce.id}", headers=entetes(admin),
                                 json=corps)
            assert reponse.status_code == 409, (statut, corps)
            assert annonce.certification_status == statut
    assert Verification.query.filter_by(objet="certification_annonce").count() == 0


def test_certification_d_une_annonce_en_examen(client, fabrique, admin, entetes):
    annonce = fabrique.annonce(certification_status="pending")
    reponse = client.put(f"/api/admin/certifier/{annonce.id}", headers=entetes(admin),
                         json={"approuve": True})
    assert reponse.status_code == 200
    assert annonce.certification_status == "certified"


# ─── Constat 3 : paiement de certification sans dossier ──────

def _initier_certification(client, entetes, bailleur, annonce):
    return client.post("/api/payments/initier", headers=entetes(bailleur),
                       json={"type_paiement": "certification", "listing_id": annonce.id})


def test_paiement_de_certification_refuse_sans_dossier(client, fabrique, bailleur, entetes,
                                                      cinetpay):
    sans_piece = fabrique.annonce(bailleur)
    sans_photo = fabrique.annonce(bailleur, documents_urls="/uploads/titre.pdf",
                                  images_urls=None)
    for annonce, attendu in ((sans_piece, "document de propriété"), (sans_photo, "photo")):
        reponse = _initier_certification(client, entetes, bailleur, annonce)
        assert reponse.status_code == 400
        assert attendu in reponse.get_json()["error"]
    assert Payment.query.count() == 0


def test_piece_retiree_avant_la_confirmation(client, fabrique, bailleur, entetes, cinetpay):
    annonce = fabrique.annonce(bailleur, documents_urls="/uploads/titre.pdf")
    transaction = _initier_certification(client, entetes, bailleur, annonce
                                         ).get_json()["transaction_id"]
    annonce.documents_urls = None
    db.session.commit()

    assert client.post("/api/payments/callback",
                       json={"cpm_trans_id": transaction}).status_code == 200

    assert Payment.query.one().statut == "success"
    assert annonce.certification_status == "none"
    # Le paiement reste un crédit : le dossier complété, la demande passe
    # sans nouveau paiement.
    annonce.documents_urls = "/uploads/titre.pdf"
    db.session.commit()
    reponse = client.post(f"/api/listings/{annonce.id}/certification", headers=entetes(bailleur))
    assert reponse.status_code == 200
    assert annonce.certification_status == "pending"


def test_paiement_avec_dossier_complet_ouvre_l_examen(client, fabrique, bailleur, entetes,
                                                     cinetpay):
    annonce = fabrique.annonce(bailleur, documents_urls="/uploads/titre.pdf")
    transaction = _initier_certification(client, entetes, bailleur, annonce
                                         ).get_json()["transaction_id"]
    client.post("/api/payments/callback", json={"cpm_trans_id": transaction})
    assert annonce.certification_status == "pending"


# ─── Constat 4 : retrait d'une candidature refusée ───────────

def test_candidature_refusee_ne_se_retire_pas(client, fabrique, locataire, annonce, entetes):
    candidature = fabrique.match(locataire, annonce, status="rejected")

    reponse = client.delete(f"/api/matches/{candidature.id}", headers=entetes(locataire))

    assert reponse.status_code == 400
    assert db.session.get(Match, candidature.id).status == "rejected"


def test_certification_d_une_annonce_inconnue(client, admin, entetes):
    reponse = client.put("/api/admin/certifier/inconnue", headers=entetes(admin),
                         json={"approuve": True})
    assert reponse.status_code == 404


@pytest.mark.parametrize("statut", ["certified", "pending"])
def test_confirmation_sans_dossier_ne_change_pas_l_etat(client, fabrique, bailleur, statut):
    from app.routes.payments import _confirmer

    annonce = fabrique.annonce(bailleur, certification_status=statut)
    paiement = fabrique.paiement(bailleur, type_paiement="certification", montant=250_000,
                                 statut="pending", listing_id=annonce.id)
    _confirmer(paiement)
    db.session.commit()

    assert paiement.statut == "success"
    assert annonce.certification_status == statut
