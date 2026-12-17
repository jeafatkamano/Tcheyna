"""
app/origine.py — Verrou d'origine et IP client derrière Cloudflare (lot B).

Cloudflare ajoute à chaque requête, par une Transform Rule « Set » (qui écrase
toute valeur envoyée par le client), l'en-tête `X-Origine-Jeton` porteur d'un
secret partagé avec l'API. Une requête qui le porte est donc passée par
Cloudflare, et son `CF-Connecting-IP`, posé par Cloudflare, est fiable : il
devient l'IP client (clé des limites de débit). Sans jeton valide, la requête
a atteint Render en direct (tcheyna-api.onrender.com) : selon ORIGINE_VERROU,
elle est servie comme avant (`off`), servie et journalisée (`observer`) ou
refusée (`bloquer`).

Pourquoi un jeton plutôt que les plages d'IP de Cloudflare : derrière Render,
REMOTE_ADDR est l'IP du répartiteur de Render, jamais celle de Cloudflare, et
la liste des plages change. Le jeton se vérifie en une comparaison.

Middleware WSGI monté sous ProxyFix (voir create_app) : ProxyFix calcule
d'abord l'IP des accès directs, ce middleware la remplace pour les requêtes
passées par Cloudflare, avant Flask-Limiter et toute journalisation.
"""
import hmac
import ipaddress
import json
import logging

MODES_VERROU = ("off", "observer", "bloquer")
EN_TETE_JETON = "HTTP_X_ORIGINE_JETON"
EN_TETE_IP_CLOUDFLARE = "HTTP_CF_CONNECTING_IP"
CLE_VIA_CLOUDFLARE = "tcheyna.via_cloudflare"
# Le contrôle de santé de Render appelle l'API en direct, sans Cloudflare.
CHEMINS_LIBRES = frozenset({"/health"})
MESSAGE_REFUS = "Accès direct refusé : passez par le domaine de l'API."

journal = logging.getLogger("tcheyna.origine")


def lire_jetons(brut):
    """Jetons séparés par des virgules (plusieurs pendant une rotation)."""
    return tuple(j.strip() for j in (brut or "").split(",") if j.strip())


def _ip_valide(valeur):
    try:
        return str(ipaddress.ip_address(valeur.strip()))
    except (AttributeError, ValueError):
        return None


class OrigineCloudflare:
    def __init__(self, application, jetons, mode):
        if mode not in MODES_VERROU:
            raise ValueError(
                f"ORIGINE_VERROU doit valoir {', '.join(MODES_VERROU)} (reçu : {mode!r})."
            )
        self.application = application
        self.jetons = tuple(j.encode() for j in jetons)
        self.mode = mode

    def _jeton_valide(self, recu):
        if not recu or not self.jetons:
            return False
        recu = recu.encode()
        # Toutes les comparaisons sont faites : la durée ne dit pas lequel a
        # failli correspondre.
        return any([hmac.compare_digest(recu, jeton) for jeton in self.jetons])

    def __call__(self, environ, start_response):
        # Retiré dans tous les cas : le secret ne doit atteindre ni une route,
        # ni un journal, ni le diagnostic.
        recu = environ.pop(EN_TETE_JETON, None)
        environ[CLE_VIA_CLOUDFLARE] = False

        if self._jeton_valide(recu):
            # Passée par Cloudflare. Sans CF-Connecting-IP lisible (jamais
            # observé, Cloudflare le pose toujours), l'IP de ProxyFix reste.
            environ[CLE_VIA_CLOUDFLARE] = True
            ip = _ip_valide(environ.get(EN_TETE_IP_CLOUDFLARE))
            if ip:
                environ["REMOTE_ADDR"] = ip
            else:
                # Sans lui, les clients partagent l'IP de sortie de Cloudflare
                # comme clé de limite : à signaler, sans la valeur reçue.
                journal.warning("Jeton d'origine valide sans CF-Connecting-IP lisible : %s",
                                environ.get("PATH_INFO", ""))
            return self.application(environ, start_response)

        chemin = environ.get("PATH_INFO", "")
        if self.mode == "off" or chemin in CHEMINS_LIBRES:
            return self.application(environ, start_response)

        # Méthode et chemin seulement : ni IP, ni jeton reçu.
        journal.warning("Accès hors Cloudflare (%s) : %s %s",
                        self.mode, environ.get("REQUEST_METHOD", ""), chemin)
        if self.mode == "observer":
            return self.application(environ, start_response)

        corps = json.dumps({"error": MESSAGE_REFUS, "details": []}).encode()
        start_response("403 FORBIDDEN", [
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(corps))),
            ("X-Content-Type-Options", "nosniff"),
            ("Cache-Control", "no-store"),
        ])
        return [corps]
