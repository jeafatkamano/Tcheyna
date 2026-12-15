"""
tests/test_telephone_unique.py — Lot 1.14 : un numéro n'est réservé que par
le compte qui l'a vérifié.

Avant : `users.phone` unique sur toute la table, si bien qu'un numéro
seulement déclaré (inscription, faute de frappe, numéro d'un tiers) bloquait
son vrai titulaire en 409, pour toujours.
"""
import logging.config

import pytest
from flask_migrate import downgrade, upgrade
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import create_app, db
from app.models import User
from config import TestingConfig
from tests.conftest import MOT_DE_PASSE
from tests.test_migrations import DOSSIER_MIGRATIONS

NUMERO = "+224622529252"


def _inscription(client, email, phone):
    return client.post("/api/auth/register", json={
        "email": email, "password": "motdepasse-solide", "full_name": "Awa Camara",
        "role": "tenant", "phone": phone})


# ─── Inscription ─────────────────────────────────────────────

def test_inscription_avec_un_numero_seulement_declare_ailleurs(client, fabrique):
    squatteur = fabrique.locataire(niveau=0, phone=NUMERO)

    reponse = _inscription(client, "titulaire@exemple.test", "622 52 92 52")

    assert reponse.status_code == 201
    assert User.query.filter_by(phone=NUMERO).count() == 2
    assert User.query.get(squatteur.id).phone == NUMERO


def test_inscription_refuse_un_numero_verifie_par_un_autre(client, fabrique):
    fabrique.locataire(niveau=1, phone=NUMERO)

    reponse = _inscription(client, "autre@exemple.test", NUMERO)

    assert reponse.status_code == 409
    assert User.query.filter_by(email="autre@exemple.test").count() == 0


# ─── send-otp ────────────────────────────────────────────────

def test_send_otp_vers_un_numero_seulement_declare_ailleurs(client, fabrique, entetes, codes_otp):
    fabrique.locataire(niveau=0, phone=NUMERO)
    titulaire = fabrique.locataire(niveau=0, phone=None)

    reponse = client.post("/api/auth/send-otp", headers=entetes(titulaire),
                          json={"phone": NUMERO})

    assert reponse.status_code == 200
    assert User.query.get(titulaire.id).phone == NUMERO
    assert len(codes_otp) == 1


def test_send_otp_refuse_un_numero_verifie_par_un_autre(client, fabrique, entetes, codes_otp):
    fabrique.locataire(niveau=1, phone=NUMERO)
    demandeur = fabrique.locataire(niveau=0, phone=None)

    reponse = client.post("/api/auth/send-otp", headers=entetes(demandeur),
                          json={"phone": NUMERO})

    assert reponse.status_code == 409
    assert User.query.get(demandeur.id).phone is None
    assert codes_otp == []


def test_send_otp_refuse_le_numero_du_compte_verifie_depuis_par_un_autre(
        client, fabrique, entetes, codes_otp):
    # Numéro déclaré à l'inscription, vérifié ensuite par son vrai titulaire :
    # aucun SMS facturé ne part plus vers lui pour le compte qui l'avait déclaré.
    declarant = fabrique.locataire(niveau=0, phone=NUMERO)
    fabrique.locataire(niveau=1, phone=NUMERO)

    reponse = client.post("/api/auth/send-otp", headers=entetes(declarant), json={})

    assert reponse.status_code == 409
    assert codes_otp == []


# ─── verify-otp ──────────────────────────────────────────────

def test_verification_libere_le_numero_des_comptes_qui_le_declaraient(
        client, fabrique, entetes, codes_otp):
    squatteur = fabrique.locataire(niveau=0, phone=NUMERO)
    titulaire = fabrique.locataire(niveau=0, phone=NUMERO)
    tiers = fabrique.locataire(niveau=0)

    client.post("/api/auth/send-otp", headers=entetes(titulaire), json={})
    reponse = client.post("/api/auth/verify-otp", headers=entetes(titulaire),
                          json={"code": codes_otp[-1]})

    assert reponse.status_code == 200
    relu = User.query.get(titulaire.id)
    assert relu.phone == NUMERO and relu.phone_verified is True
    assert User.query.get(squatteur.id).phone is None
    # Un compte qui n'avait rien à voir garde son numéro.
    assert User.query.get(tiers.id).phone == tiers.phone


def test_code_en_attente_du_declarant_ne_vaut_plus_apres_la_verification_du_titulaire(
        client, fabrique, entetes, codes_otp):
    declarant = fabrique.locataire(niveau=0, phone=NUMERO)
    titulaire = fabrique.locataire(niveau=0, phone=NUMERO)

    client.post("/api/auth/send-otp", headers=entetes(declarant), json={})
    code_declarant = codes_otp[-1]
    client.post("/api/auth/send-otp", headers=entetes(titulaire), json={})
    assert client.post("/api/auth/verify-otp", headers=entetes(titulaire),
                       json={"code": codes_otp[-1]}).status_code == 200

    reponse = client.post("/api/auth/verify-otp", headers=entetes(declarant),
                          json={"code": code_declarant})

    assert reponse.status_code == 409
    relu = User.query.get(declarant.id)
    assert relu.phone_verified is False and relu.phone is None


