"""Mode histoire : quelques dizaines de faux utilisateurs vivent N jours sur Tcheyna.

Usage (l'API doit tourner ; `lancer.sh` s'en occupe) :

    python histoire.py --api http://127.0.0.1:5055 --locataires 30 \
        --proprietaires 8 --jours 10 --graine 42 --sortie rapport/

Produit dans --sortie :
    rapport.md   entonnoir, freins, anomalies, temps de réponse, récit
    journal.json chaque appel (qui, quoi, route, code, verdict, durée)

Même graine = même simulation (à l'ordre des réponses de l'API près).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from simu import personas as P
from simu.client import Journal
from simu.monde import Monde

HOTES_LOCAUX = ("127.0.0.1", "localhost", "[::1]")

ETAPES = [
    ("inscrits_tenant", "Locataires inscrits"),
    ("telephone_verifie_tenant", "… téléphone vérifié"),
    ("passeport_complete", "… Passeport Locataire rempli"),
    ("cni_deposee", "… pièce d'identité déposée"),
    ("cni_validees", "… pièce validée par l'admin"),
    ("inscrits_landlord", "Propriétaires inscrits"),
    ("telephone_verifie_landlord", "… téléphone vérifié"),
    ("annonces_publiees", "Annonces publiées"),
    ("recherche_avec_resultats", "Recherches avec résultats"),
    ("recherche_vide", "Recherches sans résultat (élargies)"),
    ("candidatures", "Candidatures envoyées"),
    ("candidature_bloquee_niveau", "Candidatures bloquées (niveau de confiance)"),
    ("frais_payes", "Frais de mise en relation payés (faux CinetPay)"),
    ("paiements_refuses", "Paiements refusés par l'opérateur"),
    ("frais_abandonnes", "Bailleurs qui renoncent à payer les frais"),
    ("candidatures_acceptees", "Candidatures acceptées"),
    ("acceptations_annulees_par_le_serveur", "Acceptées puis refusées par le serveur"),
    ("candidatures_refusees", "Candidatures refusées"),
    ("a_rembourser_en_attente", "Frais à rembourser par l'admin (fin de simulation)"),
    ("messages", "Messages échangés"),
    ("visites", "Visites planifiées"),
    ("conclusions_declarees", "Locations déclarées conclues"),
    ("locations_conclues", "Locations confirmées par les deux"),
    ("avis", "Avis laissés"),
]


def verifier_api_locale(url: str, forcer: bool) -> None:
    """Refuse toute API qui n'est pas sur ce poste.

    La simulation crée des dizaines de comptes, d'annonces et de candidatures :
    lancée sur la production, elle polluerait la vraie base et enverrait de
    vrais SMS (payants) si un fournisseur y est configuré.
    """
    hote = url.split("://", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
    if hote in HOTES_LOCAUX or forcer:
        return
    sys.exit(f"⛔ API distante refusée : {hote}. La simulation ne tourne que sur une "
             "API locale (127.0.0.1). Jamais sur tcheyna.onrender.com.")


def ecrire_rapport(dossier: Path, journal: Journal, args, duree: float) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    c = journal.compteurs
    total = len(journal.evenements)
    anomalies = journal.anomalies()
    lignes = [
        "# Simulation Tcheyna",
        "",
        f"Lancée le {datetime.now():%d/%m/%Y à %H:%M}, {args.locataires} locataires, "
        f"{args.proprietaires} propriétaires, 1 administrateur, {args.jours} jours simulés, "
        f"graine {args.graine}. {total} appels à l'API en {duree:.0f} s.",
        "",
        "Tous les utilisateurs, annonces et pièces sont inventés. Base SQLite jetable, "
        "aucun SMS ni paiement réel (clés vides, code OTP renvoyé par l'API en mode debug).",
        "",
        "## Entonnoir",
        "",
        "| Étape | Nombre |",
        "|---|---:|",
    ]
    lignes += [f"| {libelle} | {c.get(cle, 0)} |" for cle, libelle in ETAPES]

    lignes += ["", f"## Anomalies ({len(anomalies)})", ""]
    if anomalies:
        lignes += ["Réponses qui ne sont ni un succès ni un refus métier prévu : "
                   "bogues possibles, ou refus à ajouter à `REFUS_PREVUS` "
                   "(simu/client.py) s'ils sont voulus.", "",
                   "| Route | Code | Nombre | Exemple d'erreur |", "|---|---:|---:|---|"]
        groupes: dict[tuple[str, int], list] = {}
        for e in anomalies:
            groupes.setdefault((f"{e.methode} {e.route}", e.code), []).append(e)
        for (route, code), evs in sorted(groupes.items(), key=lambda kv: -len(kv[1])):
            detail = evs[0].detail.replace("|", "\\|").replace("\n", " ")[:160]
            lignes.append(f"| `{route}` | {code} | {len(evs)} | {detail} |")
    else:
        lignes.append("Aucune : chaque réponse était un succès ou un refus métier prévu.")

    refus = journal.refus()
    lignes += ["", f"## Freins rencontrés ({sum(refus.values())} refus métier)", ""]
    if refus:
        lignes += ["Refus voulus par les règles de l'application, mais qui "
                   "arrêtent un vrai utilisateur : à surveiller côté expérience.", "",
                   "| Refus | Nombre |", "|---|---:|"]
        lignes += [f"| {r.replace('|', '/')} | {n} |" for r, n in refus.most_common(15)]

    lignes += ["", "## Temps de réponse (API locale, SQLite)", "",
               "| Route | Appels | Médiane (ms) | p95 (ms) |", "|---|---:|---:|---:|"]
    for route, (n, med, p95) in sorted(journal.latences().items(), key=lambda kv: -kv[1][2])[:20]:
        lignes.append(f"| `{route}` | {n} | {med:.0f} | {p95:.0f} |")

    lignes += ["", "## Récit", "", "Ce que les faux utilisateurs ont fait, jour par jour.", ""]
    lignes += [f"- {ligne}" for ligne in journal.recit]

    rapport = dossier / "rapport.md"
    rapport.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    (dossier / "journal.json").write_text(
        json.dumps([asdict(e) for e in journal.evenements], ensure_ascii=False, indent=1),
        encoding="utf-8")
    return rapport


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:5055")
    ap.add_argument("--locataires", type=int, default=30)
    ap.add_argument("--proprietaires", type=int, default=8)
    ap.add_argument("--jours", type=int, default=10)
    ap.add_argument("--graine", type=int, default=42)
    ap.add_argument("--sortie", default="rapport")
    ap.add_argument("--admin-email", default=os.getenv("SIMU_ADMIN_EMAIL", "admin@simulation.test"))
    ap.add_argument("--admin-mdp", default=os.getenv("SIMU_ADMIN_MDP", ""))
    ap.add_argument("--forcer-api-distante", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    verifier_api_locale(args.api, args.forcer_api_distante)
    try:
        requests.get(f"{args.api}/health", timeout=5).raise_for_status()
    except requests.RequestException as exc:
        sys.exit(f"⛔ API injoignable sur {args.api} ({exc}). Lancez plutôt ./lancer.sh.")

    rng = random.Random(args.graine)
    prefixe = f"s{args.graine % 100:02d}{random.Random().getrandbits(12):03x}"
    personas = P.generer(rng, args.locataires, args.proprietaires, prefixe)
    journal = Journal()
    admin = (args.admin_email, args.admin_mdp) if args.admin_mdp else None
    monde = Monde(requests.Session, args.api, rng, journal, personas, admin)
    if not admin:
        print("ℹ️  Pas d'administrateur (SIMU_ADMIN_MDP vide) : aucune pièce ne sera validée.")

    debut = time.time()
    for _ in range(args.jours):
        avant = len(journal.recit)
        monde.tour()
        print(f"── Jour {monde.jour}")
        for ligne in journal.recit[avant:]:
            print("  ", ligne.split(" · ", 1)[-1])
    rapport = ecrire_rapport(Path(args.sortie), journal, args, time.time() - debut)
    nb = len(journal.anomalies())
    print(f"\n📄 Rapport : {rapport}  ({len(journal.evenements)} appels, {nb} anomalie(s))")
    return 1 if nb else 0


if __name__ == "__main__":
    sys.exit(main())
