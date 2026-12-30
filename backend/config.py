"""
config.py — Configuration de l'API Tcheyna.

Toutes les valeurs sensibles proviennent de l'environnement (.env en local,
variables Render en production). Les valeurs par défaut sont conçues pour un
poste de développement, jamais pour la production.
"""
import logging
import os
from datetime import timedelta
from urllib.parse import urlparse, urlsplit

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    # ─── Application ────────────────────────────────────────
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-a-changer-en-production")
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    # ─── Base de données ────────────────────────────────────
    # En local, SQLite suffit ; en production, PostgreSQL (Supabase).
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(BASE_DIR, 'tcheyna.sqlite')}",
    )
    # Render et Heroku fournissent des URLs `postgres://`, que SQLAlchemy 2 refuse.
    if SQLALCHEMY_DATABASE_URI.startswith("postgres://"):
        SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace(
            "postgres://", "postgresql://", 1
        )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        # Une connexion inactive est testée avant réemploi : les hébergeurs
        # mutualisés coupent les connexions dormantes sans prévenir.
        "pool_pre_ping": True,
        "pool_recycle": 280,
        # Le pool est volontairement petit : l'offre gratuite de Supabase
        # plafonne le nombre de connexions simultanées, et chaque worker
        # gunicorn possède son propre pool.
        "pool_size": 5,
        "max_overflow": 5,
    }

    # ─── JWT ────────────────────────────────────────────────
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret-a-changer")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=2)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    # ─── Limitation de débit (flask-limiter) ────────────────
    # Stockage déclaré explicitement : sans valeur, flask-limiter retombe sur
    # la mémoire en émettant un avertissement (qui ferait échouer les tests,
    # `filterwarnings = error`).
    #   • Production (lot A) : Redis Upstash, `rediss://default:<jeton>@<hôte>
    #     .upstash.io:6379` (TLS). Les 2 workers gunicorn partagent alors les
    #     compteurs, qui survivent aux redémarrages de Render.
    #   • `memory://` (défaut, dépannage) : chaque worker tient ses propres
    #     compteurs, remis à zéro à chaque redémarrage ; le plafond réel de
    #     login et register va de 1× à 2× le quota affiché.
    # Le quota d'envoi de SMS, qui coûte de l'argent, est compté en base et ne
    # dépend pas de ce stockage.
    # Espaces autour retirés : un copier-coller depuis un tableau de bord en
    # ajoute souvent. Le reste est contrôlé par `verifier_stockage_limites`.
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://").strip()
    # Redis injoignable (panne d'Upstash, réseau) : les mêmes limites sont
    # comptées en mémoire, comme avec `memory://`, au lieu de répondre 500 à
    # chaque requête limitée. flask-limiter revient à Redis dès qu'il répond.
    RATELIMIT_IN_MEMORY_FALLBACK_ENABLED = True
    # Clés rangées sous « tcheyna » dans la base Redis.
    RATELIMIT_KEY_PREFIX = "tcheyna"
    # Retry-After et X-RateLimit-* sur les routes limitées.
    RATELIMIT_HEADERS_ENABLED = True
    # Fenêtre glissante : une fenêtre fixe laisserait passer 2× le quota à
    # cheval sur deux périodes (10 essais à 14 min 59, 10 à 15 min 01).
    RATELIMIT_STRATEGY = "moving-window"

    # Nombre de proxys de confiance devant l'API, qui ajoutent chacun une
    # entrée à X-Forwarded-For. L'IP du client sert de clé aux limites de
    # débit : trop petit, tout le monde partage l'IP du proxy (inscriptions
    # bloquées pour tout le pays) ; trop grand, un client choisit sa clé en
    # ajoutant une fausse IP en tête de l'en-tête (force brute illimitée).
    # 1 = le répartiteur de Render ; à confirmer par la section « reseau »
    # de GET /api/admin/diagnostic.
    TRUSTED_PROXY_HOPS = int(os.getenv("TRUSTED_PROXY_HOPS", "1"))

    # ─── Verrou d'origine Cloudflare (lot B, RUNBOOK §15) ───
    # Jetons que la Transform Rule de Cloudflare pose dans X-Origine-Jeton
    # (plusieurs, séparés par des virgules, pendant une rotation). Une requête
    # qui en porte un est passée par Cloudflare : son CF-Connecting-IP devient
    # l'IP client. ORIGINE_VERROU dit quoi faire des autres (accès directs à
    # onrender.com) : off (servies), observer (servies et journalisées),
    # bloquer (403, sauf /health).
    ORIGINE_JETONS = os.getenv("ORIGINE_JETONS", "")
    ORIGINE_VERROU = os.getenv("ORIGINE_VERROU", "off").strip().lower()

    # ─── Turnstile, preuve « humain » (lot C, RUNBOOK §17) ───
    # Secret du widget Cloudflare (vide : aucune vérification). Le mode dit
    # quoi faire d'un jeton absent ou refusé : off, observer (servi et
    # journalisé), bloquer (400/403 `verifier_robot`). Les hôtes sont ceux où
    # le widget peut s'afficher ; localhost = l'APK (Capacitor sert ses
    # écrans depuis https://localhost).
    TURNSTILE_SECRET = os.getenv("TURNSTILE_SECRET", "").strip()
    TURNSTILE_MODE = os.getenv("TURNSTILE_MODE", "off").strip().lower()
    TURNSTILE_HOTES = os.getenv("TURNSTILE_HOTES",
                                "tcheyna.com,tcheyna.onrender.com,localhost")

    # ─── Codes OTP ──────────────────────────────────────────
    # Clé du HMAC qui protège les codes OTP en base. Vide : dérivée de
    # SECRET_KEY. Une clé dédiée permet de changer l'une sans l'autre ; la
    # changer invalide seulement les codes en cours (10 minutes de validité).
    OTP_HMAC_KEY = os.getenv("OTP_HMAC_KEY", "")

    # ─── CORS ───────────────────────────────────────────────
    CORS_ORIGINS = [
        origine.strip()
        for origine in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origine.strip()
    ]

    # ─── Fichiers téléversés (CNI, justificatifs, documents) ─
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads"))
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 Mo
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "pdf"}

    # ─── Supabase Storage (photos et pièces justificatives) ─
    # Sans ces valeurs, les fichiers sont écrits sur le disque local — ce qui
    # convient au développement, mais pas à Render : son offre gratuite n'a
    # pas de disque persistant et efface les fichiers à chaque redémarrage.
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
    SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
    # Deux compartiments, et non un seul : un compartiment public rendrait
    # lisibles par leur URL les CNI et les titres de propriété qu'il
    # contiendrait, quel que soit le dossier.
    SUPABASE_BUCKET_PUBLIC = os.getenv("SUPABASE_BUCKET_PUBLIC", "tcheyna-photos")
    SUPABASE_BUCKET_PRIVE = os.getenv("SUPABASE_BUCKET_PRIVE", "tcheyna-documents")

    # ─── Conservation des pièces (décision D5) ──────────────
    # Nombre de jours au-delà duquel une pièce d'identité ou de revenus
    # restée SANS décision est supprimée par `flask donnees purger-pieces`.
    # D5 (15/10/2026) : 12 mois, comme l'annonce la politique de confidentialité ;
    # une pièce examinée est, elle, supprimée dès la décision.
    # Lue telle quelle : une valeur invalide ne doit pas empêcher l'application
    # de démarrer, c'est la purge qui la refuse (`purger_pieces_sans_decision`).
    DUREE_CONSERVATION_PIECES_JOURS = os.getenv("DUREE_CONSERVATION_PIECES_JOURS", "365").strip() or None

    # ─── Tâches nocturnes (lot 1.25, D13 révisée) ───────────
    # Jeton attendu dans l'en-tête X-Taches-Jeton par
    # POST /api/interne/taches-nocturnes, que cron-job.org appelle chaque
    # nuit. Vide : la route répond 404, la fonction est désactivée.
    TACHES_NOCTURNES_JETON = os.getenv("TACHES_NOCTURNES_JETON", "")

    # ─── SMS (codes OTP), lot 1.27 : services/sms.py ────────
    # Essayés dans l'ordre : Nimba SMS (Guinée, tous opérateurs), Orange SMS
    # API Guinée (secours), Africa's Talking (autres pays : il ne couvre pas
    # la Guinée). Un fournisseur sans ses variables est ignoré.
    # Vrai en production : sans SMS parti, /send-otp répond 503 au lieu de
    # « code envoyé ».
    SMS_OBLIGATOIRE = False
    NIMBA_SERVICE_ID = os.getenv("NIMBA_SERVICE_ID", "")
    NIMBA_SECRET_TOKEN = os.getenv("NIMBA_SECRET_TOKEN", "")
    NIMBA_SENDER_NAME = os.getenv("NIMBA_SENDER_NAME", "")
    NIMBA_BASE_URL = os.getenv("NIMBA_BASE_URL", "https://api.nimbasms.com/v1")
    ORANGE_SMS_AUTH_HEADER = os.getenv("ORANGE_SMS_AUTH_HEADER", "")
    ORANGE_SMS_SENDER_NAME = os.getenv("ORANGE_SMS_SENDER_NAME", "")
    ORANGE_SMS_SENDER_ADDRESS = os.getenv("ORANGE_SMS_SENDER_ADDRESS", "tel:+2240000")

    # ─── Africa's Talking (OTP SMS hors Guinée) ─────────────
    AT_API_KEY = os.getenv("AT_API_KEY", "")
    AT_USERNAME = os.getenv("AT_USERNAME", "sandbox")
    AT_SENDER_ID = os.getenv("AT_SENDER_ID", "TCHEYNA")

    # ─── CinetPay (Mobile Money) ────────────────────────────
    CINETPAY_API_KEY = os.getenv("CINETPAY_API_KEY", "")
    CINETPAY_SITE_ID = os.getenv("CINETPAY_SITE_ID", "")
    CINETPAY_NOTIFY_URL = os.getenv("CINETPAY_NOTIFY_URL", "")
    CINETPAY_RETURN_URL = os.getenv("CINETPAY_RETURN_URL", "")


