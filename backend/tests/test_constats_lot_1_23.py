"""Lot 1.23 : constats 1 à 4 de la spécification (§4.2)."""
from app import db
from app.models import Match, Verification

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
