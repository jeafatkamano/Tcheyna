# Simulation de Tcheyna avec de faux utilisateurs

Fait vivre l'application comme si elle avait de vrais utilisateurs : des
locataires, des propriétaires et un administrateur inventés s'inscrivent,
vérifient leur numéro, publient, cherchent, candidatent, paient les frais,
discutent, visitent, concluent et se notent, **en passant par la vraie API**
(mêmes routes, mêmes règles, mêmes refus que le site).

Tout tourne sur le poste : base SQLite jetable, aucun SMS, aucun paiement
réel, aucune clé. La production n'est jamais touchée : les faux utilisateurs
refusent toute API qui n'est pas sur ce poste ET qui ne renvoie pas le jeton
aléatoire du lancement en cours (`simu/garde.py`). Un `python run.py` local
branché sur la vraie base est donc refusé lui aussi.

## Lancer

Prérequis : l'environnement du backend (`bash scripts/agent-setup.sh backend`,
ou sous Windows : `cd backend`, `py -3.12 -m venv .venv`,
`.venv\Scripts\pip install -r requirements.txt`).

Depuis la racine du dépôt (cmd Windows, PowerShell ou bash) :

```
python scripts/simulation/lancer.py
```

C'est le **mode histoire** : 30 locataires, 8 propriétaires, 10 jours. Le récit
défile jour par jour, puis le rapport est écrit dans
`scripts/simulation/rapport/rapport.md` (et chaque appel dans `journal.json`).

Options : `--locataires 50 --proprietaires 12 --jours 15 --graine 7`. Même
graine, même histoire.

Le **mode charge** lance des dizaines ou des centaines d'utilisateurs en même
temps avec [Locust](https://github.com/locustio/locust) (MIT), et montre en
direct dans le navigateur les requêtes par seconde, les temps de réponse et
les erreurs de chaque route :

```
python scripts/simulation/lancer.py charge
```

puis ouvrir http://127.0.0.1:8089 (visible de ce poste seulement). Le
dépôt de pièces et la modération par l'admin restent propres au mode
histoire. Sans interface, avec un rapport HTML :

```
python scripts/simulation/lancer.py charge --headless -u 100 -r 5 -t 3m --html rapport/charge.html
```

Le premier lancement installe Locust dans `scripts/simulation/.venv` (une
minute) ; rien n'est ajouté aux dépendances du backend.

## Lire le rapport

- **Entonnoir** : combien d'inscrits vont jusqu'au téléphone vérifié, au
  dossier, à la candidature, à l'acceptation, à la visite, à la location
  conclue, à l'avis. Là où le nombre chute, l'application perd des gens.
- **Anomalies** : réponses qui ne sont ni un succès ni un refus prévu par les
  règles (erreur 500, 422 sur un formulaire valide…). À examiner : bogue, ou
  refus voulu à ajouter à `REFUS_PREVUS` dans `simu/client.py`.
- **Freins** : refus voulus par les règles (frais à payer, numéro à vérifier,
  discussion fermée…) mais qui arrêtent un utilisateur.
- **Temps de réponse** : par route. Sur SQLite et le serveur de
  développement, les chiffres servent à comparer deux versions, pas à prédire
  la production.
- **Récit** : qui a fait quoi, jour par jour.
- `rapport/api.log` : journal de l'API pendant la simulation, pour retrouver
  la cause d'une anomalie 500.

## Comment c'est fait

| Fichier | Rôle |
|---|---|
| `lancer.py` | Démarre l'API sur une base jetable, lance les faux utilisateurs, arrête tout |
| `serveur_simulation.py` | La vraie API (`backend/run.py`) avec un environnement imposé et un faux CinetPay |
| `histoire.py` | Mode histoire et rapport |
| `locustfile.py` | Mode charge (Locust) |
| `simu/personas.py` | Faux habitants de Conakry : noms, quartiers, métiers, budgets, annonces |
| `simu/monde.py` | Ce que chacun fait à chaque tour, selon son rôle et son caractère |
| `simu/client.py` | Appels HTTP, verdict de chaque réponse, journal |
| `simu/garde.py` | Refuse toute API autre que celle du lancement en cours |

Choix qui comptent :

- **Environnement imposé avant l'import de l'application** : base SQLite dans
  un dossier temporaire, mode développement, toutes les clés externes vides
  (SMS, Supabase, Turnstile), clés de signature neuves à chaque lancement. `load_dotenv` ne remplace jamais une variable
  déjà posée : même un `backend/.env` qui contiendrait l'URL de la production
  ou de vraies clés SMS est ignoré.
- **Faux CinetPay** : sans lui, toute acceptation de candidature s'arrête sur
  le 402 des frais de mise en relation (en développement, un paiement reste en
  attente pour toujours). `serveur_simulation.py` redirige les deux URL
  CinetPay de `app/routes/payments.py` vers un mini serveur local : le vrai
  code de paiement tourne de bout en bout (initiation, page de paiement,
  webhook, revérification, contrôle du montant), sans requête vers Internet.
  Un paiement sur vingt est refusé (solde insuffisant), un bailleur sur dix
  renonce devant le montant.
- **Une adresse IP par faux utilisateur** (`X-Forwarded-For`, plage réservée
  aux tests 198.18.0.0/15) : les limites de débit par IP s'appliquent à
  chacun, comme dans la vraie vie, au lieu de bloquer toute la simulation.
- **Codes OTP** : l'API en mode développement renvoie le code
  (`debug_code`) au lieu d'envoyer un SMS ; les faux utilisateurs le saisissent,
  et un sur dix se trompe une fois.
- **Données inventées** : e-mails en `@simulation.test` (domaine réservé,
  aucun message ne peut partir), numéros `+224 699…` / `+224 698…` inventés, pièces d'identité dessinées (fond clair et traits, aucun vrai
  document imité), photos unies.
- Le temps est le vrai temps : un « jour » est un tour, pas 24 heures. Ce qui
  dépend des dates (rappels de la veille, expiration des annonces, délai de
  confirmation de 7 jours) n'est donc pas simulé.

## Aller plus loin

- Des utilisateurs pilotés par une IA (chaque persona décide en langage
  naturel, par exemple avec [TinyTroupe](https://github.com/microsoft/TinyTroupe)
  ou [browser-use](https://github.com/browser-use/browser-use) dans le vrai
  site) : plus réaliste sur l'ergonomie, mais payant à l'usage (clé d'API) et
  non reproductible. À envisager pour tester l'interface, pas la logique.
- Rejouer la simulation en CI à chaque PR (petit effectif, quelques tours) pour
  détecter une régression de parcours avant le merge.
