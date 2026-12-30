"""
tests/test_limites_redis.py — Lot A : compteurs des limites de débit dans
Redis (Upstash en production), avec repli en mémoire.

Aucun vrai Redis : « injoignable » est un port local fermé (127.0.0.1:1),
qui refuse la connexion sans sortir du conteneur.
"""
import importlib
import logging

import pytest

from app import create_app, db, limiter
from app.routes import auth
from config import (
    OPTIONS_REDIS_LIMITES,
    ProductionConfig,
    TestingConfig,
    options_stockage_limites,
    verifier_stockage_limites,
)

REDIS_INJOIGNABLE = "redis://127.0.0.1:1/0"


def _connexion(client, email):
    return client.post("/api/auth/login", json={"email": email, "password": "mauvais"})


# ─── Configuration ───────────────────────────────────────────

def test_options_redis_seulement_pour_une_uri_redis():
    assert options_stockage_limites("memory://") == {}
    assert options_stockage_limites("redis://localhost:6379") == OPTIONS_REDIS_LIMITES
    assert options_stockage_limites(
        "rediss://default:jeton@exemple.upstash.io:6379") == OPTIONS_REDIS_LIMITES
    # Délais courts : un Redis lent ne bloque pas un worker.
    assert OPTIONS_REDIS_LIMITES["socket_connect_timeout"] <= 1
    assert OPTIONS_REDIS_LIMITES["socket_timeout"] <= 1
    # Copie : modifier le résultat ne touche pas la constante.
    options_stockage_limites("redis://x")["socket_timeout"] = 99
    assert OPTIONS_REDIS_LIMITES["socket_timeout"] == 1


def test_application_memoire_sans_options_redis(app):
    assert app.config["RATELIMIT_STORAGE_URI"] == "memory://"
    assert app.config["RATELIMIT_STORAGE_OPTIONS"] == {}
    assert app.config["RATELIMIT_IN_MEMORY_FALLBACK_ENABLED"] is True
    assert app.config["RATELIMIT_KEY_PREFIX"] == "tcheyna"


# ─── Repli en mémoire quand Redis ne répond pas ──────────────

@pytest.fixture
def app_redis_injoignable(tmp_path, monkeypatch):
    class RedisInjoignable(TestingConfig):
        RATELIMIT_STORAGE_URI = REDIS_INJOIGNABLE
        UPLOAD_FOLDER = str(tmp_path)
        SECRET_KEY = "secret-de-test"
        JWT_SECRET_KEY = "jwt-secret-de-test-assez-long-pour-hs256"

    # La limite se juge au nombre d'essais : inutile de payer scrypt.
    monkeypatch.setattr(auth, "check_password_hash", lambda *_: False)
    application = create_app(RedisInjoignable)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
    # L'état « stockage en panne » vit sur le limiteur global : il ne doit pas
    # suivre le test suivant.
    limiter._storage_dead = False


def test_redis_injoignable_options_et_stockage(app_redis_injoignable):
    assert app_redis_injoignable.config["RATELIMIT_STORAGE_OPTIONS"] == OPTIONS_REDIS_LIMITES
    assert limiter.storage.check() is False


def test_redis_injoignable_la_connexion_repond_et_reste_limitee(app_redis_injoignable, caplog):
    client = app_redis_injoignable.test_client()
    quota = int(auth.LIMITE_CONNEXION.split()[0])

    reponses = [_connexion(client, "personne@exemple.test") for _ in range(quota)]

    # Pas de 500 : le repli en mémoire prend le relais…
    assert [r.status_code for r in reponses] == [401] * quota
    assert "X-RateLimit-Remaining" in reponses[0].headers
    # … et la limite reste appliquée.
    bloquee = _connexion(client, "personne@exemple.test")
    assert bloquee.status_code == 429
    assert bloquee.get_json()["error"].startswith("Trop de tentatives.")
    # Les journaux de la panne ne citent pas l'URI (elle porterait le mot de passe).
    assert "127.0.0.1:1" not in caplog.text


# ─── Diagnostic ──────────────────────────────────────────────

def test_diagnostic_stockage_memoire_joignable(client, admin, entetes):
    reseau = client.get("/api/admin/diagnostic", headers=entetes(admin)).get_json()["reseau"]

    assert reseau["limites_stockage"] == "memory"
    assert reseau["limites_joignable"] is True
    # Mode dépannage : le diagnostic le rappelle.
    assert "propres à chaque worker" in reseau["limites_consequence"]


def test_diagnostic_redis_joignable_sans_consequence(client, admin, entetes, app, monkeypatch):
    monkeypatch.setitem(app.config, "RATELIMIT_STORAGE_URI",
                        "rediss://default:jeton@exemple.upstash.io:6379")
    monkeypatch.setattr(limiter.storage, "check", lambda: True)

    reseau = client.get("/api/admin/diagnostic", headers=entetes(admin)).get_json()["reseau"]

    assert reseau["limites_stockage"] == "rediss"
    assert reseau["limites_joignable"] is True
    assert reseau["limites_consequence"] is None


