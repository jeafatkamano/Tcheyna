"""Mode charge : des centaines de faux utilisateurs en même temps, avec Locust.

Locust (https://github.com/locustio/locust, licence MIT) fait tourner les
mêmes parcours que le mode histoire, mais en parallèle, et affiche en direct
dans le navigateur le nombre d'utilisateurs, les requêtes par seconde, les
temps de réponse et les erreurs de chaque route.

    locust -f locustfile.py --host http://127.0.0.1:5055
    # puis ouvrir http://127.0.0.1:8089, choisir le nombre d'utilisateurs

Sans interface (rapport HTML à la fin) :

    locust -f locustfile.py --host http://127.0.0.1:5055 --headless \
        -u 100 -r 5 -t 3m --html rapport/charge.html

Ici, un refus métier (402 des frais, 403 niveau de confiance…) compte comme
un succès dans les statistiques Locust : seules les anomalies (5xx, codes
imprévus) apparaissent en échec. Le détail des refus est dans le mode histoire.
"""
from __future__ import annotations

import os
import random
import sys
from pathlib import Path

from locust import HttpUser, between, events, task

sys.path.insert(0, str(Path(__file__).resolve().parent))

from simu import personas as P
from simu.client import Journal
from simu.monde import Monde

HOTES_LOCAUX = ("127.0.0.1", "localhost", "[::1]")
_rng = random.Random(int(os.getenv("SIMU_GRAINE", "7")))
_prefixe = f"c{random.Random().getrandbits(16):04x}"
_compteur = {"n": 0}
JOURNAL = Journal()
MONDE: Monde | None = None


class SessionLocust:
    """Adapte la session d'un utilisateur Locust au client de la simulation.

    Les refus métier sont marqués comme des succès ; tout le reste (5xx,
    codes imprévus, réseau) comme des échecs, avec le message de l'API.
    """

    _locust = True

    def __init__(self, client):
        self.client = client

    def request(self, methode, url, **kwargs):
        name = kwargs.pop("name", None)
        reponse = self.client.request(methode, url, name=name, catch_response=True, **kwargs)
        # Le contexte reste ouvert : le client de la simulation pose le verdict
        # puis appelle `conclure`, qui publie la requête dans les statistiques.
        return reponse.__enter__()

    @staticmethod
    def conclure(reponse, verdict: str, detail: str) -> None:
        if verdict == "anomalie":
            reponse.failure(detail[:300])
        else:
            reponse.success()
        reponse.__exit__(None, None, None)


@events.init.add_listener
def _initialiser(environment, **_kwargs):
    global MONDE
    hote = (environment.host or "").split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
    if hote not in HOTES_LOCAUX:
        raise SystemExit(f"⛔ Hôte refusé : {hote!r}. Le mode charge ne vise qu'une API locale.")
    admin_mdp = os.getenv("SIMU_ADMIN_MDP", "")
    admin = (os.getenv("SIMU_ADMIN_EMAIL", "admin@simulation.test"), admin_mdp) if admin_mdp else None
    MONDE = Monde(lambda: None, environment.host, _rng, JOURNAL, [], admin)


@events.quitting.add_listener
def _bilan(environment, **_kwargs):
    anomalies = JOURNAL.anomalies()
    print(f"\n── Bilan : {len(JOURNAL.evenements)} appels, {len(anomalies)} anomalie(s)")
    for cle, n in sorted(JOURNAL.compteurs.items()):
        print(f"   {cle:45s} {n}")
    if anomalies:
        environment.process_exit_code = 1


def _nouvelle_persona(role: str) -> P.Persona:
    _compteur["n"] += 1
    n = _compteur["n"]
    if role == "tenant":
        p = P.generer(_rng, 1, 0, f"{_prefixe}{n:x}")[0]
    else:
        p = P.generer(_rng, 0, 1, f"{_prefixe}{n:x}")[0]
    # Un e-mail et un numéro propres à cet utilisateur de la charge.
    p.email = f"{_prefixe}-{n:05d}@simulation.test"
    p.telephone = f"+224698{(int(_prefixe[1:], 16) * 10_000 + n) % 1_000_000:06d}"
    return p


class _Base(HttpUser):
    abstract = True
    wait_time = between(1, 5)   # un vrai utilisateur lit, tape, hésite
    role = "tenant"

    def on_start(self):
        self.p = _nouvelle_persona(self.role)
        MONDE.ajouter(self.p, SessionLocust(self.client))
        self.p.etat["inscrit"] = MONDE.inscrire(self.p)

    def _pret(self) -> bool:
        if not self.p.etat.get("inscrit"):
            self.p.etat["inscrit"] = MONDE.inscrire(self.p)
        return bool(self.p.etat.get("inscrit"))


class Locataire(_Base):
    weight = 4
    role = "tenant"

    @task(1)
    def dossier(self):
        if self._pret():
            if not self.p.etat.get("tel_verifie"):
                MONDE.verifier_telephone(self.p)
            if not self.p.etat.get("passeport"):
                MONDE.completer_passeport(self.p)

    @task(6)
    def chercher(self):
        if self._pret():
            # La moitié des locataires vérifie son numéro avant de chercher,
            # les autres le découvrent au premier refus de candidature.
            if not self.p.etat.get("tel_verifie") and MONDE.rng.random() < 0.5:
                MONDE.verifier_telephone(self.p)
            MONDE.chercher_et_candidater(self.p)

    @task(3)
    def suivre(self):
        if self._pret():
            MONDE.lire_notifications(self.p)
            MONDE.suivre(self.p)


class Proprietaire(_Base):
    weight = 1
    role = "landlord"

    @task(2)
    def publier(self):
        if self._pret():
            if not self.p.etat.get("tel_verifie"):
                MONDE.verifier_telephone(self.p)
            if self.p.etat.get("publiees", 0) < self.p.nb_biens:
                MONDE.publier(self.p)

    @task(4)
    def trier(self):
        if self._pret():
            MONDE.trier_candidatures(self.p)
            MONDE.suivre(self.p)
