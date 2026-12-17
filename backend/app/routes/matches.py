"""
routes/matches.py — Mise en relation bidirectionnelle.

Cycle de vie : le locataire candidate (`pending`) → le propriétaire accepte
(`accepted`, ce qui ouvre la messagerie) ou refuse (`rejected`) → une partie
déclare la location conclue, l'autre la confirme (ou d'office à J+7) : elle est
conclue (`completed`, ce qui ouvre les avis croisés).

Location (D1) : l'acceptation exige les frais de mise en relation. La
candidature reste `pending` jusqu'à la confirmation du paiement, qui
l'accepte (`routes.payments._confirmer` → `accepter_candidature`).
"""
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import select

from app import db
from app.models import (
    DELAI_CONFIRMATION_CONCLUSION,
    Conversation,
    Listing,
    Match,
    User,
    abonnements_passeport,
)
from app.routes import current_user_required, role_required
from app.routes.listings import _annonce_verrouillee
from app.routes.payments import (
    frais_regles,
    refus_acceptation_sans_frais,
    rembourser_frais_ecartes,
)
from app.schemas import valider_corps
from app.schemas.matches import Candidature, DecisionCandidature, Visite
from app.services import donnees_personnelles as dp
from app.services import notifications as notify
from app.services.acces import locataires_ouverts, passeport_pour, profil_suggestion
from app.services.matching import score_compatibilite

matches_bp = Blueprint("matches", __name__)

# Un locataire doit être au moins « Basique » (téléphone vérifié) pour candidater,
# et « Identifié » (CNI validée) pour candidater à une annonce certifiée.
NIVEAU_MIN_CANDIDATURE = 1
NIVEAU_MIN_ANNONCE_CERTIFIEE = 2

# D7 : au plus 5 candidatures actives (en attente ou acceptées) par locataire.
# Un refus, un retrait ou la conclusion libèrent une place.
PLAFOND_CANDIDATURES_ACTIVES = 5
STATUTS_CANDIDATURE_ACTIVE = ("pending", "accepted")

# Lot 2.5 suite : rappel à la partie qui n'a pas répondu, la veille de la
# confirmation d'office d'une conclusion déclarée.
DELAI_RAPPEL_CONCLUSION = timedelta(days=1)


# ─── POST /api/matches ───────────────────────────────────────

@matches_bp.route("/", methods=["POST"])
@role_required("tenant")
@valider_corps(Candidature)
def create_match(current_user, corps):
    listing_id = corps.listing_id

    niveau = current_user.trust_level or 0
    if niveau < NIVEAU_MIN_CANDIDATURE:
        return jsonify({
            "error": "Vérifiez votre numéro de téléphone pour pouvoir candidater",
            "action_requise": "verifier_telephone",
        }), 403

    Listing.query.get_or_404(listing_id)
    # Annonce relue sous verrou (toujours l'annonce avant la candidature) :
    # une candidature ne se glisse pas pendant un changement de type de
    # transaction (`listings.update_listing`, D1).
    listing = _annonce_verrouillee(listing_id)

    if listing.status != "active" or not listing.is_visible:
        return jsonify({"error": "Cette annonce n'est plus disponible"}), 400

    # Constat 1 (lot 1.23) : le compte du bailleur a pu être désactivé avant
    # que ses annonces soient retirées avec lui.
    bailleur = db.session.get(User, listing.landlord_id)
    if bailleur is None or not bailleur.is_active:
        return jsonify({"error": "Cette annonce n'est plus disponible"}), 400

    if listing.landlord_id == current_user.id:
        return jsonify({"error": "Vous ne pouvez pas candidater à votre propre annonce"}), 400

    if listing.is_certified and niveau < NIVEAU_MIN_ANNONCE_CERTIFIEE:
        return jsonify({
            "error": "Les annonces certifiées demandent une identité vérifiée (niveau 2)",
            "action_requise": "verifier_identite",
        }), 403

    if Match.query.filter_by(tenant_id=current_user.id, listing_id=listing_id).first():
        return jsonify({"error": "Vous avez déjà candidaté pour cette annonce"}), 409

    # Verrou sur la ligne du compte (PostgreSQL ; sans effet sur SQLite) : deux
    # candidatures simultanées ne franchissent pas le plafond ensemble.
    current_user = (User.query.filter_by(id=current_user.id)
                    .with_for_update().populate_existing().one())
    actives = Match.query.filter(Match.tenant_id == current_user.id,
                                 Match.status.in_(STATUTS_CANDIDATURE_ACTIVE)).count()
    if actives >= PLAFOND_CANDIDATURES_ACTIVES:
        return jsonify({
            "error": (f"Vous avez déjà {PLAFOND_CANDIDATURES_ACTIVES} candidatures en cours, "
                      "le maximum. Retirez-en une depuis « Mes candidatures » pour "
                      "candidater ici. Une place se libère aussi quand une candidature "
                      "est refusée ou qu'une location est conclue."),
            "code": "plafond_candidatures",
            "plafond": PLAFOND_CANDIDATURES_ACTIVES,
        }), 409

    score, _ = score_compatibilite(current_user.passport, listing, current_user)

    match = Match(
        tenant_id=current_user.id,
        listing_id=listing_id,
        message=corps.message or None,
        score_compatibilite=score,
    )
    db.session.add(match)
    # L'identifiant n'est attribué qu'à l'écriture : sans flush, le lien de la
    # notification pointerait vers une candidature « None ».
    db.session.flush()

    notify.nouvelle_candidature(
        listing.landlord_id, current_user.full_name, listing.title_fr, match.id
    )
    db.session.commit()

    return jsonify({"message": "Candidature envoyée",
                    "match": match.to_dict(viewer=current_user)}), 201