class DevelopmentConfig(Config):
    DEBUG = True


LONGUEUR_MIN_SECRET = 32

# Valeurs de repli de Config, ou d'exemple de .env.example. Le dépôt est
# public : une clé connue de tous permet de signer soi-même un JWT
# administrateur, ou de recalculer le HMAC des codes OTP.
# Clés secrètes de test publiées par Cloudflare pour Turnstile.
SECRETS_TEST_TURNSTILE = frozenset({
    "1x0000000000000000000000000000000AA",
    "2x0000000000000000000000000000000AA",
    "3x0000000000000000000000000000000AA",
})

SECRETS_CONNUS = frozenset({
    "dev-secret-a-changer-en-production",
    "dev-jwt-secret-a-changer",
    "changez-moi-en-production",
    "changez-moi-aussi-en-production",
})


# Délais du client Redis des limites de débit (passés à redis.Redis.from_url).
# Une limite est vérifiée à chaque connexion : un Redis lent doit coûter au
# pire une seconde, puis céder la place au repli en mémoire, au lieu de
# bloquer un worker gunicorn.
OPTIONS_REDIS_LIMITES = {
    "socket_connect_timeout": 1,
    "socket_timeout": 1,
    "health_check_interval": 30,
}


HOTES_LOCAUX = frozenset({"localhost", "127.0.0.1", "::1"})


