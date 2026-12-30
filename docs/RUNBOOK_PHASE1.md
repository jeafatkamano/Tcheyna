# Mise en production de la phase 1

Pour Kamano. Commandes PowerShell, depuis le poste Windows, dans
`C:\Users\Kamano\Desktop\Desktop\Tcheyna`. Durée : 1 h à 2 h, dont l'essentiel
est la comparaison des schémas (étape 3).

Render déploie `main` automatiquement : **tant que la base de production n'est
pas prête, ne merge rien sur `main`.** L'offre gratuite de Render n'a pas de
shell : tout ce qui touche la base se fait depuis ton poste.

La référence technique reste `backend/migrations/README`. Ce document l'applique
pas à pas ; en cas de doute, c'est le README qui fait foi.

---

## 0. Outils, une seule fois

1. **Version de PostgreSQL de Supabase** : SQL Editor → `select version();`.
   Note la version majeure (15, 16 ou 17).
2. **PostgreSQL pour Windows, même version majeure ou plus récente** : il
   fournit `pg_dump`, `pg_restore`, `psql`, et un serveur local vide pour la
   comparaison de l'étape 3 (sans Docker).

   ```powershell
   winget install PostgreSQL.PostgreSQL.17      # adapte 17 à la version notée
   $env:Path += ";C:\Program Files\PostgreSQL\17\bin"
   pg_dump --version
   ```
   `pg_dump` refuse une base plus récente que lui : sa version doit être ≥ celle
   de Supabase.
3. **Python 3.12 et les dépendances du backend** :

   ```powershell
   cd backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   cd ..
   ```
4. **Chaîne de connexion de production** : Supabase → Project Settings →
   Database → Connection string → **Session pooler** (port 5432). La connexion
   directe `db.<projet>.supabase.co` est en IPv6 seulement sur l'offre gratuite ;
   le pooler passe en IPv4. Ne colle cette chaîne **que** quand une étape la
   demande, jamais dans un fichier versionné.

## 1. Vérifier les variables Render avant tout merge

Render → service `tcheyna-api` → Environment.

| Variable | Exigence | Si elle manque |
|---|---|---|
| `SECRET_KEY`, `JWT_SECRET_KEY` | ≥ 32 caractères, pas une valeur d'exemple (lot 1.10 : sinon l'API refuse de démarrer) | Générer : `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Changer `JWT_SECRET_KEY` déconnecte tout le monde. |
| `OTP_HMAC_KEY` | Facultatif ; s'il est rempli, ≥ 32 caractères | Laisser vide : il est dérivé de `SECRET_KEY` |
| `DATABASE_URL` | URL PostgreSQL de Supabase | Bloquant |
| `TRUSTED_PROXY_HOPS` | `1` (répartiteur Render) | Défaut du code : 1 |
| `RATELIMIT_STORAGE_URI` | Secret : `rediss://default:<jeton>@<hôte>.upstash.io:6379` (Upstash, §14) | Défaut du code : `memory://`, compteurs par worker ; avertissement dans les journaux au démarrage |
| `CORS_ORIGINS` | `https://tcheyna.onrender.com,https://localhost` : l'adresse du site **et** `https://localhost`, origine de l'application Android (sans `/` final, séparées par une virgule) | Le site, ou l'application Android, ne peut plus appeler l'API (voir ci-dessous) |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Renseignés | Les téléversements sont refusés |
| `CINETPAY_*`, `AT_*` | Renseignés si les paiements et SMS sont réels | Paiements en attente, OTP renvoyé par l'API |

Si le service a été créé par le Blueprint (`render.yaml`), Render a généré les
trois clés ; vérifie seulement qu'elles existent. S'il a été créé à la main,
c'est cette étape qui évite un déploiement qui ne démarre pas.

