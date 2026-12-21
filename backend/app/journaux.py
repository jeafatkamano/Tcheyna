"""
app/journaux.py — Journaux applicatifs visibles en production.

Sans configuration, Python ne laisse passer que WARNING et au-dessus (repli
`logging.lastResort`, message nu, sans nom de journal). Gunicorn ne configure
que ses propres journaux. Résultat avant ce module : toutes les lignes INFO
de l'API étaient perdues sur Render, dont celles que le RUNBOOK demande de
chercher :
  • `tcheyna.turnstile` en mode observer (§17 c : critère de bascule vers
    `bloquer`) ;
  • `SMS envoyé via …`, `Paiement … remboursé`, etc. (journal Flask).

`configurer_journaux` règle les journaux `tcheyna.*` sur INFO et leur donne
une sortie d'erreur standard au format `NIVEAU nom : message` : le nom permet
la recherche demandée par le RUNBOOK dans Render → Logs (Render ajoute
l'horodatage). Les journaux restent propagés à la racine, que personne ne
configure en production (pas de doublon) et que pytest écoute (`caplog`).
"""
import logging
import sys

from flask.logging import default_handler

RACINE = "tcheyna"
FORMAT = "%(levelname)s %(name)s : %(message)s"


class _SortieErreur(logging.StreamHandler):
    """Écrit dans le `sys.stderr` du moment de l'écriture, et non dans celui
    de la création : un flux remplacé depuis (capture de pytest, redirection)
    n'est jamais utilisé une fois fermé."""

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, _valeur):
        pass


def _brancher(journal):
    """INFO (sauf niveau réglé explicitement) et une seule sortie d'erreur."""
    if journal.level == logging.NOTSET:
        journal.setLevel(logging.INFO)
    if not any(isinstance(h, _SortieErreur) for h in journal.handlers):
        sortie = _SortieErreur()
        sortie.setFormatter(logging.Formatter(FORMAT))
        journal.addHandler(sortie)
    return journal


def configurer_journaux():
    """Idempotent : appelé par run.py avant la lecture de la configuration (ses
    avertissements portent alors un nom) et par create_app (flask CLI, tests,
    tâches)."""
    return _brancher(logging.getLogger(RACINE))


def regler_journal_flask(app):
    """Le journal Flask (`app.logger`) héritait du niveau WARNING de la racine :
    ses `logger.info` disparaissaient. Il reçoit la même sortie et le même
    format que `tcheyna.*`, à la place du gestionnaire par défaut de Flask
    (que Flask n'ajoute d'ailleurs pas quand la racine a déjà une sortie :
    comportement qui différerait entre tests et production)."""
    app.logger.removeHandler(default_handler)
    return _brancher(app.logger)
