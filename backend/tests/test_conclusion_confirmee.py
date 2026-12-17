"""Lot 2.5 suite (D8) : une partie déclare la location conclue, l'autre la
confirme ou la conteste ; sans réponse, confirmation d'office à J+7."""
from datetime import datetime, timedelta

import pytest

from app import db
from app.models import DELAI_CONFIRMATION_CONCLUSION, Listing, Match, Notification, Verification
from app.routes.matches import DECISION_CONCLUSION_CONTESTEE, confirmer_conclusions_echues
from app.services.taches_nocturnes import Budget


def _conclure(client, entetes, match, partie):
    return client.put(f"/api/matches/{match.id}/conclure", headers=entetes(partie))


def _contester(client, entetes, match, partie):
    return client.put(f"/api/matches/{match.id}/contester", headers=entetes(partie))


def _notifs(user, type_notif):
    return Notification.query.filter_by(user_id=user.id, type=type_notif).all()


def _recharger(match):
    return db.session.get(Match, match.id)


def _declaree_il_y_a(match, declarant, jours, heures=0):
    match.conclusion_declaree_par = declarant.id
    match.conclusion_declaree_le = datetime.utcnow() - timedelta(days=jours, hours=heures)
    db.session.commit()
    return match


# ─── Déclaration, puis confirmation par l'autre partie ───────

def test_declaration_du_bailleur_n_conclut_pas_encore(client, fabrique, match, annonce,
                                                       bailleur, entetes):
    autre = fabrique.match(fabrique.locataire(), annonce, status="accepted")

    reponse = _conclure(client, entetes, match, bailleur)

    assert reponse.status_code == 200
    corps = reponse.get_json()
    assert corps["conclusion"] == "declaree"
    assert corps["match"]["status"] == "accepted"
    assert corps["match"]["conclusion_declaree_par"] == "bailleur"
    declaree_le = datetime.fromisoformat(corps["match"]["conclusion_declaree_le"])
    assert (datetime.fromisoformat(corps["match"]["confirmation_automatique_le"])
            == declaree_le + DELAI_CONFIRMATION_CONCLUSION)
    assert corps["match"]["completed_at"] is None
    # Rien ne bouge avant la confirmation : l'annonce reste en ligne, les
    # autres candidats restent en lice.
    assert db.session.get(Listing, annonce.id).status == "active"
    assert _recharger(autre).status == "accepted"
    (notif,) = _notifs(match.tenant, "conclusion_declaree")
    assert notif.lien == f"/tenant/matches?match={match.id}"
    assert _notifs(bailleur, "conclusion_declaree") == []


def test_confirmation_par_le_locataire_conclut(client, fabrique, match, annonce, bailleur,
                                               entetes):
    autre = fabrique.match(fabrique.locataire(), annonce, status="accepted")
    _conclure(client, entetes, match, bailleur)

    reponse = _conclure(client, entetes, match, match.tenant)

    assert reponse.status_code == 200
    corps = reponse.get_json()
    assert corps["conclusion"] == "confirmee"
    assert corps["match"]["status"] == "completed"
    assert corps["match"]["confirmation_automatique_le"] is None
    # Trace de qui a déclaré, gardée après la conclusion.
    assert corps["match"]["conclusion_declaree_par"] == "bailleur"
    match = _recharger(match)
    assert match.completed_at is not None
    assert match.completed_at >= match.conclusion_declaree_le
    assert db.session.get(Listing, annonce.id).status == "matched"
    assert _recharger(autre).status == "rejected"
    for partie in (match.tenant, bailleur):
        (notif,) = _notifs(partie, "conclusion_confirmee")
        assert notif.lien.endswith(f"?avis={match.id}")


def test_le_locataire_declare_le_bailleur_confirme(client, match, annonce, bailleur, entetes):
    reponse = _conclure(client, entetes, match, match.tenant)
    assert reponse.get_json()["match"]["conclusion_declaree_par"] == "locataire"
    (notif,) = _notifs(bailleur, "conclusion_declaree")
    assert notif.lien == f"/owner/matches?match={match.id}"

    reponse = _conclure(client, entetes, match, bailleur)

    assert reponse.status_code == 200
    assert reponse.get_json()["conclusion"] == "confirmee"
    assert _recharger(match).status == "completed"
    assert db.session.get(Listing, annonce.id).status == "matched"