# ─── GET /api/matches/mes-candidatures ───────────────────────

@matches_bp.route("/mes-candidatures", methods=["GET"])
@role_required("tenant")
def mes_candidatures(current_user):
    """Côté locataire : le suivi de ses candidatures."""
    lang = request.args.get("lang", "fr")
    query = Match.query.filter_by(tenant_id=current_user.id)
    if statut := request.args.get("statut"):
        query = query.filter_by(status=statut)

    matches = query.order_by(Match.created_at.desc()).all()

    return jsonify({
        "matches": [m.to_dict(lang=lang, viewer=current_user) for m in matches],
        "stats": {
            "total":     len(matches),
            "en_attente": sum(1 for m in matches if m.status == "pending"),
            "acceptees":  sum(1 for m in matches if m.status == "accepted"),
            "refusees":   sum(1 for m in matches if m.status == "rejected"),
            "conclues":   sum(1 for m in matches if m.status == "completed"),
        },
    }), 200


# ─── GET /api/matches/mes-demandes ───────────────────────────

@matches_bp.route("/mes-demandes", methods=["GET"])
@role_required("landlord", "agency")
def mes_demandes(current_user):
    """Côté propriétaire : les candidatures reçues, les meilleurs dossiers d'abord."""
    lang = request.args.get("lang", "fr")
    listing_ids = [annonce.id for annonce in current_user.listings]
    if not listing_ids:
        return jsonify({"matches": [], "stats": {"total": 0, "en_attente": 0,
                                                 "acceptees": 0, "conclues": 0}}), 200

    query = Match.query.filter(Match.listing_id.in_(listing_ids))
    if statut := request.args.get("statut"):
        query = query.filter(Match.status == statut)
    if listing_id := request.args.get("listing_id"):
        query = query.filter(Match.listing_id == listing_id)

    matches = query.order_by(Match.created_at.desc()).all()

    # Le propriétaire voit le dossier du candidat, sans ses données
    # bancaires, tant que la règle d'accès l'y autorise (candidature refusée
    # ou retirée : plus de dossier). Règle précalculée en une requête.
    niveau_passeport = locataires_ouverts(current_user)
    resultats = []
    for match in matches:
        data = match.to_dict(lang=lang, viewer=current_user)
        data["passeport"] = passeport_pour(current_user, match.tenant,
                                           niveau=niveau_passeport(match.tenant))
        resultats.append(data)

    resultats.sort(
        key=lambda d: (d.get("score_compatibilite") or 0,
                       (d.get("passeport") or {}).get("score", 0)),
        reverse=True,
    )

    return jsonify({
        "matches": resultats,
        "stats": {
            "total":      len(matches),
            "en_attente": sum(1 for m in matches if m.status == "pending"),
            "acceptees":  sum(1 for m in matches if m.status == "accepted"),
            "conclues":   sum(1 for m in matches if m.status == "completed"),
        },
    }), 200


