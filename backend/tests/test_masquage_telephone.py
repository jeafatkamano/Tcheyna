"""Lot 2.13 — Annonces des bailleurs au téléphone non vérifié (D3).

Décision D3, révisée le 27/10/2026 : les annonces publiées avant que la
publication n'exige un téléphone vérifié sont signalées à leur bailleur,
puis masquées 14 jours plus tard s'il n'a toujours pas vérifié son numéro.
Masquer, c'est retirer : candidatures inchangées (tranché le 15/12/2026).
"""
from datetime import datetime, timedelta

import pytest

from app import db
from app.models import Listing, Match, Notification, User, Verification
from app.routes import listings as routes_listings
from app.routes.listings import (
    DECISION_MASQUEE_TELEPHONE,
    DECISION_RELANCE_TELEPHONE,
    masquer_annonces_non_verifiees,
)

JOUR = timedelta(days=1)
TYPE_RELANCE = "annonces_masquage_telephone"
TYPE_MASQUEES = "annonces_masquees_telephone"


@pytest.fixture
def t0():
    """Premier passage de la commande : il y a 20 jours, pour que les
    passages simulés (t0 + n jours) restent dans le passé."""
    return datetime.utcnow().replace(microsecond=0) - 20 * JOUR


@pytest.fixture
def non_verifie(fabrique):
    return fabrique.bailleur(phone="+224620000101", phone_verified=False)


def _en_ligne(annonce):
    annonce = db.session.get(Listing, annonce.id)
    return (annonce.status, annonce.is_visible) == ("active", True)


def _notifs(user, type_notif):
    return Notification.query.filter_by(user_id=user.id, type=type_notif).all()


def _journal(cible_id, decision):
    return Verification.query.filter_by(cible_id=cible_id, decision=decision).all()


# ─── Relance ─────────────────────────────────────────────────

def test_relance_une_seule_fois_et_consignee(fabrique, non_verifie, t0):
    fabrique.annonce(non_verifie)
    fabrique.annonce(non_verifie)

    assert masquer_annonces_non_verifiees(t0) == (1, 0)
    # Commande rejouée le même jour, puis les jours suivants : rien de plus.
    assert masquer_annonces_non_verifiees(t0) == (0, 0)
    assert masquer_annonces_non_verifiees(t0 + 5 * JOUR) == (0, 0)

    [notif] = _notifs(non_verifie, TYPE_RELANCE)
    assert notif.lien == "/owner/profile"
    assert "2 annonce(s)" in notif.contenu
    assert f"{t0 + 14 * JOUR:%d/%m/%Y}" in notif.contenu
    [ligne] = _journal(non_verifie.id, DECISION_RELANCE_TELEPHONE)
    assert ligne.objet == "compte" and ligne.acteur_id is None and ligne.created_at == t0


# ─── Masquage à J+14 ─────────────────────────────────────────

def test_masquage_a_j_plus_14_et_pas_a_j_plus_13(fabrique, non_verifie, t0):
    a1 = fabrique.annonce(non_verifie)
    a2 = fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)

    assert masquer_annonces_non_verifiees(t0 + 13 * JOUR) == (0, 0)
    assert _en_ligne(a1) and _en_ligne(a2)

    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 2)
    for annonce in (a1, a2):
        relue = db.session.get(Listing, annonce.id)
        assert (relue.status, relue.is_visible) == ("closed", False)
        [ligne] = _journal(annonce.id, DECISION_MASQUEE_TELEPHONE)
        assert ligne.objet == "annonce"
    [notif] = _notifs(non_verifie, TYPE_MASQUEES)
    assert "2 annonce(s)" in notif.contenu and "candidatures" in notif.contenu

    # Rejouée : plus rien en ligne, plus rien à faire.
    assert masquer_annonces_non_verifiees(t0 + 15 * JOUR) == (0, 0)
    assert len(_notifs(non_verifie, TYPE_MASQUEES)) == 1


def test_supprimer_la_notification_ne_repousse_pas_le_masquage(client, fabrique, non_verifie,
                                                               entetes, t0):
    annonce = fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)
    [notif] = _notifs(non_verifie, TYPE_RELANCE)

    assert client.delete(f"/api/notifications/{notif.id}",
                         headers=entetes(non_verifie)).status_code in (200, 204)
    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 1)
    assert not _en_ligne(annonce)


def test_annonce_publiee_apres_la_relance_est_aussi_masquee(fabrique, non_verifie, t0):
    # Le masquage porte sur les annonces en ligne au jour J+14, pas sur
    # celles de la relance. Aucune route ne laisse aujourd'hui un bailleur
    # non vérifié publier : le test fixe la règle pour toute voie future.
    fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)
    tardive = fabrique.annonce(non_verifie)

    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 2)
    assert not _en_ligne(tardive)


# ─── Vérification du téléphone ───────────────────────────────

def test_verification_avant_j_plus_14_garde_les_annonces(fabrique, non_verifie, t0):
    annonce = fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)
    non_verifie.phone_verified = True
    db.session.commit()

    assert masquer_annonces_non_verifiees(t0 + 20 * JOUR) == (0, 0)
    assert _en_ligne(annonce)
    assert _notifs(non_verifie, TYPE_MASQUEES) == []