def test_agence_peut_declarer(client, fabrique, agence, entetes):
    annonce = fabrique.annonce(agence)
    match = fabrique.match(fabrique.locataire(), annonce, status="accepted")

    reponse = _conclure(client, entetes, match, agence)

    assert reponse.status_code == 200
    assert reponse.get_json()["match"]["conclusion_declaree_par"] == "bailleur"


def test_declarer_deux_fois_ne_change_rien(client, match, bailleur, entetes):
    premiere = _conclure(client, entetes, match, bailleur).get_json()

    reponse = _conclure(client, entetes, match, bailleur)

    assert reponse.status_code == 200
    corps = reponse.get_json()
    assert corps["conclusion"] == "declaree"
    assert corps["match"]["status"] == "accepted"
    assert (corps["match"]["conclusion_declaree_le"]
            == premiere["match"]["conclusion_declaree_le"])
    assert len(_notifs(match.tenant, "conclusion_declaree")) == 1


def test_un_tiers_ne_peut_ni_declarer_ni_confirmer(client, fabrique, match, bailleur, entetes):
    _conclure(client, entetes, match, bailleur)

    for tiers in (fabrique.locataire(), fabrique.bailleur(), fabrique.admin()):
        assert _conclure(client, entetes, match, tiers).status_code == 403
    assert _recharger(match).status == "accepted"


@pytest.mark.parametrize("statut", ["pending", "rejected", "cancelled"])
def test_seule_une_candidature_acceptee_peut_etre_declaree(client, fabrique, annonce, bailleur,
                                                            entetes, statut):
    match = fabrique.match(fabrique.locataire(), annonce, status=statut)

    for partie in (bailleur, match.tenant):
        assert _conclure(client, entetes, match, partie).status_code == 400
    assert _recharger(match).conclusion_declaree_le is None


def test_une_location_conclue_ne_se_reconclut_pas(client, match, bailleur, entetes, conclure):
    conclure(match, bailleur)

    assert _conclure(client, entetes, match, bailleur).status_code == 400


# ─── Contestation ────────────────────────────────────────────

def test_contestation_efface_la_declaration(client, match, annonce, bailleur, entetes):
    _conclure(client, entetes, match, bailleur)

    reponse = _contester(client, entetes, match, match.tenant)

    assert reponse.status_code == 200
    corps = reponse.get_json()["match"]
    assert corps["status"] == "accepted"
    assert corps["conclusion_declaree_par"] is None
    assert corps["conclusion_declaree_le"] is None
    assert corps["confirmation_automatique_le"] is None
    assert db.session.get(Listing, annonce.id).status == "active"
    (ligne,) = Verification.query.filter_by(cible_id=match.id).all()
    assert (ligne.acteur_id, ligne.objet, ligne.decision) == (
        match.tenant_id, "candidature", DECISION_CONCLUSION_CONTESTEE)
    (notif,) = _notifs(bailleur, "conclusion_contestee")
    assert notif.lien == f"/owner/matches?match={match.id}"


def test_apres_contestation_une_nouvelle_declaration_est_possible(client, match, bailleur,
                                                                   entetes):
    _conclure(client, entetes, match, bailleur)
    _contester(client, entetes, match, match.tenant)

    reponse = _conclure(client, entetes, match, match.tenant)

    assert reponse.get_json()["conclusion"] == "declaree"
    assert reponse.get_json()["match"]["conclusion_declaree_par"] == "locataire"


def test_le_declarant_ne_peut_pas_contester(client, match, bailleur, entetes):
    _conclure(client, entetes, match, bailleur)

    assert _contester(client, entetes, match, bailleur).status_code == 403
    assert _recharger(match).conclusion_declaree_par == bailleur.id


def test_contester_sans_declaration(client, match, bailleur, entetes):
    assert _contester(client, entetes, match, match.tenant).status_code == 409
    assert _contester(client, entetes, match, bailleur).status_code == 409
    assert Verification.query.count() == 0


def test_contester_une_location_conclue(client, match, bailleur, entetes, conclure):
    conclure(match, bailleur)

    assert _contester(client, entetes, match, match.tenant).status_code == 409
    assert _recharger(match).status == "completed"


def test_un_tiers_ne_peut_pas_contester(client, fabrique, match, bailleur, entetes):
    _conclure(client, entetes, match, bailleur)

    assert _contester(client, entetes, match, fabrique.locataire()).status_code == 403
    assert _recharger(match).conclusion_declaree_par == bailleur.id