# ─── GET /api/matches/candidats-suggeres ─────────────────────

@matches_bp.route("/candidats-suggeres", methods=["GET"])
@role_required("landlord", "agency")
def candidats_suggeres(current_user):
    """Locataires vérifiés dont le profil correspond à une annonce donnée.

    C'est la face « propriétaire » du matching : au lieu d'attendre des
    candidatures, le bailleur voit qui, dans la base vérifiée, cherche
    exactement son bien.
    """
    listing_id = request.args.get("listing_id")
    if not listing_id:
        return jsonify({"error": "listing_id requis"}), 400

    listing = Listing.query.get_or_404(listing_id)
    if listing.landlord_id != current_user.id:
        return jsonify({"error": "Cette annonce ne vous appartient pas"}), 403

    limite = min(request.args.get("limite", 10, type=int), 30)
    deja_candidats = {m.tenant_id for m in listing.matches}

    # On ne suggère que des locataires ayant au moins le téléphone vérifié.
    locataires = (User.query
                  .filter(User.role == "tenant",
                          User.is_active.is_(True),
                          User.trust_level >= NIVEAU_MIN_CANDIDATURE)
                  .limit(200).all())
    abonnes = abonnements_passeport([locataire.id for locataire in locataires])

    suggestions = []
    for locataire in locataires:
        if locataire.id in deja_candidats:
            continue
        score, details = score_compatibilite(locataire.passport, listing, locataire)
        if score < 50:  # en dessous, la suggestion ferait perdre du temps
            continue
        # Version réduite : ce locataire n'a pas candidaté (services.acces).
        suggestions.append(profil_suggestion(locataire, score, details,
                                             locataire.id in abonnes))

    # Parmi les dossiers déjà jugés compatibles, les abonnés Passeport passent
    # devant : c'est la mise en avant qu'ils ont payée. L'interface l'indique
    # au propriétaire, pour qu'il ne la confonde pas avec un meilleur score.
    suggestions.sort(key=lambda s: (s["abonne_passeport"], s["score_compatibilite"]),
                     reverse=True)

    return jsonify({"candidats": suggestions[:limite], "total": len(suggestions)}), 200


# ─── GET /api/matches/<id> ───────────────────────────────────

@matches_bp.route("/<string:match_id>", methods=["GET"])
@current_user_required
def get_match(current_user, match_id):
    match = Match.query.get_or_404(match_id)

    est_locataire = match.tenant_id == current_user.id
    est_bailleur = match.listing and match.listing.landlord_id == current_user.id
    if not (est_locataire or est_bailleur or current_user.role == "admin"):
        # Même réponse qu'une candidature inexistante : pas d'oracle.
        return jsonify({"error": "Ressource introuvable", "details": []}), 404

    data = match.to_dict(lang=request.args.get("lang", "fr"), viewer=current_user)
    # Le locataire et l'admin voient le passeport complet, le bailleur la
    # version publique tant que la règle d'accès l'y autorise.
    passeport = passeport_pour(current_user, match.tenant)
    if passeport is not None:
        data["passeport"] = passeport
    return jsonify(data), 200


# ─── PUT /api/matches/<id>/statut ────────────────────────────

def accepter_candidature(match):
    """Accepte `match` : ouvre la conversation privée entre les deux parties
    et prévient le locataire. Ne valide pas la transaction.

    Appelée par la décision du bailleur quand rien n'est à payer (vente), et
    par la confirmation des frais de mise en relation (location, D1).
    """
    match.status = "accepted"
    if not match.conversation:
        db.session.add(Conversation(
            match_id=match.id,
            tenant_id=match.tenant_id,
            landlord_id=match.listing.landlord_id,
        ))
    notify.candidature_traitee(match.tenant_id, True, match.listing.title_fr, match.id)


