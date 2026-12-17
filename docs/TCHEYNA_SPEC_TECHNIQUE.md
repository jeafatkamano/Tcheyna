# Tcheyna : spécification technique

> **Source.** Ce document est tiré du code de `main` au commit `71d7c82`. Il est à confronter au PRD §6, absent du dépôt (rangé dans les fichiers du projet, sous `audit/`). Là où le PRD et ce document divergent, c'est le code qui est décrit ici, pas l'intention.
>
> **Lecture.** Chaque section décrit `main`, puis liste dans un encadré « Changements en PR (non mergés) » ce que chaque PR ouverte y change, avec son numéro. Relevé arrêté aux PR ouvertes jusqu'à #41, au 22/10/2026. **À chaque merge**, on déplace la ligne de la PR depuis l'encadré vers le corps de la section. L'encadré sert ainsi de liste de contrôle.
>
> **Mise à jour du 27/10/2026.** Les sections 3 à 5 décrivent `main` après l'intégration des PR #19 à #48 (`f833a17`) et les décisions de Kamano du 27/10. Dans les sections 1 et 2, les encadrés « Changements en PR » des PR #19 à #48 décrivent désormais du code mergé : ils restent à reporter dans le corps de chaque section (lot de suivi). Le lot 2.12 (#51) met à jour les lignes qu'il change ; pour #49, #50 et le lot 1.22, les lignes de l'encadré se reportent au merge.
>
> **Renvois.** `fichier:fonction` désigne un chemin relatif à `backend/app/` (par exemple `routes/matches.py:create_match`), sauf mention contraire. Toutes les dates sont en UTC naïf (`datetime.utcnow()`), ce qui correspond à l'heure de Conakry (UTC+0, sans heure d'été).

## Sommaire