def test_retrait_et_refus_restent_possibles_pendant_la_declaration(client, fabrique, annonce,
                                                                   bailleur, entetes):
    retiree = fabrique.match(fabrique.locataire(), annonce, status="accepted")
    refusee = fabrique.match(fabrique.locataire(), annonce, status="accepted")
    _conclure(client, entetes, retiree, bailleur)
    _conclure(client, entetes, refusee, refusee.tenant)

    assert client.delete(f"/api/matches/{retiree.id}",
                         headers=entetes(retiree.tenant)).status_code == 200
    assert client.put(f"/api/matches/{refusee.id}/statut", headers=entetes(bailleur),
                      json={"statut": "rejected"}).status_code == 200

    assert _recharger(retiree).status == "cancelled"
    assert _recharger(refusee).status == "rejected"
    for match in (retiree, refusee):
        assert _recharger(match).to_dict()["confirmation_automatique_le"] is None


# ─── Tâche nocturne : rappel la veille, confirmation à J+7 ───

def test_rien_avant_la_veille_de_l_echeance(match, bailleur):
    _declaree_il_y_a(match, bailleur, 5)

    assert confirmer_conclusions_echues() == (0, 0, 0)
    assert _notifs(match.tenant, "conclusion_rappel") == []


def test_rappel_unique_la_veille(match, bailleur):
    _declaree_il_y_a(match, bailleur, 6)

    assert confirmer_conclusions_echues() == (1, 0, 0)
    assert confirmer_conclusions_echues() == (0, 0, 0)

    (notif,) = _notifs(match.tenant, "conclusion_rappel")
    assert notif.lien == f"/tenant/matches?match={match.id}"
    assert _notifs(bailleur, "conclusion_rappel") == []
    assert _recharger(match).status == "accepted"
    assert _recharger(match).conclusion_rappel_le is not None


def test_rappel_au_declarant_locataire_va_au_bailleur(match, bailleur):
    _declaree_il_y_a(match, match.tenant, 6)

    assert confirmer_conclusions_echues() == (1, 0, 0)
    assert len(_notifs(bailleur, "conclusion_rappel")) == 1


def test_confirmation_d_office_a_j_plus_7(fabrique, match, annonce, bailleur):
    autre = fabrique.match(fabrique.locataire(), annonce)
    _declaree_il_y_a(match, bailleur, 7)
    maintenant = datetime.utcnow()

    assert confirmer_conclusions_echues(maintenant=maintenant) == (0, 1, 0)

    match = _recharger(match)
    assert match.status == "completed"
    assert match.completed_at == maintenant
    assert db.session.get(Listing, annonce.id).status == "matched"
    assert _recharger(autre).status == "rejected"
    assert len(_notifs(match.tenant, "conclusion_confirmee")) == 1
    assert len(_notifs(bailleur, "conclusion_confirmee")) == 1
    # Rejouer ne refait rien.
    assert confirmer_conclusions_echues() == (0, 0, 0)


def test_cron_manque_confirmation_sans_rappel_prealable(match, bailleur):
    # Tâche nocturne manquée pendant la fenêtre de rappel : l'échéance est
    # tenue, comme annoncé à la déclaration.
    _declaree_il_y_a(match, bailleur, 9)

    assert confirmer_conclusions_echues() == (0, 1, 0)


@pytest.mark.parametrize("statut", ["rejected", "cancelled"])
def test_pas_de_confirmation_apres_retrait_ou_refus(match, bailleur, statut):
    _declaree_il_y_a(match, bailleur, 8)
    match.status = statut
    db.session.commit()

    assert confirmer_conclusions_echues() == (0, 0, 0)
    assert _recharger(match).status == statut


def test_pas_de_confirmation_apres_contestation(client, match, bailleur, entetes):
    _conclure(client, entetes, match, bailleur)
    _contester(client, entetes, match, match.tenant)

    assert confirmer_conclusions_echues(
        maintenant=datetime.utcnow() + timedelta(days=8)) == (0, 0, 0)
    assert _recharger(match).status == "accepted"