def test_verification_entre_la_lecture_et_le_verrou(fabrique, non_verifie, t0, monkeypatch):
    # Course : le bailleur vérifie son numéro après la lecture des bailleurs
    # concernés, avant le verrou de son compte. Le masquage relit sous
    # verrou et renonce.
    annonce = fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)
    masquer = routes_listings._masquer_pour_telephone

    def verifie_puis_masque(bailleur_id, maintenant):
        db.session.execute(db.update(User).where(User.id == bailleur_id)
                           .values(phone_verified=True))
        db.session.commit()
        return masquer(bailleur_id, maintenant)

    monkeypatch.setattr(routes_listings, "_masquer_pour_telephone", verifie_puis_masque)

    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 0)
    assert _en_ligne(annonce)
    assert _journal(annonce.id, DECISION_MASQUEE_TELEPHONE) == []


# ─── Périmètre ───────────────────────────────────────────────

def test_hors_perimetre(fabrique, non_verifie, t0):
    verifie = fabrique.bailleur(phone="+224620000102", phone_verified=True)
    garde = fabrique.annonce(verifie)
    conclue = fabrique.annonce(non_verifie, status="matched")
    retiree = fabrique.annonce(non_verifie, status="closed", is_visible=False)

    # Aucune annonce en ligne du bailleur non vérifié : pas de relance.
    assert masquer_annonces_non_verifiees(t0) == (0, 0)
    assert masquer_annonces_non_verifiees(t0 + 30 * JOUR) == (0, 0)
    assert _en_ligne(garde)
    assert db.session.get(Listing, conclue.id).status == "matched"
    assert db.session.get(Listing, retiree.id).is_visible is False
    assert Verification.query.count() == 0


def test_agence_non_verifiee_concernee(fabrique, t0):
    agence = fabrique.agence(phone_verified=False)
    annonce = fabrique.annonce(agence)

    assert masquer_annonces_non_verifiees(t0) == (1, 0)
    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 1)
    assert not _en_ligne(annonce)


def test_mise_en_avant_ne_protege_pas(fabrique, non_verifie, t0):
    annonce = fabrique.annonce(non_verifie, is_premium=True,
                               premium_until=datetime.utcnow() + 30 * JOUR)
    masquer_annonces_non_verifiees(t0)

    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 1)
    assert not _en_ligne(annonce)


def test_candidatures_inchangees(fabrique, non_verifie, t0):
    annonce = fabrique.annonce(non_verifie)
    en_attente = fabrique.match(annonce=annonce, status="pending")
    acceptee = fabrique.match(annonce=annonce, status="accepted")
    masquer_annonces_non_verifiees(t0)
    masquer_annonces_non_verifiees(t0 + 14 * JOUR)

    assert db.session.get(Match, en_attente.id).status == "pending"
    assert db.session.get(Match, acceptee.id).status == "accepted"


# ─── Remise en ligne ─────────────────────────────────────────

def test_remise_en_ligne_exige_le_telephone_verifie(client, fabrique, non_verifie, entetes, t0):
    annonce = fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)
    masquer_annonces_non_verifiees(t0 + 14 * JOUR)
    url = f"/api/listings/{annonce.id}/reactiver"

    reponse = client.put(url, headers=entetes(non_verifie))
    assert reponse.status_code == 403
    assert reponse.get_json()["details"][0]["code"] == "telephone_non_verifie"

    non_verifie.phone_verified = True
    db.session.commit()
    assert client.put(url, headers=entetes(non_verifie)).status_code == 200
    assert _en_ligne(annonce)


def test_remise_en_ligne_apres_verification_n_est_pas_re_masquee(client, fabrique, non_verifie,
                                                                   entetes, t0):
    annonce = fabrique.annonce(non_verifie)
    masquer_annonces_non_verifiees(t0)
    masquer_annonces_non_verifiees(t0 + 14 * JOUR)
    non_verifie.phone_verified = True
    db.session.commit()
    assert client.put(f"/api/listings/{annonce.id}/reactiver",
                      headers=entetes(non_verifie)).status_code == 200

    # Passage nocturne suivant : la relance ancienne ne vaut plus rien.
    assert masquer_annonces_non_verifiees(t0 + 16 * JOUR) == (0, 0)
    assert _en_ligne(annonce)


def test_compte_desactive_par_l_admin_aussi_concerne(fabrique, t0):
    desactive = fabrique.bailleur(phone_verified=False, is_active=False)
    annonce = fabrique.annonce(desactive)

    assert masquer_annonces_non_verifiees(t0) == (1, 0)
    assert masquer_annonces_non_verifiees(t0 + 14 * JOUR) == (0, 1)
    assert not _en_ligne(annonce)


# ─── Budget ──────────────────────────────────────────────────

class _BudgetEpuise:
    def reste(self):
        return False


def test_budget_epuise_rien_ne_part(fabrique, non_verifie, t0):
    fabrique.annonce(non_verifie)

    assert masquer_annonces_non_verifiees(t0, budget=_BudgetEpuise()) == (0, 0)
    assert Verification.query.count() == 0
