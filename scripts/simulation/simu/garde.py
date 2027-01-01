"""Garde : les faux utilisateurs ne parlent qu'à l'API de simulation.

Deux conditions, toutes deux exigées :

1. l'URL vise ce poste (127.0.0.1, localhost, ::1), lue avec `urlsplit` :
   `http://127.0.0.1:80@tcheyna.onrender.com` vise bien onrender.com ;
2. l'API renvoie, sur `/__simulation`, le jeton aléatoire de CE lancement
   (variable SIMU_JETON, tirée par lancer.py et transmise à
   serveur_simulation.py). Un `python run.py` local, branché par son .env sur
   la base de production ou sur un vrai fournisseur SMS, n'a pas cette route :
   il est refusé.
"""
from __future__ import annotations

import os
import sys
from urllib.parse import urlsplit

import requests

HOTES_LOCAUX = ("127.0.0.1", "localhost", "::1")
ROUTE_JETON = "/__simulation"


def verifier_api_de_simulation(url: str) -> None:
    hote = urlsplit(url).hostname or ""
    if hote not in HOTES_LOCAUX:
        sys.exit(f"⛔ API refusée : {hote or url!r}. La simulation ne vise que l'API "
                 "de simulation lancée sur ce poste, jamais tcheyna.onrender.com.")
    attendu = os.environ.get("SIMU_JETON", "")
    if len(attendu) < 16:
        sys.exit("⛔ SIMU_JETON absent : lancez la simulation avec "
                 "`python scripts/simulation/lancer.py`.")
    try:
        r = requests.get(f"{url.rstrip('/')}{ROUTE_JETON}", timeout=5)
        recu = r.json().get("jeton") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        recu = None
    if recu != attendu:
        sys.exit(f"⛔ {url} n'est pas l'API de simulation de ce lancement "
                 "(jeton absent ou différent). Arrêt, rien n'a été envoyé.")