def options_stockage_limites(uri: str) -> dict:
    """Options du stockage des limites : les délais Redis pour une URI
    `redis://` ou `rediss://`, rien pour `memory://` (qui refuserait des
    options inconnues)."""
    return dict(OPTIONS_REDIS_LIMITES) if uri.startswith(("redis://", "rediss://")) else {}


SCHEMAS_STOCKAGE_LIMITES = ("memory://", "redis://", "rediss://")
# Seuls caractères admis dans une URI Redis : ceux d'une URL Upstash
# (`rediss://default:<jeton>@<nom>.upstash.io:6379`), plus `%` pour un mot de
# passe encodé. Tout le reste (guillemets, espaces, sauts de ligne, `#`, `?`,
# crochets, caractères non ASCII) vient d'un copier-coller raté, et ferait
# citer la valeur par l'analyse d'URL ou par redis-py.
CARACTERES_URI_REDIS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~%:@/"
)


def _cause_stockage_illisible(uri: str):
    """Ce qui cloche dans `uri`, ou None si flask-limiter saura la lire.
    Ne renvoie jamais un fragment de la valeur."""
    if not uri.startswith(SCHEMAS_STOCKAGE_LIMITES):
        if "redis://" in uri or "rediss://" in uri:
            return ("elle contient une adresse Redis, mais pas au début : retirez "
                    "ce qui l'entoure (préfixe REDIS_URL=, guillemets, espaces)")
        return "elle ne commence ni par memory://, ni par redis://, ni par rediss://"
    if uri.startswith("memory://"):
        return None if uri == "memory://" else "memory:// ne prend rien après le schéma"
    if not set(uri) <= CARACTERES_URI_REDIS:
        return ("elle contient un caractère qu'une URL Upstash n'a pas (guillemet, "
                "espace, saut de ligne, « # », « ? », crochet, accent…) : collez "
                "l'URL seule, sans rien autour")
    lisible = True
    try:
        # Toutes ces lectures peuvent lever ValueError avec la valeur dans le
        # message : on ne garde que l'échec, et on lève hors de ce bloc pour
        # ne chaîner aucune exception.
        morceaux = urlsplit(uri)
        hote = morceaux.hostname
        port = morceaux.port
    except ValueError:
        lisible = False
    if not lisible or not hote or port == 0:
        return "l'hôte ou le port est illisible (URL tronquée ou mal copiée ?)"
    if hote not in HOTES_LOCAUX and "@" not in morceaux.netloc:
        return "il manque « utilisateur:mot de passe@ » devant l'hôte (URL tronquée ?)"
    if morceaux.path not in ("", "/") and not morceaux.path[1:].isdigit():
        return "la partie après l'hôte n'est pas un numéro de base (URL mal copiée ?)"
    return None


