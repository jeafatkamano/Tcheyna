"""
tests/test_turnstile.py — Lot C : preuve « humain » Cloudflare Turnstile
(app/services/turnstile.py) sur l'inscription, l'envoi d'OTP, le mot de passe
oublié et la connexion après plusieurs échecs.

Aucun réseau : Siteverify est simulé par la fixture `reseau` du conftest.
"""
import importlib
import logging

import pytest
import requests

from app import create_app, limiter
from app.routes import auth
from app.services import turnstile
from config import ProductionConfig, TestingConfig

SECRET = "0x4AAAAAAAdeTestSecretTurnstile000"
JETON = "jeton-turnstile-" + "x" * 40
URL = turnstile.URL_SITEVERIFY
ENTETE = {"X-Turnstile-Jeton": JETON}


def reglage(mode, secret=SECRET):
    return pytest.mark.parametrize("reglage_turnstile", [(mode, secret)], indirect=True)


@pytest.fixture(autouse=True)
def reglage_turnstile(request, monkeypatch):
    """`@reglage(mode)` règle Turnstile de l'application créée par la fixture
    `app` (lu à chaque requête). Défaut : bloquer, avec un secret."""
    mode, secret = getattr(request, "param", ("bloquer", SECRET))
    monkeypatch.setattr(TestingConfig, "TURNSTILE_MODE", mode, raising=False)
    monkeypatch.setattr(TestingConfig, "TURNSTILE_SECRET", secret, raising=False)
    monkeypatch.setattr(TestingConfig, "TURNSTILE_HOTES", "tcheyna.com,localhost", raising=False)


@pytest.fixture
def siteverify(reseau):
    """`siteverify(succes=True, hote=…, codes=…, action=…)` simule la réponse."""
    def repondre(succes=True, hote="tcheyna.com", codes=(), action="register", status=200,
                 exception=None):
        reseau.repondre("POST", URL, status=status, exception=exception, json={
            "success": succes, "hostname": hote, "error-codes": list(codes),
            "action": action,
        })
        return reseau
    return repondre


def _inscription(client, headers=None, **surcharges):
    corps = {"email": "awa@exemple.test", "password": "motdepasse-solide",
             "full_name": "Awa Camara", "role": "tenant", "phone": "622000111"}
    corps.update(surcharges)
    return client.post("/api/auth/register", json=corps, headers=headers or {})


def _connexion(client, headers=None, email="awa@exemple.test", ip="41.223.50.7"):
    return client.post("/api/auth/login", json={"email": email, "password": "faux-mot-de-passe"},
                       headers=headers or {}, environ_base={"REMOTE_ADDR": ip})


# ─── Inscription : les trois modes ───────────────────────────

def test_bloquer_sans_jeton_400_sans_appel_reseau(client, reseau):
    reponse = _inscription(client)
    assert reponse.status_code == 400
    assert reponse.get_json()["action_requise"] == "verifier_robot"
    assert reseau.appels_vers(URL) == []


def test_bloquer_jeton_valide_inscrit(client, siteverify):
    reseau = siteverify()
    reponse = _inscription(client, headers=ENTETE)
    assert reponse.status_code == 201
    (appel,) = reseau.appels_vers(URL)
    assert appel["methode"] == "POST"


def test_siteverify_recoit_secret_jeton_et_ip(client, monkeypatch):
    recu = {}

    def faux_post(url, data=None, timeout=None, **_):
        recu.update(url=url, data=data, timeout=timeout)
        reponse = requests.Response()
        reponse.status_code = 200
        reponse._content = b'{"success": true, "hostname": "tcheyna.com", "action": "register"}'
        return reponse

    monkeypatch.setattr(turnstile.requests, "post", faux_post)
    assert _inscription(client, headers=ENTETE,
                        ).status_code == 201
    assert recu["url"] == URL
    assert recu["data"]["secret"] == SECRET
    assert recu["data"]["response"] == JETON
    assert recu["data"]["remoteip"] == "127.0.0.1"
    assert recu["data"]["idempotency_key"]
    assert recu["timeout"] == turnstile.DELAI_RESEAU


@pytest.mark.parametrize("codes", [["invalid-input-response"], ["timeout-or-duplicate"]])
def test_bloquer_jeton_refuse_403(client, siteverify, codes):
    siteverify(succes=False, codes=codes)
    reponse = _inscription(client, headers=ENTETE)
    assert reponse.status_code == 403
    assert reponse.get_json()["action_requise"] == "verifier_robot"


