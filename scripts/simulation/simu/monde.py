"""Le petit monde simulé : qui existe, ce qu'il fait, tour après tour.

Chaque « jour » simulé, chaque faux utilisateur se connecte ou non (selon son
assiduité), puis agit selon son rôle :

- locataire : complète son dossier, vérifie son téléphone, dépose sa pièce
  d'identité, cherche, met en favori, candidate, discute, propose une visite,
  confirme la location, laisse un avis ;
- propriétaire : vérifie son téléphone, publie ses biens avec photo, trie
  les candidatures (accepte ou refuse selon son exigence et le dossier),
  répond aux messages, déclare la location conclue, laisse un avis ;
- administrateur : valide ou refuse les pièces d'identité et de revenus.

Le temps de l'API est le vrai temps : un « jour » simulé est un tour, pas
24 heures. Les visites sont donc fixées dans le futur réel.
"""
from __future__ import annotations

import random
import struct
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import personas as P
from .client import ClientTcheyna, Journal


def image_png(rng: random.Random, largeur: int = 320, hauteur: int = 240) -> bytes:
    """Une image PNG valide, unie, d'une couleur au hasard (sans Pillow).

    L'API ré-encode et vérifie les photos et les pièces : il faut une vraie
    image, pas des octets quelconques.
    """
    r, g, b = (rng.randrange(256) for _ in range(3))
    ligne = b"\x00" + bytes((r, g, b)) * largeur
    return _png(largeur, hauteur, ligne * hauteur)


def image_piece(rng: random.Random, largeur: int = 1200, hauteur: int = 800) -> bytes:
    """Fausse photo de pièce d'identité : fond clair, lignes de « texte » nettes.

    L'API refuse une photo trop petite, trop sombre ou floue (variance du
    laplacien, services/qualite_piece.py) : une image unie serait jugée
    floue. Des traits sombres de quelques pixels sur fond clair passent,
    comme une vraie carte bien photographiée. Aucun vrai document n'est imité.
    """
    fond = bytes((214, 208, 192))
    encre = bytes((30, 34, 48))
    lignes_texte = []
    for _ in range(8):
        pixels = bytearray(fond * largeur)
        x = rng.randint(60, 120)
        while x < largeur - 80:
            run = rng.randint(3, 9)
            for xx in range(x, min(x + run, largeur - 80)):
                pixels[xx * 3:xx * 3 + 3] = encre
            x += run + rng.randint(2, 7) + (rng.random() < 0.15) * 14
        lignes_texte.append(bytes(pixels))
    vide = fond * largeur
    brut = bytearray()
    for y in range(hauteur):
        dans_le_texte = 40 <= y < hauteur - 40 and y % 28 < 12
        ligne = lignes_texte[y // 28 % len(lignes_texte)] if dans_le_texte else vide
        brut += b"\x00" + ligne
    return _png(largeur, hauteur, bytes(brut))


def _png(largeur: int, hauteur: int, brut: bytes) -> bytes:
    def bloc(type_: bytes, donnees: bytes) -> bytes:
        return (struct.pack(">I", len(donnees)) + type_ + donnees
                + struct.pack(">I", zlib.crc32(type_ + donnees) & 0xFFFFFFFF))

    entete = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", entete)
            + bloc(b"IDAT", zlib.compress(brut, 6)) + bloc(b"IEND", b""))


@dataclass
class Annonce:
    id: str
    proprietaire: str   # e-mail
    titre: str
    prix: int
    type_bien: str
    quartier: str


@dataclass
class Candidature:
    id: str
    locataire: str      # e-mail
    proprietaire: str   # e-mail
    annonce_id: str
    statut: str = "pending"
    visite: bool = False
    conclusion: str | None = None   # declaree | confirmee
    avis: set = field(default_factory=set)
    messages: int = 0