def _requete_candidature_verrouillee(match_id):
    """Relecture de la candidature sous verrou de ligne (`FOR NO KEY UPDATE`),
    comme `payments._verrouiller_service` : une décision du bailleur et la
    confirmation des frais de mise en relation se sérialisent, et aucune
    n'écrase l'autre sur la foi d'un statut périmé.

    Ordre des verrous, partout : l'annonce (`FOR UPDATE`) PUIS la
    candidature, sans quoi deux requêtes croisées s'interbloqueraient. En
    PostgreSQL, `FOR UPDATE` et `FOR NO KEY UPDATE` sur une même ligne
    s'excluent mutuellement : ces verrous sérialisent bien les routes entre
    elles."""
    return (select(Match).where(Match.id == match_id)
            .with_for_update(key_share=True).execution_options(populate_existing=True))


@matches_bp.route("/<string:match_id>/statut", methods=["PUT"])
@role_required("landlord", "agency")
@valider_corps(DecisionCandidature)
def update_match_status(current_user, match_id, corps):
    """Le propriétaire accepte ou refuse une candidature.

    Une acceptation ouvre la conversation privée entre les deux parties. Sur
    une location, elle attend les frais de mise en relation (402) : la
    candidature reste en attente et le locataire n'est prévenu de rien.
    """
    match = Match.query.get_or_404(match_id)
    if not match.listing or match.listing.landlord_id != current_user.id:
        return jsonify({"error": "Non autorisé"}), 403
    # L'annonce d'abord (son type décide des frais), puis la candidature.
    _annonce_verrouillee(match.listing_id)
    match = db.session.execute(_requete_candidature_verrouillee(match_id)).scalar_one()

    statut = corps.statut

    if match.status not in ("pending", "accepted"):
        return jsonify({"error": f"Candidature déjà « {match.status} »"}), 409

    rembourses = []
    if statut == "accepted":
        refus = refus_acceptation_sans_frais(match)
        if refus:
            return jsonify(refus[0]), refus[1]
        accepter_candidature(match)
    else:
        match.status = statut
        notify.candidature_traitee(match.tenant_id, False, match.listing.title_fr, match.id)
        # Refus après paiement des frais : remboursés (décision du 27/10/2026).
        rembourses = rembourser_frais_ecartes(match)
    db.session.commit()

    if statut == "accepted":
        message = "Candidature acceptée — la messagerie est ouverte"
    elif rembourses:
        message = ("Candidature refusée. Les frais de mise en relation réglés vous seront "
                   "remboursés par l'équipe Tcheyna.")
    else:
        message = "Candidature refusée"
    return jsonify({
        "message": message,
        "match": match.to_dict(viewer=current_user),
        "frais_a_rembourser": [p.to_dict() for p in rembourses],
    }), 200


# ─── PUT /api/matches/<id>/visite ────────────────────────────

@matches_bp.route("/<string:match_id>/visite", methods=["PUT"])
@current_user_required
@valider_corps(Visite)
def planifier_visite(current_user, match_id, corps):
    """Fixe la date de visite. Les deux parties peuvent la proposer."""
    match = Match.query.get_or_404(match_id)

    autorise = (match.tenant_id == current_user.id
                or (match.listing and match.listing.landlord_id == current_user.id))
    if not autorise:
        return jsonify({"error": "Non autorisé"}), 403

    if match.status != "accepted":
        return jsonify({"error": "La candidature doit être acceptée avant de planifier une visite"}), 400

    match.visite_date = corps.visite_date

    autre_id = (match.listing.landlord_id if current_user.id == match.tenant_id
                else match.tenant_id)
    notify.notifier(
        autre_id, "nouveau_message", "Visite planifiée",
        f"{current_user.full_name} propose une visite le "
        f"{match.visite_date.strftime('%d/%m/%Y à %H:%M')}.",
        f"/messages/{match.id}",
    )
    db.session.commit()

    return jsonify({"message": "Visite planifiée", "match": match.to_dict(viewer=current_user)}), 200


