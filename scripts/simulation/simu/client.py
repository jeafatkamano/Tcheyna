"""Client HTTP d'un utilisateur virtuel, et journal de ce qui s'est passé.

Le client accepte une session `requests` (mode histoire) ou la session HTTP
d'un utilisateur Locust (mode charge) : les deux ont la même méthode
`request`. Chaque appel est noté dans le journal, avec son verdict :

- `ok`        : 2xx ;
- `refus`     : un refus métier prévu par l'API (niveau insuffisant, plafond
                de candidatures, doublon…), c'est-à-dire un frein dans le
                parcours et non un bogue ;
- `anomalie`  : tout le reste (5xx, 422 sur un corps censé être valide, 401
                avec un jeton frais…), à examiner.
"""
from __future__ import annotations

import json
import re
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

# (méthode, motif de route, code) considérés comme des refus métier attendus.
# Le motif est comparé au début du chemin, identifiants remplacés par {id}.
REFUS_PREVUS: set[tuple[str, str, int]] = {
    ("POST", "/api/matches/", 403),            # niveau de confiance insuffisant
    ("POST", "/api/matches/", 409),            # déjà candidaté, plafond atteint
    ("POST", "/api/matches/", 400),            # annonce plus disponible
    ("POST", "/api/listings/", 403),           # bailleur non vérifié (D3)
    ("PUT", "/api/matches/{id}/statut", 409),  # candidature déjà décidée
    ("PUT", "/api/matches/{id}/conclure", 400),
    ("PUT", "/api/matches/{id}/conclure", 409),
    ("POST", "/api/reviews/", 400),
    ("POST", "/api/reviews/", 409),
    ("POST", "/api/messages/conversations/{id}", 403),  # messagerie fermée (2.8)
    ("POST", "/api/messages/conversations/{id}", 409),
    ("POST", "/api/auth/send-otp", 429),       # quota de SMS
    ("POST", "/api/payments/initier", 409),    # paiement déjà en cours
    ("POST", "/api/payments/initier", 400),
    ("POST", "/api/payments/initier", 429),    # 10 paiements par minute et par compte
}


def motif_route(chemin: str) -> str:
    """`/api/matches/3f2a…/statut` → `/api/matches/{id}/statut`."""
    chemin = chemin.split("?")[0]
    morceaux = []
    for morceau in chemin.split("/"):
        est_id = len(morceau) >= 16 and sum(c.isdigit() for c in morceau) >= 4
        morceaux.append("{id}" if est_id else morceau)
    return "/".join(morceaux)


@dataclass
class Evenement:
    instant: float
    qui: str
    role: str
    action: str
    methode: str
    route: str
    code: int
    verdict: str
    duree_ms: float
    detail: str = ""