class Monde:
    def __init__(self, fabrique_session, base_url: str, rng: random.Random,
                 journal: Journal, personas: list[P.Persona],
                 admin: tuple[str, str] | None):
        """`fabrique_session()` rend une session HTTP neuve par utilisateur."""
        self.rng = rng
        self.journal = journal
        self.base_url = base_url
        self.fabrique_session = fabrique_session
        self.personas: dict[str, P.Persona] = {}
        self.clients: dict[str, ClientTcheyna] = {}
        self.annonces: dict[str, Annonce] = {}
        self.candidatures: dict[str, Candidature] = {}
        self.jour = 0
        for p in personas:
            self.ajouter(p)
        self.admin: ClientTcheyna | None = None
        self.admin_ids: tuple[str, str] | None = admin
        if admin:
            self.admin = ClientTcheyna(fabrique_session(), base_url, journal,
                                       "Admin Tcheyna", "admin", "198.19.0.1")

    def ajouter(self, p: P.Persona, session=None) -> ClientTcheyna:
        """Fait entrer un faux utilisateur dans le monde (session fournie par Locust)."""
        i = len(self.personas)
        # Adresses de la plage réservée aux tests 198.18.0.0/15 (RFC 2544).
        ip = f"198.18.{i // 250 % 256}.{i % 250 + 1}"
        self.personas[p.email] = p
        client = ClientTcheyna(session or self.fabrique_session(), self.base_url,
                               self.journal, p.nom_complet, p.role, ip)
        self.clients[p.email] = client
        return client

    # ─── Récit ─────────────────────────────────────────────────
    def dire(self, texte: str) -> None:
        self.journal.raconter(f"J{self.jour:02d} · {texte}")

    # ─── Comptes ───────────────────────────────────────────────
    def inscrire(self, p: P.Persona) -> bool:
        c = self.clients[p.email]
        code, corps = c.appeler("POST", "/api/auth/register", "inscription", json_corps={
            "email": p.email, "password": p.mot_de_passe, "full_name": p.nom_complet,
            "role": p.role, "phone": p.telephone, "pays": "Guinée",
            "ville": "Conakry", "quartier": p.quartier,
        })
        if code != 201 and code != 200:
            self.dire(f"❌ {p.nom_complet} n'arrive pas à s'inscrire ({code}).")
            return False
        c.jeton = corps.get("access_token")
        p.etat["id"] = (corps.get("user") or {}).get("id")
        self.journal.compter(f"inscrits_{p.role}")
        role = "locataire" if p.role == "tenant" else "propriétaire"
        self.dire(f"👋 {p.nom_complet} ({role}, {p.quartier}) s'inscrit.")
        return True

    def connecter(self, p: P.Persona) -> bool:
        c = self.clients[p.email]
        code, corps = c.appeler("POST", "/api/auth/login", "connexion", json_corps={
            "email": p.email, "password": p.mot_de_passe})
        if code == 200:
            c.jeton = corps.get("access_token")
            return True
        return False

    def connecter_admin(self) -> bool:
        if not self.admin or not self.admin_ids:
            return False
        code, corps = self.admin.appeler("POST", "/api/auth/login", "connexion",
                                         json_corps={"email": self.admin_ids[0],
                                                     "password": self.admin_ids[1]})
        if code == 200:
            self.admin.jeton = corps.get("access_token")
            return True
        self.dire(f"⚠️ L'administrateur ne peut pas se connecter ({code}).")
        return False

    def verifier_telephone(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        code, corps = c.appeler("POST", "/api/auth/send-otp", "envoi OTP",
                                json_corps={"phone": p.telephone})
        if code != 200:
            return
        otp = corps.get("debug_code") if isinstance(corps, dict) else None
        if not otp:
            self.dire("⚠️ Pas de code OTP renvoyé : l'API n'est pas en mode debug, "
                      "ou un vrai fournisseur SMS est configuré (à ne jamais faire ici).")
            return
        # Un utilisateur sur dix se trompe une fois de code.
        if self.rng.random() < 0.1:
            c.appeler("POST", "/api/auth/verify-otp", "code OTP erroné",
                      json_corps={"code": "000000" if otp != "000000" else "111111"},
                      refus_prevus=(400,))
        code, _ = c.appeler("POST", "/api/auth/verify-otp", "vérification OTP",
                            json_corps={"code": otp})
        if code == 200:
            p.etat["tel_verifie"] = True
            self.journal.compter(f"telephone_verifie_{p.role}")
            self.dire(f"📱 {p.nom_complet} vérifie son numéro.")

    # ─── Locataire ─────────────────────────────────────────────
    def completer_passeport(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        situation, employeur = p.metier or ("autre", None)
        garant = self.rng.random() < 0.4
        code, _ = c.appeler("POST", "/api/passport/", "passeport", json_corps={
            "revenu_mensuel": p.revenu, "devise": "GNF", "employeur": employeur,
            "situation_pro": situation, "a_un_garant": garant,
            "garant_nom": f"{self.rng.choice(P.PRENOMS)} {self.rng.choice(P.NOMS)}" if garant else None,
            "garant_revenu": (p.revenu or 0) * 2 if garant else None,
        })
        c.appeler("PUT", "/api/passport/preferences", "préférences", json_corps={
            "budget_max": p.budget_max, "budget_min": (p.budget_max or 0) // 3,
            "ville_souhaitee": "Conakry", "type_bien_souhaite": p.type_bien,
            "quartiers_souhaites": self.rng.sample(P.QUARTIERS, 3),
        })
        if code == 200:
            p.etat["passeport"] = True
            self.journal.compter("passeport_complete")
            self.dire(f"🗂️ {p.nom_complet} remplit son Passeport Locataire "
                      f"({situation}, {p.revenu:,} GNF/mois).".replace(",", " "))

    def deposer_pieces(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        ok = True
        for doc in ("cni_recto", "cni_verso"):
            code, _ = c.appeler(
                "POST", f"/api/passport/upload/{doc}", f"dépôt {doc}",
                fichiers={"file": (f"{doc}.png", image_piece(self.rng), "image/png")})
            ok = ok and code in (200, 201)
        if ok:
            p.etat["pieces"] = True
            self.journal.compter("cni_deposee")
            self.dire(f"🪪 {p.nom_complet} dépose sa pièce d'identité.")

    def chercher_et_candidater(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        params = {"ville": "Conakry", "prix_max": p.budget_max, "per_page": 12}
        if self.rng.random() < 0.6:
            params["type"] = p.type_bien
        code, corps = c.appeler("GET", "/api/listings/", "recherche", params=params)
        resultats = (corps.get("listings") or []) if code == 200 and isinstance(corps, dict) else []
        if self.rng.random() < 0.5:
            c.appeler("GET", "/api/listings/recommandations", "recommandations")
        if not resultats:
            # Élargit la recherche, comme un vrai utilisateur déçu.
            code, corps = c.appeler("GET", "/api/listings/", "recherche élargie",
                                    params={"ville": "Conakry"})
            resultats = (corps.get("listings") or []) if code == 200 and isinstance(corps, dict) else []
            self.journal.compter("recherche_vide")
        if not resultats:
            return
        self.journal.compter("recherche_avec_resultats")
        vues = self.rng.sample(resultats, min(len(resultats), self.rng.randint(1, 3)))
        for annonce in vues:
            c.appeler("GET", f"/api/listings/{annonce['id']}", "fiche annonce")
            if self.rng.random() < 0.3:
                c.appeler("POST", f"/api/favorites/{annonce['id']}", "favori",
                          refus_prevus=(409,))
        deja = p.etat.setdefault("candidatures", set())
        for annonce in vues:
            if annonce["id"] in deja or self.rng.random() > 0.6:
                continue
            message = self.rng.choice(P.MOTS_CANDIDATURE).format(lieu=self.rng.choice(P.QUARTIERS))
            code, corps = c.appeler("POST", "/api/matches/", "candidature",
                                    json_corps={"listing_id": annonce["id"], "message": message})
            # Après un 403 (numéro ou identité à vérifier), le locataire
            # pourra recandidater une fois vérifié.
            if code in (200, 201, 409):
                deja.add(annonce["id"])
            if code in (200, 201):
                m = corps.get("match") or corps
                proprio = self.annonces.get(annonce["id"])
                self.candidatures[m["id"]] = Candidature(
                    id=m["id"], locataire=p.email,
                    proprietaire=proprio.proprietaire if proprio else "",
                    annonce_id=annonce["id"])
                self.journal.compter("candidatures")
                self.dire(f"✉️ {p.nom_complet} candidate pour « {annonce.get('title') or annonce.get('title_fr')} ».")
            elif code == 403:
                self.journal.compter("candidature_bloquee_niveau")
                self.dire(f"🚧 {p.nom_complet} veut candidater mais doit d'abord "
                          f"vérifier son identité ({(corps or {}).get('error', '')[:60]}).")
            elif code == 409:
                self.journal.compter("candidature_refusee_409")

    # ─── Propriétaire ──────────────────────────────────────────
    def publier(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        corps_annonce = P.annonce(self.rng, p)
        code, corps = c.appeler("POST", "/api/listings/", "publication", json_corps=corps_annonce)
        if code == 403:
            self.journal.compter("publication_bloquee")
            self.dire(f"🚧 {p.nom_complet} ne peut pas encore publier : "
                      f"{(corps or {}).get('error', '')[:80]}")
            return
        if code != 201:
            return
        annonce = corps["listing"]
        self.annonces[annonce["id"]] = Annonce(
            id=annonce["id"], proprietaire=p.email, titre=corps_annonce["title_fr"],
            prix=corps_annonce["prix"], type_bien=corps_annonce["type_bien"],
            quartier=corps_annonce["quartier"])
        p.etat["publiees"] = p.etat.get("publiees", 0) + 1
        self.journal.compter("annonces_publiees")
        c.appeler("POST", f"/api/listings/{annonce['id']}/photos", "photo",
                  fichiers={"files": ("salon.png", image_png(self.rng, 640, 480), "image/png")})
        self.dire(f"🏠 {p.nom_complet} publie « {corps_annonce['title_fr']} » à "
                  f"{corps_annonce['prix']:,} GNF.".replace(",", " "))

    def trier_candidatures(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        code, corps = c.appeler("GET", "/api/matches/mes-demandes", "candidatures reçues",
                                params={"statut": "pending"})
        if code != 200:
            return
        self.synchroniser(p, corps.get("matches"))
        paiements = 0
        for m in corps.get("matches", []):
            if paiements >= 3:
                break  # assez payé pour aujourd'hui
            if self.rng.random() > p.serieux:
                continue  # laissera la candidature en attente : un classique
            score = m.get("score_compatibilite") or 0
            accepter = self.rng.random() > p.exigence * (1 - score / 100)
            statut = "accepted" if accepter else "rejected"
            code, corps_decision = c.appeler("PUT", f"/api/matches/{m['id']}/statut", "décision",
                                             json_corps={"statut": statut}, refus_prevus=(402,))
            if code == 402 and isinstance(corps_decision, dict):
                # Frais de mise en relation : le bailleur paie, puis la
                # confirmation du paiement accepte la candidature.
                paiements += 1
                if not self.payer_frais(p, m["id"]):
                    continue
            elif code != 200:
                continue
            cand = self.candidatures.get(m["id"])
            if cand:
                cand.statut = statut
            nom = (m.get("tenant") or {}).get("full_name") or "un locataire"
            if accepter:
                self.journal.compter("candidatures_acceptees")
                self.dire(f"✅ {p.nom_complet} accepte le dossier de {nom} (score {score}).")
            else:
                self.journal.compter("candidatures_refusees")
                self.dire(f"🙅 {p.nom_complet} refuse le dossier de {nom} (score {score}).")

    def payer_frais(self, p: P.Persona, match_id: str) -> bool:
        """Paie les frais de mise en relation via le faux CinetPay.

        Renvoie True si la candidature est acceptée à la fin. Un bailleur sur
        dix abandonne devant le montant ; un paiement sur vingt est refusé par
        l'opérateur (solde insuffisant).
        """
        c = self.clients[p.email]
        if self.rng.random() < 0.1:
            self.journal.compter("frais_abandonnes")
            self.dire(f"💸 {p.nom_complet} renonce à payer les frais de mise en relation.")
            return False
        code, corps = c.appeler("POST", "/api/payments/initier", "frais de mise en relation",
                                json_corps={"type_paiement": "frais_mise_en_relation",
                                            "match_id": match_id,
                                            "methode": self.rng.choice(["orange_money", "mtn_momo"])})
        url = corps.get("payment_url") if code == 200 and isinstance(corps, dict) else None
        if not url:
            if code == 200:
                self.dire("⚠️ Aucun lien de paiement : l'API ne parle pas au faux CinetPay "
                          "(lancez-la avec serveur_simulation.py).")
            return False
        issue = "REFUSED" if self.rng.random() < 0.05 else "ACCEPTED"
        code, _ = c.appeler("POST", url, "paiement Mobile Money", params={"issue": issue})
        if code != 200:
            return False
        code, corps = c.appeler("GET", f"/api/matches/{match_id}", "statut après paiement")
        statut = ((corps.get("match") or corps).get("status")
                  if code == 200 and isinstance(corps, dict) else None)
        if issue == "REFUSED":
            self.journal.compter("paiements_refuses")
            self.dire(f"📵 Le paiement Mobile Money de {p.nom_complet} est refusé (solde insuffisant).")
            return False
        self.journal.compter("frais_payes")
        if statut != "accepted":
            self.dire(f"⚠️ Frais payés par {p.nom_complet}, mais candidature « {statut} ».")
            return False
        return True

    # ─── Échanges entre les deux parties ───────────────────────
    def converser(self, p: P.Persona, cand: Candidature) -> None:
        c = self.clients[p.email]
        code, fil = c.appeler("GET", f"/api/messages/par-match/{cand.id}", "ouvrir le fil",
                              refus_prevus=(404,))
        if code != 200 or not isinstance(fil, dict):
            return
        conv_id = fil.get("id") or (fil.get("conversation") or {}).get("id")
        if not conv_id:
            return
        mots = P.MOTS_LOCATAIRE if p.role == "tenant" else P.MOTS_BAILLEUR
        code, _ = c.appeler("POST", f"/api/messages/conversations/{conv_id}", "message",
                            json_corps={"contenu": self.rng.choice(mots)})
        if code in (200, 201):
            cand.messages += 1
            self.journal.compter("messages")

    def proposer_visite(self, p: P.Persona, cand: Candidature) -> None:
        c = self.clients[p.email]
        quand = (datetime.now() + timedelta(days=self.rng.randint(1, 6))).replace(
            hour=self.rng.choice([9, 10, 11, 15, 16]), minute=0, second=0, microsecond=0)
        code, _ = c.appeler("PUT", f"/api/matches/{cand.id}/visite", "visite",
                            json_corps={"visite_date": quand.strftime("%Y-%m-%dT%H:%M")})
        if code == 200:
            cand.visite = True
            self.journal.compter("visites")
            self.dire(f"📅 {p.nom_complet} propose une visite le {quand:%d/%m à %H h}.")

    def conclure(self, p: P.Persona, cand: Candidature) -> None:
        c = self.clients[p.email]
        code, corps = c.appeler("PUT", f"/api/matches/{cand.id}/conclure", "conclusion")
        if code != 200:
            return
        etat = corps.get("conclusion")
        if etat == "declaree" and cand.conclusion is None:
            cand.conclusion = "declaree"
            self.journal.compter("conclusions_declarees")
            self.dire(f"🤝 {p.nom_complet} déclare la location conclue.")
        elif etat == "confirmee":
            cand.conclusion = "confirmee"
            cand.statut = "completed"
            self.journal.compter("locations_conclues")
            self.dire(f"🎉 {p.nom_complet} confirme : location conclue !")

    def noter(self, p: P.Persona, cand: Candidature) -> None:
        if p.email in cand.avis:
            return
        c = self.clients[p.email]
        note = self.rng.choices([5, 4, 3, 2, 1], weights=[45, 30, 12, 8, 5])[0]
        code, _ = c.appeler("POST", "/api/reviews/", "avis", json_corps={
            "match_id": cand.id, "note": note,
            "commentaire": self.rng.choice(P.COMMENTAIRES[note])})
        if code in (200, 201):
            cand.avis.add(p.email)
            self.journal.compter("avis")
            self.dire(f"⭐ {p.nom_complet} laisse un avis {note}/5.")

    def lire_notifications(self, p: P.Persona) -> None:
        c = self.clients[p.email]
        code, corps = c.appeler("GET", "/api/notifications/non-lues", "pastille")
        if code == 200 and self.rng.random() < 0.7:
            c.appeler("GET", "/api/notifications/", "notifications")
            c.appeler("PUT", "/api/notifications/tout-lire", "tout lire")

    # ─── Administration ────────────────────────────────────────
    def moderer(self) -> None:
        if not self.admin or not self.admin.jeton:
            return
        a = self.admin
        code, corps = a.appeler("GET", "/api/admin/cni-pending", "pièces en attente")
        en_attente = corps if isinstance(corps, list) else []
        for element in en_attente[:25]:
            u = element.get("user", element) if isinstance(element, dict) else None
            if not isinstance(u, dict) or "id" not in u:
                continue
            approuve = self.rng.random() < 0.85
            code, _ = a.appeler("PUT", f"/api/admin/verify-cni/{u['id']}", "décision CNI",
                                json_corps={"approuve": approuve,
                                            "motif": None if approuve else "Photo floue, merci de recommencer."})
            if code == 200:
                self.journal.compter("cni_validees" if approuve else "cni_refusees")
                self.dire(f"🛡️ L'admin {'valide' if approuve else 'refuse'} la pièce de "
                          f"{u.get('full_name', 'un utilisateur')}.")
        a.appeler("GET", "/api/admin/stats", "statistiques")
        code, corps = a.appeler("GET", "/api/admin/paiements-a-rembourser", "remboursements")
        if code == 200:
            liste = corps if isinstance(corps, list) else (corps.get("paiements") or [])
            self.journal.compteurs["a_rembourser_en_attente"] = len(liste)

    # ─── Un tour complet ───────────────────────────────────────
    def tour(self) -> None:
        self.jour += 1
        ordre = list(self.personas.values())
        self.rng.shuffle(ordre)
        for p in ordre:
            if not p.etat.get("inscrit"):
                # Tout le monde ne s'inscrit pas le premier jour.
                if self.rng.random() < 0.6 or self.jour >= 3:
                    p.etat["inscrit"] = self.inscrire(p)
                continue
            if self.rng.random() > p.assiduite:
                continue
            if not self.connecter(p):
                continue
            self.lire_notifications(p)
            if p.role == "tenant":
                self.tour_locataire(p)
            else:
                self.tour_proprietaire(p)
        if self.admin and self.connecter_admin():
            self.moderer()

    def _mes_candidatures(self, p: P.Persona) -> list[Candidature]:
        cle = "locataire" if p.role == "tenant" else "proprietaire"
        return [c for c in self.candidatures.values() if getattr(c, cle) == p.email]

    def tour_locataire(self, p: P.Persona) -> None:
        if not p.etat.get("tel_verifie") and self.rng.random() < p.serieux:
            self.verifier_telephone(p)
        if not p.etat.get("passeport") and self.rng.random() < p.serieux:
            self.completer_passeport(p)
        if (p.etat.get("tel_verifie") and not p.etat.get("pieces")
                and self.rng.random() < p.serieux * 0.6):
            self.deposer_pieces(p)
        self.chercher_et_candidater(p)
        self.suivre(p)

    def tour_proprietaire(self, p: P.Persona) -> None:
        if not p.etat.get("tel_verifie") and self.rng.random() < p.serieux + 0.2:
            self.verifier_telephone(p)
        if p.etat.get("publiees", 0) < p.nb_biens and self.rng.random() < 0.7:
            self.publier(p)
        self.trier_candidatures(p)
        self.suivre(p)

    def synchroniser(self, p: P.Persona, matches: list) -> None:
        """Met à jour l'état connu des candidatures depuis ce que l'API affiche.

        Le serveur peut changer une candidature sans que l'utilisateur agisse :
        paiement confirmé, autres candidats refusés quand le bien est loué…
        Comme un vrai utilisateur, on se fie à l'écran, pas à sa mémoire.
        """
        for m in matches or []:
            cand = self.candidatures.get(m.get("id"))
            if cand is None:
                continue
            statut = m.get("status")
            if statut and statut != cand.statut and cand.statut != "completed":
                if statut == "rejected" and cand.statut == "accepted":
                    self.journal.compter("acceptations_annulees_par_le_serveur")
                cand.statut = statut
            if statut == "completed":
                cand.conclusion = "confirmee"

    def suivre(self, p: P.Persona) -> None:
        """Fait avancer les candidatures acceptées : messages, visite, conclusion, avis."""
        c = self.clients[p.email]
        if p.role == "tenant":
            code, corps = c.appeler("GET", "/api/matches/mes-candidatures", "suivi candidatures")
        else:
            code, corps = c.appeler("GET", "/api/matches/mes-demandes", "suivi demandes")
        if code == 200 and isinstance(corps, dict):
            self.synchroniser(p, corps.get("matches"))
        for cand in self._mes_candidatures(p):
            if cand.statut not in ("accepted", "completed"):
                continue
            if cand.statut == "accepted":
                if self.rng.random() < p.serieux:
                    self.converser(p, cand)
                if not cand.visite and cand.messages >= 1 and self.rng.random() < 0.5:
                    self.proposer_visite(p, cand)
                elif cand.visite and self.rng.random() < 0.35:
                    self.conclure(p, cand)
            elif cand.conclusion == "confirmee" and self.rng.random() < p.serieux:
                self.noter(p, cand)