# ─── Conclusion : déclarée par une partie, confirmée par l'autre ──
#
# Lot 2.5 suite (D8, audit du 20/10/2026). Une partie déclare la location
# conclue ; l'autre la confirme (même route) ou la conteste. Sans réponse,
# la tâche nocturne la confirme d'office à J+7 (`DELAI_CONFIRMATION_CONCLUSION`),
# après un rappel la veille. Seule la confirmation conclut : statut
# `completed`, annonce `matched`, autres candidatures refusées, avis ouverts
# pendant 30 jours à partir de `completed_at`. Un bailleur ne peut donc plus
# fabriquer seul une location « conclue » pour obtenir ou donner des avis.

DECISION_CONCLUSION_CONTESTEE = "conclusion_contestee"


def _parties(match):
    """(bailleur_id, locataire_id) de la candidature."""
    return (match.listing.landlord_id if match.listing else None), match.tenant_id


def _candidature_conclusion_verrouillee(match_id, current_user):
    """La candidature relue sous verrou, avec l'annonce verrouillée avant
    elle (même ordre que partout ailleurs, sans quoi deux requêtes croisées
    s'interbloqueraient ; une remise en ligne simultanée, qui prend le même
    verrou, ne peut ni s'intercaler ni écraser « matched »).

    Retourne (candidature, None) ou (None, réponse d'erreur). Un compte qui
    n'est pas partie à la candidature reçoit 403, comme avant."""
    match = Match.query.get_or_404(match_id)
    bailleur_id, locataire_id = _parties(match)
    if current_user.id not in (bailleur_id, locataire_id):
        return None, (jsonify({"error": "Non autorisé"}), 403)
    _annonce_verrouillee(match.listing_id)
    match = db.session.execute(_requete_candidature_verrouillee(match_id)).scalar_one()
    return match, None


def _reponse_conclusion(match, current_user, message, conclusion, code=200):
    return jsonify({
        "message": message,
        "conclusion": conclusion,
        "match": match.to_dict(viewer=current_user),
        "commission": match.commission,
        "devise": match.listing.devise,
    }), code


def confirmer_conclusion(match, maintenant):
    """Conclut la location : la candidature passe `completed`, l'annonce sort
    du marché, les autres candidats sont libérés, les deux parties peuvent se
    noter pendant 30 jours. Ne valide pas la transaction.

    L'appelant tient les verrous de l'annonce puis de la candidature, et a
    vérifié qu'elle est acceptée avec une conclusion déclarée."""
    match.status = "completed"
    match.completed_at = maintenant
    # Une annonce retirée entre-temps par son propriétaire (« closed »,
    # invisible) le reste : la passer « matched » la remettrait en vue.
    # La candidature conclue suffit à la dire conclue (`listings._conclue`).
    if match.listing.status == "active":
        match.listing.status = "matched"

    # Les autres candidats sont libérés plutôt que laissés sans réponse.
    autres = Match.query.filter(Match.listing_id == match.listing_id,
                                Match.id != match.id,
                                Match.status.in_(STATUTS_CANDIDATURE_ACTIVE)).all()
    for autre in autres:
        autre.status = "rejected"
        notify.candidature_traitee(autre.tenant_id, False, match.listing.title_fr, autre.id)
        # Le bailleur écarte ces candidatures en concluant avec un autre :
        # des frais réglés sur l'une d'elles sont remboursés (27/10/2026).
        rembourser_frais_ecartes(autre)

    bailleur_id, locataire_id = _parties(match)
    notify.conclusion_confirmee(locataire_id, match, "le propriétaire")
    notify.conclusion_confirmee(bailleur_id, match, "le locataire")


