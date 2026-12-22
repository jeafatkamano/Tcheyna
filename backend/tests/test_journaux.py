"""
tests/test_journaux.py — Les lignes INFO de l'API atteignent la sortie
d'erreur (journaux Render), nommées pour la recherche du RUNBOOK.

Avant app/journaux.py, Python ne laissait passer que WARNING : le mode
observer de Turnstile (RUNBOOK §17 c) et les `app.logger.info` ne
produisaient rien en production. Ces tests lisent la sortie réelle
(`capsys`), pas `caplog`, qui abaisse lui-même le niveau et masquerait la
régression.
"""
import io
import logging
import sys

import pytest

from app import create_app
from app.journaux import RACINE, _SortieErreur, configurer_journaux
from config import TestingConfig


@pytest.fixture
def journal_neuf():
    """Remet le journal `tcheyna` dans l'état d'un processus qui démarre."""
    journal = logging.getLogger(RACINE)
    niveau, sorties = journal.level, list(journal.handlers)
    journal.setLevel(logging.NOTSET)
    for sortie in sorties:
        journal.removeHandler(sortie)
    yield journal
    for sortie in list(journal.handlers):
        journal.removeHandler(sortie)
    for sortie in sorties:
        journal.addHandler(sortie)
    journal.setLevel(niveau)


def test_create_app_active_info_pour_tcheyna(journal_neuf, capsys):
    create_app(TestingConfig)
    logging.getLogger("tcheyna.turnstile").info("Requête sans jeton Turnstile (observer) : POST /x.")
    err = capsys.readouterr().err
    assert "INFO tcheyna.turnstile : Requête sans jeton Turnstile" in err


def test_journal_flask_en_info(journal_neuf, capsys):
    app = create_app(TestingConfig)
    with app.app_context():
        app.logger.info("SMS envoyé via test à 62*****11")
    assert "SMS envoyé via test" in capsys.readouterr().err


def test_idempotent(journal_neuf):
    configurer_journaux()
    configurer_journaux()
    create_app(TestingConfig)
    assert sum(isinstance(s, _SortieErreur) for s in journal_neuf.handlers) == 1


def test_niveau_explicite_respecte(journal_neuf, capsys):
    journal_neuf.setLevel(logging.WARNING)
    configurer_journaux()
    logging.getLogger("tcheyna.turnstile").info("ne doit pas sortir")
    assert "ne doit pas sortir" not in capsys.readouterr().err


def test_sortie_suit_le_stderr_courant(journal_neuf, monkeypatch):
    """Le gestionnaire ne garde pas le flux de sa création : après un
    remplacement de sys.stderr, il écrit dans le nouveau."""
    configurer_journaux()
    nouveau = io.StringIO()
    monkeypatch.setattr(sys, "stderr", nouveau)
    logging.getLogger("tcheyna.x").warning("après remplacement")
    assert "WARNING tcheyna.x : après remplacement" in nouveau.getvalue()