def verifier_stockage_limites(uri: str) -> None:
    """Refuse une RATELIMIT_STORAGE_URI que flask-limiter ne saurait pas lire.

    Sans ce contrôle, flask-limiter échoue au démarrage avec
    `unknown storage scheme : <valeur>` ou `Port could not be cast…`, et
    recopie ainsi tout ou partie de la valeur, mot de passe Redis compris,
    dans les journaux (incident du 30/12/2026 : `REDIS_URL="rediss://…"`
    collé depuis l'onglet .env d'Upstash).

    Le message ne cite aucun caractère de la valeur, pas même son début : il
    dit seulement ce qui cloche."""
    cause = _cause_stockage_illisible(uri)
    if cause is None:
        return
    raise RuntimeError(
        f"RATELIMIT_STORAGE_URI est illisible : {cause}. Collez l'URL seule, "
        "telle que l'onglet URL d'Upstash la donne (RUNBOOK §14)."
    )


def _secret_valide(valeur: str) -> bool:
    return len(valeur) >= LONGUEUR_MIN_SECRET and valeur not in SECRETS_CONNUS


class ProductionConfig(Config):
    DEBUG = False
    # Sans SMS parti, l'API le dit (503) au lieu d'annoncer « code envoyé ».
    SMS_OBLIGATOIRE = True

    def __init__(self):
        # Sans DATABASE_URL, la classe de base retombe sur SQLite. En
        # production, cela écrirait sur un disque éphémère : les comptes et
        # les paiements disparaîtraient au premier redémarrage, sans erreur
        # visible. Mieux vaut refuser de démarrer.
        if not os.getenv("DATABASE_URL"):
            raise RuntimeError(
                "DATABASE_URL est absent. En production, la base PostgreSQL "
                "est obligatoire : le repli SQLite perdrait les données à "
                "chaque redémarrage."
            )

        # Même logique pour les secrets : la classe de base retombe sur des
        # valeurs publiques. Les valeurs sont relues ici et posées sur
        # l'instance, pour que la clé contrôlée soit celle qu'emploie Flask
        # (`from_object` lit les attributs de l'instance). Le message ne cite
        # jamais la valeur reçue.
        for cle in ("SECRET_KEY", "JWT_SECRET_KEY"):
            valeur = os.getenv(cle, "")
            if not _secret_valide(valeur):
                raise RuntimeError(
                    f"{cle} est absent, trop court (moins de "
                    f"{LONGUEUR_MIN_SECRET} caractères) ou égal à une valeur "
                    "d'exemple publique. Générez-en un avec : "
                    'python -c "import secrets; print(secrets.token_urlsafe(48))"'
                )
            setattr(self, cle, valeur)

        # OTP_HMAC_KEY reste facultatif (dérivé de SECRET_KEY s'il est vide),
        # mais une clé fournie doit être aussi forte que les autres.
        otp = os.getenv("OTP_HMAC_KEY", "")
        if otp and not _secret_valide(otp):
            raise RuntimeError(
                f"OTP_HMAC_KEY est trop court (moins de {LONGUEUR_MIN_SECRET} "
                "caractères) ou égal à une valeur d'exemple publique. "
                "Laissez-le vide pour le dériver de SECRET_KEY."
            )
        self.OTP_HMAC_KEY = otp

        # Jeton des tâches nocturnes : facultatif (absent, la route est
        # désactivée) ; fourni, aussi fort que les autres secrets.
        jeton = os.getenv("TACHES_NOCTURNES_JETON", "")
        if jeton and not _secret_valide(jeton):
            raise RuntimeError(
                f"TACHES_NOCTURNES_JETON est trop court (moins de {LONGUEUR_MIN_SECRET} "
                "caractères) ou égal à une valeur d'exemple publique. Générez-en un avec : "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        # Le jeton sort de Render (il est saisi chez cron-job.org) : identique
        # à une autre clé, il en livrerait une copie (JWT_SECRET_KEY permet de
        # signer un jeton administrateur).
        if jeton and jeton in {self.SECRET_KEY, self.JWT_SECRET_KEY, self.OTP_HMAC_KEY}:
            raise RuntimeError(
                "TACHES_NOCTURNES_JETON doit être distinct de SECRET_KEY, "
                "JWT_SECRET_KEY et OTP_HMAC_KEY : générez-en un à part."
            )
        self.TACHES_NOCTURNES_JETON = jeton

        # Verrou d'origine (lot B) : actif, il lui faut des jetons forts et
        # distincts des autres secrets (ils sont saisis chez Cloudflare).
        jetons_origine = [j.strip() for j in self.ORIGINE_JETONS.split(",") if j.strip()]
        if self.ORIGINE_VERROU != "off" and not jetons_origine:
            raise RuntimeError(
                f"ORIGINE_VERROU={self.ORIGINE_VERROU} exige ORIGINE_JETONS "
                "(RUNBOOK §15), sinon toutes les requêtes seraient refusées "
                "ou journalisées."
            )
        if any(not _secret_valide(j) for j in jetons_origine):
            raise RuntimeError(
                f"Un jeton d'ORIGINE_JETONS est trop court (moins de {LONGUEUR_MIN_SECRET} "
                "caractères) ou égal à une valeur d'exemple publique. Générez-en un avec : "
                'python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )
        autres = {self.SECRET_KEY, self.JWT_SECRET_KEY, self.OTP_HMAC_KEY, jeton} - {""}
        if autres.intersection(jetons_origine):
            raise RuntimeError(
                "Les jetons d'ORIGINE_JETONS doivent être distincts des autres "
                "secrets : générez-en un à part."
            )

        # Turnstile (lot C) : un mode actif sans secret ne vérifierait rien ;
        # une clé de test publique laisserait passer tous les robots.
        turnstile = self.TURNSTILE_SECRET
        if self.TURNSTILE_MODE != "off" and not turnstile:
            raise RuntimeError(
                f"TURNSTILE_MODE={self.TURNSTILE_MODE} exige TURNSTILE_SECRET "
                "(RUNBOOK §17)."
            )
        if turnstile in SECRETS_TEST_TURNSTILE:
            raise RuntimeError(
                "TURNSTILE_SECRET est une clé de test publique de Cloudflare : "
                "utilisez la clé secrète du widget (RUNBOOK §17)."
            )
        if turnstile and turnstile in autres.union(jetons_origine):
            raise RuntimeError(
                "TURNSTILE_SECRET doit être distinct des autres secrets."
            )

        # Limites de débit (lot A) : `memory://` reste accepté (dépannage
        # documenté, RUNBOOK §14), mais la production doit compter dans Redis.
        uri = self.RATELIMIT_STORAGE_URI
        verifier_stockage_limites(uri)
        journal = logging.getLogger("tcheyna.config")
        if not uri.startswith(("redis://", "rediss://")):
            journal.warning(
                "RATELIMIT_STORAGE_URI n'est pas un Redis : chaque worker compte "
                "ses propres limites de débit, remises à zéro à chaque "
                "redémarrage (RUNBOOK §14)."
            )
        elif uri.startswith("redis://") and urlparse(uri).hostname not in HOTES_LOCAUX:
            # Sans TLS, le mot de passe Redis circulerait en clair sur Internet.
            # Le message ne cite jamais l'URI (elle porte le mot de passe).
            journal.warning(
                "RATELIMIT_STORAGE_URI vise un Redis distant sans TLS : utilisez "
                "le schéma rediss:// (RUNBOOK §14)."
            )


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    # Une base SQLite en mémoire n'a qu'une connexion, partagée : les options
    # de pool pensées pour PostgreSQL y sont refusées dès le démarrage.
    SQLALCHEMY_ENGINE_OPTIONS = {}


CONFIGS = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config():
    """Sélectionne la configuration via FLASK_ENV (défaut : production).

    Retourne une instance et non la classe : ProductionConfig valide sa
    configuration dans son __init__. `Flask.config.from_object` accepte
    indifféremment une classe ou une instance.
    """
    return CONFIGS.get(os.getenv("FLASK_ENV", "production"), ProductionConfig)()