def test_hote_non_autorise_refuse(client, siteverify):
    siteverify(hote="site-pirate.example")
    assert _inscription(client, headers=ENTETE).status_code == 403


def test_hote_localhost_de_l_apk_accepte(client, siteverify):
    siteverify(hote="localhost")
    assert _inscription(client, headers=ENTETE).status_code == 201


def test_jeton_d_une_autre_action_refuse(client, siteverify):
    siteverify(action="login")
    assert _inscription(client, headers=ENTETE).status_code == 403


def test_jeton_sans_action_refuse(client, siteverify):
    siteverify(action="")
    assert _inscription(client, headers=ENTETE).status_code == 403


@pytest.mark.parametrize("code", ["invalid-input-secret", "missing-input-secret"])
def test_secret_refuse_par_cloudflare_sert_et_alerte(client, siteverify, caplog, code):
    siteverify(succes=False, codes=[code])
    with caplog.at_level(logging.ERROR, logger="tcheyna.turnstile"):
        assert _inscription(client, headers=ENTETE).status_code == 201
    assert any(r.levelno == logging.ERROR for r in caplog.records)


def test_jeton_de_la_bonne_action_accepte(client, siteverify):
    siteverify(action="register")
    assert _inscription(client, headers=ENTETE).status_code == 201


def test_jeton_demesure_traite_comme_absent(client, reseau):
    reponse = _inscription(client, headers={"X-Turnstile-Jeton": "x" * 5000})
    assert reponse.status_code == 400
    assert reseau.appels_vers(URL) == []


@pytest.mark.parametrize("panne", [
    {"exception": requests.Timeout()},
    {"exception": requests.ConnectionError()},
    {"status": 503},
    {"succes": False, "codes": ["internal-error"]},
])
def test_cloudflare_indisponible_sert_et_journalise(client, siteverify, caplog, panne):
    siteverify(**panne)
    with caplog.at_level(logging.WARNING, logger="tcheyna.turnstile"):
        assert _inscription(client, headers=ENTETE).status_code == 201
    assert any(r.name == "tcheyna.turnstile" for r in caplog.records)


@reglage("observer")
def test_observer_sans_jeton_sert_et_journalise(client, caplog):
    with caplog.at_level(logging.INFO, logger="tcheyna.turnstile"):
        assert _inscription(client).status_code == 201
    assert "sans jeton" in caplog.text


@reglage("observer")
def test_observer_sans_jeton_atteint_les_journaux(client, capsys):
    """Sans `caplog` (qui abaisse le niveau) : la ligne doit sortir telle que
    Render la reçoit, avec le nom cherché par le RUNBOOK §17 c."""
    assert _inscription(client).status_code == 201
    assert "INFO tcheyna.turnstile : Requête sans jeton Turnstile" in capsys.readouterr().err


@reglage("observer")
def test_observer_jeton_refuse_sert_et_journalise(client, siteverify, caplog):
    siteverify(succes=False, codes=["invalid-input-response"])
    with caplog.at_level(logging.INFO, logger="tcheyna.turnstile"):
        assert _inscription(client, headers=ENTETE).status_code == 201
    assert "refusé" in caplog.text


@reglage("off")
def test_off_aucune_verification(client, reseau):
    assert _inscription(client).status_code == 201
    assert reseau.appels_vers(URL) == []


@reglage("bloquer", "")
def test_sans_secret_aucune_verification(client, reseau):
    assert _inscription(client).status_code == 201
    assert reseau.appels_vers(URL) == []


def test_corps_invalide_422_sans_appel_siteverify(client, reseau):
    reponse = client.post("/api/auth/register", json={"email": "pas-un-email"}, headers=ENTETE)
    assert reponse.status_code == 422
    assert reseau.appels_vers(URL) == []


def test_jeton_et_secret_jamais_journalises(client, siteverify, caplog):
    siteverify(succes=False, codes=["invalid-input-response"])
    with caplog.at_level(logging.DEBUG):
        _inscription(client, headers=ENTETE)
    assert JETON not in caplog.text
    assert SECRET not in caplog.text


# ─── Autres routes coûteuses ─────────────────────────────────

def test_mot_de_passe_oublie_exige_turnstile(client, reseau):
    reponse = client.post("/api/auth/mot-de-passe-oublie", json={"phone": "622000111"})
    assert reponse.status_code == 400
    assert reponse.get_json()["action_requise"] == "verifier_robot"


