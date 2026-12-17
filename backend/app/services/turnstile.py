"""
turnstile.py — Preuve « humain » Cloudflare Turnstile (lot C, RUNBOOK §17).

Le client affiche le widget Turnstile et envoie le jeton obtenu dans l'en-tête
`X-Turnstile-Jeton`. L'API le fait vérifier par Siteverify avant de servir les
routes qui coûtent un SMS (inscription, envoi d'OTP, mot de passe oublié) ou
qui subissent la force brute (connexion, à partir de 3 échecs).

TURNSTILE_MODE règle l'effet d'un jeton absent ou refusé :
  • off      : aucune vérification (défaut, développement, tests) ;
  • observer : la requête est servie, le refus est journalisé (transition :
               les anciens APK n'envoient pas de jeton) ;
  • bloquer  : 400 (jeton absent) ou 403 (jeton refusé), avec
               `action_requise: verifier_robot`.

Si Cloudflare ne répond pas, la requête est servie et l'incident journalisé :
les limites de débit et les quotas de SMS restent la défense de fond, et une
panne chez Cloudflare ne doit pas fermer l'inscription.

Ni le jeton ni le secret n'apparaissent dans les journaux : seuls les codes
d'erreur de Siteverify y figurent.
"""
import logging
import uuid
from enum import Enum
from functools import wraps

import requests
from flask import current_app, jsonify, request
from flask_limiter.util import get_remote_address

URL_SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
# (connexion, lecture), en secondes : la requête de l'utilisateur attend.
DELAI_RESEAU = (2, 3)
MODES = ("off", "observer", "bloquer")
EN_TETE_JETON = "X-Turnstile-Jeton"
# Au-delà, ce n'est pas un jeton Turnstile (ils font environ 2 000 caractères).
LONGUEUR_MAX_JETON = 4096
ACTION_REQUISE = "verifier_robot"
# Erreurs de Siteverify qui viennent de Cloudflare, pas du jeton.
ERREURS_SERVICE = frozenset({"internal-error"})
# Erreurs de notre configuration (secret faux ou absent) : traitées comme une
# panne (requête servie) mais journalisées en erreur, sinon le mode `bloquer`
# refuserait tout le monde sans alarme.
ERREURS_CONFIGURATION = frozenset({"invalid-input-secret", "missing-input-secret"})

journal = logging.getLogger("tcheyna.turnstile")


class Resultat(Enum):
    OK = "ok"
    REFUSE = "refuse"
    INDISPONIBLE = "indisponible"


def lire_hotes(brut):
    """Noms d'hôte admis, séparés par des virgules, en minuscules."""
    return frozenset(h.strip().lower() for h in (brut or "").split(",") if h.strip())


def mode_actif():
    """Le mode en vigueur. Sans secret, rien ne peut être vérifié : `off`.
    (En production, la configuration refuse un mode actif sans secret.)"""
    cfg = current_app.config
    if not cfg.get("TURNSTILE_SECRET"):
        return "off"
    return cfg.get("TURNSTILE_MODE", "off")


def verifier(jeton, ip, action=None):
    """Fait vérifier `jeton` par Siteverify. Renvoie un `Resultat`.

    `action` : l'action du widget (`register`, `login`…) doit être celle de
    la route : un jeton obtenu pour la connexion ne sert pas à
    l'inscription. Le client nomme donc toujours l'action du widget."""
    cfg = current_app.config
    try:
        reponse = requests.post(
            URL_SITEVERIFY,
            data={
                "secret": cfg["TURNSTILE_SECRET"],
                "response": jeton,
                "remoteip": ip or "",
                # Permet à Cloudflare de reconnaître un renvoi de la même
                # vérification (pas de « jeton déjà utilisé » sur un renvoi).
                "idempotency_key": str(uuid.uuid4()),
            },
            timeout=DELAI_RESEAU,
        )
    except requests.RequestException as exc:
        journal.warning("Siteverify injoignable (%s) : requête servie.", exc.__class__.__name__)
        return Resultat.INDISPONIBLE
    if reponse.status_code >= 500:
        journal.warning("Siteverify en erreur (HTTP %s) : requête servie.", reponse.status_code)
        return Resultat.INDISPONIBLE
    try:
        corps = reponse.json()
    except ValueError:
        journal.warning("Siteverify : réponse illisible (HTTP %s) : requête servie.",
                        reponse.status_code)
        return Resultat.INDISPONIBLE
    if not isinstance(corps, dict):
        journal.warning("Siteverify : réponse inattendue : requête servie.")
        return Resultat.INDISPONIBLE

    codes = [str(c) for c in corps.get("error-codes") or []]
    if corps.get("success") is True:
        hote = str(corps.get("hostname") or "").lower()
        if hote not in lire_hotes(cfg.get("TURNSTILE_HOTES")):
            journal.warning("Jeton Turnstile émis pour un hôte non autorisé (%s).", hote[:100])
            return Resultat.REFUSE
        action_jeton = str(corps.get("action") or "")
        if action and action_jeton != action:
            journal.warning("Jeton Turnstile émis pour une autre action (%s).", action_jeton[:50])
            return Resultat.REFUSE
        return Resultat.OK
    if ERREURS_CONFIGURATION.intersection(codes):
        journal.error("TURNSTILE_SECRET refusé par Cloudflare (%s) : vérification "
                      "impossible, requête servie (RUNBOOK §17).", ", ".join(codes)[:200])
        return Resultat.INDISPONIBLE
    if ERREURS_SERVICE.intersection(codes):
        journal.warning("Siteverify : erreur interne de Cloudflare : requête servie.")
        return Resultat.INDISPONIBLE
    journal.info("Jeton Turnstile refusé : %s.", ", ".join(codes)[:200] or "sans code")
    return Resultat.REFUSE


def _refus(message, statut):
    return jsonify({"error": message, "action_requise": ACTION_REQUISE}), statut


def controler(action):
    """Contrôle la requête courante. Renvoie None (servie) ou une réponse
    d'erreur (mode `bloquer`)."""
    mode = mode_actif()
    if mode == "off":
        return None
    jeton = request.headers.get(EN_TETE_JETON, "").strip()
    if not jeton or len(jeton) > LONGUEUR_MAX_JETON:
        if mode == "observer":
            journal.info("Requête sans jeton Turnstile (observer) : %s %s.",
                         request.method, request.path)
            return None
        return _refus("Vérification anti-robot requise.", 400)

    resultat = verifier(jeton, get_remote_address(), action)
    if resultat is Resultat.REFUSE:
        if mode == "observer":
            journal.info("Jeton Turnstile refusé (observer, %s) : %s %s.",
                         action, request.method, request.path)
            return None
        return _refus("Vérification anti-robot échouée : réessayez.", 403)
    return None


def exiger_humain(action, quand=None):
    """Décorateur de route : exige un jeton Turnstile valide (selon le mode).

    `quand` : fonction sans argument ; si elle renvoie False, la route est
    servie sans contrôle (connexion : seulement après plusieurs échecs).
    À placer sous `valider_corps` et `current_user_required` : un corps
    invalide ou un appel non authentifié ne coûte pas d'appel à Siteverify.
    """
    def decorateur(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if quand is None or quand():
                refus = controler(action)
                if refus is not None:
                    return refus
            return fn(*args, **kwargs)

        # Lu par app/openapi.py : en-tête attendu et réponses 400/403.
        wrapper.turnstile = action
        wrapper.turnstile_conditionnel = quand is not None
        return wrapper
    return decorateur