@dataclass
class Journal:
    """Tout ce que les utilisateurs virtuels ont fait, pour le rapport."""

    evenements: list[Evenement] = field(default_factory=list)
    recit: list[str] = field(default_factory=list)
    compteurs: Counter = field(default_factory=Counter)
    _verrou: threading.Lock = field(default_factory=threading.Lock)

    def noter(self, ev: Evenement) -> None:
        with self._verrou:
            self.evenements.append(ev)

    def raconter(self, ligne: str) -> None:
        with self._verrou:
            self.recit.append(ligne)

    def compter(self, etape: str, n: int = 1) -> None:
        with self._verrou:
            self.compteurs[etape] += n

    def anomalies(self) -> list[Evenement]:
        return [e for e in self.evenements if e.verdict == "anomalie"]

    def refus(self) -> Counter:
        # Chiffres masqués : « Patientez 58 secondes » et « 43 secondes »
        # sont le même frein.
        return Counter(f"{e.methode} {e.route} → {e.code} : {re.sub(r'[0-9]+', 'N', e.detail[:90])}"
                       for e in self.evenements if e.verdict == "refus")

    def latences(self) -> dict[str, tuple[int, float, float]]:
        """Par route : nombre d'appels, médiane et p95 en ms."""
        par_route: dict[str, list[float]] = defaultdict(list)
        for e in self.evenements:
            par_route[f"{e.methode} {e.route}"].append(e.duree_ms)
        resultat = {}
        for route, durees in par_route.items():
            durees.sort()
            n = len(durees)
            resultat[route] = (n, durees[n // 2], durees[min(n - 1, int(n * 0.95))])
        return resultat


class ErreurApi(Exception):
    def __init__(self, code: int, corps: Any):
        super().__init__(f"HTTP {code}: {corps}")
        self.code = code
        self.corps = corps


class ClientTcheyna:
    """Un utilisateur virtuel connecté à l'API.

    `ip` est posée dans X-Forwarded-For : l'API (ProxyFix, 1 saut de
    confiance) la prend pour l'adresse du client. Chaque faux utilisateur a
    ainsi la sienne, comme dans la vraie vie, et les limites de débit par IP
    s'appliquent à lui seul au lieu de bloquer toute la simulation.
    """

    def __init__(self, session, base_url: str, journal: Journal, qui: str,
                 role: str, ip: str):
        self.session = session
        self.base_url = base_url.rstrip("/")
        self.journal = journal
        self.qui = qui
        self.role = role
        self.ip = ip
        self.jeton: str | None = None

    def appeler(self, methode: str, chemin: str, action: str, *,
                json_corps: dict | None = None, fichiers: dict | None = None,
                params: dict | None = None, refus_prevus: tuple[int, ...] = ()) -> tuple[int, Any]:
        entetes = {"X-Forwarded-For": self.ip}
        if self.jeton:
            entetes["Authorization"] = f"Bearer {self.jeton}"
        # Une URL complète (page de paiement du faux CinetPay) est appelée telle quelle.
        externe = chemin.startswith("http")
        url = chemin if externe else f"{self.base_url}{chemin}"
        route = "[faux CinetPay] /payer" if externe else motif_route(chemin)
        if externe:
            entetes.pop("Authorization", None)
        debut = time.perf_counter()
        kwargs: dict[str, Any] = {"headers": entetes, "params": params, "timeout": 30}
        if fichiers is not None:
            kwargs["files"] = fichiers
        elif json_corps is not None:
            kwargs["json"] = json_corps
        # Locust : `name` regroupe les statistiques par route et non par URL.
        if getattr(self.session, "_locust", False):
            kwargs["name"] = route
        reponse_brute = None
        try:
            reponse = reponse_brute = self.session.request(methode, url, **kwargs)
            code = reponse.status_code
            try:
                corps = reponse.json()
            except ValueError:
                corps = reponse.text[:300]
        except Exception as exc:  # noqa: BLE001 - réseau coupé, délai dépassé : noté, pas fatal
            code, corps = 0, f"{type(exc).__name__}: {exc}"
        duree = (time.perf_counter() - debut) * 1000

        if 200 <= code < 300:
            verdict = "ok"
        elif code in refus_prevus or (methode, route, code) in REFUS_PREVUS:
            verdict = "refus"
        else:
            verdict = "anomalie"
        detail = ""
        if verdict != "ok":
            detail = corps.get("error", json.dumps(corps, ensure_ascii=False)) \
                if isinstance(corps, dict) else str(corps)
            detail = str(detail)[:300]
        # Locust : succès ou échec dans ses statistiques, selon le verdict.
        conclure = getattr(self.session, "conclure", None)
        if conclure is not None and reponse_brute is not None:
            conclure(reponse_brute, verdict, f"{code} {detail}")
        self.journal.noter(Evenement(
            instant=time.time(), qui=self.qui, role=self.role, action=action,
            methode=methode, route=route, code=code, verdict=verdict,
            duree_ms=duree, detail=detail,
        ))
        return code, corps