def test_envoi_otp_exige_turnstile_apres_authentification(client, fabrique, entetes, sms):
    user = fabrique.locataire(niveau=0, phone="+224622000222")
    # Sans jeton d'accès : 401, sans appel à Siteverify.
    assert client.post("/api/auth/send-otp", json={}).status_code == 401
    reponse = client.post("/api/auth/send-otp", json={}, headers=entetes(user))
    assert reponse.status_code == 400
    assert reponse.get_json()["action_requise"] == "verifier_robot"


def test_envoi_otp_avec_jeton_envoie_le_sms(client, fabrique, entetes, siteverify, sms):
    siteverify(action="send_otp")
    user = fabrique.locataire(niveau=0, phone="+224622000222")
    reponse = client.post("/api/auth/send-otp", json={}, headers={**entetes(user), **ENTETE})
    assert reponse.status_code == 200, reponse.get_json()


# ─── Connexion : seulement après plusieurs échecs ────────────

def test_connexion_turnstile_apres_trois_echecs_par_identifiant(client, reseau):
    for ip in ("41.0.0.1", "41.0.0.2", "41.0.0.3"):
        assert _connexion(client, ip=ip).status_code == 401
    # 3 échecs pour cet identifiant, chacun depuis une IP différente.
    reponse = _connexion(client, ip="41.0.0.4")
    assert reponse.status_code == 400
    assert reponse.get_json()["action_requise"] == "verifier_robot"
    # Un autre identifiant, depuis une autre IP, n'est pas concerné.
    assert _connexion(client, email="autre@exemple.test", ip="41.0.0.5").status_code == 401
    assert reseau.appels_vers(URL) == []


def test_connexion_turnstile_apres_dix_echecs_par_ip(client):
    for i in range(auth.SEUIL_ECHECS_PAR_IP):
        assert _connexion(client, email=f"compte{i}@exemple.test").status_code == 401
    reponse = _connexion(client, email="nouveau@exemple.test")
    assert reponse.status_code == 400


def test_connexion_reussie_sans_widget(client, locataire):
    from tests.conftest import MOT_DE_PASSE
    reponse = client.post("/api/auth/login",
                          json={"email": locataire.email, "password": MOT_DE_PASSE})
    assert reponse.status_code == 200


def test_connexion_apres_echecs_avec_jeton_valide(client, locataire, siteverify):
    from tests.conftest import MOT_DE_PASSE
    siteverify(action="login")
    for _ in range(auth.SEUIL_ECHECS_PAR_IDENTIFIANT):
        _connexion(client, email=locataire.email)
    assert _connexion(client, email=locataire.email).status_code == 400
    reponse = client.post("/api/auth/login",
                          json={"email": locataire.email, "password": MOT_DE_PASSE},
                          headers=ENTETE, environ_base={"REMOTE_ADDR": "41.223.50.7"})
    assert reponse.status_code == 200


def test_connexion_reussie_remet_l_identifiant_a_zero(client, locataire, siteverify):
    from tests.conftest import MOT_DE_PASSE
    siteverify(action="login")
    for _ in range(auth.SEUIL_ECHECS_PAR_IDENTIFIANT):
        _connexion(client, email=locataire.email)
    assert client.post("/api/auth/login",
                       json={"email": locataire.email, "password": MOT_DE_PASSE},
                       headers=ENTETE).status_code == 200
    # Une faute de frappe ensuite : pas de widget exigé.
    assert _connexion(client, email=locataire.email).status_code == 401


def test_compteur_d_echecs_expire(client, monkeypatch):
    for _ in range(auth.SEUIL_ECHECS_PAR_IDENTIFIANT):
        _connexion(client)
    assert _connexion(client).status_code == 400
    # Fin de la fenêtre : le stockage a oublié les compteurs.
    limiter.storage.reset()
    assert _connexion(client).status_code == 401


def test_compteur_sans_email_en_clair(client):
    for _ in range(auth.SEUIL_ECHECS_PAR_IDENTIFIANT):
        _connexion(client)
    cles = " ".join(str(c) for c in vars(limiter.storage).get("storage", {}))
    assert "awa@exemple.test" not in cles
    assert "echecs-connexion" in cles