1. [Machines à états](#1-machines-à-états)
   1. [Candidature](#11-candidature-matchstatus) (`Match.status`)
   2. [Annonce](#12-annonce-listingstatus-et-listingis_visible) (`Listing.status`, `Listing.is_visible`)
   3. [Certification d'une annonce](#13-certification-dune-annonce-listingcertification_status) (`Listing.certification_status`)
   4. [Paiement](#14-paiement-paymentstatut) (`Payment.statut`)
   5. [Niveaux de confiance](#15-passeport-et-niveaux-de-confiance-usertrust_level) (`User.trust_level`)
   6. [Compte utilisateur](#16-compte-utilisateur)
   7. [Code OTP](#17-code-otp-otpcode)
2. [Contrat d'API](#2-contrat-dapi)
3. [Règles transverses](#3-règles-transverses)
4. [Questions ouvertes](#4-questions-ouvertes)
5. [Annexe : état de l'intégration et ordre de merge](#5-annexe--état-de-lintégration-et-ordre-de-merge)

---

## 1. Machines à états

### 1.1 Candidature (`Match.status`)

Valeurs : `pending`, `accepted`, `rejected`, `completed`, `cancelled` (`models.py:MATCH_STATUSES`). Une seule candidature par couple locataire-annonce (contrainte `uq_match_tenant_listing`).

```mermaid
stateDiagram-v2
    [*] --> pending : candidature du locataire
    pending --> accepted : acceptation du bailleur
    pending --> rejected : refus du bailleur, ou autre candidature conclue
    accepted --> rejected : refus du bailleur, ou autre candidature conclue
    accepted --> completed : conclusion déclarée par une partie, confirmée par l'autre ou d'office à J+7
    pending --> cancelled : retrait du locataire, ou compte supprimé
    accepted --> cancelled : retrait du locataire, ou compte supprimé
    completed --> [*]
```

| Transition | Déclencheur | Qui | Contrôles | Effets |
|---|---|---|---|---|
| → `pending` | `POST /api/matches/` (`routes/matches.py:create_match`) | locataire (`tenant`) | niveau ≥ 1, sinon 403 `action_requise: verifier_telephone` ; annonce `active` et visible, sinon 400 ; bailleur désactivé : 400 (lot 1.23) ; pas sa propre annonce (400) ; annonce certifiée : niveau ≥ 2, sinon 403 `action_requise: verifier_identite` ; une seule candidature par annonce (409) | score de compatibilité figé (`services/matching.py:score_compatibilite`) ; notification `nouvelle_candidature` au bailleur |
| `pending` → `accepted` | `PUT /api/matches/<id>/statut` `{"statut": "accepted"}` (`routes/matches.py:update_match_status`) | bailleur ou agence propriétaire de l'annonce (403 sinon) | statut courant `pending` ou `accepted`, sinon 409 | conversation créée si absente ; notification `candidature_acceptee` ; l'adresse exacte s'ouvre au locataire (`services/acces.py:STATUTS_OUVRANT_ADRESSE`) |
| `pending`/`accepted` → `rejected` | même route, `{"statut": "rejected"}` | idem | idem | notification `candidature_refusee` ; le passeport du candidat se ferme au bailleur (`services/acces.py:STATUTS_OUVRANT_PASSEPORT`) ; frais de mise en relation déjà payés → `a_rembourser` (lot 2.12, 1.4), listés dans `frais_a_rembourser` de la réponse |
| `accepted` → `completed` | lot 2.5 suite : `PUT /api/matches/<id>/conclure` (`routes/matches.py:conclure_location`) par la partie qui n'a PAS déclaré la conclusion, ou tâche nocturne à l'échéance (`confirmer_conclusions_echues`) | l'autre partie (bailleur ou agence propriétaire, ou locataire) ; la tâche nocturne | statut `accepted` (400 sinon) et conclusion déclarée par l'autre partie (voir « Conclusion » ci-dessous) ; verrous annonce, puis candidature | `completed_at` = date de la confirmation ; annonce → `matched` si elle est encore en ligne (retirée entre-temps par son propriétaire, elle reste `closed` et invisible : la candidature conclue la dit conclue, `listings._conclue`) ; les autres candidatures `pending`/`accepted` de l'annonce → `rejected`, chacune notifiée, et leurs frais de mise en relation payés → `a_rembourser` (lot 2.12) ; notification `conclusion_confirmee` aux deux parties ; les avis s'ouvrent pour 30 jours (`routes/reviews.py:create_review`, D8) |
| `pending`/`accepted` → `cancelled` | `DELETE /api/matches/<id>` (`routes/matches.py:retirer_candidature`) | le locataire auteur (403 sinon) | `completed` ou `rejected` : 400 (lot 1.23, constat 4) ; verrous annonce, puis candidature, puis frais | retrait d'une candidature `accepted` : notification `candidature_retiree` au bailleur, qui précise que les frais payés ne sont pas remboursés (lot 2.12) ; sinon aucune notification |
| `pending`/`accepted` → `cancelled` | suppression d'un compte (`services/donnees_personnelles.py:anonymiser_compte`) | titulaire du compte, locataire ou bailleur | — | candidatures du locataire supprimé (message effacé) et candidatures reçues sur les annonces du bailleur supprimé |

Autres règles liées au statut :
- **Conclusion (lot 2.5 suite, D8)** : sur une candidature `accepted`, l'une des deux parties déclare la location conclue (`PUT /api/matches/<id>/conclure`) : `conclusion_declaree_par`, `conclusion_declaree_le` ; le statut reste `accepted`, l'annonce reste en ligne, l'autre partie reçoit `conclusion_declaree`. Redéclarer ne change rien (200). L'autre partie confirme par la même route (→ `completed`) ou conteste (`PUT /api/matches/<id>/contester`, `contester_conclusion`) : la déclaration est effacée, la candidature reste `accepted`, sans arbitrage ; journal `verifications` (objet `candidature`, décision `conclusion_contestee`) ; notification `conclusion_contestee` au déclarant. Le déclarant ne peut pas contester (403) ; sans déclaration en attente : 409. Sans réponse, la tâche nocturne envoie `conclusion_rappel` la veille de l'échéance (une fois, `conclusion_rappel_le`), puis confirme d'office à J+7 (`models.py:DELAI_CONFIRMATION_CONCLUSION`), après relecture sous verrou : une contestation, un retrait ou un refus arrivés entre-temps l'emportent ; une candidature en erreur est annulée et comptée en échec (compteur `en_echec`, étape en échec) sans bloquer les suivantes. Retrait du locataire et refus du bailleur restent permis pendant la déclaration. La réponse `Match` expose `conclusion_declaree_le`, `conclusion_declaree_par` (`bailleur` ou `locataire`, jamais un identifiant) et `confirmation_automatique_le` (tant que la candidature est `accepted`). Les deux premiers restent renseignés après la conclusion, et aussi sur une candidature refusée ou retirée pendant la déclaration : le client lit le statut avant de les afficher. Locations conclues avant le lot : inchangées.
- **Visite** : `PUT /api/matches/<id>/visite` (`routes/matches.py:planifier_visite`) fixe `visite_date`. Seulement sur une candidature `accepted` (400 sinon), par l'une des deux parties. La date n'est pas contrôlée (une date passée est acceptée). L'autre partie reçoit une notification (type `nouveau_message`).
- **Messagerie** : la conversation naît à l'acceptation. Sur `main`, l'écriture reste ouverte quel que soit le statut ultérieur (`routes/messages.py:envoyer_message` ne vérifie que la participation).
- **Commission** affichée : `Match.commission`, 6 % du loyer (`models.py:COMMISSION_RATE`), 0 pour une vente.

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#33** (D1) : sur une **location**, `{"statut": "accepted"}` répond **402** (`action_requise: payer_frais_mise_en_relation`, bloc `paiement` avec montant et devise) et la candidature **reste `pending`**. Elle passe `accepted` à la confirmation du paiement des frais (`routes/payments.py:_confirmer` → `routes/matches.py:accepter_candidature`). Une vente s'accepte directement. Hors GNF : 400. Verrous dans l'ordre annonce, puis candidature (`_requete_candidature_verrouillee`), aussi à la création. `Match.commission` vaut toujours 0.
> - **#37** : `conclure_location` relit l'annonce, puis la candidature, sous verrou.
> - **#30** : écriture dans la conversation fermée si le statut n'est pas `pending`, `accepted` ou `completed` (donc après `rejected` ou `cancelled`) : 409 avec `motif` (`candidature_refusee`, `candidature_retiree`). Le fil reste lisible.
> - **#38** : `visite_date` doit être future et à moins de 365 jours (422 `date_passee`, `date_trop_lointaine`) ; une date avec fuseau est convertie en UTC. Rappel la veille par `flask visites rappeler` (candidatures `accepted` seulement). La confirmation par l'autre partie attend une migration, après #19.
> - D7 (5 candidatures actives au plus par locataire) : **aucune PR ouverte** ne l'applique (lot 2.5, bloqué par la migration en attente #19).

### 1.2 Annonce (`Listing.status` et `Listing.is_visible`)

Deux colonnes portent l'état : `status` (`active`, `matched`, `closed`) et `is_visible`. Il n'y a ni brouillon ni expiration.

```mermaid
stateDiagram-v2
    state "en ligne (active, visible)" as en_ligne
    state "conclue (matched, visible)" as conclue
    state "retirée (closed, invisible)" as retiree
    [*] --> en_ligne : création par le bailleur ou l'agence
    en_ligne --> conclue : conclusion d'une candidature
    en_ligne --> retiree : retrait, désactivation ou suppression du compte
    conclue --> retiree : retrait, désactivation ou suppression du compte
```

| Transition | Déclencheur | Qui | Contrôles | Effets |
|---|---|---|---|---|
| → en ligne | `POST /api/listings/` (`routes/listings.py:create_listing`) | `landlord`, `agency` | schéma `CreationAnnonce` (pays parmi `MARCHES_OUVERTS`, ville du pays, loyer ≤ `LOYER_MAX`, devise déduite du pays) | `status=active`, `is_visible=True` ; aucune vérification du bailleur exigée |
| en ligne → conclue | `PUT /api/matches/<id>/conclure` | bailleur | voir 1.1 | `status=matched` ; l'annonce sort de la recherche (filtre `status=active`) mais reste lisible par son URL |
| → retirée | `DELETE /api/listings/<id>` (`routes/listings.py:delete_listing`) | propriétaire (403 sinon) | — | `is_visible=False`, `status=closed` ; candidatures inchangées |
| → retirée | `DELETE /api/users/me` (`routes/users.py:desactiver_compte`) | titulaire | — | toutes ses annonces retirées |
| → retirée | `POST /api/users/me/suppression` (`services/donnees_personnelles.py:anonymiser_compte`) | titulaire | — | annonces retirées, photos, pièces et adresse effacées, examen de certification en cours remis à `none`, candidatures `pending`/`accepted` annulées |

Règles liées à l'état :
- Recherche, recommandations et profil public ne montrent que `status=active` et `is_visible=True` (`routes/listings.py:get_listings`, `recommandations`, `routes/users.py:get_user`).
- Une annonce retirée n'est lisible que par son propriétaire, l'admin et ses candidats, sinon 404 (`services/acces.py:peut_voir_annonce`).
- Candidater exige `active` et visible (1.1). Modifier, ajouter des photos ou des pièces n'a pas de condition d'état.
- Seul `PUT /api/listings/<id>/reactiver` (#37) remet en ligne une annonce retirée, et il exige le téléphone vérifié (`publication_autorisee`) ; aucune route ne fait sortir de `matched`.
- **Lot 2.13 (D3)**, en ligne → retirée par le système : un bailleur ou une agence sans téléphone vérifié qui a des annonces en ligne reçoit une relance (`annonces_masquage_telephone`, une seule, consignée au journal `verifications` : objet `compte`, décision `relance_telephone`). 14 jours plus tard, s'il n'a toujours pas vérifié, toutes ses annonces en ligne sont retirées (`_retirer`, décision `masquee_telephone` par annonce, notification `annonces_masquees_telephone`). Fonction `routes/listings.py:masquer_annonces_non_verifiees`, commande `flask annonces masquer-non-verifiees`, étape nocturne `masquage_telephone`. La date vit dans le journal, que l'utilisateur ne peut pas effacer, et non dans la notification, qu'il peut supprimer : aucune migration. La mise en avant ne protège pas. Les candidatures sont inchangées. La remise en ligne (`/reactiver`) exige le téléphone vérifié.
- Mise en avant (indépendante de l'état) : `is_premium` et `premium_until`, posés par un paiement `mise_en_avant` (+30 jours) ; seule la date compte (`models.py:Listing.premium_actif`).
- **Lot 1.23 (constat 1)**, en ligne → retirée par le système : la désactivation d'un compte par un admin (`routes/admin.py:basculer_statut`) retire ses annonces `active` et visibles, comme la désactivation par le titulaire, et consigne chacune au journal `verifications` (objet `annonce`, décision `compte_desactive`). Les annonces `matched` et les candidatures sont inchangées ; une réactivation ne remet rien en ligne.

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#31** (D3) : `POST /api/listings/` exige un téléphone vérifié (`services/acces.py:publication_autorisee`), sinon 403 `details[0].code = telephone_non_verifie`. Les annonces déjà publiées ne sont pas touchées (question en 4.1).
> - **#37** : `PUT /api/listings/<id>/retirer` (idempotent ; `DELETE` en devient l'alias) et `PUT /api/listings/<id>/reactiver` (idempotent, soumis à `publication_autorisee` ; 409 `annonce_conclue` si l'annonce est `matched` ou a une candidature `completed`). Réactiver remet `status=active`, `is_visible=True`. `GET /mes-annonces?inclure_retirees=1` ; champs propriétaire `retiree` et `certification_resoumission`. Le retrait ne touche toujours pas aux candidatures (question en 4.1).
> - **#33** : `PUT /api/listings/<id>` refuse (409) de changer `type_transaction` tant qu'une candidature est `pending` ou `accepted` ; annonce relue sous verrou.
> - **#20** : `PUT /api/listings/<id>` relit l'annonce sous verrou (même bloc que #33).
> - **#39** (D6, fondée sur #37 et #31) : nouvelle transition en ligne → retirée, « 30 jours sans activité, après relance ». Une annonce en ligne sans activité depuis 30 jours est retirée (`_retirer`, comme un retrait par le bailleur) par `flask annonces expirer` (`routes/listings.py:expirer_annonces`, `_expirer`), après une relance à J-7.
>   - Activité = la plus récente de trois dates (`dernieres_activites`) : la publication (`created_at`), la dernière écriture du propriétaire (`updated_at`, y compris un formulaire enregistré sans changement) et la dernière candidature reçue.
>   - Un écouteur `before_update` (`_garder_date_d_activite`) laisse `updated_at` inchangé quand une écriture ne touche que des colonnes du système (`COLONNES_SYSTEME` : vues, décision de certification, mise en avant).
>   - Le retrait n'arrive jamais moins de 7 jours après la relance de la même échéance. Une annonce en mise en avant en cours n'est ni relancée ni retirée.
>   - Retrait journalisé (`verifications`, objet `annonce`, décision `expiree`). Notifications `annonce_bientot_expiree` et `annonce_expiree`. Candidatures inchangées.
>   - Nouvelle route `PUT /api/listings/<id>/confirmer` (propriétaire), idempotente : elle compte comme une activité. 409 `annonce_retiree` ou `annonce_conclue` si l'annonce n'est pas en ligne. Une annonce expirée se remet en ligne par `PUT /<id>/reactiver` (#37).

### 1.3 Certification d'une annonce (`Listing.certification_status`)

Valeurs : `none`, `pending`, `certified`, `rejected` (`models.py:CERTIFICATION_STATUSES`). Une annonce certifiée passe devant dans la recherche (après la mise en avant) et n'accepte que des candidats de niveau ≥ 2.

```mermaid
stateDiagram-v2
    [*] --> none
    none --> pending : demande du bailleur, ou paiement confirmé
    rejected --> pending : demande du bailleur, ou paiement confirmé
    pending --> certified : approbation de l'admin
    pending --> rejected : refus motivé de l'admin
    rejected --> none : ajout de pièces par le bailleur
    certified --> none : modification d'un champ certifié
    pending --> none : suppression du compte
```

| Transition | Déclencheur | Qui | Contrôles | Effets |
|---|---|---|---|---|
| `none`/`rejected` → `pending` | `POST /api/listings/<id>/certification` (`routes/listings.py:demander_certification`) | propriétaire (403 sinon) | déjà `pending` : 409 ; déjà `certified` : 200 sans effet ; au moins une pièce (400) et une photo (400) ; si `CINETPAY_API_KEY` est configurée, un paiement `certification` réussi pour l'annonce, sinon 402 `paiement_requis: certification` | `certification_requested_at`, note effacée ; pas de notification |
| non certifiée → `pending` | confirmation d'un paiement `certification` (`routes/payments.py:_confirmer`) | CinetPay, via callback ou vérification | au moins une pièce et une photo (`dossier_de_certification_incomplet`, lot 1.23) ; sinon l'annonce reste hors examen et le paiement compte comme crédit pour la demande suivante | `certification_requested_at` |
| `pending` → `certified` | `PUT /api/admin/certifier/<id>` `{"approuve": true}` (`routes/admin.py:certifier_annonce`) | admin | annonce `pending`, sinon 409 (lot 1.23) ; relue sous verrou | `certified_at`, note = motif ; journal `verifications` (`certification_annonce`, `approuvee`) ; notification `annonce_certifiee` |
| `pending` → `rejected` | même route, `{"approuve": false, "motif": …}` | admin | motif obligatoire (400) | journal (`refusee`) ; notification `annonce_refusee` avec le motif ; les pièces sont conservées |
| `rejected` → `none` | `POST /api/listings/<id>/documents` (`routes/listings.py:televerser_documents`) | propriétaire | au plus 6 pièces (`MAX_DOCUMENTS`) | permet une nouvelle demande |
| `certified` → `none` | `PUT /api/listings/<id>` (`routes/listings.py:update_listing`) | propriétaire | un champ de `CHAMPS_CERTIFIES` change : `adresse`, `quartier`, `ville`, `type_bien`, `type_transaction`, `superficie` | `certified_at` effacé, note « Certification annulée : les caractéristiques du bien ont été modifiées. » |
| `pending` → `none` | suppression du compte (`services/donnees_personnelles.py:anonymiser_compte`) | titulaire | — | — |

Autres règles : retirer une pièce est refusé pendant l'examen (409, `routes/listings.py:supprimer_document`). Les pièces de propriété ne sont jamais publiques : liens signés pour le propriétaire et l'admin (`lister_documents`, `routes/admin.py:certifications_pending`).

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#20** : `CHAMPS_CERTIFIES` couvre aussi `pays`, `nb_pieces`, `etage`, `meuble` et les six équipements ; la comparaison porte sur l'état enregistré avant et après (`_etat_certifie`). Ajouter ou retirer une photo annule la certification (`_annuler_certification`) ; réordonner, non. Retirer une pièce d'une annonce certifiée : 409. Pendant `pending`, modifier un champ certifié, ajouter ou retirer une photo : 409 (`_refus_pendant_examen`) ; prix, textes et ordre des photos restent modifiables.
> - **#37** (D4) : une re-soumission après refus est gratuite une fois par annonce, payante ensuite (`routes/listings.py:etats_certification`, `RESOUMISSIONS_GRATUITES = 1`, calcul rejoué sur le journal `verifications` et les paiements, sans migration). Le 402 porte `certification_resoumission`. `/payments/initier` refuse une certification (409) si l'annonce est certifiée, en examen ou retirée. `_service_deja_regle` passe par `certification_a_payer`.

### 1.4 Paiement (`Payment.statut`)

Valeurs : `pending`, `success`, `failed`, `a_rembourser`, `rembourse` (`models.py:Payment`, `schemas/payments.py:A_REMBOURSER`, `REMBOURSE`). Types : `PAYMENT_TYPES` de `models.py`. Le montant et la devise sont toujours fixés par le serveur (`routes/payments.py:_montant_attendu`). Le statut n'est jamais lu dans le corps d'un callback : il est revérifié auprès de CinetPay (`_verifier_aupres_de_cinetpay`), puis appliqué une seule fois sous verrou (`_appliquer_verification`).

```mermaid
stateDiagram-v2
    [*] --> pending : initiation
    pending --> success : ACCEPTED, montant conforme, service dû
    pending --> failed : REFUSED
    pending --> a_rembourser : ACCEPTED mais hors plateforme ou doublon
    success --> a_rembourser : frais d'une candidature écartée par le bailleur
    pending --> pending : statut inconnu ou montant non conforme
    a_rembourser --> rembourse : clôture par un admin
    success --> [*]
    failed --> [*]
    rembourse --> [*]
```

| Transition | Déclencheur | Qui | Contrôles | Effets |
|---|---|---|---|---|
| → `pending` | `POST /api/payments/initier` (`routes/payments.py:initier_paiement`) | utilisateur connecté ; 10 par minute par compte | `caution` et `premier_loyer` refusés par le schéma (422 `hors_plateforme`, D2) ; match ou annonce d'autrui : 403 ; commission réglée par le bailleur seulement (403) ; commission : candidature `accepted` ou `completed` d'une location ; certification et mise en avant : `listing_id` requis ; abonnement : locataire sans abonnement en cours ; paiement en attente du même service revérifié d'abord (409 s'il vient d'être confirmé, ou s'il a moins de 30 min) ; service déjà réglé (commission, certification, abonnement) : 409 ; tarifs fixes en GNF seulement : annonce en XOF, GHS ou NGN → 422 `devise_non_prise_en_charge`, contrôlé avant toute reprise (lot 2.12) | référence `TCH-XXXXXXXX` ; sans `CINETPAY_API_KEY` : reste `pending`, `mode: hors_ligne` ; CinetPay injoignable 503, illisible 502, refus d'initiation 400 |
| `pending` → `success` | `POST /api/payments/callback` (webhook), `POST /api/payments/<id>/verifier` (payeur), ou reprise à l'initiation | CinetPay | `ACCEPTED`, montant et devise conformes (`_montant_conforme`), aucun motif de remboursement | `paid_at` ; certification : annonce → `pending` ; mise en avant : `premium_until` prolongé de 30 jours ; notification `paiement_recu` |
| `pending` → `failed` | idem | CinetPay | `REFUSED` explicite | — |
| `pending` → `a_rembourser` | idem | CinetPay | `ACCEPTED` mais type hors plateforme, ou service déjà réglé (`_motif_remboursement`) | notification `paiement_a_rembourser` au payeur et à chaque admin |
| `pending` reste `pending` | idem | — | statut inconnu, panne, ou montant non conforme (journalisé en erreur) | aucun ; un client a peut-être été débité |
| `success` → `a_rembourser` | refus de la candidature, ou conclusion d'une autre location sur l'annonce (`routes/payments.py:rembourser_frais_ecartes`, lot 2.12) | bailleur | frais de mise en relation `success` de cette candidature, verrouillés après l'annonce et la candidature | motif `ecartee_par_le_bailleur` ; notification `paiement_a_rembourser` au bailleur et à chaque admin. Un retrait du locataire ne rembourse rien (décision du 27/10/2026) |
| `a_rembourser` → `rembourse` | `PUT /api/admin/paiements/<id>/rembourse` (`routes/admin.py:marquer_rembourse`) | admin, après remboursement manuel dans le back-office CinetPay | statut `a_rembourser`, sinon 409 | notification `paiement_rembourse` |

Tarifs (`routes/payments.py:TARIFS_GNF`) : certification 250 000 GNF, abonnement Passeport 150 000 GNF (un an, `models.py:DUREE_ABONNEMENT_PASSEPORT`), mise en avant 200 000 GNF (30 jours) ; commission 6 % du loyer.

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#33** (D1) : nouveau type `frais_mise_en_relation`, 250 000 GNF, payé par le bailleur sur une candidature de location encore `pending` ; un seul paiement réussi par candidature. Sa confirmation accepte la candidature (1.1). Motif de remboursement `candidature_close` si la candidature n'est plus `pending` à la confirmation. `commission` n'est plus initiable (422 `type_retire`), mais reste lisible. `/payments/tarifs` perd son bloc `commission` et gagne l'entrée des frais (champ `moment`). `COMMISSION_RATE` est supprimée.
> - **#37** (D4) : un paiement `certification` n'est admis que si une nouvelle demande l'exige (`certification_a_payer`).

### 1.5 Passeport et niveaux de confiance (`User.trust_level`)

Le niveau est **stocké** et recalculé par `models.py:User.update_trust_level`. Les niveaux sont cumulatifs : perdre une vérification fait redescendre au dernier niveau dont toutes les conditions tiennent.

| Niveau | Libellé (`TRUST_LEVELS`) | Condition | Ce qu'il ouvre dans le code |
|---|---|---|---|
| 0 | Non vérifié | compte créé | consultation |
| 1 | Basique | `phone_verified` | candidater (`routes/matches.py:NIVEAU_MIN_CANDIDATURE`) ; figurer dans les candidats suggérés ; points de compatibilité (voir sous le tableau) |
| 2 | Identifié | 1 et `cni_verified` | candidater à une annonce certifiée (`NIVEAU_MIN_ANNONCE_CERTIFIEE`) ; points de compatibilité |
| 3 | Solvable | 2 et `income_verified` | points de compatibilité |
| 4 | Recommandé | 3 et au moins 3 avis positifs reçus (`is_positive`, note ≥ 4) | points de compatibilité ; étape 4 du passeport marquée faite (`routes/passport.py:_etapes_verification`) |

À tous les niveaux, le score de compatibilité locataire-annonce lit `trust_level` : le critère « Confiance » donne `int(POIDS["confiance"] * 0.5 * min(niveau, 4) / 4)` points (`services/matching.py:score_compatibilite`). Ce score sert au tri « match » de la recherche, aux recommandations, aux candidats suggérés et au tri des candidatures reçues.

```mermaid
stateDiagram-v2
    N0 : 0 Non vérifié
    N1 : 1 Basique
    N2 : 2 Identifié
    N3 : 3 Solvable
    N4 : 4 Recommandé
    [*] --> N0 : inscription
    N0 --> N1 : code OTP vérifié
    N1 --> N2 : pièce d'identité validée par un admin
    N2 --> N3 : justificatif de revenus validé par un admin
    N3 --> N4 : troisième avis positif reçu
    N2 --> N1 : identité invalidée
    N3 --> N2 : revenus invalidés
    N4 --> N2 : revenus invalidés
```

Montées :
- 0 → 1 : `POST /api/auth/verify-otp` (`routes/auth.py:verify_otp`) ; notification `niveau_confiance`.
- 1 → 2 : `PUT /api/admin/verify-cni/<id>` `{"approuve": true}` (`routes/admin.py:verify_cni`), seulement si une pièce est déposée (sinon 422 `piece_absente`).
- 2 → 3 : `PUT /api/admin/verify-revenus/<id>` `{"approuve": true}` (`routes/admin.py:verify_revenus`), seulement si un justificatif est déposé.
- 3 → 4 : `POST /api/reviews/` (`routes/reviews.py:create_review`), qui recalcule le niveau de la cible.

Chaque décision admin est journalisée (`services/donnees_personnelles.py:consigner`, table `verifications`) et la pièce est supprimée dès la décision, validée ou refusée (D5).

Descentes :
- `cni_verified` repasse à faux quand une pièce d'identité est déposée de nouveau ou retirée (`routes/passport.py:upload_document`, `supprimer_document`), ou à un refus admin. Le niveau tombe alors à 1 au plus, quels que soient les revenus.
- `income_verified` repasse à faux à un nouveau justificatif, à son retrait, à un refus admin, ou quand `POST /api/passport/` déclare un autre `revenu_mensuel` (`routes/passport.py:create_or_update_passport`).
- `phone_verified` ne repasse jamais à faux sur `main`, sauf à la suppression du compte (`send-otp` répond « déjà vérifié » avant tout changement de numéro).
- Suppression du compte : niveau 0 (`anonymiser_compte`).
- La purge des pièces sans décision (D5) ne retire aucune vérification acquise : elle ne porte que sur des pièces non validées.

Le score du passeport (0 à 100, `models.py:TenantPassport.calculate_score`) est distinct du niveau.

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#24** : niveau 4 = avis positifs de **3 auteurs distincts** (`models.py:AUTEURS_POSITIFS_NIVEAU_4`, `User.nb_auteurs_positifs`). La note moyenne donne une voix par auteur (`moyenne_par_auteur`). Un locataire auteur d'un avis est réduit à « Prénom I. » (`auteur_public`). Effet différé : un niveau 4 existant n'est revu qu'au prochain recalcul.
> - **#35** (D12) : la vérification des revenus expire 90 jours après le dépôt du justificatif validé (`revenus_deposes_le` conservé à la validation). Relance à J-7, puis retrait de la vérification et recalcul du niveau, par `flask donnees expirer-revenus` (`services/donnees_personnelles.py:appliquer_validite_revenus`). Deux nouvelles décisions au journal : `relancee`, `expiree`.
> - **#31** (D3) : badge calculé `proprietaire_verifie` = bailleur ou agence avec `cni_verified` (`models.py:User.proprietaire_verifie`), exposé dans `User.to_dict`. Ce n'est pas un niveau. Un bailleur ne peut pas encore déposer de pièce (dépôt réservé au rôle `tenant`), donc le badge vaut faux en production.

### 1.6 Compte utilisateur

Trois états, portés par `is_active` et `supprime_le`.

```mermaid
stateDiagram-v2
    state "actif" as actif
    state "désactivé (is_active faux)" as desactive
    state "supprimé et anonymisé (supprime_le posé)" as supprime
    [*] --> actif : inscription
    actif --> desactive : par le titulaire ou par un admin
    desactive --> actif : réactivation par un admin
    actif --> supprime : suppression par le titulaire
    supprime --> [*]
```

| Transition | Déclencheur | Qui | Contrôles | Effets |
|---|---|---|---|---|
| → actif | `POST /api/auth/register` (`routes/auth.py:register`) | public ; 5 par heure par IP | rôle `tenant`, `landlord` ou `agency` (un admin se crée par `backend/create_admin.py`) ; e-mail et téléphone uniques (409) | locataire : passeport créé ; jetons émis |
| actif → désactivé | `DELETE /api/users/me` (`routes/users.py:desactiver_compte`) | titulaire | — | jetons révoqués ; toutes ses annonces retirées ; pas de ligne au journal |
| actif → désactivé | `PUT /api/admin/users/<id>/statut` (`routes/admin.py:basculer_statut`) | admin, pas sur lui-même (400) | `is_active` absent : bascule | jetons révoqués ; journal `statut_compte`/`desactivation` ; annonces en ligne retirées (`_retirer`, journal `annonce`/`compte_desactive`), annonces conclues et candidatures inchangées ; une réactivation ne les remet pas en ligne (lot 1.23) |
| désactivé → actif | même route | admin | compte supprimé : 409 | journal `activation` ; les jetons révoqués ne revivent pas ; les annonces retirées le restent |
| actif → supprimé | `POST /api/users/me/suppression` (`routes/users.py:supprimer_compte`) | titulaire non admin (403) ; 5 par heure par IP | mot de passe exigé (422 si faux) | `services/donnees_personnelles.py:anonymiser_compte` : fichiers supprimés, passeport effacé, annonces retirées et vidées, candidatures en cours annulées, favoris, notifications et codes OTP effacés, e-mail remplacé, mot de passe inutilisable, niveau 0, jetons révoqués |

Effets d'un compte désactivé :
- Avec un jeton émis avant la désactivation : 401 « Session révoquée ». La désactivation et la suppression appellent `revoquer_jetons`, et `__init__.py:jeton_revoque` passe avant tout autre contrôle.
- Connexion : 403 « Compte désactivé ». Les contrôles 403 de `routes/auth.py:refresh` et de `routes/__init__.py:role_required` existent aussi, mais un ancien jeton y est déjà refusé en 401.
- Le reste : `GET /api/users/<id>` répond 404 ; il disparaît des candidats suggérés ; il n'a plus de droit sur les passeports et les adresses (`services/acces.py`).

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#22** : `POST /api/auth/logout` révoque les jetons du compte, sur tous les appareils. Connexion : deux limites de plus sur les échecs (50 par 15 min par IP, 30 par heure par e-mail). Changement de mot de passe : 5 par heure par compte.
> - **#32** : connexion par numéro **vérifié** dans le champ `email` (pas pour un admin) ; mot de passe oublié par SMS en deux routes ; la réinitialisation révoque les jetons.
> - **#27** (web) : le bouton de déconnexion appelle `POST /api/auth/logout` (après #22).
> - **#21** : la suppression du compte garde ses lignes `otp_codes`, vidées du numéro et des secrets, pour qu'elles restent comptées dans le plafond global des SMS.

### 1.7 Code OTP (`OTPCode`)

Un code de 6 chiffres (`secrets`), stocké sous forme de HMAC-SHA256 lié à la ligne (`routes/auth.py:hacher_otp`, clé `OTP_HMAC_KEY` ou dérivée de `SECRET_KEY`), valable 10 minutes, 5 essais. La colonne `code` en clair est obsolète.

```mermaid
stateDiagram-v2
    state "en attente" as en_attente
    state "consommé" as consomme
    state "remplacé" as remplace
    state "grillé" as grille
    state "expiré" as expire
    [*] --> en_attente : send-otp
    en_attente --> consomme : bon code
    en_attente --> remplace : nouveau send-otp
    en_attente --> grille : essais épuisés
    en_attente --> expire : 10 minutes écoulées
```

- **Envoi** : `POST /api/auth/send-otp` (`routes/auth.py:send_otp`), utilisateur connecté, ligne du compte verrouillée. Numéro normalisé (`normaliser_phone`, `+224` par défaut) et contrôlé (`PHONE_RE`, 400). Téléphone déjà vérifié : 200 sans envoi. Anti-spam 60 s, 5 codes par compte et 5 par numéro sur 24 h glissantes, comptés en base (429 avec `reessayer_dans`). Numéro vérifié par un autre compte : 409, même s'il est déjà celui du compte (lot 1.14 ; un numéro seulement déclaré ailleurs ne bloque pas). SMS par le premier fournisseur qui réussit (`services/sms.py` : Nimba SMS, Orange SMS API Guinée, Africa's Talking ; lot 1.27). SMS parti : les codes précédents non utilisés passent `is_used`. Aucun SMS parti : en production (`SMS_OBLIGATOIRE`), 503 et le code est supprimé (il ne compte pas dans les quotas) ; en `DEBUG`, la réponse contient `debug_code`.
- **Vérification** : `POST /api/auth/verify-otp` (`routes/auth.py:verify_otp`). Dernier code non utilisé ; essai décompté avant la comparaison par un `UPDATE` conditionnel ; comparaison à temps constant ; consommation atomique. Erreurs : aucun code ou code sans empreinte, expiré, incorrect ou déjà utilisé : 400 ; essais épuisés : 429 et code grillé ; numéro du compte changé depuis l'envoi : 409 ; numéro vérifié entre-temps par un autre compte (index `uq_users_phone_verifie`) : 409. Succès : `phone_verified`, numéro retiré des autres comptes qui ne faisaient que le déclarer (lot 1.14), niveau recalculé, score du passeport recalculé.

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#21** : plafond global de 100 codes par heure et 500 par 24 h, tous comptes confondus (`_plafond_global`, 429), alerte dans les journaux à 80 % ; numéro et code masqués dans les journaux (`masquer_numero`).
> - **#32** : codes de réinitialisation du mot de passe dans la même table, séparés par le domaine du HMAC (`hacher_otp_reinitialisation`) ; mêmes durée, essais et quotas, partagés entre les deux usages ; soumis au plafond de #21 (la branche contient #21).

---

## 2. Contrat d'API

### 2.1 Généralités

- **Source de vérité, une fois #18 mergée** : `backend/openapi.json`, généré par `flask api spec` depuis `app.url_map`, `role_required` et `valider_corps` (`openapi.py`), avec les modèles de réponse de `schemas/reponses.py`. La CI refuse une spécification ou des types TypeScript en retard. Les tableaux ci-dessous sont alors un résumé lisible ; en cas d'écart, le fichier fait foi.
- **Préfixes** : un blueprint par préfixe `/api/<nom>` (`__init__.py:create_app`). Hors API : `GET /health` (public) et `GET /uploads/<fichier>` (développement et tests seulement, préfixes `annonce-` et `profil-` seulement, sinon 404).
- **Corps** : JSON validé par un schéma Pydantic (`schemas/__init__.py:valider_corps`) : champ inconnu refusé (`extra="forbid"`), longueurs bornées comme les colonnes, caractère NUL refusé. Corps illisible : 400. Les téléversements sont en `multipart/form-data` (champ `file`, ou `files` pour plusieurs), 10 Mo au plus (413).
- **Format d'erreur** : `{"error": "<message en français, affichable>", "details": [...]}`. Sur un 422, `details` liste `{champ, code, message}` (`schemas/__init__.py:reponse_422`, `erreur_champ`) ; `code` est stable. Sur `main`, `details` est toujours présent dans les réponses des gestionnaires globaux (400, 404, 405, 413, 415, 429, 500), des 401 JWT et des 422, mais **beaucoup d'erreurs de route renvoient `{"error"}` seul** (dont les 403 et 404 de `role_required`). Un client traite donc `details` comme facultatif, comme le fait le modèle `Erreur` de #18. Champs supplémentaires selon la route : `action_requise`, `paiement_requis`, `reessayer_dans` (429), `ajoutees`/`ajoutes` (envoi partiel).
- **Authentification** : `Authorization: Bearer <jeton>`. Jeton d'accès 2 h, de rafraîchissement 30 jours (`backend/config.py`). Chaque jeton porte `sub` (identifiant du compte) et `tv` (`token_version`, `routes/auth.py:emettre_tokens`). `__init__.py:jeton_revoque` refuse tout jeton dont `tv` diffère de `users.token_version` (401 « Session révoquée ») ; un jeton sans `tv` vaut 0. `User.revoquer_jetons` incrémente la version en SQL : changement de mot de passe, désactivation, suppression. `POST /api/auth/refresh` (jeton de rafraîchissement) ne renvoie qu'un nouveau jeton d'accès. `role_required` relit le compte : absent 404, désactivé 403, rôle non admis 403. 401 : jeton absent, invalide, expiré ou révoqué.
- **Limites de débit** : flask-limiter, fenêtre glissante, stockage Redis en production (Upstash, `rediss://`, lot A : compteurs partagés entre workers et conservés aux redémarrages ; délais de 1 s ; repli automatique en mémoire si Redis ne répond pas ; clés préfixées `tcheyna`), `memory://` par défaut et en dépannage (chaque worker compte à part : de 1 à 2 fois le quota affiché), clé par défaut l'IP rendue fiable par ProxyFix (`TRUSTED_PROXY_HOPS = 1`), remplacée par `CF-Connecting-IP` quand la requête porte un jeton d'origine valide (lot B, `app/origine.py` : en-tête `X-Origine-Jeton` posé par une Transform Rule Cloudflare, retiré avant les routes ; `ORIGINE_VERROU` = `off` | `observer` | `bloquer` pour les accès directs à Render, `/health` toujours servi ; RUNBOOK §15). Le quota de SMS est compté en base, hors flask-limiter. 429 : `reessayer_dans` dans le corps et en-tête `Retry-After`.
- **Anti-robot (lot C)** : Cloudflare Turnstile (`app/services/turnstile.py`, décorateur `exiger_humain`) sur `POST /auth/register`, `/auth/send-otp`, `/auth/mot-de-passe-oublie`, et `/auth/login` seulement après 3 échecs récents pour le même identifiant (ou 10 depuis la même IP) en 15 min (compteurs dans le stockage des limites, clés en empreintes HMAC). Jeton dans l'en-tête `X-Turnstile-Jeton`, vérifié par Siteverify (délai 3 s, IP client, hôte dans `TURNSTILE_HOTES`, action du widget si fournie). `TURNSTILE_MODE` = `off` | `observer` | `bloquer` : en `bloquer`, 400 (jeton absent) ou 403 (refusé) avec `action_requise: verifier_robot`. Cloudflare injoignable : requête servie et journalisée. Vérifié après les limites de débit et la validation du corps (pas d'appel Siteverify pour un 429 ou un 422). RUNBOOK §17.
- **Paramètres communs** : `lang=fr|en` sur les lectures d'annonces ; pagination `page`, `per_page`.

### 2.2 Routes

Légende de la colonne Accès : **public** (sans jeton), **public+** (jeton facultatif, qui enrichit la réponse), **connecté** (tout rôle actif), sinon le ou les rôles exigés (`tenant`, `landlord`, `agency`, `admin`). Fonctions dans `routes/<blueprint>.py`.

#### `auth` (`/api/auth`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `POST /register` | public | `Inscription` | 201 avec jetons ; 400 téléphone invalide ; 409 e-mail pris, ou téléphone vérifié par un autre compte (lot 1.14) | 5/h par IP | `register` |
| `POST /login` | public | `Connexion` | 401 identifiants incorrects (temps égalisé) ; 403 compte désactivé | 10/15 min par IP + e-mail, échecs seulement | `login` |
| `POST /refresh` | jeton de rafraîchissement | — | 401 compte introuvable ; 403 désactivé | — | `refresh` |
| `GET /me` | connecté | — | profil privé, `niveau`, `prochain_niveau` | — | `me` |
| `PUT /password` | connecté | `ChangementMotDePasse` | 422 `mot_de_passe_incorrect` (et non 401) ; 200 avec nouveaux jetons, autres sessions révoquées | — | `change_password` |
| `POST /send-otp` | connecté | `EnvoiOTP` | 400 ; 409 numéro vérifié par un autre compte ; 429 (voir 1.7) | quotas en base | `send_otp` |
| `POST /verify-otp` | connecté | `VerificationOTP` | 400 ; 409 numéro changé ou vérifié ailleurs ; 429 essais épuisés | — | `verify_otp` |
| `GET /niveaux` | public | — | grille `TRUST_LEVELS` | — | `niveaux` |

#### `users` (`/api/users`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `GET /<user_id>` | public+ | — | 404 inconnu ou désactivé ; locataire : nom réduit, sans photo, bio ni quartier, sauf pour qui peut lire son passeport | — | `get_user` |
| `PUT /me` | connecté | `MajProfil` | mise à jour partielle (`avatar_url` exclu) | — | `update_profile` |
| `DELETE /me` | connecté | — | désactivation (1.6) | — | `desactiver_compte` |
| `POST /me/suppression` | connecté, pas `admin` | `SuppressionCompte` | 403 admin ; 422 mot de passe | 5/h par IP | `supprimer_compte` |
| `POST /me/avatar` | connecté | multipart `file` | 400 ; 422 image illisible | — | `televerser_avatar` |
| `DELETE /me/avatar` | connecté | — | — | — | `supprimer_avatar` |

#### `listings` (`/api/listings`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `GET /` | public+ | paramètres : `page`, `per_page` (≤ 50), `pays`, `ville`, `quartier`, `type`, `transaction`, `prix_min`, `prix_max`, `nb_pieces_min`, `surface_min`, `has_water`, `has_generator`, `has_wifi`, `is_secured`, `has_parking`, `has_ac`, `meuble`, `certified_only`, `q`, `tri` (`recent`, `prix_asc`, `prix_desc`, `surface`, `match` pour un locataire) | mise en avant puis certifiée en tête ; connecté : `is_favorite` ; locataire : `score_compatibilite` | — | `get_listings` |
| `GET /recommandations` | `tenant` | `limite` (≤ 30) | locations seulement | — | `recommandations` |
| `GET /mes-annonces` | `landlord`, `agency` | — | annonces visibles du bailleur, adresse comprise | — | `mes_annonces` |
| `GET /<id>` | public+ | — | 404 si retirée et lecteur sans droit ; compteur de vues ; locataire : `ma_candidature` | — | `get_listing` |
| `POST /` | `landlord`, `agency` | `CreationAnnonce` | 201 ; 422 `lieu_invalide`, `devise_incoherente`, `montant_trop_eleve` | — | `create_listing` |
| `PUT /<id>` | propriétaire | `MajAnnonce` | 403 ; 422 ; annule la certification (1.3) | — | `update_listing` |
| `DELETE /<id>` | propriétaire | — | retrait logique | — | `delete_listing` |
| `POST /<id>/certification` | propriétaire | — | 400 sans pièce ou sans photo ; 402 `paiement_requis` ; 409 déjà en examen | — | `demander_certification` |
| `POST /<id>/photos` | propriétaire | multipart `files` ou `file` | 201 ajout ; 200 doublon reconnu ; 400 au-delà de 10 photos ; 422 image illisible | — | `televerser_photos` |
| `DELETE /<id>/photos` | propriétaire | `UrlFichier` | 404 photo inconnue | — | `supprimer_photo` |
| `PUT /<id>/photos/ordre` | propriétaire | `OrdrePhotos` | 400 si ce n'est pas une permutation des photos actuelles | — | `reordonner_photos` |
| `POST /<id>/documents` | propriétaire | multipart `files` ou `file` | 201 ; 400 au-delà de 6 pièces ou fichier refusé | — | `televerser_documents` |
| `GET /<id>/documents` | propriétaire ou `admin` | — | liens signés temporaires (`null` si impossible) | — | `lister_documents` |
| `DELETE /<id>/documents` | propriétaire | `UrlFichier` | 404 ; 409 pendant l'examen | — | `supprimer_document` |

« propriétaire » : rôle `landlord` ou `agency` et propriétaire de l'annonce, sinon 403.

#### `matches` (`/api/matches`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `POST /` | `tenant` | `Candidature` | 201 ; 403 `action_requise` ; 400 ; 409 (voir 1.1) | — | `create_match` |
| `GET /mes-candidatures` | `tenant` | `statut` | candidatures et compteurs | — | `mes_candidatures` |
| `GET /mes-demandes` | `landlord`, `agency` | `statut`, `listing_id` | passeport public du candidat tant que la candidature l'ouvre | — | `mes_demandes` |
| `GET /candidats-suggeres` | `landlord`, `agency` | `listing_id` (requis, 400), `limite` (≤ 30) | 403 annonce d'autrui ; profils réduits, score ≥ 50, abonnés Passeport en tête | — | `candidats_suggeres` |
| `GET /<id>` | les deux parties, `admin` | — | 404 pour tout autre lecteur (pas d'oracle) | — | `get_match` |
| `PUT /<id>/statut` | `landlord`, `agency` propriétaire | `DecisionCandidature` | 403 ; 409 ; 402 frais à payer ; 422 `devise_non_prise_en_charge` (location hors GNF) ; refus : `frais_a_rembourser` | — | `update_match_status` |
| `PUT /<id>/visite` | les deux parties | `Visite` | 403 ; 400 si non acceptée | — | `planifier_visite` |
| `PUT /<id>/conclure` | les deux parties (`landlord`, `agency` propriétaire, `tenant` auteur) | — | 200 `conclusion: declaree` (déclaration, ou redéclaration sans effet) ou `confirmee` (l'autre partie avait déclaré) ; 403 ; 400 si non acceptée (lot 2.5 suite) | — | `conclure_location` |
| `PUT /<id>/contester` | la partie qui n'a pas déclaré la conclusion | — | 200, candidature toujours `accepted` ; 403 déclarant ou tiers ; 409 aucune conclusion en attente (lot 2.5 suite) | — | `contester_conclusion` |
| `DELETE /<id>` | `tenant` auteur | — | 403 ; 400 si conclue | — | `retirer_candidature` |

#### `passport` (`/api/passport`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `GET /` | `tenant` | — | passeport privé, `etapes`, `abonnement` | — | `get_passport` |
| `POST /` | `tenant` | `MajPasseport` | situation, revenus, garant | — | `create_or_update_passport` |
| `PUT /preferences` | `tenant` | `Criteres` | 422 `budget_incoherent` | — | `update_preferences` |
| `POST /upload/<doc_type>` | `tenant` | multipart `file` ; `doc_type` : `cni_recto`, `cni_verso`, `passport`, `income` | 400 type ou fichier refusé | — | `upload_document` |
| `DELETE /upload/<doc_type>` | `tenant` | — | 400 type | — | `supprimer_document` |
| `GET /<tenant_id>` | connecté | — | complet pour le locataire et l'admin, public pour un bailleur à qui il a candidaté ; 404 sinon | — | `voir_passeport` |

#### `messages` (`/api/messages`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `GET /conversations` | connecté | — | conversations du compte, `non_lus` | — | `liste_conversations` |
| `GET /conversations/<id>` | participant | — | 403 ; fil complet, messages reçus marqués lus | — | `get_conversation` |
| `POST /conversations/<id>` | participant | `NouveauMessage` | 201 ; 403 | — | `envoyer_message` |
| `GET /par-match/<match_id>` | participant | — | 404 sans conversation ; 403 | — | `conversation_par_match` |
| `GET /non-lus` | connecté | — | compteur | — | `compteur_non_lus` |

#### `favorites`, `notifications`, `reviews`, `geo`

| Méthode et chemin | Accès | Corps | Réponses notables | Fonction |
|---|---|---|---|---|
| `GET /api/favorites/` | connecté | — | annonces visibles seulement | `favorites.liste_favoris` |
| `POST /api/favorites/<listing_id>` | connecté | — | 201 ; 200 si déjà présent ; 404 annonce | `favorites.ajouter_favori` |
| `DELETE /api/favorites/<listing_id>` | connecté | — | 200 dans tous les cas | `favorites.retirer_favori` |
| `GET /api/notifications/` | connecté | `limite` (≤ 100), `non_lues` | — | `notifications.liste` |
| `GET /api/notifications/non-lues` | connecté | — | compteur | `notifications.compteur` |
| `PUT /api/notifications/<id>/lue` | connecté | — | 403 notification d'autrui | `notifications.marquer_lue` |
| `PUT /api/notifications/tout-lire` | connecté | — | — | `notifications.tout_marquer_lu` |
| `DELETE /api/notifications/<id>` | connecté | — | 403 notification d'autrui | `notifications.supprimer` |
| `GET /api/reviews/user/<user_id>` | public | — | 404 ; avis, moyenne, répartition | `reviews.get_user_reviews` |
| `GET /api/reviews/a-donner` | connecté | — | locations conclues pas encore notées | `reviews.avis_a_donner` |
| `POST /api/reviews/` | partie à la location | `Avis` | 201 ; 400 non conclue ; 403 pas partie ; 409 déjà noté | `reviews.create_review` |
| `GET /api/geo/pays` | public | — | pays, devise, marché ouvert | `geo.get_pays` |
| `GET /api/geo/villes/<pays>` | public | — | 404 | `geo.get_villes` |
| `GET /api/geo/quartiers/<pays>/<ville>` | public | — | 404 | `geo.get_quartiers` |
| `GET /api/geo/referentiel` | public | — | lieux, devises, types de bien, marchés ouverts | `geo.referentiel` |

#### `payments` (`/api/payments`)

| Méthode et chemin | Accès | Corps | Réponses notables | Débit | Fonction |
|---|---|---|---|---|---|
| `GET /tarifs` | public | — | services, `devise`, `devises_prises_en_charge` (`["GNF"]`, lot 2.12) | — | `tarifs` |
| `POST /initier` | connecté | `InitierPaiement` | voir 1.4 (400, 403, 409, 422, 502, 503) ; certification : 400 sans pièce ou sans photo (lot 1.23) | 10/min par compte (sinon IP) | `initier_paiement` |
| `POST /callback` | public (webhook CinetPay) | `CallbackCinetPay`, JSON ou formulaire, champs inconnus ignorés | 200 pour tout corps valide, transaction inconnue ou déjà traitée comprises ; 400 ou 422 si `cpm_trans_id` manque ou si le corps est illisible ; 429 au-delà de la limite ; statut revérifié auprès de CinetPay | 60/min par IP | `cinetpay_callback` |
| `GET /mes-paiements` | connecté | `statut` | paiements du compte, `total_paye` | — | `mes_paiements` |
| `GET /<id>` | payeur, parties de la candidature, `admin` | — | 403 ; reçu | — | `recu` |
| `POST /<id>/verifier` | payeur | — | 403 ; revérification d'un paiement `pending` | 10/min par IP | `verifier_paiement` |

#### `admin` (`/api/admin`, rôle `admin` partout)

| Méthode et chemin | Corps | Réponses notables | Fonction |
|---|---|---|---|
| `GET /diagnostic` | — | état de la configuration, sans secret | `diagnostic` |
| `GET /stats` | — | tableau de bord ; caution et loyer historiques comptés à part | `stats` |
| `GET /cni-pending` | — | file des pièces d'identité, liens signés | `cni_pending` |
| `PUT /verify-cni/<user_id>` | `Decision` | 422 `piece_absente` si approuvée sans pièce ; refus sans pièce : demande classée | `verify_cni` |
| `GET /revenus-pending` | — | file des justificatifs | `revenus_pending` |
| `PUT /verify-revenus/<user_id>` | `Decision` | 404 sans passeport ; 422 `piece_absente` | `verify_revenus` |
| `GET /certifications-pending` | — | annonces en examen, pièces en liens signés | `certifications_pending` |
| `PUT /certifier/<listing_id>` | `Decision` | 400 refus sans motif ; 409 hors examen (lot 1.23) | `certifier_annonce` |
| `GET /paiements-a-rembourser` | — | motif `hors_plateforme`, `doublon`, `candidature_close` ou `ecartee_par_le_bailleur` (lot 2.12) | `paiements_a_rembourser` |
| `PUT /paiements/<id>/rembourse` | `Remboursement` | 404 ; 409 si pas `a_rembourser` | `marquer_rembourse` |
| `GET /users` | paramètres `page`, `per_page` (≤ 200), `role`, `q` | — | `list_users` |
| `PUT /users/<user_id>/statut` | `StatutCompte` | 400 sur soi-même ; 409 compte supprimé | `basculer_statut` |

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#18** : `backend/openapi.json` (OpenAPI 3.1), `flask api spec [--check]`, `x-roles` par opération, modèles stricts de `schemas/reponses.py` validés contre chaque `to_dict()` pendant les tests, types `frontend/src/api/schema.gen.ts`. Les réponses de succès ne sont pas encore décrites route par route. Après #18, toute PR qui touche à l'API met à jour `reponses.py` et régénère la spécification (règle ajoutée à `docs/agents/LANES.md`).
> - **#22** : `POST /api/auth/logout` (jeton d'accès ou de rafraîchissement) ; `POST /login` : + 50/15 min par IP et 30/h par e-mail, échecs seulement ; `PUT /password` : 5/h par compte.
> - **#32** : `POST /login` accepte un numéro vérifié dans `email` (+ 10/15 min par IP + numéro et 30/h par numéro, échecs seulement) ; `POST /api/auth/mot-de-passe-oublie` (`DemandeReinitialisation` ; même réponse 200 dans tous les cas ; 10/h par IP, 5/h par numéro) ; `POST /api/auth/mot-de-passe-oublie/confirmer` (`ConfirmationReinitialisation` ; un seul refus 400 pour tous les échecs ; 20/h par IP et 10/h par numéro sur les échecs) ; 422 `telephone_invalide`.
> - **#21** : `POST /send-otp` : 429 « service momentanément saturé » au plafond global.
> - **#31** : `POST /api/listings/` : 403 `telephone_non_verifie` ; `proprietaire_verifie` dans `User`.
> - **#37** : `PUT /api/listings/<id>/retirer`, `PUT /api/listings/<id>/reactiver` (403 `telephone_non_verifie`, 409 `annonce_conclue`) ; `GET /mes-annonces?inclure_retirees=1` ; champs propriétaire `retiree`, `certification_resoumission` ; 402 de certification enrichi ; `/payments/initier` : 409 pour une certification sans objet.
> - **#39** : `PUT /api/listings/<id>/confirmer` (`landlord` ou `agency` propriétaire ; 200 avec `expiration_prevue` ; 409 `annonce_retiree`, `annonce_conclue`) ; `PUT /<id>` compte comme une activité, même sans changement.
> - **#20** : 409 pendant l'examen sur `PUT /<id>` (champ certifié), `POST`/`DELETE /<id>/photos` ; 409 sur `DELETE /<id>/documents` d'une annonce certifiée.
> - **#33** : `PUT /matches/<id>/statut` : 402 (`action_requise`, `paiement`), 400 hors GNF ; `PUT /listings/<id>` : 409 changement de type ; `/payments/initier` : type `frais_mise_en_relation`, 422 `type_retire` pour `commission` ; `/payments/tarifs` sans bloc `commission`.
> - **#30** : `GET /messages/conversations?page=&per_page=` (≤ 50) ; `GET` d'un fil `?limite=&avant=` (≤ 100, bloc `pagination`) ; champs `ecriture_fermee`, `motif_fermeture` ; `POST` d'un message : 409 `motif` ; `GET /api/messages/modeles`. Sans paramètre, réponses inchangées.
> - **#38** : `PUT /matches/<id>/visite` : 422 `date_passee`, `date_trop_lointaine`.
> - **#24** : `GET /reviews/user/<id>` : moyenne par auteur, champ `auteurs` ; `reviewer` d'un avis réduit s'il est locataire.
> - **#26** : `POST /passport/upload/<doc_type>` : 422 si le contenu ne correspond pas à son type (`services/stockage.py:type_reel`), avec `details` vide. Les pièces de propriété (`POST /listings/<id>/documents`) restent en 400.
> - **#29** : en-têtes de sécurité sur toutes les réponses de l'API (`nosniff`, CSP `default-src 'none'; frame-ancestors 'none'`, `X-Frame-Options`, `Referrer-Policy`, HSTS un an).

---

## 3. Règles transverses

### 3.1 Décisions D1 à D13

**Source.** D1, D3, D4, D6, D7, D8, D11, D12 et D13 viennent de la consigne de Kamano du 20/10/2026 aux agents ; D2, D5 et D10 de `docs/BACKLOG.md` (15/10/2026). La consigne du 27/10/2026 révise D13 et tranche les questions de la section 4.1. Ces consignes ne sont pas recopiées dans `docs/BACKLOG.md`, que seul Kamano modifie.

État au 27/10/2026, après l'intégration des PR #19 à #48 (`main` = `f833a17`, déployé).

| # | Décision | Dans le code de `main` | En PR |
|---|---|---|---|
| D1 | Frais fixes de mise en relation, 250 000 GNF, payés par le bailleur à l'acceptation ; remplacent les 6 % ; vente gratuite. 27/10 : GNF seulement ; remboursés si le bailleur refuse ou annule après avoir payé, pas si le locataire se retire | appliquée : 402 à l'acceptation d'une location, acceptation à la confirmation du paiement (`routes/payments.py:FRAIS_MISE_EN_RELATION_GNF`, `refus_acceptation_sans_frais`, `_confirmer`) ; commission retirée | #51 (remboursement, 422 hors GNF), #52 (CGU, tarifs) |
| D2 | A : caution et premier loyer hors plateforme | appliquée : refus à l'initiation (`schemas/payments.py:PAIEMENTS_HORS_PLATEFORME`), encaissement éventuel → `a_rembourser` | — |
| D3 | Téléphone vérifié par OTP pour publier ; CNI validée = badge « Propriétaire vérifié », sans bloquer. 27/10 : annonces existantes de bailleurs non vérifiés masquées 14 jours après notification | appliquée pour les nouvelles annonces (403 `telephone_non_verifie`) et le badge (`proprietaire_verifie`) | lot 2.13 : relance puis masquage à J+14 des annonces existantes, sans migration (1.2) |
| D4 | Re-soumission d'une certification refusée gratuite une fois, payante ensuite | appliquée (`routes/listings.py:RESOUMISSIONS_GRATUITES`, `certification_a_payer`) | — |
| D5 | A : pièces supprimées dès la décision, 12 mois au plus sans décision | appliquée : suppression à la décision, purge par `flask donnees purger-pieces` (`DUREE_CONSERVATION_PIECES_JOURS = 365`) ; **rien ne la lance chaque nuit** (voir D13) | #49 |
| D6 | Expiration après 30 jours sans activité, relance à J-7 | appliquée (`routes/listings.py:expirer_annonces`, `flask annonces expirer`) | — |
| D7 | 5 candidatures actives au plus par locataire | appliquée (`routes/matches.py:PLAFOND_CANDIDATURES_ACTIVES`, 409 `plafond_candidatures`) | — |
| D8 | Avis possible 30 jours après la conclusion | appliquée depuis `completed_at` (`routes/reviews.py:DELAI_AVIS`), qui est depuis le lot 2.5 suite la date de CONFIRMATION de la conclusion par l'autre partie (ou d'office à J+7) | lot 2.5 suite (migration `e3c58a1f6b24`) |
| D9 | Hébergement Render | offre gratuite ; procédure de réveil par UptimeRobot décrite dans `docs/RUNBOOK_PHASE1.md` §9 (mise en place non vérifiée) ; ouverte au backlog | — |
| D10 | A : un seul dépôt ; déploiement séparé (3.9) et contrat d'API (3.10) | un seul dépôt, `buildFilter` par service | #50 (3.10, remplace #18) |
| D11 | Éditeur légal Kamino, champs laissés vides. « Kamino » est le nom de l'éditeur légal choisi, à ne pas confondre avec Kamano, le porteur du projet. | `frontend/src/lib/editeur.ts` : tous les champs vides, affichés « à compléter » | — |
| D12 | Justificatif de revenus valable 3 mois | appliquée (`services/donnees_personnelles.py:appliquer_validite_revenus`, 90 jours, `flask donnees expirer-revenus`) | — |
| D13 | Révisée le 27/10 : pas de Render Cron Job (carte bancaire exigée). Tâches nocturnes par une route interne protégée par un jeton, appelée chaque nuit par cron-job.org (gratuit) ; les clés de la base restent sur Render | `render.yaml` décrit encore le cron `tcheyna-purge-pieces`, mais les services Render ne sont pas gérés par un Blueprint : il n'a jamais été créé, **aucune tâche ne tourne la nuit** | #49 (route et réglage de cron-job.org) |

### 3.2 Couloirs, socle, migrations

- **Couloirs et socle partagé** : `docs/agents/LANES.md`. Une API qui change : la PR backend d'abord (changement additif, spécification à jour), la PR web ensuite avec « Dépend de #n ». #50 (qui remplace #18) y ajoute au socle `schemas/reponses.py`, `openapi.py`, `backend/openapi.json` et `frontend/src/api/schema.gen.ts`.
- **Migrations**. Source de ces règles : la consigne de Kamano du 20/10/2026, qui n'est écrite nulle part dans le dépôt. `LANES.md` n'a pas de section dédiée. `backend/migrations/README` ne décrit que la mise en œuvre technique ; seule la règle du RLS y est reprise, par #19.
  - une seule tête Alembic, une seule migration ouverte à la fois. Tête sur `main` et en production (27/10/2026) : `4506c18d7fd6` (chaîne `d5a017c5d0f3` → `3b8e2c41f7a9` → `7c4f1d2e9a6b` → `694ce1497b2e` → `4506c18d7fd6`, RLS sur toutes les tables). Lot 1.14 en PR : `b1e4a7c9d203` (numéro unique parmi les seuls vérifiés) ;
  - révision additive, compatible avec le code déjà en production ;
  - toute nouvelle table active le RLS dans sa révision (`ALTER TABLE … ENABLE ROW LEVEL SECURITY`), seulement si `op.get_context().dialect.name == "postgresql"`. La CI et `backend/tests/test_migrations_rls.py` échouent sinon ;
  - le corps de la PR donne le SQL à appliquer en production **avant** le merge (sortie de `flask db upgrade <précédente>:<nouvelle> --sql`, dialecte PostgreSQL) et une requête de contrôle en lecture seule (`SELECT version_num FROM alembic_version;`) ; titre préfixé `[MIGRATION]`.
- **Migrations à venir, une à la fois, dans cet ordre (consigne du 27/10/2026)** : 1.14 unicité (`b1e4a7c9d203`, mergée le 16/12/2026) de `users.phone` parmi les numéros vérifiés ; 2.5 suite, conclusion confirmée (en PR, `e3c58a1f6b24`) ; 2.7 suite, confirmation de visite ; 2.6 signalements ; 2.9 reçu de caution ; 3.2 compteur de vues ; 3.4 clé d'idempotence ; 3.7 notifications push. 3.6 (journal d'événements) attend le PRD. 2.13 (délai de 14 jours des annonces de bailleurs non vérifiés) sort de cette file le 15/12/2026 : la date de relance est tenue par le journal `verifications`, sans colonne nouvelle. Pistes encore sans lot : dépôt de la pièce d'identité d'un bailleur (#31) ; index sur `otp_codes.created_at` et empreinte du numéro (#21).
- **Matrice d'accès** : toutes les règles « qui voit quoi » vivent dans `services/acces.py` : passeport complet (le locataire, l'admin) ou public (un bailleur qui a reçu une candidature `pending`, `accepted` ou `completed`) ; adresse exacte (propriétaire, admin, locataire dont la candidature est `accepted` ou `completed`) ; annonce retirée (propriétaire, admin, candidats). Les sérialisations masquent par défaut (`models.py:Listing.to_dict`).

### 3.3 Tâches planifiées et commandes `flask`

Aucune tâche ne se déclenche seule dans l'application (`commandes.py`). **Sur `main`, aucune ne tourne la nuit** (voir D13).

| Commande | Rôle | Fréquence |
|---|---|---|
| `flask donnees retenter-suppressions` | reprend les suppressions de fichiers en échec (`fichiers_a_supprimer`) ; sort en erreur s'il en reste | quotidienne |
| `flask donnees purger-pieces` | D5 : supprime les pièces sans décision au-delà de `DUREE_CONSERVATION_PIECES_JOURS` ; refuse sans valeur valide | quotidienne |
| `flask donnees expirer-revenus` | D12 : relance à J-7, puis expiration des revenus vérifiés | quotidienne |
| `flask annonces masquer-non-verifiees` | D3 (lot 2.13) : relance, puis masquage 14 jours plus tard, des annonces en ligne des bailleurs au téléphone non vérifié | quotidienne |
| `flask annonces expirer` | D6 : relance à J-7, puis retrait des annonces sans activité depuis 30 jours | quotidienne |
| `flask visites rappeler` | rappel des visites d'aujourd'hui et de demain aux deux parties, sans doublon | quotidienne |
| `flask candidatures confirmer-conclusions` | D8, lot 2.5 suite : rappel la veille, puis confirmation d'office à J+7, des conclusions déclarées sans réponse ; sans doublon | quotidienne |
| `flask donnees rattraper-pieces-decidees` | supprime les pièces validées avant le lot 1.5 | une fois |

Le `startCommand` ci-dessous est celui du cron `tcheyna-purge-pieces` dans `render.yaml` sur `main` depuis l'intégration du 27/10 (commande unique de l'ancienne annexe). Chaque étape tourne même si la précédente échoue, et le code de sortie est celui de la première étape en échec. **Ce service n'existe pas chez Render** : les services n'étant pas gérés par un Blueprint, `render.yaml` n'est pas appliqué, et la consigne du 27/10 abandonne le Render Cron Job (D13 révisée).

```yaml
    startCommand: >-
      cd backend && flask donnees retenter-suppressions; reprise=$?;
      flask donnees purger-pieces; purge=$?;
      flask donnees expirer-revenus; revenus=$?;
      flask annonces expirer; annonces=$?;
      flask visites rappeler; visites=$?;
      for code in $reprise $purge $revenus $annonces $visites; do
      [ "$code" -ne 0 ] && exit "$code"; done; exit 0
```

> [!NOTE]
> **Changements en PR (non mergés)**
> - **#49** (lot 1.25, D13 révisée) : `POST /api/interne/taches-nocturnes`, protégée par l'en-tête `X-Taches-Jeton` (`TACHES_NOCTURNES_JETON`, distinct des autres clés ; absente : 404), 5 échecs par heure et par IP et 10 appels par jour avec le bon jeton (les échecs ne comptent pas contre lui), sans CORS. Elle enchaîne les cinq tâches quotidiennes ci-dessus dans le même ordre, par les mêmes fonctions, chacune même si une précédente échoue, avec un budget de 5 s par étape (3 s par étape, 7 étapes, 21 s). Elle répond 200, ou 500 si une étape échoue. Appelée chaque nuit à 03:00 (Africa/Conakry) par cron-job.org. Le service `type: cron` sort de `render.yaml`. Réglage : `docs/RUNBOOK_PHASE1.md` §11.
> - **#50** (lot 3.10) : `flask api spec [--check]` écrit ou vérifie `backend/openapi.json`, à chaque changement d'API et en CI.
> - **Lot 1.22** : `flask admin reinitialiser-mot-de-passe <email>`, récupération manuelle d'un compte administrateur.
> - **Lot 2.5 suite** : étape nocturne `confirmation_conclusions` (compteurs `rappels`, `confirmations`, `en_echec`), après `rappels_visites`, par la même fonction que `flask candidatures confirmer-conclusions`. Budget : 3 s par étape (7 étapes, 21 s).

---

## 4. Questions ouvertes

### 4.1 Questions posées à Kamano dans les PR #18 à #41 (tranchées le 27/10/2026)

Une ligne par question, regroupées par thème. Kamano les a tranchées le 27/10/2026 : décision explicite, ou « choix du lot retenu ». Le détail et les options sont dans le corps de chaque PR (toutes fermées ; leur contenu est dans `main`, sauf #18, remplacée par #50).

**Comptes, connexion, SMS**
- #21 : indicatifs acceptés pour l'OTP : seulement les marchés ouverts (A), ou tous avec un plafond séparé plus bas hors marchés ouverts (B) ? **Tranché le 27/10 : choix du lot retenu** — tous les indicatifs restent acceptés, sans plafond séparé (`PHONE_RE` inchangé). Restreindre les pays de destination dans le tableau de bord Africa's Talking : action manuelle, reste à faire par Kamano.
- #21 : plafonds globaux de 100 SMS par heure et 500 par 24 h ? **Tranché le 27/10 : choix du lot retenu** — 100 par heure et 500 par 24 h, alerte dans les journaux à 80 % (`routes/auth.py:OTP_PLAFOND_GLOBAL_*`).
- #22 : limites de connexion de 50 échecs par 15 min par IP et 30 par heure par e-mail ? **Tranché le 27/10 :** limites gardées.
- #22 : blocage ciblé d'un compte par la limite par e-mail ? **Tranché le 27/10 : choix du lot retenu** — risque accepté, aucune parade ajoutée : le blocage ne touche que la connexion par mot de passe et dure au plus une heure.
- #22, #27 : la déconnexion ferme tous les appareils du compte ? **Tranché le 27/10 :** voulu.
- #22 : confirmer `TRUSTED_PROXY_HOPS` par `/api/admin/diagnostic`. **Action manuelle, reste à faire par Kamano** (aussi demandée par #49 avant la mise en service des tâches nocturnes).
- #25 : le repli `AT_USERNAME = "sandbox"` de `config.py` doit-il devenir `""` ? **Tranché le 27/10 : choix du lot retenu** — le repli `"sandbox"` de `backend/config.py` est gardé ; `render.yaml` passe `AT_USERNAME` en `sync: false`.
- #32 : durée et essais du code de réinitialisation ? **Tranché le 27/10 : choix du lot retenu** — 10 min et 5 essais, comme la vérification du téléphone.
- #32 : quota propre à la réinitialisation, ou parade contre la privation de récupération ? **Tranché le 27/10 : choix du lot retenu** — ni l'un ni l'autre : quotas partagés avec la vérification (5 codes par compte et par numéro sur 24 h), plus le plafond global.
- #32 : valeurs des limites de la réinitialisation et de la connexion par téléphone ? **Tranché le 27/10 : choix du lot retenu** — demande 10/h par IP et 5/h par numéro ; confirmation 10 échecs/h par numéro et 20/h par IP ; connexion par téléphone 30 échecs/h par numéro.
- #32 : exclure les admins de la connexion par téléphone et de la récupération par SMS ? **Tranché le 27/10 :** oui. Récupération d'un admin : parcours manuel (lot 1.22, commande `flask admin reinitialiser-mot-de-passe`).
- #32 : après une réinitialisation, ouvrir une session ou exiger une connexion ? **Tranché le 27/10 : choix du lot retenu** — aucune session ouverte d'office : tous les jetons sont révoqués, l'utilisateur se reconnecte.
- #32 : prévenir le titulaire par SMS après une réinitialisation ? **Tranché le 27/10 : choix du lot retenu** — non (chaque SMS est facturé).
- #41 : texte pour les administrateurs, ou parcours manuel documenté ? **Tranché le 27/10 :** parcours manuel documenté (lot 1.22).
- #41 : page « Mot de passe oublié » accessible à un utilisateur connecté ? **Tranché le 27/10 : choix du lot retenu** — oui ; la session de l'appareil est vidée quand la réinitialisation réussit.
- #29 : HSTS de l'API ? **Tranché le 27/10 : choix du lot retenu** — `max-age=31536000` (un an), sans `includeSubDomains` ni `preload`.

**Annonces et certification**
- #20 : après une annulation de certification : nouvel examen complet (A) ou réexamen gratuit (B) ? **Tranché le 27/10 : choix du lot retenu** — l'annonce repasse à `none`, puis nouvelle demande avec examen complet, sans nouveau paiement (voir #37, option B).
- #20 : action « renoncer à la certification » ? **Tranché le 27/10 : choix du lot retenu** — pas d'action dédiée ; une pièce ne se retire pas d'une annonce certifiée (409).
- #31 : annonces déjà publiées par des bailleurs au téléphone non vérifié ? **Tranché le 27/10 :** notification, puis masquage au bout de 14 jours s'ils n'ont pas vérifié (lot 2.13). **Tranché le 15/12/2026 :** les passeports déjà ouverts ne sont pas fermés ; les candidatures restent inchangées, comme pour un retrait ou une expiration. Le lot 2.13 tient la date de relance dans le journal `verifications`, sans migration.
- #31 : dépôt de la pièce d'identité d'un bailleur ? **Non tranché** : #31 n'a rien implémenté ; il recommande une table dédiée avec RLS (ou, plus simple, des colonnes sur `users`), sans réutiliser `TenantPassport`. À trancher avec la migration qui l'ajoutera.
- #31, #34 : libellé du badge pour une agence ? **Tranché le 27/10 : choix du lot retenu** — « Propriétaire vérifié » partout, agence comprise (`BadgeVerification.tsx:LIBELLE_PROPRIETAIRE_VERIFIE`).
- #37 : D4 : une re-soumission gratuite par annonce, ou une par paiement ? **Tranché le 27/10 : choix du lot retenu** — une seule par annonce (`RESOUMISSIONS_GRATUITES = 1`) ; chaque paiement suivant couvre un examen.
- #37 : certification accordée puis annulée par une modification ? **Tranché le 27/10 : choix du lot retenu** — B : la redemande reste gratuite, seuls les refus consomment un examen.
- #37 : au retrait d'une annonce, que deviennent les candidatures en cours ? **Tranché le 27/10 : choix du lot retenu** — elles restent en l'état, sans notification, au retrait comme à la réactivation.
- #37 : un bien déjà loué se republie par une nouvelle annonce, avec une nouvelle certification payante ? **Tranché le 27/10 : choix du lot retenu** — oui : une annonce conclue ne se réactive pas (409 `annonce_conclue`).
- #37 : suspendre la mise en avant pendant un retrait ? **Tranché le 27/10 : choix du lot retenu** — non, elle continue de courir.
- #39 : définition de l'activité ? **Tranché le 27/10 : choix du lot retenu** — publication, écriture du propriétaire sur l'annonce (y compris un enregistrement sans changement et `PUT /confirmer`), dernière candidature reçue. Les vues, la décision de certification et la mise en avant ne comptent pas.
- #39 : annonce en mise en avant payée ? **Tranché le 27/10 : choix du lot retenu** — épargnée jusqu'à la fin de la mise en avant, puis relancée, puis retirée 7 jours après.
- #39 : préavis garanti de 7 jours après la relance, y compris au premier passage ? **Tranché le 27/10 : choix du lot retenu** — oui, jamais de retrait moins de 7 jours après la relance.
- #39 : candidatures en attente d'une annonce expirée ? **Tranché le 27/10 : choix du lot retenu** — laissées en l'état ; le propriétaire est informé, pas les candidats.
- #39 : exiger le téléphone vérifié pour confirmer une annonce ? **Tranché le 27/10 : choix du lot retenu** — non ; seule la remise en ligne (`/reactiver`) l'exige.
- #39 : relance d'expiration par SMS ? **Tranché le 27/10 : choix du lot retenu** — non, notification dans l'application seulement.

**Frais de mise en relation (D1)**
- #33, #36 : montants hors GNF ? **Tranché le 27/10 :** GNF seulement pour l'instant ; services payants refusés sur une annonce en XOF, GHS ou NGN, avec un message clair (lot 2.12, #51).
- #33, #36 : remboursement si le bailleur refuse après avoir payé, ou si le locataire se retire ? **Tranché le 27/10 :** remboursés si le bailleur refuse ou annule après avoir payé ; pas remboursés si le locataire se retire (lot 2.12, #51).
- #33, #36 : délai pour payer ? **Tranché le 27/10 : choix du lot retenu** — aucun ; un paiement en attente bloque seulement un nouvel essai pendant 30 min.
- #33, #36 : agences ? **Tranché le 27/10 : choix du lot retenu** — mêmes frais, 250 000 GNF par candidature de location acceptée.
- #33 : candidatures acceptées avant le déploiement, commissions de 6 % déjà payées ou en attente ? **Tranché le 27/10 : choix du lot retenu** — les candidatures restent acceptées sans frais ; les commissions sont conservées telles quelles (lisibles, une commission en attente reste confirmable).
- #33, #36 : conclusion avec un autre candidat pendant un paiement de frais ? **Tranché le 27/10 : choix du lot retenu** — le paiement passe « à rembourser » (motif `candidature_close`).
- #36 : article 8 des CGU : viser aussi la poursuite hors plateforme d'une candidature reçue sur Tcheyna ? **Tranché le 27/10 : choix du lot retenu** — non ; l'article vise la soustraction aux frais (présenter une location comme une vente).
- #36 : commissions de l'ancien barème encore dues ? **Tranché le 27/10 : choix du lot retenu** — abandonnées : elles ne peuvent plus être payées (type `commission` refusé).

**Passeport, avis, revenus**
- #24 : niveau 4 exigé de 3 auteurs distincts ? **Tranché le 27/10 :** validé.
- #24 : recalculer tout de suite le niveau des comptes concernés ? **Tranché le 27/10 : choix du lot retenu** — non ; le niveau se recalcule au prochain événement (avis reçu, décision admin, changement de passeport).
- #24 : moyenne par auteur, ou note la plus récente ? **Tranché le 27/10 : choix du lot retenu** — moyenne par auteur, puis moyenne des auteurs.
- #35 : 3 mois depuis le dépôt ou depuis la validation ? **Tranché le 27/10 : choix du lot retenu** — depuis le dépôt (`revenus_deposes_le`).
- #35 : demander la date du justificatif lui-même ? **Tranché le 27/10 : choix du lot retenu** — non.
- #35 : 90 jours ou 3 mois calendaires ? **Tranché le 27/10 : choix du lot retenu** — 90 jours (`VALIDITE_REVENUS_JOURS`).
- #35 : préavis de 7 jours au premier passage ? **Tranché le 27/10 : choix du lot retenu** — oui, 7 jours après la relance. Vérifier si `flask donnees rattraper-pieces-decidees` a déjà tourné en production : **action manuelle, reste à faire par Kamano** (requête en lecture seule dans #35).
- #35 : relance par SMS ? **Tranché le 27/10 : choix du lot retenu** — non.
- #35 : garder la validation en cours jusqu'à la décision sur un nouveau justificatif ? **Tranché le 27/10 : choix du lot retenu** — non : un nouveau dépôt annule la validation jusqu'à la décision de l'admin.

**Messagerie et visites**
- #30 : modèles de messages ? **Tranché le 27/10 : choix du lot retenu** — les textes de #30, en français seulement, servis par l'API (`GET /api/messages/modeles`).
- #30 : écriture après une location conclue ? **Tranché le 27/10 : choix du lot retenu** — reste ouverte, sans délai.
- #30 : prévenir l'autre partie quand une discussion se ferme ? **Tranché le 27/10 : choix du lot retenu** — non.
- #40 : puces de messages types masquées dès qu'on écrit ? **Tranché le 27/10 : choix du lot retenu** — oui, elles restent masquées tant que la saisie contient du texte.
- #38 : marge minimale avant une visite ? **Tranché le 27/10 : choix du lot retenu** — aucune : la date doit être strictement future.
- #38 : borne haute de 365 jours ? **Tranché le 27/10 : choix du lot retenu** — gardée.
- #38 : rappel de visite par SMS ? **Tranché le 27/10 : choix du lot retenu** — non.
- #38 : rappel à 03:00 ou second cron vers 08:00 ? **Tranché le 27/10 : choix du lot retenu** — dans l'appel de 03:00, le seul appel nocturne (D13 révisée, #49).
- #38 : après la confirmation des visites, rappeler aussi les visites non confirmées ? **Sans objet pour l'instant** : la confirmation n'existe pas encore (lot 2.7 suite, avec migration). À décider avec ce lot.
- #38 : pas de rappel pour une candidature conclue ? **Tranché le 27/10 : choix du lot retenu** — voulu : seules les candidatures acceptées sont rappelées.

**Exploitation et lots**
- #28 : services Render créés par un Blueprint ? **Tranché le 27/10 :** non. D13 révisée : pas de Render Cron Job (carte bancaire exigée) ; tâches nocturnes par une route interne protégée par un jeton, appelée par cron-job.org (lot 1.25, #49). En-têtes du site posés à la main (lot 1.24, #53).
- #23 : Pillow 13 ? **Tranché le 27/10 : choix du lot retenu** — gardé (`pillow==13.0.0`).
- #18 : lot 3.11 qui décrit les réponses de succès route par route ? **Tranché le 27/10 : choix du lot retenu** — oui, à ouvrir après #50 (qui remplace #18).
- #20, #21 : inscrire au backlog les numéros de lots proposés (1.12, 1.13, 1.15 à 1.21, 2.10, et ceux de la file du 27/10 : 1.22 à 1.25, 2.12, 2.13). **Action manuelle, reste à faire par Kamano** (seul Kamano modifie `docs/BACKLOG.md`).

### 4.2 Constats relevés en écrivant ce document

Ce sont des constats sur le code de `main`, pas des règles. La consigne du 27/10/2026 les confie au lot 1.23, un commit par constat. Les constats 1 à 4 sont corrigés par le lot 1.23 (règles reportées en 1.1, 1.3, 1.6 et 2.2) ; le 5 touche `backend/app/__init__.py` (socle) et attend que le socle soit libre.

1. La désactivation d'un compte par un admin (`routes/admin.py:basculer_statut`) ne retire pas ses annonces, contrairement à la désactivation par le titulaire (`routes/users.py:desactiver_compte`). Elles restent dans la recherche et ouvertes aux candidatures (`routes/matches.py:create_match` ne regarde pas le bailleur), alors que son profil répond 404.
2. `PUT /api/admin/certifier/<id>` ne vérifie pas que l'annonce est en examen : un admin peut certifier ou refuser une annonce `none`.
3. La confirmation d'un paiement de certification met l'annonce en examen sans vérifier pièces et photos (`routes/payments.py:_confirmer`), contrairement à `routes/listings.py:demander_certification`.
4. Une candidature refusée peut encore être « retirée » par le locataire (`rejected` → `cancelled`) : `retirer_candidature` ne refuse que `completed`.
5. Le format d'erreur n'est pas uniforme : beaucoup d'erreurs de route n'ont pas de `details` (2.1).

---

## 5. Annexe : état de l'intégration et ordre de merge

**Intégration du 27/10/2026, faite.** Les PR #19 à #48 ont été réunies dans la branche `claude/integration-2026-10-27`, avec trois commits d'intégration (test du lot 2.10 aligné sur la règle des auteurs distincts, test d'actualité qui simule le compte connecté, `startCommand` unique du cron). `main` = `f833a17`, déployé (Render `live`). Contrôles après déploiement : `/health`, recherche (dont le tri « match »), connexion, `/payments/tarifs`, en-têtes de sécurité de l'API, aucune erreur dans les journaux. Base de production à la révision `4506c18d7fd6`, RLS actif sur toutes les tables. Les PR #2 à #17 et #19 à #48 sont fermées ; #18 est remplacée par #50.

**Écarts constatés en production** :
- `render.yaml` n'est pas appliqué (pas de Blueprint). Le site statique n'envoie que `nosniff` et HSTS, posés par Render ; les en-têtes de la #25 (CSP, `Referrer-Policy`, `Permissions-Policy`, cache) sont à poser à la main (#53, `docs/RUNBOOK_PHASE1.md` §12).
- Le cron `tcheyna-purge-pieces` n'existe pas : aucune tâche nocturne ne tourne, purge D5 comprise (#49).

**PR ouvertes au 27/10/2026, dans l'ordre de merge proposé.** Aucune ne contient de migration. L'essai de fusion deux à deux (`git merge-tree`) passe sans conflit.

| Ordre | PR | Lot | Dépend de | Action manuelle |
|---|---|---|---|---|
| 1 | #49 | 1.25 tâches nocturnes | — | jeton sur Render, tâche cron-job.org, `TRUSTED_PROXY_HOPS` |
| 2 | #50 | 3.10 contrat d'API | — | — |
| 3 | #51 | 2.12 frais (backend) | — | — |
| 4 | #52 | 2.12 frais (web) | #51 | — |
| 5 | #53 | 1.24 Render hors Blueprint | — | en-têtes du site statique |
| 6 | #55 | 1.22 récupération d'un admin | — | — |
| 7 | #54 | 0.3 suite (ce document) | — | — |

Après #50, toute PR qui change une réponse de l'API met à jour `backend/app/schemas/reponses.py`, puis lance `flask api spec` et `npm run api:types`. Les tests et la CI le vérifient.
