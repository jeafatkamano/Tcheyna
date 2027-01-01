"""Faux habitants de Conakry : noms, quartiers, budgets, comportements.

Tout est inventé. Les e-mails finissent en `.test` (domaine réservé, RFC 2606 :
aucun message ne peut partir) et les numéros sont tirés d'une plage fictive
`+224 6 99 …`, pour qu'aucune donnée ne ressemble à celle d'une vraie personne
joignable.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

PRENOMS = [
    "Mamadou", "Fatoumata", "Ibrahima", "Aïssatou", "Alpha", "Mariama",
    "Ousmane", "Kadiatou", "Sékou", "Hawa", "Abdoulaye", "Aminata",
    "Thierno", "Djénabou", "Moussa", "Binta", "Lansana", "Nènè", "Souleymane",
    "Fanta", "Elhadj", "Ramatoulaye", "Mohamed", "Safiatou", "Karamo", "Maïmouna",
]
NOMS = [
    "Diallo", "Bah", "Barry", "Camara", "Sylla", "Keïta", "Soumah", "Condé",
    "Touré", "Kourouma", "Kaba", "Sow", "Baldé", "Cissé", "Bangoura", "Fofana",
    "Traoré", "Doumbouya", "Haïdara", "Kanté",
]
# Quartiers du référentiel de l'API (backend/app/routes/geo.py).
QUARTIERS = [
    "Kaloum Centre", "Almamya", "Boulbinet", "Ratoma", "Kipé", "Nongo",
    "Taouyah", "Lambanyi", "Sonfonia", "Kaporo",
]
METIERS = [
    ("salarié", "Orange Guinée"), ("fonctionnaire", "Ministère de la Santé"),
    ("commerçant", "Marché Madina"), ("indépendant", None),
    ("étudiant", "Université Gamal Abdel Nasser"), ("salarié", "Port autonome"),
]
TYPES_BIEN = ["appartement", "studio", "maison", "chambre", "villa"]
# Loyers mensuels plausibles à Conakry, en GNF, par type de bien.
LOYERS = {
    "chambre": (500_000, 1_200_000),
    "studio": (1_000_000, 2_500_000),
    "appartement": (2_000_000, 6_000_000),
    "maison": (3_000_000, 8_000_000),
    "villa": (6_000_000, 20_000_000),
}


@dataclass
class Persona:
    """Un faux utilisateur et sa façon d'utiliser l'application."""

    role: str                    # tenant | landlord | admin
    prenom: str
    nom: str
    email: str
    telephone: str
    quartier: str
    mot_de_passe: str = "simulation-2027"
    # Comportement : probabilités par tour (0 à 1).
    assiduite: float = 0.7       # se connecte ce jour-là
    serieux: float = 0.7         # complète son dossier, répond aux messages
    # Locataire
    budget_max: int | None = None
    type_bien: str | None = None
    revenu: int | None = None
    metier: tuple[str, str | None] | None = None
    # Propriétaire
    nb_biens: int = 0
    exigence: float = 0.5        # probabilité de refuser un dossier moyen
    # État pendant la simulation
    etat: dict = field(default_factory=dict)

    @property
    def nom_complet(self) -> str:
        return f"{self.prenom} {self.nom}"


def _telephone(n: int) -> str:
    # Plage fictive, jamais attribuée : +224 699 xx xx xx.
    return f"+224699{n % 1_000_000:06d}"


def generer(rng: random.Random, nb_locataires: int, nb_proprietaires: int,
            prefixe: str) -> list[Persona]:
    """Tire au sort les faux utilisateurs d'une simulation.

    `prefixe` rend les e-mails uniques d'une exécution à l'autre sur une même
    base (plusieurs lancements de suite).
    """
    personas: list[Persona] = []
    compteur = 0

    def identite() -> tuple[str, str, str, str]:
        nonlocal compteur
        compteur += 1
        prenom, nom = rng.choice(PRENOMS), rng.choice(NOMS)
        email = f"{prefixe}-{compteur:03d}@simulation.test"
        return prenom, nom, email, _telephone(int(prefixe[-3:], 16) % 1000 * 1000 + compteur)

    for _ in range(nb_proprietaires):
        prenom, nom, email, tel = identite()
        personas.append(Persona(
            role="landlord", prenom=prenom, nom=nom, email=email, telephone=tel,
            quartier=rng.choice(QUARTIERS),
            assiduite=rng.uniform(0.5, 0.95), serieux=rng.uniform(0.4, 0.95),
            nb_biens=rng.choice([1, 1, 2, 2, 3]),
            exigence=rng.uniform(0.2, 0.8),
        ))

    for _ in range(nb_locataires):
        prenom, nom, email, tel = identite()
        type_bien = rng.choice(TYPES_BIEN)
        bas, haut = LOYERS[type_bien]
        budget = rng.randrange(bas, haut + 1, 100_000)
        metier = rng.choice(METIERS)
        personas.append(Persona(
            role="tenant", prenom=prenom, nom=nom, email=email, telephone=tel,
            quartier=rng.choice(QUARTIERS),
            assiduite=rng.uniform(0.4, 0.95), serieux=rng.uniform(0.3, 0.95),
            budget_max=budget, type_bien=type_bien,
            revenu=int(budget * rng.uniform(2.0, 4.5)) // 100_000 * 100_000,
            metier=metier,
        ))
    return personas


def annonce(rng: random.Random, proprietaire: Persona) -> dict:
    """Corps de POST /api/listings/ pour un bien inventé."""
    type_bien = rng.choice(TYPES_BIEN)
    bas, haut = LOYERS[type_bien]
    prix = rng.randrange(bas, haut + 1, 100_000)
    quartier = rng.choice([proprietaire.quartier] + QUARTIERS)
    pieces = {"chambre": 1, "studio": 1}.get(type_bien, rng.randint(2, 6))
    meuble = rng.random() < 0.3
    titre = f"{type_bien.capitalize()} {pieces} pièce{'s' if pieces > 1 else ''} à {quartier}"
    return {
        "title_fr": titre + (" (meublé)" if meuble else ""),
        "description_fr": (
            f"{type_bien.capitalize()} situé à {quartier}, proche de la route "
            f"principale. {'Groupe électrogène, ' if rng.random() < 0.5 else ''}"
            f"eau courante, quartier calme. Annonce fictive (simulation)."
        ),
        "pays": "Guinée",
        "ville": "Conakry",
        "quartier": quartier,
        "type_transaction": "location",
        "type_bien": type_bien,
        "prix": prix,
        "caution": prix * rng.choice([1, 2, 3]),
        "nb_pieces": pieces,
        "meuble": meuble,
        "has_generator": rng.random() < 0.5,
        "has_water": rng.random() < 0.8,
        "has_wifi": rng.random() < 0.3,
        "is_secured": rng.random() < 0.6,
        "has_parking": rng.random() < 0.4,
        "has_ac": rng.random() < 0.4,
    }


MOTS_CANDIDATURE = [
    "Bonjour, je suis très intéressé(e) par votre bien. Je peux visiter cette semaine.",
    "Bonsoir, le logement est-il toujours disponible ? Je travaille à {lieu}.",
    "Salam, je cherche pour ma petite famille, le quartier me convient bien.",
    "Bonjour, je peux payer 3 mois d'avance. Quand peut-on visiter ?",
]
MOTS_LOCATAIRE = [
    "Merci pour votre réponse. Samedi matin vous irait pour la visite ?",
    "Y a-t-il du courant EDG toute la journée ou seulement le groupe ?",
    "Je serai là à l'heure. Faut-il apporter une copie de ma pièce ?",
    "La caution est-elle négociable ?",
]
MOTS_BAILLEUR = [
    "Bonjour, oui le bien est disponible. Passez samedi à 10 h.",
    "Le gardien vous fera visiter, il s'appelle Fodé.",
    "La caution est de deux mois, non négociable.",
    "Merci, à bientôt pour la visite.",
]
COMMENTAIRES = {
    5: ["Tout s'est très bien passé, je recommande.", "Très sérieux, merci !"],
    4: ["Bonne expérience, quelques retards de réponse."],
    3: ["Correct, sans plus."],
    2: ["Communication difficile."],
    1: ["Ne s'est pas présenté à la visite."],
}