def test_diagnostic_stockage_injoignable_sans_fuite_d_uri(client, admin, entetes, app,
                                                         monkeypatch):
    uri = "rediss://default:jeton-secret-upstash@exemple.upstash.io:6379"
    monkeypatch.setitem(app.config, "RATELIMIT_STORAGE_URI", uri)

    def panne():
        raise ConnectionError("Upstash injoignable")

    monkeypatch.setattr(limiter.storage, "check", panne)

    reponse = client.get("/api/admin/diagnostic", headers=entetes(admin))

    reseau = reponse.get_json()["reseau"]
    assert reseau["limites_stockage"] == "rediss"
    assert reseau["limites_joignable"] is False
    assert "injoignable" in reseau["limites_consequence"]
    corps = reponse.get_data(as_text=True)
    assert "jeton-secret-upstash" not in corps
    assert "upstash.io" not in corps


# ─── Production ──────────────────────────────────────────────

@pytest.fixture
def env_production(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/db")
    monkeypatch.setenv("SECRET_KEY", "s" * 48)
    monkeypatch.setenv("JWT_SECRET_KEY", "j" * 48)
    monkeypatch.delenv("OTP_HMAC_KEY", raising=False)
    monkeypatch.delenv("TACHES_NOCTURNES_JETON", raising=False)


def test_production_en_memoire_avertit(env_production, monkeypatch, caplog):
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI", "memory://")

    with caplog.at_level(logging.WARNING, logger="tcheyna.config"):
        ProductionConfig()

    assert any("RATELIMIT_STORAGE_URI" in r.getMessage() for r in caplog.records)


def test_production_avec_redis_sans_avertissement(env_production, monkeypatch, caplog):
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI",
                        "rediss://default:jeton@exemple.upstash.io:6379")

    with caplog.at_level(logging.WARNING, logger="tcheyna.config"):
        ProductionConfig()

    assert not [r for r in caplog.records if r.name == "tcheyna.config"]


def test_production_redis_distant_sans_tls_avertit(env_production, monkeypatch, caplog):
    uri = "redis://default:mot-de-passe-secret@exemple.upstash.io:6379"
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI", uri)

    with caplog.at_level(logging.WARNING, logger="tcheyna.config"):
        ProductionConfig()

    messages = [r.getMessage() for r in caplog.records if r.name == "tcheyna.config"]
    assert any("sans TLS" in m for m in messages)
    assert "mot-de-passe-secret" not in caplog.text


def test_production_redis_local_sans_tls_accepte(env_production, monkeypatch, caplog):
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI", "redis://localhost:6379/0")

    with caplog.at_level(logging.WARNING, logger="tcheyna.config"):
        ProductionConfig()

    assert not [r for r in caplog.records if r.name == "tcheyna.config"]


# ─── Pas d'e-mail ni de numéro en clair dans les clés ────────

def _cles_stockees():
    """Toutes les clés que le stockage mémoire des limites a écrites."""
    stockage = limiter.storage
    return set(stockage.storage) | set(stockage.events) | set(stockage.expirations)


def test_cles_de_limite_sans_email_ni_numero_en_clair(client):
    limiter.reset()
    client.post("/api/auth/login", json={"email": "Awa.Camara@Exemple.gn", "password": "x"})
    client.post("/api/auth/login", json={"email": "622529252", "password": "x"})
    client.post("/api/auth/mot-de-passe-oublie", json={"phone": "+224 622 52 92 52"})
    cles = _cles_stockees()
    assert any("email:" in cle for cle in cles)
    assert any("telephone:" in cle for cle in cles)
    texte = " ".join(cles).lower()
    for fragment in ("awa.camara", "exemple.gn", "622529252", "52 92 52"):
        assert fragment not in texte, [cle for cle in cles if fragment in cle.lower()]


def test_empreinte_stable_normalisee_et_distincte(app):
    with app.test_request_context():
        a = auth._empreinte_limite("awa@exemple.gn")
        assert a == auth._empreinte_limite("awa@exemple.gn")
        assert a != auth._empreinte_limite("binta@exemple.gn")
        assert len(a) == 32 and "awa" not in a
        assert auth._empreinte_limite("") == ""
        assert auth._empreinte_limite(None) == ""


def test_empreinte_depend_de_la_cle_secrete(app, monkeypatch):
    with app.test_request_context():
        avant = auth._empreinte_limite("+224622529252")
        monkeypatch.setitem(app.config, "SECRET_KEY", "une-autre-cle")
        assert auth._empreinte_limite("+224622529252") != avant