def test_budget_epuise_le_reste_attend(fabrique, annonce, bailleur):
    matches = [fabrique.match(fabrique.locataire(), annonce, status="accepted")
               for _ in range(2)]
    for match in matches:
        _declaree_il_y_a(match, bailleur, 8)

    assert confirmer_conclusions_echues(budget=Budget(0)) == (0, 0, 0)
    assert all(_recharger(m).status == "accepted" for m in matches)

    # La première confirmée met l'annonce en `matched` et écarte l'autre.
    assert confirmer_conclusions_echues() == (0, 1, 0)


def test_une_candidature_en_erreur_ne_bloque_pas_les_suivantes(fabrique, annonce, bailleur,
                                                                 monkeypatch):
    from app.routes import matches as routes_matches

    premiere, seconde = (fabrique.match(fabrique.locataire(), fabrique.annonce(bailleur),
                                        status="accepted") for _ in range(2))
    _declaree_il_y_a(premiere, bailleur, 9)
    _declaree_il_y_a(seconde, bailleur, 8)
    vraie = routes_matches.confirmer_conclusion

    def capricieuse(match, maintenant):
        if match.id == premiere.id:
            raise RuntimeError("panne simulée")
        return vraie(match, maintenant)

    monkeypatch.setattr(routes_matches, "confirmer_conclusion", capricieuse)

    assert confirmer_conclusions_echues() == (0, 1, 1)
    assert _recharger(premiere).status == "accepted"
    assert _recharger(seconde).status == "completed"


def test_annonce_retiree_reste_retiree_a_la_confirmation(client, match, annonce, bailleur,
                                                         entetes):
    _declaree_il_y_a(match, bailleur, 7)
    assert client.put(f"/api/listings/{annonce.id}/retirer",
                      headers=entetes(bailleur)).status_code == 200

    assert confirmer_conclusions_echues() == (0, 1, 0)

    retiree = db.session.get(Listing, annonce.id)
    assert (retiree.status, retiree.is_visible) == ("closed", False)
    assert _recharger(match).status == "completed"


def test_commande_flask(app, match, bailleur):
    _declaree_il_y_a(match, bailleur, 7)

    resultat = app.test_cli_runner().invoke(args=["candidatures", "confirmer-conclusions"])

    assert resultat.exit_code == 0
    assert ("0 rappel(s) envoyé(s), 1 location(s) confirmée(s) d'office, 0 en échec."
            in resultat.output)
    assert _recharger(match).status == "completed"


# ─── Avis (D8) : ouverts à la confirmation, pour 30 jours ────

def _avis(client, entetes, auteur, match):
    return client.post("/api/reviews/", headers=entetes(auteur),
                       json={"match_id": match.id, "note": 5})


def test_pas_d_avis_sur_une_simple_declaration(client, match, bailleur, entetes):
    _conclure(client, entetes, match, bailleur)

    assert _avis(client, entetes, bailleur, match).status_code == 400
    assert _avis(client, entetes, match.tenant, match).status_code == 400


def test_avis_ouverts_a_la_confirmation(client, match, bailleur, entetes, conclure):
    conclure(match, bailleur)

    assert _avis(client, entetes, match.tenant, match).status_code == 201
    assert _avis(client, entetes, bailleur, match).status_code == 201


def test_delai_d_avis_compte_depuis_la_confirmation(client, match, bailleur, entetes):
    # Déclarée il y a 40 jours, confirmée d'office il y a 29 : avis encore possible.
    _declaree_il_y_a(match, bailleur, 40)
    confirmer_conclusions_echues(maintenant=datetime.utcnow() - timedelta(days=29))

    assert _avis(client, entetes, match.tenant, match).status_code == 201


def test_delai_d_avis_depasse_30_jours_apres_la_confirmation(client, match, bailleur, entetes):
    _declaree_il_y_a(match, bailleur, 40)
    confirmer_conclusions_echues(maintenant=datetime.utcnow() - timedelta(days=31))

    reponse = _avis(client, entetes, match.tenant, match)
    assert reponse.status_code == 400
    assert "30 jours" in reponse.get_json()["error"]


def test_locations_conclues_avant_le_lot_inchangees(client, fabrique, locataire, annonce,
                                                    entetes):
    ancienne = fabrique.match(locataire, annonce, status="completed")

    corps = ancienne.to_dict()
    assert corps["conclusion_declaree_par"] is None
    assert corps["conclusion_declaree_le"] is None
    assert corps["confirmation_automatique_le"] is None
    assert confirmer_conclusions_echues() == (0, 0, 0)
    assert _avis(client, entetes, locataire, ancienne).status_code == 201