@matches_bp.route("/<string:match_id>/conclure", methods=["PUT"])
@role_required("landlord", "agency", "tenant")
def conclure_location(current_user, match_id):
    """Déclare la location conclue, ou confirme la déclaration de l'autre partie.

    • aucune déclaration : celle de l'appelant est enregistrée, l'autre partie
      est prévenue (`conclusion: "declaree"`) ;
    • déjà déclarée par l'appelant : rien ne change (idempotent) ;
    • déclarée par l'autre partie : la location est conclue
      (`conclusion: "confirmee"`).
    """
    match, refus = _candidature_conclusion_verrouillee(match_id, current_user)
    if refus:
        return refus

    if match.status != "accepted":
        return jsonify({"error": "Seule une candidature acceptée peut être conclue"}), 400

    maintenant = datetime.utcnow()
    if match.conclusion_declaree_par is None:
        match.conclusion_declaree_par = current_user.id
        match.conclusion_declaree_le = maintenant
        match.conclusion_rappel_le = None
        bailleur_id, locataire_id = _parties(match)
        autre_id = locataire_id if current_user.id == bailleur_id else bailleur_id
        notify.conclusion_declaree(autre_id, current_user.full_name, match,
                                   maintenant + DELAI_CONFIRMATION_CONCLUSION)
        db.session.commit()
        return _reponse_conclusion(
            match, current_user,
            "Location déclarée conclue : l'autre partie a 7 jours pour la confirmer "
            "ou la contester.", "declaree")

    if match.conclusion_declaree_par == current_user.id:
        db.session.rollback()
        return _reponse_conclusion(
            match, current_user,
            "Location déjà déclarée conclue : en attente de l'autre partie.", "declaree")

    confirmer_conclusion(match, maintenant)
    db.session.commit()
    return _reponse_conclusion(match, current_user, "Location conclue", "confirmee")


@matches_bp.route("/<string:match_id>/contester", methods=["PUT"])
@role_required("landlord", "agency", "tenant")
def contester_conclusion(current_user, match_id):
    """La partie qui n'a pas déclaré la conclusion la conteste : la
    déclaration est effacée, la candidature reste acceptée (sans arbitrage),
    le déclarant est prévenu. Chaque contestation est consignée au journal :
    des déclarations et contestations répétées s'y lisent."""
    match, refus = _candidature_conclusion_verrouillee(match_id, current_user)
    if refus:
        return refus

    if match.status != "accepted" or match.conclusion_declaree_par is None:
        db.session.rollback()
        return jsonify({"error": "Aucune conclusion en attente sur cette candidature"}), 409
    if match.conclusion_declaree_par == current_user.id:
        db.session.rollback()
        return jsonify({"error": "Vous ne pouvez pas contester votre propre déclaration"}), 403

    declarant_id = match.conclusion_declaree_par
    declaree_le = match.conclusion_declaree_le
    match.conclusion_declaree_par = None
    match.conclusion_declaree_le = None
    match.conclusion_rappel_le = None
    dp.consigner(current_user, match.id, "candidature", DECISION_CONCLUSION_CONTESTEE,
                 f"Conclusion déclarée le {declaree_le:%d/%m/%Y}")
    notify.conclusion_contestee(declarant_id, current_user.full_name, match)
    db.session.commit()
    return jsonify({
        "message": "Conclusion contestée : la candidature reste acceptée.",
        "match": match.to_dict(viewer=current_user),
    }), 200