**Origine manquante dans `CORS_ORIGINS`** (incident du 28 au 30/10/2026 :
l'APK ne pouvait ni inscrire ni connecter). Ce que l'on observe :

- la requête de contrôle `OPTIONS` répond **200**, mais **sans** en-tête
  `Access-Control-Allow-Origin` ;
- la WebView (ou le navigateur) bloque alors la vraie requête, et l'écran
  affiche une erreur réseau ;
- aucun `POST /api/auth/*` n'arrive dans les journaux de `tcheyna-api` : seul
  le `OPTIONS` y figure.

Contrôle, en PowerShell (`curl.exe`, pas l'alias `curl` de PowerShell) :

```powershell
curl.exe -s -o NUL -D - -X OPTIONS https://tcheyna-api.onrender.com/api/auth/login -H "Origin: https://localhost" -H "Access-Control-Request-Method: POST"
```

La réponse doit contenir `access-control-allow-origin: https://localhost`
(majuscules ou minuscules, selon le proxy).
Refais-le avec `-H "Origin: https://tcheyna.onrender.com"` pour le site. Si la
ligne manque, corrige `CORS_ORIGINS` dans Render → `tcheyna-api` →
Environment, enregistre (Render redéploie), puis relance le contrôle.

## 2. Sauvegarde complète

```powershell
$env:PGPROD = Read-Host "Chaîne Session pooler de PRODUCTION"
pg_dump --format=custom --no-owner --no-privileges --schema=public `
        --file="tcheyna_prod_$(Get-Date -Format yyyyMMdd_HHmm).dump" $env:PGPROD
```

Garde le fichier `.dump` hors du dépôt (il contient des données personnelles)
et supprime-le après la phase 1 si tout va bien. Restauration, seulement en
cas de casse (étape 7) :

```powershell
pg_restore --clean --if-exists --no-owner --no-privileges --dbname=$env:PGPROD <fichier>.dump
```

## 3. Comparer le schéma de prod au schéma attendu

La prod a été créée par `db.create_all()`. Une dérive est **probable**
(`listings.type_transaction`, `listings.documents_urls` à la place de
`propriete_doc_url`) : voir la section 1 du README des migrations.

```powershell
# a) Base locale vide, au schéma attendu (révision initiale seulement)
createdb -U postgres tcheyna_compare
cd backend
$env:FLASK_APP = "run.py"; $env:FLASK_ENV = "development"
$env:DATABASE_URL = "postgresql://postgres:<mdp local>@localhost:5432/tcheyna_compare"
flask db upgrade d5a017c5d0f3
cd ..
pg_dump --schema-only --schema=public --no-owner --no-privileges $env:DATABASE_URL |
  Sort-Object | Set-Content attendu.sql
Remove-Item Env:DATABASE_URL

# b) Schéma réel de la prod (lecture seule)
pg_dump --schema-only --schema=public --no-owner --no-privileges $env:PGPROD |
  Sort-Object | Set-Content prod.sql

# c) Différences
git diff --no-index prod.sql attendu.sql
```

Seules doivent différer : la table `alembic_version`, les commentaires, les
lignes `\restrict`. Tout autre écart : corrige **la prod** par les
`ALTER TABLE` du README (après la sauvegarde), puis refais b) et c) jusqu'à un
diff vide. N'écris jamais de nouvelle révision pour ces écarts.

## 4. Tamponner, puis monter la base

Ces révisions sont additives et compatibles avec le code actuellement en
production : on les applique **avant** de déployer le nouveau code.

```powershell
cd backend
$env:FLASK_APP = "run.py"; $env:FLASK_ENV = "production"
$env:DATABASE_URL = $env:PGPROD
# ProductionConfig exige aussi des secrets forts ; pour ces commandes, des
# valeurs jetables suffisent (elles ne signent rien).
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
$env:JWT_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"

flask db stamp d5a017c5d0f3     # une seule fois, uniquement après un diff vide
flask db upgrade                # applique les 3 révisions ci-dessous
flask db current                # attendu : 694ce1497b2e (head)
flask db check                  # attendu : « No new upgrade operations detected. »

Remove-Item Env:DATABASE_URL, Env:PGPROD, Env:SECRET_KEY, Env:JWT_SECRET_KEY
cd ..
```

| Révision | Lot | Effet | Compatible avec l'ancien code |
|---|---|---|---|
| `3b8e2c41f7a9` | 1.2 | `listings.prix` passe en `BIGINT` | Oui |
| `7c4f1d2e9a6b` | 1.4 | `users.token_version` (défaut 0), `otp_codes.code_hash` et `otp_codes.phone` ajoutées, `otp_codes.code` devient facultatif | Oui |
| `694ce1497b2e` | 1.5 | Tables `verifications` (journal des décisions sur les pièces) et `fichiers_a_supprimer` ; dates de dépôt des pièces | Oui |

Si `flask db check` signale une opération : `flask db stamp base` (ne touche
que `alembic_version`) et retour à l'étape 3.

## 5. Merger, dans cet ordre

Ordre vérifié : chaque étape fusionnée sur la précédente, tests backend et
frontend verts, une seule tête Alembic.

| # | Branche | Contenu | Remarque |
|---|---|---|---|
| 1 | `claude/project-thread-2ollr2` | Phase 1 : lots 1.1, 1.2, 1.4, 1.6, 1.7, 1.3, 1.3b, 1.5 (PR #2 à #8, #11) | Voir ci-dessous |
| 2 | `claude/lot-1.10-secrets-prod` | Secrets forts exigés en production | Étape 1 faite avant |
| 3 | `claude/lot-1.11-runbook-phase1` | Ce document | — |
| 4 | `claude/lot-0.4-subagents` | Subagents de relecture | — |
| 5 | `claude/lot-3.9-deploiement-separe` | Chaque service Render ne se redéploie que si son dossier change | — |
| 6 | `claude/project-thread-2m8yp9` | Backlog, couloirs, règles multi-agents (lot 0.2) | — |
| 7 | `claude/cgu-d2-proposition` | CGU §6 : caution et loyer hors plateforme (lot 1.8) | Relis le texte : c'est un engagement juridique |
| 8 | `claude/tests-windows` | Tests lançables sous Windows | — |
| 9 | `claude/lot-3.1-requetes` | Recherche sans N+1 | — |
| 10 | `claude/lot-3.3-pwa` | Site installable, hors ligne | — |
| 11 | `claude/lot-3.5-images` | Vignettes, `srcset` | — |
| 12 | `claude/apk-android` | Projet Android Capacitor | — |

**Pour la ligne 1, deux façons équivalentes** (même contenu final, historique
linéaire) :

- **Rapide** : avancer `main` d'un coup.
  ```powershell
  git fetch origin
  git switch main
  git merge --ff-only origin/claude/project-thread-2ollr2
  git push origin main
  ```
  Les PR #2 à #8 et #11 qui visent `main` passent seules en « Merged ». Une PR
  qui vise une autre branche de la pile reste ouverte : ferme-la à la main.
- **Une par une** : sur GitHub, merge #2, puis #3, #4, #5, #6, #7, #8, #11, en
  changeant si besoin la base de chaque PR vers `main` (« Edit » à côté du
  titre) avant de la merger.

Ensuite, pour les lignes 2 à 12 : bouton « Merge » de chaque PR, dans l'ordre.
Attends que le déploiement Render de la ligne 1 soit vert (étape 6) avant de
continuer.

## 6. Vérifier après le déploiement

Render → `tcheyna-api` → Events : le déploiement doit être « Live ». S'il
échoue au démarrage avec `RuntimeError`, le message dit quelle variable
corriger (étape 1).

| Contrôle | Attendu |
|---|---|
| `https://<api>.onrender.com/health` | `{"status": "ok", …}` |
| Connexion avec un compte existant | OK. Les anciens jetons restent valides (`token_version` = 0). |
| Inscription → OTP | Code reçu par SMS. Sans fournisseur SMS configuré (`NIMBA_*`, `ORANGE_SMS_*`), l'API répond 503 « envoi de SMS indisponible » |
| Recherche d'annonces | Résultats, photos affichées |
| Admin → état de la configuration (`GET /api/admin/diagnostic`) | Stockage « prêt », pas d'alerte sur les clés |
| Initier un paiement `caution` ou `premier_loyer` | Refusé (D2 = A) |
| Téléverser une photo d'annonce | Acceptée, ré-encodée en WebP |

## 6 bis. Récupérer un compte administrateur (lot 1.22)

Un administrateur n'a aucune récupération en libre-service : ni connexion par
téléphone, ni « Mot de passe oublié » par SMS (décision du 27/10/2026). Si
un administrateur a perdu son mot de passe, ou s'il faut le changer d'urgence
(fuite), on le réinitialise depuis un poste qui a la base de production.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
$env:PGPROD = Read-Host "Chaîne Session pooler de PRODUCTION"
$env:FLASK_APP = "run.py"; $env:FLASK_ENV = "production"
$env:DATABASE_URL = $env:PGPROD
# ProductionConfig exige aussi des secrets forts ; pour cette commande, des
# valeurs jetables suffisent (elle ne signe rien).
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
$env:JWT_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"

flask admin reinitialiser-mot-de-passe admin@exemple.com
# Le nouveau mot de passe est demandé deux fois, sans s'afficher
# (8 caractères minimum). Attendu :
# « Mot de passe de admin@exemple.com réinitialisé ; toutes ses sessions sont fermées. »

Remove-Item Env:DATABASE_URL, Env:PGPROD, Env:SECRET_KEY, Env:JWT_SECRET_KEY
cd ..
```

`$env:PGPROD` est la même chaîne qu'à la section 2 (voir la section 0,
point 4). Elle est demandée par `Read-Host`, qui ne l'inscrit pas dans
l'historique du terminal : ne la colle pas directement dans une commande.
Vérifie qu'elle désigne bien la **production** : la commande agit sur la base
de `DATABASE_URL`, quelle qu'elle soit.

- Le mot de passe ne se passe **jamais** en argument : la commande le refuse,
  et il resterait dans l'historique du terminal.
- Toutes les sessions du compte sont fermées, sur tous les appareils, et
  tout code OTP encore valide est annulé.
- La commande refuse un compte qui n'est pas administrateur (il passe par
  « Mot de passe oublié ») et un e-mail inconnu. Pour créer un administrateur
  ou en promouvoir un : `python create_admin.py`.
- Si le compte est désactivé, la commande le signale : un autre administrateur
  doit le réactiver (Admin → Utilisateurs).
- La commande tourne sur ton poste : sa trace est le message affiché dans ton
  terminal, pas les journaux Render.

## 7. Retour arrière

1. **Code** : Render → Deploys → déploiement précédent → « Rollback ». Les
   trois révisions étant compatibles avec l'ancien code, **la base n'a pas
   besoin d'être touchée**.
2. **Base**, seulement si elle est abîmée : `pg_restore` de l'étape 2. Tout ce
   qui a été écrit depuis la sauvegarde (comptes, messages, paiements) est
   perdu : note l'heure et préviens les utilisateurs concernés.
3. Ne lance pas `flask db downgrade` en production sans avoir relu la révision :
   un retour en arrière supprime les colonnes ajoutées et leurs données.

## 8. Lot 1.9 : cautions et premiers loyers déjà encaissés ou en attente

Depuis D2 = A, Tcheyna ne détient plus de fonds de tiers. Après le déploiement,
liste ce qui reste en base. Requête **en lecture seule**, dans le SQL Editor de
Supabase :

```sql
SELECT p.reference,
       p.type_paiement,
       p.statut,
       p.montant,
       p.devise,
       p.created_at,
       p.paid_at,
       p.cinetpay_transaction_id,
       u.email,
       u.phone,
       p.match_id
FROM payments AS p
JOIN users AS u ON u.id = p.user_id
WHERE p.type_paiement IN ('caution', 'premier_loyer')
  AND p.statut IN ('pending', 'success', 'a_rembourser')
ORDER BY p.statut, p.created_at;
```

| Statut | Ce que c'est | Action |
|---|---|---|
| `pending` | Initié, jamais confirmé | Cherche `cinetpay_transaction_id` dans le back-office CinetPay. Non payé : rien à faire, la ligne reste sans effet. Payé : rembourse depuis CinetPay et note la référence. Si le payeur clique « Vérifier » sur son paiement, le code le passe lui-même en `a_rembourser` (lot 1.3b) ; seul le payeur peut lancer cette vérification. |
| `a_rembourser` | Encaissé, pas dû | Rembourser depuis le back-office CinetPay, puis Admin → Remboursements → « Remboursé ». |
| `success` | Encaissé avant D2 | **Décision à prendre** : rembourser le locataire, ou reverser au bailleur avec son accord écrit. Dans les deux cas, garder une trace (référence CinetPay, date, destinataire). |

## 9. Réveil du plan gratuit (D9, en attendant ta décision)

Le service gratuit s'endort après 15 minutes sans requête. En production
(31/10–02/11/2026), le réveil a dépassé 45 s : environ 20 s de démarrage du
conteneur avant même que gunicorn écoute, puis le chargement de l'application.
L'application abandonnait alors au bout de 31 s et affichait « Le serveur ne
répond pas encore » (journaux du 02/11 à 01:54 : préflights reçus, GET jamais
arrivés, le téléphone avait déjà coupé).

Depuis le lot 3.18, l'application tolère ce réveil : elle réveille le serveur
dès l'ouverture (`GET /health`), la reprise qui suit un délai dépassé attend
jusqu'à 90 s, une écriture (connexion, inscription) attend la fin du réveil,
et l'écran d'erreur se débloque seul. Le réveil reste long pour la personne
qui ouvre l'application la première après 15 min de silence. Pour qu'il
n'arrive plus, en attendant D9 :

- UptimeRobot → New monitor → HTTP(s) → URL `https://tcheyna-api.onrender.com/health`,
  intervalle 5 minutes. **Vérification** : dans les journaux Render de
  `tcheyna-api`, une ligne `GET /health` toutes les 5 minutes et plus aucune
  ligne `Starting gunicorn` en dehors des déploiements. Au 03/11/2026, ce
  moniteur n'était pas en place (deux démarrages à froid le 02/11).
- Un seul service tenu éveillé consomme environ 744 h par mois, sous le quota
  gratuit de 750 h de l'espace Render. Un second service éveillé en
  permanence le dépasserait : ne surveille que l'API (le site statique ne
  dort pas).
- Les 2 workers gunicorn restent en l'état. Leurs limites de débit sont
  comptées dans Redis Upstash, sur son plan gratuit (§14) : le plan payant de
  Render n'est pas nécessaire pour cela.

## 10. Après la phase 1

- Supprime `attendu.sql`, `prod.sql` et la base locale `tcheyna_compare`
  (`dropdb -U postgres tcheyna_compare`).
- Garde le `.dump` hors du dépôt quelques jours, puis supprime-le.
- Pour les prochaines révisions : `flask db upgrade` depuis ton poste avant
  chaque merge qui en contient une (le corps de la PR le signale), ou ajoute-le
  en tête de `startCommand` dans `render.yaml`.

## 11. Tâches nocturnes (lot 1.25, D5, D13 révisée)

D5 : une pièce d'identité ou de revenus est supprimée dès la décision, et au
plus tard 12 mois après son dépôt si personne ne l'a examinée. D'autres
tâches tournent aussi chaque nuit : validité de 3 mois des justificatifs de
revenus (D12), masquage des annonces de bailleurs au téléphone non vérifié
(D3, lot 2.13), expiration des annonces sans activité (D6), rappels de visite,
confirmation d'office à J+7 des locations déclarées conclues par une partie
et laissées sans réponse par l'autre (D8, lot 2.5 suite).

D13 révisée (27/10/2026) : **pas de Render Cron Job** (Render exige une carte
bancaire, même pour 1 $ par mois). Chaque nuit, **cron-job.org** (gratuit)
appelle une route de l'API protégée par un jeton :

```
POST https://tcheyna-api.onrender.com/api/interne/taches-nocturnes
X-Taches-Jeton: <le jeton>
```

La route enchaîne, dans cet ordre, les mêmes fonctions que les commandes
`flask` : reprise des suppressions de fichiers en échec, purge des pièces,
expiration des revenus, masquage des annonces de bailleurs au téléphone non
vérifié, expiration des annonces, rappels de visite, confirmation des
conclusions (`flask candidatures confirmer-conclusions`). Chaque
étape tourne même si une précédente échoue. Les clés de la base restent sur
Render : seul le jeton sort, et il ne permet que de lancer ces tâches, toutes
rejouables sans doublon.

- Jeton absent sur Render : la route répond 404 (fonction désactivée).
- Jeton faux ou absent dans l'appel : 401. Le jeton n'est lu que dans
  l'en-tête, jamais dans l'URL.
- Limites : 5 échecs (mauvais jeton) par heure et par IP ; 10 appels par jour
  avec le bon jeton, toutes IP confondues. Les échecs ne comptent pas contre
  le bon jeton : un inconnu ne peut pas épuiser la limite avant cron-job.org.
- Le jeton doit être différent de `SECRET_KEY`, `JWT_SECRET_KEY` et
  `OTP_HMAC_KEY` : sinon l'API refuse de démarrer.
- Réponse : 200 si tout a réussi, 500 si une étape a échoué (cron-job.org
  compte alors l'exécution en échec et prévient par e-mail). Le corps donne,
  pour chaque étape, ses compteurs et son erreur éventuelle ; le détail
  d'une erreur est dans les journaux Render, pas dans la réponse.
- Durée : cron-job.org coupe l'appel au bout de 30 s. Chaque étape a un
  budget de 3 s (7 étapes × 3 s = 21 s) ; passé ce délai, elle s'arrête et le reste attend la nuit
  suivante (`"complete": false` dans la réponse). Une étape incomplète n'est
  pas un échec. Si elle l'est plusieurs nuits de suite, relance l'appel à
  la main (voir « Vérifier ») ou lance la commande `flask` correspondante
  depuis ton poste.
- L'API doit être réveillée : le ping UptimeRobot de la section 9 s'en
  charge. Un appel sur une API endormie peut dépasser 30 s.

### Mise en place, une fois

**1. Générer le jeton**, sur ton poste :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Garde-le dans ton gestionnaire de mots de passe : il ne doit apparaître ni
dans le dépôt, ni dans une URL, ni dans un message.

**2. Le saisir sur Render** : Dashboard → `tcheyna-api` → Environment →
« Add Environment Variable » → clé `TACHES_NOCTURNES_JETON`, valeur = le
jeton → « Save Changes ». Render redéploie l'API. Moins de 32 caractères :
l'API refuse de démarrer, avec un message qui le dit.

**3. Créer la tâche sur cron-job.org** (compte gratuit, libellés de
l'interface en anglais) : « Create cronjob », puis

| Réglage | Valeur |
|---|---|
| Title | `Tcheyna — tâches nocturnes` |
| URL | `https://tcheyna-api.onrender.com/api/interne/taches-nocturnes` |
| Execution schedule | tous les jours (« Every day ») à `03:00` |
| Time zone (onglet Advanced) | `Africa/Conakry` |
| Request method (onglet Advanced) | `POST` |
| Headers (onglet Advanced) | clé `X-Taches-Jeton`, valeur = le jeton |
| Request body | vide |
| Save responses in job history | activé |
| Notifications | e-mail quand l'exécution échoue, quand elle refonctionne, et quand la tâche est désactivée |

Enregistre, puis lance une première exécution (« Test run » ou « Run now »).
cron-job.org coupe tout appel au bout de 30 s (limite fixe).

**4. Réveiller l'API avant l'appel** (recommandé) : une seconde tâche
cron-job.org, `GET https://tcheyna-api.onrender.com/health`, tous les jours
à `02:55` (Africa/Conakry), sans en-tête. Elle ne dépend plus du ping
UptimeRobot de la section 9, qui n'est que provisoire.

**5. Si un Render Cron Job `tcheyna-purge-pieces` a été créé** à la main
d'après l'ancienne version de ce fichier : le supprimer (Render → le service
→ Settings → Delete), sinon les tâches passeraient deux fois et il serait
facturé.

### Tâche désactivée par cron-job.org

cron-job.org désactive une tâche après une suite d'échecs, et prévient par
e-mail. Cause la plus probable : un fichier que Supabase refuse durablement
fait échouer l'étape de reprise chaque nuit (`"en_echec"` > 0), même si la
purge et les autres étapes tournent. Pour en sortir :

1. Render → `tcheyna-api` → Logs : `Suppression différée (…) : <référence>`
   donne le fichier, et la requête de contrôle ci-dessous ses tentatives.
2. Supprime le fichier à la main dans Supabase → Storage (ou vérifie qu'il
   n'existe plus) : à la reprise suivante, un fichier absent compte comme
   supprimé et sa ligne disparaît.
3. Réactive la tâche sur cron-job.org et lance-la une fois (« Run now ») :
   attendu `200`.

### Vérifier

- **cron-job.org** → la tâche → History : chaque exécution affiche le code
  HTTP, la durée et le corps de la réponse (conservé 2 jours). Attendu :
  `200`, `"ok": true` et `"complete": true` pour chaque étape.
- **Render** → `tcheyna-api` → Logs : une étape en échec y écrit
  `Tâche nocturne « <étape> » en échec` avec la trace complète.
- Avant la mise en service, confirme `TRUSTED_PROXY_HOPS` (section 1) :
  s'il est faux, les limites par IP de toute l'API (connexion comprise)
  visent l'IP d'un proxy partagé au lieu de celle du client.
- **À la main**, depuis PowerShell (10 appels par jour au plus avec le bon jeton) :

```powershell
$jeton = Read-Host "Jeton des tâches nocturnes"
Invoke-RestMethod -Method Post `
  -Uri "https://tcheyna-api.onrender.com/api/interne/taches-nocturnes" `
  -Headers @{ "X-Taches-Jeton" = $jeton } | ConvertTo-Json -Depth 5
```

Un 500 lève une erreur dans PowerShell ; le détail est alors dans les
journaux Render.

Les commandes restent disponibles pour un lancement manuel depuis un poste
qui a `DATABASE_URL` (mêmes précautions qu'à la section 4) :
`flask donnees retenter-suppressions`, `flask donnees purger-pieces`,
`flask donnees expirer-revenus`, `flask annonces masquer-non-verifiees`,
`flask annonces expirer`, `flask visites rappeler`.

**Changer le jeton** (fuite, départ d'un tiers) : générer un nouveau jeton,
le saisir sur Render, attendre le redéploiement, puis le reporter dans
l'en-tête de la tâche cron-job.org. **Désactiver** : supprimer la variable
sur Render (la route répond 404), puis désactiver la tâche sur cron-job.org.

Contrôle en lecture seule, dans le SQL Editor de Supabase, des fichiers
restés en file :

```sql
SELECT origine, count(*) AS fichiers, max(tentatives) AS tentatives_max,
       min(created_at) AS plus_ancien
FROM fichiers_a_supprimer
GROUP BY origine
ORDER BY plus_ancien;
```

## 12. Render : appliquer `render.yaml` à la main (lot 1.24)

Les services Render de Tcheyna ont été créés sans Blueprint : **`render.yaml`
n'est pas appliqué automatiquement**. Ce qu'une PR y change ne prend effet
qu'une fois reporté à la main dans le tableau de bord. Constaté le 27/10/2026 :
le site statique n'envoie ni la CSP ni les autres en-têtes de sécurité du lot
1.17 (seuls `nosniff` et HSTS, posés d'office par Render, sont présents).

Règle (`.claude/rules/multi-agents.md`) : toute PR qui modifie `render.yaml`
donne dans son corps l'action manuelle équivalente.

### a) En-têtes du site statique

Render → service **`tcheyna`** (Static Site) → **Headers** (menu du service ;
selon la version de l'interface, Settings → Headers). Pour chaque règle
ci-dessous : ajoute une règle (bouton d'ajout de la page Headers), remplis
Path, Name et Value **copiés tels quels**, puis enregistre. Les libellés
exacts des boutons dépendent de la version de l'interface. Les valeurs viennent de `render.yaml` (service
`tcheyna`, clé `headers`) ; elles ne contiennent aucun secret.

Avant d'ajouter, supprime une éventuelle règle existante de même Path et de
même Name, pour ne pas envoyer l'en-tête deux fois. `/*` couvre toutes les
adresses du site, y compris celles réécrites vers `index.html`.

**Règle 1 : cache long des fichiers du build**
- Path : `/assets/*`
- Name : `Cache-Control`
- Value :
  ```
  public, max-age=31536000, immutable
  ```

**Règle 2 : service worker toujours revérifié**
- Path : `/sw.js`
- Name : `Cache-Control`
- Value :
  ```
  no-cache
  ```

**Règle 3 : manifest toujours revérifié**
- Path : `/manifest.webmanifest`
- Name : `Cache-Control`
- Value :
  ```
  no-cache
  ```

**Règle 4 : politique de sécurité du contenu (CSP)**, valeur sur une seule ligne :
- Path : `/*`
- Name : `Content-Security-Policy`
- Value :
  ```
  default-src 'self'; script-src 'self' 'unsafe-hashes' 'sha256-9gOBGqEQINNDuds+tkXbNzih6klbz+KeCyxEj4KRLeM='; style-src 'self' https://fonts.googleapis.com 'sha256-4fLmxw9BupI3iooEXtTtNH0Cs3dvHVHAPY1IjcoaLJc='; font-src 'self' https://fonts.gstatic.com; img-src 'self' blob: https://*.supabase.co https://tcheyna-api.onrender.com; connect-src 'self' https://tcheyna-api.onrender.com https://*.supabase.co; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'
  ```

**Règle 5**
- Path : `/*`
- Name : `X-Content-Type-Options`
- Value :
  ```
  nosniff
  ```
  Render pose déjà cet en-tête. Si la vérification (b) le montre en double
  (`nosniff, nosniff`), supprime cette règle.

**Règle 6**
- Path : `/*`
- Name : `Referrer-Policy`
- Value :
  ```
  strict-origin-when-cross-origin
  ```

**Règle 7**
- Path : `/*`
- Name : `Permissions-Policy`
- Value :
  ```
  camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), hid=(), midi=(), display-capture=(), browsing-topics=()
  ```

Vérifie aussi, dans **Redirects/Rewrites** du même service, la règle de
l'application monopage : Source `/*`, Destination `/index.html`, Action
**Rewrite**. Sans elle, recharger `/tenant/dashboard` renvoie une 404.

Si la valeur de la CSP change dans `render.yaml` (par exemple quand
`node scripts/verifier-csp.mjs` signale une nouvelle empreinte de
`public/hors-ligne.html`), recopie la nouvelle valeur dans la règle 4.

### b) Vérifier

Depuis PowerShell, sur le site en production :

```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$site = "https://tcheyna.onrender.com"
$noms = "content-security-policy|x-content-type-options|referrer-policy|permissions-policy|strict-transport-security|cache-control"
function Entetes($url) {
  $r = Invoke-WebRequest -Uri $url -UseBasicParsing
  "--- $url"
  $r.Headers.GetEnumerator() | Where-Object { $_.Key -match $noms } |
    Sort-Object Key | Format-Table Key, Value -AutoSize -Wrap | Out-String -Width 400
}
Entetes "$site/"
Entetes "$site/tenant/dashboard"   # page réécrite vers index.html
Entetes "$site/sw.js"
# Un fichier du build : son nom change à chaque déploiement, on le lit dans index.html.
$page = (Invoke-WebRequest -Uri "$site/" -UseBasicParsing).Content
$asset = [regex]::Match($page, '/assets/[^"'']+\.js').Value
Entetes "$site$asset"
```

Attendu :
- sur `/`, `/tenant/dashboard` et `sw.js` : `Content-Security-Policy` (la
  valeur de la règle 4), `X-Content-Type-Options: nosniff` (une seule fois),
  `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, et
  `Strict-Transport-Security` (posé par Render) ;
- `sw.js` : `Cache-Control: no-cache` ;
- le fichier `/assets/…js` : `Cache-Control: public, max-age=31536000, immutable`.

Ouvre ensuite le site dans un navigateur, F12 → Console, et parcours
l'accueil, une annonce, la connexion et la messagerie. **Aucun message
« Content Security Policy » ne doit apparaître.** S'il en apparaît un (page
blanche, police ou photo absente), supprime la règle 4 pour rétablir le site,
puis signale le message exact : la CSP sera corrigée dans `render.yaml`.

### c) Variables d'environnement

Une variable `sync: false` de `render.yaml` n'a jamais de valeur dans le
dépôt : elle se saisit dans Render → le service → Environment. Celles qui
restent à poser à la main sont listées dans le corps de la PR qui les ajoute
(par exemple `TACHES_NOCTURNES_JETON`, lot 1.25, ou `AT_USERNAME`, lot 1.17).
Une variable avec `value:` dans `render.yaml` doit avoir la même valeur dans le
tableau de bord : en cas d'écart, c'est le tableau de bord qui fait foi pour
le service en production.

## 13. SMS des codes OTP (lot 1.27)

Sans SMS, personne ne vérifie son numéro : tout le monde reste au niveau 0 et
ne peut pas candidater. Africa's Talking, prévu à l'origine, **ne couvre pas
la Guinée** (liste de pays sur help.africastalking.com). Le serveur essaie,
dans l'ordre, chaque fournisseur dont les variables sont renseignées :

1. **Nimba SMS** (principal) : agrégateur guinéen, tous opérateurs.
2. **Orange SMS API Guinée** (secours) : opérateur officiel, paiement Orange Money.
3. Africa's Talking : hors Guinée seulement (Côte d'Ivoire, Ghana, Nigeria…).

En production, si aucun SMS ne part, `/api/auth/send-otp` répond **503**
« L'envoi de SMS est momentanément indisponible » au lieu d'annoncer un code
envoyé. Les journaux Render disent quel fournisseur a servi
(`SMS envoyé via nimba à +224…52`) ou pourquoi il a échoué
(`Échec envoi OTP via nimba à … : HTTP 402 …`), sans numéro ni code en clair.

### a) Nimba SMS (à faire en premier)

1. Créer un compte sur nimbasms.com, puis acheter un pack de SMS.
2. Demander le nom d'expéditeur **TCHEYNA** (11 caractères au plus) et attendre
   sa validation : un nom non validé fait refuser les envois.
3. Page « Clés API » du compte : copier le **SERVICE ID** et le **SECRET TOKEN**.
4. Render → `tcheyna-api` → Environment → ajouter :
   - `NIMBA_SERVICE_ID` = le SERVICE ID ;
   - `NIMBA_SECRET_TOKEN` = le SECRET TOKEN ;
   - `NIMBA_SENDER_NAME` = `TCHEYNA` (exactement le nom validé).

   Puis « Save, rebuild and deploy ».

### b) Orange SMS API Guinée (secours, facultatif)

1. developer.orange.com → créer une application → ajouter l'API
   « SMS Guinea Conakry ».
2. Acheter un pack (le premier, 15 SMS pour 1 200 GNF, suffit à tester) avec
   une puce Orange, par crédit ou Orange Money.
3. Demander le nom d'expéditeur **TCHEYNA** par le formulaire (jusqu'à 5 jours
   ouvrés) ; ne pas l'utiliser avant le courriel de confirmation.
4. Page de l'application : copier l'**en-tête d'autorisation** (« Basic … »).
5. Render → `tcheyna-api` → Environment → ajouter :
   - `ORANGE_SMS_AUTH_HEADER` = l'en-tête complet, `Basic` compris ;
   - `ORANGE_SMS_SENDER_NAME` = `TCHEYNA` une fois validé (vide avant).

### c) Vérifier

1. Connecté en administrateur sur le site : `GET /api/admin/diagnostic` →
   `sms.fournisseurs` liste `nimba` (et `orange`).
2. Dans l'app, Profil → Vérification du téléphone → « Recevoir le code par
   SMS » : le SMS arrive en moins d'une minute, sur un numéro Orange **et** sur
   un numéro MTN.
3. Journaux Render : `SMS envoyé via nimba à +224…`.

## 14. Redis Upstash pour les limites de débit (lot A)

Les limites de connexion, d'inscription et de réinitialisation sont comptées
dans Redis : les 2 workers partagent les mêmes compteurs, qui survivent aux
redémarrages. Sans Redis (`memory://`), chaque worker compte à part, si bien
qu'un attaquant obtient jusqu'à 2 fois le quota, remis à zéro à chaque
redémarrage.

### a) Créer la base, une fois

1. upstash.com → se connecter → **Redis** → **Create Database** :
   - Name : `tcheyna-limites` ;
   - Type : **Regional**, Region : **eu-central-1 (Frankfurt)**, la même que
     l'API Render ;
   - Plan : **Free** ;
   - **TLS activé** (par défaut) ; **Eviction** désactivée : un compteur
     évincé laisserait passer des essais.
2. Page de la base → **Connect** → onglet **URL** : copier l'URL qui
   commence par `rediss://default:` (deux « s » : TLS). **Pas l'onglet
   `.env`** : il ajoute `REDIS_URL="…"` autour de l'URL, que l'API refuse.
   Elle contient le mot de passe : ne la colle nulle part ailleurs que dans
   Render.

### b) Brancher l'API

1. Render → `tcheyna-api` → **Environment** → `RATELIMIT_STORAGE_URI`
   (ou l'ajouter) → coller l'URL `rediss://…upstash.io:6379` → **Save,
   rebuild and deploy**.
2. Le service était créé sans Blueprint (§12) : `render.yaml` ne le fait pas
   à ta place.

### c) Vérifier

1. Journaux Render, au démarrage : plus de ligne
   `RATELIMIT_STORAGE_URI n'est pas un Redis`.
2. Connecté en administrateur : `GET /api/admin/diagnostic` → section
   `reseau` :
   - `limites_stockage` = `rediss` ;
   - `limites_joignable` = `true`, `limites_consequence` = `null`.
3. Deux connexions ratées de suite sur `/api/auth/login` : l'en-tête
   `X-RateLimit-Remaining` baisse d'une unité à chaque fois, sans jamais
   remonter, même si les deux requêtes tombent sur des workers différents.
4. Upstash → **Data Browser** : des clés `LIMITS:LIMITER/tcheyna/…`
   apparaissent, puis expirent seules à la fin de leur fenêtre.

En `memory://` (dépannage), le diagnostic donne `limites_joignable: true`
et une `limites_consequence` qui rappelle que les compteurs sont par worker.

En cas de valeur illisible (préfixe, guillemets, espace, saut de ligne, URL
tronquée, schéma inconnu), l'API refuse de démarrer avec `RuntimeError:
RATELIMIT_STORAGE_URI est illisible : …`. Le message dit ce qui cloche sans
citer la valeur. Avant ce contrôle (incident du 30/12/2026), flask-limiter
recopiait tout ou partie de la valeur dans les journaux : si une ligne
`unknown storage scheme` ou `Port could not be cast` y figure, **changer le
mot de passe** (Upstash → base → Reset Password), puis remettre la nouvelle
URL dans Render.

### d) Budget et vie privée

- Le plan gratuit d'Upstash compte 500 000 commandes par mois. Seules les
  routes d'authentification, le rappel CinetPay et la route des tâches de nuit
  sont limitées. Une connexion vérifie 3 à 4 limites, chacune par un script
  Lua (fenêtre glissante) : quelques commandes par requête, très en dessous du
  quota à ce trafic. **À contrôler la première semaine** dans le tableau de
  bord d'Upstash (onglet Usage) : la façon dont Upstash compte un script n'a
  pas été mesurée.
- Les clés contiennent l'IP, et pour la connexion et la réinitialisation,
  une **empreinte** de l'e-mail ou du numéro essayé, jamais la valeur en
  clair (HMAC sous une clé dérivée de `SECRET_KEY`) : sans cette clé, on ne
  remonte pas d'une empreinte au numéro. Une clé avec empreinte expire en
  **1 h au plus** ; une clé qui ne porte qu'une IP, en 24 h au plus (route
  des tâches de nuit). Changer `SECRET_KEY` remet ces compteurs à zéro.

### e) Panne d'Upstash

- L'API **ne tombe pas** : flask-limiter compte alors en mémoire (repli
  automatique), puis revient à Redis dès qu'il répond. Le diagnostic montre
  `limites_joignable: false`.
- La première requête limitée après le début de la panne peut être ralentie
  d'environ 1 s (délai de connexion) ; ensuite, Redis n'est réessayé qu'à
  intervalles croissants.
- Panne longue, ou pour couper Upstash : remettre
  `RATELIMIT_STORAGE_URI = memory://` dans Render. Il n'y a aucune donnée à
  migrer, ce ne sont que des compteurs.

## 15. Verrou d'origine Cloudflare (lot B)

**Pourquoi.** Derrière Cloudflare, l'API verrait l'IP d'un serveur Cloudflare :
toutes les limites par IP (connexion, inscription, OTP) seraient partagées par
des milliers de clients. Et `tcheyna-api.onrender.com` resterait joignable en
direct, à côté du pare-feu de Cloudflare, avec un `CF-Connecting-IP` forgé.
Cloudflare ajoute donc à chaque requête un en-tête secret, `X-Origine-Jeton` :
une requête qui le porte vient de Cloudflare, et son `CF-Connecting-IP` devient
l'IP client. Les autres sont, selon `ORIGINE_VERROU`, servies (`off`),
servies et journalisées (`observer`) ou refusées en 403 (`bloquer`).
`/health` est toujours servi (contrôle de santé de Render).

**Quand.** Après la bascule DNS (le domaine de l'API passe par Cloudflare,
proxy orange). Avant, laisser `ORIGINE_VERROU = off` : rien ne change.

### a) Jeton

1. Générer : `python -c "import secrets; print(secrets.token_urlsafe(32))"`
   (distinct de tous les autres secrets ; l'API refuse de démarrer sinon).
2. Render → `tcheyna-api` → Environment → `ORIGINE_JETONS` = le jeton → Save.
3. Cloudflare → le domaine → Rules → Transform Rules → **Modify Request
   Header** → Create rule :
   - nom : `Jeton d'origine API` ;
   - si : Hostname **equals** le nom de l'API (ex. `api.tcheyna.com`) ;
   - action : **Set static**, en-tête `X-Origine-Jeton`, valeur = le jeton ;
   - Deploy. (« Set » écrase toute valeur envoyée par un client.)

### b) Observer

1. Render → `ORIGINE_VERROU` = `observer` → Save (redéploie).
2. Ouvrir `GET /api/admin/diagnostic` **par le domaine Cloudflare** :
   `reseau.via_cloudflare` doit valoir `true` et `reseau.remote_addr` ta
   propre IP publique (comparer avec un site « quelle est mon IP »).
   `false` : la règle du a) 3 ne s'applique pas (hostname, valeur).
3. Basculer sur le domaine tous ceux qui appellent encore `onrender.com` :
   - CinetPay : `CINETPAY_NOTIFY_URL` dans Render ;
   - cron-job.org : URL de la tâche des nuits ;
   - site : `VITE_API_URL` et la CSP (`img-src`, `connect-src`) du site ;
   - Android : `VITE_API_URL` de `.github/workflows/android-apk.yml`, puis
     nouvel APK. Les APK déjà installés appellent `onrender.com` jusqu'à leur
     mise à jour.
4. Laisser tourner **au moins une semaine**. Render → Logs, chercher
   `Accès hors Cloudflare` : chaque ligne donne la méthode et le chemin d'un
   accès direct (ni IP, ni jeton). Il ne doit plus rester que d'éventuels
   anciens APK, ou des robots.

### c) Bloquer

1. Render → `ORIGINE_VERROU` = `bloquer` → Save.
2. Vérifier : `curl -i https://tcheyna-api.onrender.com/api/listings/` →
   `403` ; `curl -i https://tcheyna-api.onrender.com/health` → `200` ; le site
   et l'application fonctionnent normalement ; diagnostic par le domaine :
   `via_cloudflare: true`.

### d) Rotation du jeton

1. Render : `ORIGINE_JETONS` = `ancien,nouveau` → Save.
2. Cloudflare : remplacer la valeur de la règle par `nouveau`.
3. Une fois le diagnostic à `via_cloudflare: true`, Render : `ORIGINE_JETONS`
   = `nouveau`.

### e) Retour arrière

Render → `ORIGINE_VERROU` = `off` → Save : tout est servi comme avant le
lot B, l'IP client revient à `X-Forwarded-For` (`TRUSTED_PROXY_HOPS`).

## 16. Bascule vers Cloudflare (domaine tcheyna.com)

**Cible.** Le site sur `https://tcheyna.com` (`www` redirigé), l'API sur
`https://api.tcheyna.com`, tous deux derrière Cloudflare (proxy orange,
offre gratuite) : certificat, pare-feu, protection DDoS, puis verrou
d'origine (§15). Les services Render ne changent pas ; seules les adresses
changent. Chaque étape laisse tout fonctionner : l'ancienne adresse
`onrender.com` reste servie jusqu'au f).

**Durée.** 1 h de manipulations, plus l'attente DNS (de quelques minutes à
24 h après le changement de serveurs de noms).

### a) Domaine et DNS chez Cloudflare

Recommandé : **acheter `tcheyna.com` chez Cloudflare Registrar** (dash →
Domain Registration → Register Domains). Prix coûtant, sans marge ni
« promo » qui double au renouvellement, protection WHOIS gratuite, DNS déjà
sur Cloudflare : rien à transférer. Activer le renouvellement automatique.
- Si la carte est refusée : acheter chez un registraire qui accepte ton moyen
  de paiement (Namecheap, Porkbun…), puis Cloudflare → Add a site →
  `tcheyna.com` → offre **Free**, et remplacer chez le registraire les
  serveurs de noms par les deux que Cloudflare affiche. Attendre l'e-mail
  « tcheyna.com is now active on Cloudflare ».
- Activer la **double authentification** sur le compte Cloudflare (My
  Profile → Authentication) : qui tient ce compte tient le domaine.
- DNS → Settings → **DNSSEC** → Enable (avec Cloudflare Registrar, rien
  d'autre à faire ; ailleurs, recopier l'enregistrement DS chez le
  registraire).
- DNS → Records : supprimer tout enregistrement `A` ou `AAAA` déjà présent
  sur `@` ou `www` (parking du registraire) : Render refuse de valider un
  domaine qui pointe aussi ailleurs.

### b) Domaines personnalisés dans Render

1. Render → `tcheyna` (site) → Settings → Custom Domains → Add →
   `tcheyna.com`. Si Render ajoute aussi `www.tcheyna.com`, le garder : il
   faut un certificat pour `www` tant que le nuage est gris. La redirection
   `www` → racine se fait ensuite chez Cloudflare (d) 4), avant Render : une
   seule redirection pour le visiteur.
2. Render → `tcheyna-api` → Settings → Custom Domains → Add →
   `api.tcheyna.com`.
3. Render affiche pour chacun la cible DNS attendue (en principe
   `tcheyna.onrender.com` et `tcheyna-api.onrender.com`).

### c) Enregistrements DNS (d'abord en gris, sans proxy)

Cloudflare → `tcheyna.com` → DNS → Records → Add record, avec **Proxy
status : DNS only (nuage gris)** pour l'instant, afin que Render vérifie le
domaine et émette ses certificats :

| Type | Nom | Cible |
|---|---|---|
| CNAME | `@` | `tcheyna.onrender.com` |
| CNAME | `www` | `tcheyna.onrender.com` |
| CNAME | `api` | `tcheyna-api.onrender.com` |

(CNAME sur `@` : Cloudflare l'aplatit, c'est permis.) Utiliser les cibles
exactes données par Render au b) 3 si elles diffèrent.

Sans courrier sur ce domaine, interdire qu'on envoie des e-mails en son nom :

| Type | Nom | Contenu |
|---|---|---|
| TXT | `@` | `v=spf1 -all` |
| TXT | `_dmarc` | `v=DMARC1; p=reject;` |

Attendre dans Render « Verified » et « Certificate Issued » pour les trois
noms. Vérifier : `curl -I https://api.tcheyna.com/health` → `200`.

### d) Passer par Cloudflare

1. Cloudflare → SSL/TLS → Overview : **Full (strict)**. Jamais « Flexible »
   (le trajet Cloudflare → Render passerait en clair, et boucle de
   redirections).
2. SSL/TLS → Edge Certificates : **Always Use HTTPS** activé, **Minimum TLS
   Version** 1.2.
3. DNS → Records : passer les trois CNAME en **Proxied (nuage orange)**.
4. Rules → Redirect Rules → Create rule → modèle « Redirect from WWW to
   root » (`www.tcheyna.com/*` → `https://tcheyna.com/${1}`, 301, garder la
   chaîne de requête).
5. Security → Bots : **Bot Fight Mode désactivé**. Sur l'offre gratuite il
   s'applique à tout le domaine et ne s'exclut pas par chemin : il
   bloquerait le rappel de CinetPay, cron-job.org et l'application Android.
6. Vérifier :
   - `curl -I https://api.tcheyna.com/health` → `200`, en-tête
     `server: cloudflare` ;
   - `curl -I https://www.tcheyna.com` → `301` vers `https://tcheyna.com/` ;
   - `https://tcheyna.com` s'ouvre et se connecte à l'API ;
   - `curl -vI https://api.tcheyna.com/health 2>&1 | grep -i "error\|526\|525"`
     → rien (526/525 = Cloudflare refuse le certificat de Render : revenir
     au gris, attendre « Certificate Issued », recommencer) ;
   - diagnostic admin par `https://api.tcheyna.com` : `remote_addr` = l'IP
     d'un serveur Cloudflare tant que le verrou n'est pas réglé (normal) —
     c'est le §15 qui rétablit l'IP réelle. **Faire le §15 a) et b) dans la
     foulée** : entre-temps, toutes les connexions par le domaine partagent
     quelques IP Cloudflare pour les limites de débit.

### e) Faire pointer chaque appelant vers le domaine

Dans cet ordre, en vérifiant après chacun :
1. **API** (Render → `tcheyna-api` → Environment) : `CORS_ORIGINS` =
   `https://tcheyna.com,https://tcheyna.onrender.com,https://localhost` →
   Save. Vérifier que `https://tcheyna.onrender.com` fonctionne encore.
2. **Site** (Render → `tcheyna` → Environment) : `VITE_API_URL` =
   `https://api.tcheyna.com/api`. Puis Settings → Headers → règle
   `Content-Security-Policy` (§12, règle 4) : dans la valeur, remplacer
   exactement ces deux directives (les autres ne changent pas) :

   ```
   img-src 'self' blob: https://*.supabase.co https://api.tcheyna.com https://tcheyna-api.onrender.com;
   connect-src 'self' https://api.tcheyna.com https://tcheyna-api.onrender.com https://*.supabase.co;
   ```

   Save, puis Manual Deploy → Clear build cache & deploy (la variable est
   lue au build). Vérifier une connexion et une recherche sur
   `https://tcheyna.com`, et dans la console du navigateur : aucune erreur
   « Content Security Policy ».

   **Effet pour les utilisateurs** : `tcheyna.com` est une nouvelle
   origine pour le navigateur. La session (`localStorage`), les pages
   gardées hors ligne et la file d'envoi hors ligne de l'ancienne adresse
   n'y sont pas : chacun **se reconnecte une fois**, et ce qui attendait
   dans la file de `tcheyna.onrender.com` part seulement si on rouvre cette
   ancienne adresse (elle fonctionne jusqu'au f). Annoncer le changement
   d'adresse aux utilisateurs avant cette étape.
3. **CinetPay** : `CINETPAY_NOTIFY_URL` =
   `https://api.tcheyna.com/api/payments/callback`, `CINETPAY_RETURN_URL` =
   `https://tcheyna.com/paiements` (Render → `tcheyna-api`). Vérifier par un
   paiement de test que le statut passe à « payé ».
4. **cron-job.org** : URL de la tâche →
   `https://api.tcheyna.com/api/interne/taches-nocturnes` ; « Test run » →
   200.
5. **UptimeRobot** : URL du moniteur → `https://api.tcheyna.com/health`.
6. **Android** : GitHub → dépôt → Settings → Secrets and variables →
   Actions → Variables → New : `VITE_API_URL` =
   `https://api.tcheyna.com/api`. Puis publier un nouvel APK (tag `apk-v…`).
   Les APK déjà installés continuent d'appeler `onrender.com` : c'est
   pourquoi le verrou reste en `observer` tant qu'ils ne sont pas remplacés
   (§15 b) 4).

### f) Fermer les anciennes adresses

Conditions, toutes vérifiées par le domaine :
- diagnostic admin : `via_cloudflare: true` et `remote_addr` = ton IP ;
- un paiement de test confirmé (le rappel CinetPay arrive par
  `api.tcheyna.com` : sinon il serait refusé en 403, sans alerte, et les
  paiements resteraient « en attente ») ;
- cron-job.org : dernière exécution à 200 par le domaine ;
- les journaux `Accès hors Cloudflare` (§15) ne montrent plus d'accès
  directs utiles.

Alors :
- `ORIGINE_VERROU = bloquer` (§15 c) ;
- `CORS_ORIGINS` sans `https://tcheyna.onrender.com` ;
- CSP du site sans `https://tcheyna-api.onrender.com`.
Le site `tcheyna.onrender.com` reste joignable (Render ne permet pas de le
couper sur l'offre gratuite) mais n'a plus le droit d'appeler l'API.

### g) Retour arrière

À tout moment : DNS → passer les CNAME en **DNS only** (gris) — le trafic va
directement à Render, avec ses certificats — et `ORIGINE_VERROU = off`.
Les adresses `onrender.com` n'ont jamais cessé de fonctionner. Si l'on
revient à `onrender.com` comme adresse principale après le f), remettre
aussi `https://tcheyna.onrender.com` dans `CORS_ORIGINS` et
`https://tcheyna-api.onrender.com` dans la CSP, puis `VITE_API_URL` du site
et la variable de dépôt Android.

## 17. Turnstile, preuve « humain » (lot C)

**Pourquoi.** Les limites de débit comptent par IP et par identifiant : un
robot qui change d'IP (réseau de proxys) les contourne, et chaque OTP envoyé
est un SMS payé. Turnstile (Cloudflare, gratuit, sans image à déchiffrer) fait
prouver au navigateur qu'un humain est là. L'API le vérifie sur l'inscription,
l'envoi d'OTP, le mot de passe oublié, et la connexion **seulement après 3
échecs** pour le même identifiant (ou 10 depuis la même IP) en 15 minutes : une
connexion normale n'affiche jamais le widget.

**Modes** (`TURNSTILE_MODE`) : `off` (rien n'est vérifié), `observer` (jeton
absent ou refusé : servi et journalisé), `bloquer` (400 ou 403 avec
`action_requise: verifier_robot`). Si Cloudflare ne répond pas, la requête est
servie et l'incident journalisé : une panne chez Cloudflare ne ferme pas
l'inscription.

**Risques acceptés.**
- `localhost` est un hôte autorisé du widget, pour l'application Android.
  Quelqu'un peut donc obtenir des jetons valides depuis une page sur sa propre
  machine avec la clé de site (publique) : un robot sérieux qui fait résoudre
  le widget reste possible. Turnstile arrête les robots simples ; les limites
  de débit et les quotas de SMS restent la défense de fond.
- Après 3 échecs sur un identifiant, le widget est exigé pour lui pendant
  15 minutes, même depuis une autre IP. Un tiers peut donc l'imposer sur un
  compte en échouant 3 fois : le titulaire résout un widget de plus, rien de
  pire. Une connexion réussie remet le compteur de l'identifiant à zéro.

**Coût de `bloquer` pour les anciens APK.** Un APK sans widget n'envoie pas
de jeton : en `bloquer`, il ne peut plus s'inscrire, recevoir un OTP ni
demander un nouveau mot de passe (400), et ne se connecte qu'en dessous du
seuil d'échecs. D'où l'étape `observer` (c) et son critère de bascule.

**Quand.** Le code de l'API (lot C, partie API) ne change rien tant que
`TURNSTILE_SECRET` est vide. Le client (lot C, partie web) affiche le widget
dès que `VITE_TURNSTILE_SITE_KEY` est renseignée.

### a) Widget

1. Cloudflare → **Turnstile** → **Add widget** :
   - nom : `Tcheyna` ;
   - hostnames : `tcheyna.com`, `tcheyna.onrender.com`, `localhost`
     (`localhost` = l'application Android, qui sert ses écrans depuis
     `https://localhost`) ;
   - mode : **Managed** ; pre-clearance : non.
2. Noter la **Site Key** (publique) et la **Secret Key** (secrète).

### b) Clients d'abord

1. CSP du site (à faire **avant** la clé, sinon le navigateur bloque le
   script) : Render → `tcheyna` (site statique) → Settings → **Headers** →
   ligne `/*` `Content-Security-Policy` → remplacer la valeur par celle de
   `render.yaml` (une seule ligne, directives séparées par `; `). Elle ajoute
   `https://challenges.cloudflare.com` à `script-src` et un `frame-src`.
   Vérifier : `curl -sI https://tcheyna.com | grep -i content-security`
   contient `challenges.cloudflare.com` deux fois.
2. Site : même service → Environment → `VITE_TURNSTILE_SITE_KEY` = la Site
   Key → Save (reconstruit le site).
3. Android : GitHub → Settings → Secrets and variables → Actions →
   **Variables** → `VITE_TURNSTILE_SITE_KEY` = la Site Key, puis nouvel APK
   (workflow « APK Android »). La WebView n'applique pas la CSP de Render.
4. Vérifier : le widget est invisible tant que Cloudflare ne doute pas
   (mode `interaction-only`) : une case n'apparaît que pour un visiteur
   suspect. DevTools → Network : une inscription envoie l'en-tête
   `X-Turnstile-Jeton` ; une connexion normale ne charge pas
   `challenges.cloudflare.com` (le widget n'y sert qu'après un refus de
   l'API, au-delà du seuil d'échecs).

### c) API : observer, puis bloquer

1. Render → `tcheyna-api` → Environment : `TURNSTILE_SECRET` = la Secret Key,
   `TURNSTILE_MODE` = `observer` → Save.
2. `GET /api/admin/diagnostic` : `reseau.turnstile_mode` = `observer`,
   `turnstile_secret_configure` = `true`.
3. Laisser tourner **au moins une semaine après la diffusion du nouvel APK**.
   Render → Logs, chercher `tcheyna.turnstile` (lignes de la forme
   `INFO tcheyna.turnstile : …`, émises depuis le correctif des journaux de
   décembre 2026 ; avant, le niveau INFO était perdu) :
   - `Requête sans jeton Turnstile` : anciens APK ou robots ;
   - `Jeton Turnstile refusé` : robots, ou hostnames du a) 1 incomplets
     (`hôte non autorisé` dans le message).
4. Critère de bascule : sur les 3 derniers jours, les lignes `Requête sans
   jeton Turnstile` représentent moins de 5 % des inscriptions et envois d'OTP
   (comparer au nombre de lignes `POST /api/auth/register` et `send-otp` des
   journaux d'accès), et le nouvel APK est publié depuis au moins une semaine
   (prévenir les utilisateurs de mettre à jour). Alors `TURNSTILE_MODE` =
   `bloquer` → Save. Vérifier :
   `curl -i -X POST https://api.tcheyna.com/api/auth/mot-de-passe-oublie
   -H 'Content-Type: application/json' -d '{"phone":"622000000"}'` → `400`
   avec `"action_requise": "verifier_robot"` ; une inscription depuis le site
   fonctionne.

### d) Rotation de la clé secrète

Cloudflare → Turnstile → le widget → **Settings** → **Rotate Secret Key**
(l'ancienne et la nouvelle restent valables pendant 2 heures) → copier la
nouvelle dans `TURNSTILE_SECRET` → Save, avant la fin de ces 2 heures.

### e) Retour arrière

`TURNSTILE_MODE` = `off` → Save : plus aucune vérification, le widget du site
reste affiché mais son jeton est ignoré.

## 18. Site sur Cloudflare Pages (lot D)

**Cible.** `https://tcheyna.com` servi par Cloudflare Pages au lieu du site
statique Render : les fichiers partent du réseau Cloudflare sans détour par
Render, et les en-têtes de sécurité y sont posés par `frontend/public/_headers`
(copie exacte de ceux de `render.yaml`, vérifiée par
`scripts/verifier-csp.mjs`). L'API ne change pas.

**Effet pour les utilisateurs : aucun.** L'adresse reste `tcheyna.com`, donc
la même origine pour le navigateur : session, pages gardées hors ligne et
file d'envoi hors ligne sont conservées, le service worker se met à jour au
chargement suivant (`sw.js` en `no-cache`). Pas de reconnexion.

**Prérequis.** §16 terminé (domaine sur Cloudflare) et lot C web mergé
(CSP avec Turnstile). **Coût** : offre gratuite de Pages (500 builds par
mois, bande passante illimitée).

### a) Créer le projet Pages

Cloudflare → Workers & Pages → Create → **Pages** → Connect to Git → GitHub :
n'autoriser que le dépôt `Tcheyna`, puis Begin setup :

| Réglage | Valeur |
|---|---|
| Project name | `tcheyna` (s'il est pris, noter le nom choisi : l'adresse devient `<nom>.pages.dev` partout ci-dessous) |
| Production branch | `main` |
| Framework preset | None |
| Build command | `npm run build && node ../scripts/verifier-csp.mjs dist` |
| Build output directory | `dist` |
| Root directory (advanced) | `frontend` |

Variables d'environnement (Production) :

| Nom | Valeur |
|---|---|
| `NODE_VERSION` | `20.18.0` |
| `VITE_API_URL` | `https://api.tcheyna.com/api` |
| `VITE_TURNSTILE_SITE_KEY` | la même Site Key que dans Render (§17 b) |

Save and Deploy. Pages installe lui-même les dépendances
(`package-lock.json`) avant la commande de build. La vérification des
en-têtes fait échouer le déploiement si `_headers` et `render.yaml`
divergent : le site en ligne n'est alors pas remplacé.

Puis, dans le projet → Settings → Builds :
- **Branch control** → Preview branches : **None**. Une prévisualisation ne
  pourrait de toute façon pas appeler l'API (CORS limité à `tcheyna.com`) et
  chaque build compte dans les 500 du mois.
- **Build watch paths** → Include : `frontend/*`, `scripts/*`, `render.yaml`.

### b) Vérifier sur `tcheyna.pages.dev`, avant la bascule

```bash
P=https://tcheyna.pages.dev
ENTETES='^(content-security-policy|x-content-type-options|referrer-policy|permissions-policy):'
# Mêmes en-têtes de sécurité que le site actuel : aucune ligne affichée.
diff <(curl -sI https://tcheyna.com | tr -d '\r' | grep -iE "$ENTETES" | sort) \
     <(curl -sI $P | tr -d '\r' | grep -iE "$ENTETES" | sort)
curl -sI $P | grep -i x-robots-tag                  # noindex
curl -sI $P/tenant/dashboard | head -1              # 200 (route de l'application)
curl -sI $P/sw.js | grep -i cache-control           # no-cache
A=$(curl -s $P/ | grep -o '/assets/[^"]*\.js' | head -1)
curl -sI $P$A | grep -i cache-control               # max-age=31536000, immutable
```

La connexion ne fonctionne pas sur `pages.dev` : l'API n'accepte que
`tcheyna.com`. C'est voulu, **ne pas ajouter `pages.dev` à `CORS_ORIGINS`**.

### c) Bascule

1. Pages → `tcheyna` → **Custom domains** → Set up a custom domain →
   `tcheyna.com` → Continue. Cloudflare signale le CNAME `@` existant (vers
   `tcheyna.onrender.com`) et propose de le remplacer par `tcheyna.pages.dev`
   → **Activate domain**. S'il refuse à cause de cet enregistrement : DNS →
   Records → modifier le CNAME `@`, cible `tcheyna.pages.dev`, nuage orange,
   puis revenir à Activate domain (coupure de quelques minutes).
2. Attendre le statut **Active** (certificat émis, quelques minutes).
3. Vérifier :
   - `curl -sI https://tcheyna.com | grep -ci rndr-id` → `0` (l'en-tête
     `rndr-id` n'est posé que par Render) ;
   - les commandes du b) avec `P=https://tcheyna.com` ;
   - dans le navigateur : recharger `/tenant/dashboard`, se connecter, faire
     une recherche ; console sans erreur « Content Security Policy » ;
   - une inscription : le widget Turnstile fonctionne (même nom d'hôte,
     rien à changer au §17) ;
   - PWA installée : l'ouvrir, couper le réseau, recharger → les pages
     déjà vues s'affichent, sinon la page « hors ligne » ;
   - `curl -sI https://www.tcheyna.com | head -1` → `301` (la Redirect Rule
     du §16 d) 4 répond avant toute origine).

### d) Retour arrière (possible tant que le e) n'est pas fait)

Pages → Custom domains → `tcheyna.com` → Remove, puis DNS → CNAME `@` →
cible `tcheyna.onrender.com`, nuage orange. Render a gardé le domaine et son
certificat : le site d'avant revient en quelques minutes.

Pour un mauvais déploiement seulement (Pages fonctionne) : Pages →
Deployments → le déploiement précédent → **Rollback**.

### e) Supprimer le site Render (après 7 jours sans retour arrière)

Prérequis : §16 f) fait. **L'ordre compte** : une fois le service supprimé,
le nom `tcheyna.onrender.com` peut être repris par un autre compte Render ;
un enregistrement DNS qui y pointe encore lui livrerait le sous-domaine.

1. DNS → Records → CNAME `www` → cible `tcheyna.pages.dev`, nuage orange.
   Vérifier `curl -sI https://www.tcheyna.com | head -1` → `301`.
2. DNS → Records → rechercher `onrender` : seul `api` → `tcheyna-api.onrender.com`
   doit rester.
3. Render → `tcheyna` → Settings → Custom Domains : retirer `tcheyna.com` et
   `www.tcheyna.com`.
4. Render → `tcheyna` → Settings → **Delete Web Service**.
5. Lot de suivi : retirer le bloc du site statique de `render.yaml` et faire
   de `frontend/public/_headers` la seule source lue par
   `scripts/verifier-csp.mjs` (il y lit aujourd'hui la CSP et `VITE_API_URL`).
