"""
tests/test_origine_cloudflare.py — Lot B : IP client via Cloudflare et verrou
d'origine (app/origine.py).

Aucun réseau : « passée par Cloudflare » = la requête porte X-Origine-Jeton et
CF-Connecting-IP, comme les pose la Transform Rule de Cloudflare.
"""
import logging

import pytest
from flask import request

from app import create_app, limiter
from app.origine import OrigineCloudflare, lire_jetons
from app.routes import auth
from config import ProductionConfig, TestingConfig

JETON = "j" * 43
JETON_SUIVANT = "k" * 43
IP_RENDER = "10.0.0.1"


def reglage(mode, jetons):
    return pytest.mark.parametrize("reglage_origine", [(mode, jetons)], indirect=True)


@pytest.fixture(autouse=True)
def reglage_origine(request, monkeypatch):
    """`@reglage(mode, jetons)` règle le verrou de l'application créée par la
    fixture `app` du conftest (lu à sa création). Défaut : off, un jeton."""
    mode, jetons = getattr(request, "param", ("off", JETON))
    monkeypatch.setattr(TestingConfig, "ORIGINE_VERROU", mode, raising=False)
    monkeypatch.setattr(TestingConfig, "ORIGINE_JETONS", jetons, raising=False)


@pytest.fixture
def mot_de_passe_toujours_faux(monkeypatch):
    monkeypatch.setattr(auth, "check_password_hash", lambda *_: False)


def _via_cloudflare(ip, jeton=JETON):
    return {"X-Origine-Jeton": jeton, "CF-Connecting-IP": ip}


@pytest.fixture
def ip_vue(app):
    """`ip_vue(headers)` → (IP client vue par Flask, via_cloudflare, en-tête
    de jeton visible par la route), à travers toute la pile WSGI."""
    vu = {}

    @app.route("/_test_ip")
    def _test_ip():
        vu["ip"] = request.remote_addr
        vu["via"] = request.environ.get("tcheyna.via_cloudflare")
        vu["jeton"] = request.headers.get("X-Origine-Jeton")
        return "", 204

    def lire(headers=None, xff=None):
        entetes = dict(headers or {})
        if xff:
            entetes["X-Forwarded-For"] = xff
        reponse = app.test_client().get("/_test_ip", headers=entetes,
                                        environ_base={"REMOTE_ADDR": IP_RENDER})
        return reponse, vu
    return lire


# ─── IP client ───────────────────────────────────────────────

def test_off_cf_connecting_ip_forge_sans_jeton_ignore(ip_vue):
    reponse, vu = ip_vue({"CF-Connecting-IP": "6.6.6.6"}, xff="1.1.1.1")
    assert reponse.status_code == 204
    assert vu["ip"] == "1.1.1.1"  # ProxyFix, comme avant le lot B
    assert vu["via"] is False


def test_jeton_valide_ip_cloudflare(ip_vue):
    reponse, vu = ip_vue(_via_cloudflare("41.223.50.7"), xff="41.223.50.7, 172.70.1.1")
    assert reponse.status_code == 204
    assert vu["ip"] == "41.223.50.7"
    assert vu["via"] is True


def test_jeton_valide_ipv6_normalisee(ip_vue):
    _, vu = ip_vue(_via_cloudflare("2001:DB8::1"))
    assert vu["ip"] == "2001:db8::1"


@pytest.mark.parametrize("cf_ip", ["pas-une-ip", "", "1.2.3.4, 5.6.7.8"])
def test_jeton_valide_cf_ip_illisible_retombe_sur_proxyfix(ip_vue, cf_ip):
    _, vu = ip_vue(_via_cloudflare(cf_ip), xff="1.1.1.1")
    assert vu["ip"] == "1.1.1.1"
    assert vu["via"] is True


def test_jeton_faux_ignore(ip_vue):
    _, vu = ip_vue(_via_cloudflare("6.6.6.6", jeton="faux"), xff="1.1.1.1")
    assert vu["ip"] == "1.1.1.1"
    assert vu["via"] is False


def test_jeton_jamais_visible_par_la_route(ip_vue):
    _, vu = ip_vue(_via_cloudflare("41.223.50.7"))
    assert vu["jeton"] is None
    _, vu = ip_vue(_via_cloudflare("41.223.50.7", jeton="faux"))
    assert vu["jeton"] is None


@reglage("off", f"{JETON}, {JETON_SUIVANT}")
def test_rotation_deux_jetons_acceptes(ip_vue):
    for jeton in (JETON, JETON_SUIVANT):
        _, vu = ip_vue(_via_cloudflare("41.223.50.7", jeton=jeton))
        assert vu["via"] is True


@reglage("off", "")
def test_sans_jeton_configure_rien_n_est_cru(ip_vue):
    _, vu = ip_vue(_via_cloudflare("6.6.6.6", jeton=""), xff="1.1.1.1")
    assert vu["ip"] == "1.1.1.1"
    assert vu["via"] is False


def test_limites_par_ip_cloudflare(client, locataire, mot_de_passe_toujours_faux):
    limiter.reset()

    def connexion(ip):
        return client.post("/api/auth/login",
                           json={"email": locataire.email, "password": "x"},
                           headers=_via_cloudflare(ip))

    for _ in range(10):
        connexion("41.223.50.7")
    assert connexion("41.223.50.7").status_code == 429
    # Même IP Cloudflare de sortie, autre client : quota à part.
    assert connexion("41.223.50.8").status_code == 401


# ─── Modes du verrou ─────────────────────────────────────────