def confirmer_conclusions_echues(maintenant=None, budget=None):
    """Rappelle, puis confirme d'office, les conclusions laissées sans
    réponse. Retourne (rappels envoyés, conclusions confirmées, échecs).

    Faite pour la tâche nocturne et `flask candidatures confirmer-conclusions` :
      • rappel : dès la veille de l'échéance (déclaration + 6 jours), une seule
        fois par déclaration (`conclusion_rappel_le`) ;
      • confirmation : à l'échéance (déclaration + 7 jours). La candidature est
        relue sous verrou : une contestation, un retrait ou un refus arrivés
        depuis la lecture l'emportent.

    Une candidature en erreur est annulée (rollback), journalisée et comptée
    en échec : elle ne bloque pas les suivantes.

    `budget` (tâches nocturnes, lot 1.25) épuisé : les candidatures
    restantes attendent le passage suivant."""
    maintenant = maintenant or datetime.utcnow()
    debut_rappel = maintenant - DELAI_CONFIRMATION_CONCLUSION + DELAI_RAPPEL_CONCLUSION
    echues = (Match.query
              .filter(Match.status == "accepted",
                      Match.conclusion_declaree_le.isnot(None),
                      Match.conclusion_declaree_le <= debut_rappel)
              .order_by(Match.conclusion_declaree_le, Match.id)
              .with_entities(Match.id)
              .all())

    rappels = confirmations = echecs = 0
    for (match_id,) in echues:
        if budget is not None and not budget.reste():
            break
        try:
            resultat = _traiter_conclusion_echue(match_id, maintenant)
        except Exception:  # une candidature ne doit pas bloquer les suivantes
            db.session.rollback()
            current_app.logger.exception("Confirmation de la conclusion %s en échec", match_id)
            echecs += 1
            continue
        if resultat == "rappel":
            rappels += 1
        elif resultat == "confirmee":
            confirmations += 1
    return rappels, confirmations, echecs


def _traiter_conclusion_echue(match_id, maintenant):
    """Une candidature de `confirmer_conclusions_echues`, sous verrou et dans
    sa propre transaction. Retourne « rappel », « confirmee » ou None."""
    match = db.session.get(Match, match_id)
    if match is None:
        return None
    _annonce_verrouillee(match.listing_id)
    match = db.session.execute(_requete_candidature_verrouillee(match_id)).scalar_one()
    if match.status != "accepted" or match.conclusion_declaree_le is None:
        db.session.rollback()
        return None

    echeance = match.conclusion_declaree_le + DELAI_CONFIRMATION_CONCLUSION
    if maintenant >= echeance:
        confirmer_conclusion(match, maintenant)
        db.session.commit()
        return "confirmee"

    if match.conclusion_rappel_le is None and maintenant >= echeance - DELAI_RAPPEL_CONCLUSION:
        bailleur_id, locataire_id = _parties(match)
        autre_id = (locataire_id if match.conclusion_declaree_par == bailleur_id
                    else bailleur_id)
        notif = notify.conclusion_rappel(autre_id, match, echeance)
        # Date simulée par les tests ; en production, c'est maintenant.
        notif.created_at = maintenant
        match.conclusion_rappel_le = maintenant
        db.session.commit()
        return "rappel"

    db.session.rollback()
    return None


# ─── DELETE /api/matches/<id> ────────────────────────────────

@matches_bp.route("/<string:match_id>", methods=["DELETE"])
@role_required("tenant")
def retirer_candidature(current_user, match_id):
    match = Match.query.get_or_404(match_id)
    if match.tenant_id != current_user.id:
        return jsonify({"error": "Non autorisé"}), 403
    # L'annonce, puis la candidature, puis ses paiements : le même ordre que le
    # refus, la conclusion et la confirmation des frais. Sans ces verrous, un
    # retrait lu « en attente » écraserait une acceptation confirmée entre-temps.
    _annonce_verrouillee(match.listing_id)
    match = db.session.execute(_requete_candidature_verrouillee(match_id)).scalar_one()

    if match.status == "completed":
        return jsonify({"error": "Une location conclue ne peut pas être retirée"}), 400
    # Constat 4 (lot 1.23) : un refus est une décision du bailleur ; la
    # « retirer » réécrivait l'historique du locataire (refusée → retirée).
    if match.status == "rejected":
        return jsonify({"error": "Une candidature refusée ne peut pas être retirée"}), 400

    # Le bailleur d'une candidature acceptée est prévenu du retrait ; des
    # frais réglés ne sont pas remboursés (décision du 27/10/2026).
    if match.status == "accepted" and match.listing:
        notify.candidature_retiree(match.listing.landlord_id, current_user.full_name,
                                   match.listing.title_fr, match.id, bool(frais_regles(match)))
    match.status = "cancelled"
    db.session.commit()
    return jsonify({"message": "Candidature retirée"}), 200