def test_verification_concurrente_du_meme_numero(client, fabrique, entetes, codes_otp):
    # Course : un autre compte vérifie le numéro après la lecture du code mais
    # avant l'écriture. L'index partiel refuse le second ; la route répond 409.
    candidat = fabrique.locataire(niveau=0, phone=NUMERO)
    client.post("/api/auth/send-otp", headers=entetes(candidat), json={})
    rival = fabrique.locataire(niveau=0, phone="+224620000999")
    # Écriture directe : contourne volontairement la libération faite par la route.
    db.session.execute(text("UPDATE users SET phone = :p, phone_verified = 1 WHERE id = :i"),
                       {"p": NUMERO, "i": rival.id})
    db.session.commit()

    reponse = client.post("/api/auth/verify-otp", headers=entetes(candidat),
                          json={"code": codes_otp[-1]})

    assert reponse.status_code == 409
    assert "autre compte" in reponse.get_json()["error"]
    assert User.query.get(candidat.id).phone_verified is False


# ─── Connexion par téléphone (lot 3.8) ───────────────────────

def test_connexion_par_telephone_vise_le_seul_compte_verifie(client, fabrique):
    fabrique.locataire(niveau=0, phone=NUMERO)
    titulaire = fabrique.locataire(niveau=1, phone=NUMERO)

    reponse = client.post("/api/auth/login", json={"email": NUMERO, "password": MOT_DE_PASSE})

    assert reponse.status_code == 200
    assert reponse.get_json()["user"]["id"] == titulaire.id


def test_compte_verifie_ne_change_pas_de_numero_par_send_otp(client, fabrique, entetes, codes_otp):
    titulaire = fabrique.locataire(niveau=1, phone=NUMERO)

    reponse = client.post("/api/auth/send-otp", headers=entetes(titulaire),
                          json={"phone": "+224620000777"})

    assert reponse.status_code == 200 and codes_otp == []
    relu = User.query.get(titulaire.id)
    assert relu.phone == NUMERO and relu.phone_verified is True


def test_mot_de_passe_oublie_vise_le_seul_compte_verifie(client, fabrique, app, sms):
    app.config["AT_API_KEY"] = "cle-at-de-test"
    declarant = fabrique.locataire(niveau=0, phone=NUMERO)
    titulaire = fabrique.locataire(niveau=1, phone=NUMERO)

    reponse = client.post("/api/auth/mot-de-passe-oublie", json={"phone": NUMERO})
    reponse.close()

    assert reponse.status_code == 200
    assert [s["destinataires"] for s in sms] == [[NUMERO]]
    from app.models import OTPCode
    assert OTPCode.query.filter_by(user_id=declarant.id).count() == 0
    assert OTPCode.query.filter_by(user_id=titulaire.id).count() == 1


# ─── Base ────────────────────────────────────────────────────

def test_la_base_refuse_deux_comptes_verifies_sur_un_numero(fabrique):
    fabrique.locataire(niveau=1, phone=NUMERO)

    with pytest.raises(IntegrityError):
        fabrique.locataire(niveau=1, phone=NUMERO)
    db.session.rollback()


def test_la_base_accepte_plusieurs_declarations_d_un_numero(fabrique):
    fabrique.locataire(niveau=0, phone=NUMERO)
    fabrique.locataire(niveau=0, phone=NUMERO)
    fabrique.locataire(niveau=1, phone=NUMERO)

    assert User.query.filter_by(phone=NUMERO).count() == 3


def test_retour_arriere_libere_les_doublons_non_verifies(tmp_path, monkeypatch):
    """Le retour arrière rétablit l'unicité totale : chaque numéro reste au
    compte vérifié s'il y en a un, sinon au plus ancien."""
    monkeypatch.setattr(logging.config, "fileConfig", lambda *_a, **_k: None)

    class ConfigMigration(TestingConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'telephone.sqlite'}"

    application = create_app(ConfigMigration)
    with application.app_context():
        upgrade(directory=DOSSIER_MIGRATIONS)
        lignes = [
            # (id, numéro, vérifié, création)
            ("a1", "+224620000001", 0, "2026-01-01"),
            ("a2", "+224620000001", 1, "2026-02-01"),  # vérifié : garde
            ("a3", "+224620000001", 0, "2026-03-01"),
            ("b1", "+224620000002", 0, "2026-01-01"),  # plus ancien : garde
            ("b2", "+224620000002", 0, "2026-02-01"),
            ("c1", "+224620000003", 0, "2026-01-01"),  # seul : garde
        ]
        with db.engine.begin() as connexion:
            for ident, phone, verifie, cree in lignes:
                connexion.execute(text(
                    "INSERT INTO users (id, email, password_hash, full_name, role, phone, "
                    "phone_verified, created_at) VALUES (:i, :e, 'x', 'N', 'tenant', :p, :v, :c)"),
                    {"i": ident, "e": f"{ident}@exemple.test", "p": phone, "v": verifie, "c": cree})

        downgrade(directory=DOSSIER_MIGRATIONS, revision="4506c18d7fd6")

        with db.engine.begin() as connexion:
            numeros = dict(connexion.execute(text("SELECT id, phone FROM users")).all())
        assert numeros == {"a1": None, "a2": "+224620000001", "a3": None,
                           "b1": "+224620000002", "b2": None, "c1": "+224620000003"}
        db.session.remove()
        db.engine.dispose()