def test_stockage_injoignable_connexion_sans_widget(client, monkeypatch):
    def panne(*_a, **_k):
        raise ConnectionError("redis injoignable")
    monkeypatch.setattr(limiter.limiter.storage, "incr", panne)
    monkeypatch.setattr(limiter.limiter.storage, "get", panne)
    for _ in range(5):
        assert _connexion(client).status_code == 401


# ─── Contrat d'API et diagnostic ─────────────────────────────

def test_spec_documente_l_en_tete_et_les_reponses(app):
    from app.openapi import construire_spec
    chemins = construire_spec(app)["paths"]
    for chemin, action in (("/api/auth/register", "register"),
                           ("/api/auth/login", "login"),
                           ("/api/auth/send-otp", "send_otp"),
                           ("/api/auth/mot-de-passe-oublie", "mot_de_passe_oublie")):
        operation = chemins[chemin]["post"]
        assert operation["x-turnstile"] == action
        assert any(p["name"] == "X-Turnstile-Jeton" for p in operation["parameters"])
        assert "400" in operation["responses"]
    # Une route authentifiée garde son 403 général.
    assert chemins["/api/auth/send-otp"]["post"]["responses"]["403"]["$ref"].endswith("Interdit")
    assert "x-turnstile" not in chemins["/api/auth/mot-de-passe-oublie/confirmer"]["post"]


@reglage("observer")
def test_diagnostic_turnstile_sans_le_secret(client, admin, entetes):
    reponse = client.get("/api/admin/diagnostic", headers=entetes(admin))
    reseau = reponse.get_json()["reseau"]
    assert reseau["turnstile_mode"] == "observer"
    assert reseau["turnstile_secret_configure"] is True
    assert reseau["turnstile_hotes"] == ["localhost", "tcheyna.com"]
    assert SECRET not in reponse.get_data(as_text=True)


# ─── Démarrage et production ─────────────────────────────────

def test_mode_inconnu_refuse_au_demarrage(monkeypatch):
    monkeypatch.setattr(TestingConfig, "TURNSTILE_MODE", "bloque", raising=False)
    with pytest.raises(ValueError, match="TURNSTILE_MODE"):
        create_app(TestingConfig)


@pytest.fixture
def env_production(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/db")
    monkeypatch.setenv("SECRET_KEY", "s" * 48)
    monkeypatch.setenv("JWT_SECRET_KEY", "t" * 48)
    monkeypatch.delenv("OTP_HMAC_KEY", raising=False)
    monkeypatch.delenv("TACHES_NOCTURNES_JETON", raising=False)
    monkeypatch.setattr(ProductionConfig, "ORIGINE_VERROU", "off")
    monkeypatch.setattr(ProductionConfig, "ORIGINE_JETONS", "")


@pytest.mark.parametrize("mode", ["observer", "bloquer"])
def test_production_mode_actif_sans_secret_refuse(env_production, monkeypatch, mode):
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_MODE", mode)
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_SECRET", "")
    with pytest.raises(RuntimeError, match="TURNSTILE_SECRET"):
        ProductionConfig()


@pytest.mark.parametrize("cle", ["1x0000000000000000000000000000000AA",
                                 "2x0000000000000000000000000000000AA",
                                 "3x0000000000000000000000000000000AA"])
def test_production_cle_de_test_refusee(env_production, monkeypatch, cle):
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_MODE", "observer")
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_SECRET", cle)
    with pytest.raises(RuntimeError, match="test"):
        ProductionConfig()


def test_production_secret_egal_a_un_autre_refuse(env_production, monkeypatch):
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_MODE", "bloquer")
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_SECRET", "s" * 48)
    with pytest.raises(RuntimeError, match="distinct"):
        ProductionConfig()


def test_production_secret_valide_accepte(env_production, monkeypatch):
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_MODE", "bloquer")
    monkeypatch.setattr(ProductionConfig, "TURNSTILE_SECRET", SECRET)
    ProductionConfig()


def test_mode_normalise_depuis_l_environnement(monkeypatch):
    monkeypatch.setenv("TURNSTILE_MODE", " Observer ")
    monkeypatch.setenv("TURNSTILE_SECRET", f"  {SECRET} ")
    import config
    try:
        importlib.reload(config)
        assert config.Config.TURNSTILE_MODE == "observer"
        assert config.Config.TURNSTILE_SECRET == SECRET
    finally:
        monkeypatch.delenv("TURNSTILE_MODE")
        monkeypatch.delenv("TURNSTILE_SECRET")
        importlib.reload(config)