# ─── URI illisible : refusée sans jamais être recopiée ───────
# Incident du 30/12/2026 : `REDIS_URL="rediss://…"` collé depuis l'onglet .env
# d'Upstash. flask-limiter a refusé le schéma en recopiant la valeur entière,
# mot de passe compris, dans les journaux de Render.

MOT_DE_PASSE = "mdp-upstash-a-ne-jamais-journaliser"
HOTE = "hote-prive-42.upstash.io"
URIS_ILLISIBLES = [
    f'REDIS_URL="rediss://default:{MOT_DE_PASSE}@{HOTE}:6379"',
    f'"rediss://default:{MOT_DE_PASSE}@{HOTE}:6379"',
    f"default:{MOT_DE_PASSE}@{HOTE}:6379",
    f"rediss:/default:{MOT_DE_PASSE}@{HOTE}:6379",
    MOT_DE_PASSE,
    # Bon préfixe, suite mal formée : flask-limiter citerait un fragment
    # (`Port could not be cast to integer value as '…'`).
    f"rediss://default:{MOT_DE_PASSE}",
    f"rediss://default:{MOT_DE_PASSE}#abc@{HOTE}:6379",
    f"rediss://default:{MOT_DE_PASSE}/abc@{HOTE}:6379",
    f'rediss://default:{MOT_DE_PASSE}@{HOTE}:6379"',
    f'rediss://default:x@{HOTE}:6379\nUPSTASH_TOKEN="{MOT_DE_PASSE}"',
    f"rediss://default:x@{HOTE}:6379 {MOT_DE_PASSE}",
    f"memory://{MOT_DE_PASSE}",
    # Chemins où l'analyse d'URL ou redis-py citeraient la valeur.
    f"rediss://default:{MOT_DE_PASSE}\uff20{HOTE}:6379",
    f"rediss://default:x@[{MOT_DE_PASSE}]:6379",
    f"rediss://default:x@{HOTE}:6379?db={MOT_DE_PASSE}",
    f"rediss://default:12{MOT_DE_PASSE}?x@{HOTE}:6379",
    f"rediss://{MOT_DE_PASSE}",
]


@pytest.mark.parametrize("uri", ["memory://", "redis://localhost:6379/0",
                                 "redis://localhost", "redis://127.0.0.1:6379/",
                                 f"rediss://default:{MOT_DE_PASSE}@{HOTE}:6379"])
def test_uri_lisible_acceptee(uri):
    verifier_stockage_limites(uri)


@pytest.mark.parametrize("uri", URIS_ILLISIBLES)
def test_uri_illisible_refusee_sans_etre_citee(uri):
    with pytest.raises(RuntimeError, match="RATELIMIT_STORAGE_URI") as erreur:
        verifier_stockage_limites(uri)
    message = str(erreur.value)
    assert MOT_DE_PASSE not in message
    assert HOTE not in message
    assert "default" not in message
    assert erreur.value.__cause__ is None and erreur.value.__context__ is None


def test_uri_avec_prefixe_explique_la_cause():
    with pytest.raises(RuntimeError, match="pas au début"):
        verifier_stockage_limites(URIS_ILLISIBLES[0])


@pytest.mark.parametrize("uri", URIS_ILLISIBLES)
def test_create_app_refuse_l_uri_avant_flask_limiter(tmp_path, uri):
    class UriIllisible(TestingConfig):
        RATELIMIT_STORAGE_URI = uri
        UPLOAD_FOLDER = str(tmp_path)

    with pytest.raises(RuntimeError) as erreur:
        create_app(UriIllisible)
    # Notre erreur, pas celle de flask-limiter (ConfigurationError), qui
    # citerait la valeur.
    assert type(erreur.value) is RuntimeError
    assert MOT_DE_PASSE not in str(erreur.value)
    assert erreur.value.__cause__ is None and erreur.value.__context__ is None


@pytest.mark.parametrize("uri", URIS_ILLISIBLES)
def test_production_refuse_l_uri_sans_la_journaliser(env_production, monkeypatch,
                                                      caplog, uri):
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI", uri)

    with caplog.at_level(logging.DEBUG), pytest.raises(RuntimeError) as erreur:
        ProductionConfig()

    assert MOT_DE_PASSE not in str(erreur.value)
    assert MOT_DE_PASSE not in caplog.text


def test_uri_debarrassee_des_espaces_de_l_environnement(monkeypatch):
    uri = f"rediss://default:{MOT_DE_PASSE}@{HOTE}:6379"
    monkeypatch.setenv("RATELIMIT_STORAGE_URI", f"  {uri}\n")
    import config
    try:
        importlib.reload(config)
        assert uri == config.Config.RATELIMIT_STORAGE_URI
    finally:
        monkeypatch.delenv("RATELIMIT_STORAGE_URI")
        importlib.reload(config)