@reglage("bloquer", JETON)
def test_bloquer_refuse_l_acces_direct(client):
    reponse = client.get("/api/listings/")
    assert reponse.status_code == 403
    assert reponse.get_json() == {
        "error": "Accès direct refusé : passez par le domaine de l'API.", "details": []}
    assert reponse.headers["Cache-Control"] == "no-store"


@reglage("bloquer", JETON)
def test_bloquer_laisse_passer_health_et_cloudflare(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/listings/",
                      headers=_via_cloudflare("41.223.50.7")).status_code == 200
    assert client.get("/api/listings/",
                      headers=_via_cloudflare("41.223.50.7", jeton="faux")).status_code == 403


@reglage("observer", JETON)
def test_observer_sert_et_journalise_sans_secret(client, caplog):
    with caplog.at_level(logging.WARNING, logger="tcheyna.origine"):
        reponse = client.get("/api/listings/?q=1",
                             headers={"X-Origine-Jeton": "faux-jeton-envoye"})
    assert reponse.status_code == 200
    messages = [r.getMessage() for r in caplog.records if r.name == "tcheyna.origine"]
    assert messages == ["Accès hors Cloudflare (observer) : GET /api/listings/"]


@reglage("observer", JETON)
def test_observer_silencieux_via_cloudflare(client, caplog):
    with caplog.at_level(logging.WARNING, logger="tcheyna.origine"):
        client.get("/api/listings/", headers=_via_cloudflare("41.223.50.7"))
    assert not [r for r in caplog.records if r.name == "tcheyna.origine"]


def test_mode_inconnu_refuse_au_demarrage(tmp_path, monkeypatch):
    monkeypatch.setattr(TestingConfig, "ORIGINE_VERROU", "bloque", raising=False)
    with pytest.raises(ValueError, match="ORIGINE_VERROU"):
        create_app(TestingConfig)


def test_lire_jetons():
    assert lire_jetons(" a , ,b,") == ("a", "b")
    assert lire_jetons(None) == ()
    with pytest.raises(ValueError):
        OrigineCloudflare(None, (), "Bloquer")


# ─── Diagnostic ──────────────────────────────────────────────

@reglage("observer", f"{JETON},{JETON_SUIVANT}")
def test_diagnostic_origine_sans_secret(client, admin, entetes):
    reponse = client.get("/api/admin/diagnostic",
                         headers={**entetes(admin), **_via_cloudflare("41.223.50.7")})
    reseau = reponse.get_json()["reseau"]
    assert reseau["origine_verrou"] == "observer"
    assert reseau["origine_jetons_configures"] == 2
    assert reseau["via_cloudflare"] is True
    assert reseau["remote_addr"] == "41.223.50.7"
    assert "journalisés" in reseau["origine_consequence"]
    assert JETON not in reponse.get_data(as_text=True)


# ─── Production ──────────────────────────────────────────────

@pytest.fixture
def env_production(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/db")
    monkeypatch.setenv("SECRET_KEY", "s" * 48)
    monkeypatch.setenv("JWT_SECRET_KEY", "t" * 48)
    monkeypatch.delenv("OTP_HMAC_KEY", raising=False)
    monkeypatch.delenv("TACHES_NOCTURNES_JETON", raising=False)


@pytest.mark.parametrize("mode", ["observer", "bloquer"])
def test_production_verrou_actif_sans_jeton_refuse(env_production, monkeypatch, mode):
    monkeypatch.setattr(ProductionConfig, "ORIGINE_VERROU", mode)
    monkeypatch.setattr(ProductionConfig, "ORIGINE_JETONS", "")
    with pytest.raises(RuntimeError, match="ORIGINE_JETONS"):
        ProductionConfig()


def test_production_jeton_trop_court_refuse_sans_le_citer(env_production, monkeypatch):
    monkeypatch.setattr(ProductionConfig, "ORIGINE_VERROU", "bloquer")
    monkeypatch.setattr(ProductionConfig, "ORIGINE_JETONS", f"{JETON},court-secret")
    with pytest.raises(RuntimeError) as erreur:
        ProductionConfig()
    assert "court-secret" not in str(erreur.value)


def test_production_jeton_egal_a_un_autre_secret_refuse(env_production, monkeypatch):
    monkeypatch.setattr(ProductionConfig, "ORIGINE_VERROU", "bloquer")
    monkeypatch.setattr(ProductionConfig, "ORIGINE_JETONS", "s" * 48)
    with pytest.raises(RuntimeError, match="distincts"):
        ProductionConfig()


def test_production_verrou_actif_avec_jeton_accepte(env_production, monkeypatch):
    monkeypatch.setattr(ProductionConfig, "ORIGINE_VERROU", "bloquer")
    monkeypatch.setattr(ProductionConfig, "ORIGINE_JETONS", JETON)
    ProductionConfig()


def test_production_off_sans_jeton_accepte(env_production, monkeypatch):
    monkeypatch.setattr(ProductionConfig, "ORIGINE_VERROU", "off")
    monkeypatch.setattr(ProductionConfig, "ORIGINE_JETONS", "")
    ProductionConfig()


def test_production_mode_normalise(env_production, monkeypatch):
    monkeypatch.setenv("ORIGINE_VERROU", " Bloquer ")
    monkeypatch.setenv("ORIGINE_JETONS", JETON)
    import importlib

    import config
    try:
        importlib.reload(config)
        assert config.ProductionConfig().ORIGINE_VERROU == "bloquer"
    finally:
        monkeypatch.delenv("ORIGINE_VERROU")
        monkeypatch.delenv("ORIGINE_JETONS")
        importlib.reload(config)
