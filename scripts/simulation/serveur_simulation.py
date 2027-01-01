"""Lance la vraie API Tcheyna sur une base jetable, avec un faux CinetPay.

Lancé par lancer.py avec l'interpréteur du backend, et la variable SIMU_JETON :

    backend/.venv/bin/python scripts/simulation/serveur_simulation.py --dossier <dossier temporaire>

Ce que fait ce serveur, et pourquoi :

1. Il impose l'environnement AVANT d'importer l'application : base SQLite dans
   --dossier, mode développement, toutes les clés externes vides (SMS,
   Supabase, Turnstile, Redis). `load_dotenv` ne remplace jamais une variable
   déjà posée : même si backend/.env contient des clés réelles ou l'URL de la
   production, elles sont ignorées ici.
2. Il crée le schéma par les migrations (`flask db upgrade`) et le compte
   administrateur de la simulation (SIMU_ADMIN_EMAIL, SIMU_ADMIN_MDP).
3. Il démarre un faux CinetPay sur le port --port-cinetpay et y redirige les
   deux URL de `app.routes.payments`. Le vrai code de paiement tourne donc de
   bout en bout (initiation, page de paiement, webhook, revérification,
   montant contrôlé, candidature acceptée), sans qu'aucune requête ne sorte
   du poste. Sans lui, toute acceptation de candidature s'arrête sur le 402
   des frais de mise en relation : en développement, un paiement reste
   « en attente » pour toujours.
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys
import threading
import uuid
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
BACKEND = RACINE / "backend"

VARIABLES_VIDES = (
    "SUPABASE_URL", "SUPABASE_SERVICE_KEY", "NIMBA_SERVICE_ID", "NIMBA_SECRET_TOKEN",
    "ORANGE_SMS_AUTH_HEADER", "AT_API_KEY", "TURNSTILE_SECRET", "ORIGINE_JETONS",
    "TACHES_NOCTURNES_JETON",
)


def imposer_environnement(dossier: Path, port_api: int, port_cinetpay: int) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    os.environ.update({
        "FLASK_ENV": "development",
        "FLASK_DEBUG": "true",
        "DATABASE_URL": f"sqlite:///{dossier / 'tcheyna-simulation.sqlite'}",
        "UPLOAD_FOLDER": str(dossier / "uploads"),
        "RATELIMIT_STORAGE_URI": "memory://",
        "TURNSTILE_MODE": "off",
        "ORIGINE_VERROU": "off",
        "TRUSTED_PROXY_HOPS": "1",
        # Clé factice : elle active le chemin CinetPay, dont les URL sont
        # redirigées vers le faux CinetPay local (voir plus bas).
        "CINETPAY_API_KEY": "simulation-factice",
        "CINETPAY_SITE_ID": "000000",
        "CINETPAY_NOTIFY_URL": f"http://127.0.0.1:{port_api}/api/payments/callback",
        "CINETPAY_RETURN_URL": "http://127.0.0.1:5173/paiements",
        # Clés neuves à chaque lancement : jamais celles de backend/.env.
        "SECRET_KEY": secrets.token_urlsafe(48),
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "OTP_HMAC_KEY": secrets.token_urlsafe(48),
    })
    for nom in VARIABLES_VIDES:
        os.environ[nom] = ""


def faux_cinetpay(port_cinetpay: int):
    """Mini CinetPay : initiation, page de paiement, vérification, webhook."""
    import requests
    from flask import Flask, jsonify, request

    faux = Flask("faux_cinetpay")
    transactions: dict[str, dict] = {}
    verrou = threading.Lock()

    @faux.post("/v2/payment")
    def initier():
        d = request.get_json(force=True)
        with verrou:
            transactions[d["transaction_id"]] = {
                "montant": d["amount"], "devise": d["currency"],
                "notify_url": d["notify_url"], "statut": "PENDING",
            }
        return jsonify({"code": "201", "message": "CREATED", "data": {
            "payment_token": uuid.uuid4().hex,
            "payment_url": f"http://127.0.0.1:{port_cinetpay}/payer/{d['transaction_id']}",
        }})

    @faux.post("/payer/<tid>")
    def payer(tid):
        """Le client « paie » sur son téléphone : ACCEPTED ou REFUSED."""
        issue = request.args.get("issue", "ACCEPTED")
        with verrou:
            t = transactions.get(tid)
            if not t:
                return jsonify({"error": "transaction inconnue"}), 404
            t["statut"] = issue
        # Comme CinetPay : le webhook ne porte que l'identifiant.
        r = requests.post(t["notify_url"], data={"cpm_trans_id": tid, "cpm_site_id": "000000"},
                          timeout=30)
        return jsonify({"statut": issue, "webhook": r.status_code})

    @faux.post("/v2/payment/check")
    def verifier():
        d = request.get_json(force=True)
        t = transactions.get(d.get("transaction_id"))
        if not t:
            return jsonify({"code": "627", "message": "TRANSACTION_NOT_FOUND", "data": {}})
        code = "00" if t["statut"] == "ACCEPTED" else "600"
        return jsonify({"code": code, "data": {
            "status": t["statut"], "amount": str(t["montant"]), "currency": t["devise"],
            "payment_method": "OM",
        }})

    from werkzeug.serving import make_server

    serveur = make_server("127.0.0.1", port_cinetpay, faux, threaded=True)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()


def creer_admin() -> None:
    """Compte administrateur de la simulation (SIMU_ADMIN_EMAIL / SIMU_ADMIN_MDP)."""
    from werkzeug.security import generate_password_hash

    from app import db
    from app.models import User

    email = os.environ.get("SIMU_ADMIN_EMAIL", "admin@simulation.test")
    mdp = os.environ.get("SIMU_ADMIN_MDP", "")
    if len(mdp) < 12:
        print("ℹ️  SIMU_ADMIN_MDP absent : pas d'administrateur dans cette simulation.")
        return
    admin = User.query.filter_by(email=email).first()
    if admin is None:
        admin = User(email=email, full_name="Admin Simulation", role="admin")
        db.session.add(admin)
    admin.role = "admin"
    admin.password_hash = generate_password_hash(mdp)
    db.session.commit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dossier", required=True, type=Path)
    ap.add_argument("--port", type=int, default=5055)
    ap.add_argument("--port-cinetpay", type=int, default=5056)
    args = ap.parse_args()

    jeton = os.environ.get("SIMU_JETON", "")
    if len(jeton) < 16:
        sys.exit("⛔ SIMU_JETON absent : lancez la simulation avec lancer.py.")
    imposer_environnement(args.dossier.resolve(), args.port, args.port_cinetpay)
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))

    from flask_migrate import upgrade

    import app.routes.payments as paiements
    from run import app

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if not uri.startswith("sqlite:") or str(args.dossier.resolve()) not in uri:
        sys.exit(f"⛔ Base inattendue ({uri[:30]}…) : arrêt, rien n'a été écrit.")
    with app.app_context():
        upgrade(directory=str(BACKEND / "migrations"))
        creer_admin()

    paiements.CINETPAY_INIT_URL = f"http://127.0.0.1:{args.port_cinetpay}/v2/payment"
    paiements.CINETPAY_CHECK_URL = f"http://127.0.0.1:{args.port_cinetpay}/v2/payment/check"
    faux_cinetpay(args.port_cinetpay)

    # Marqueur de CE lancement : histoire.py et locustfile.py refusent toute API
    # qui ne le renvoie pas (simu/garde.py). Ajouté ici, pas dans le backend.
    app.add_url_rule("/__simulation", "simulation_jeton", lambda: {"jeton": jeton})

    print(f"✅ API de simulation : http://127.0.0.1:{args.port}  "
          f"(faux CinetPay : {args.port_cinetpay}, base : {args.dossier})", flush=True)
    # Pas de `debug=False` : Flask.run l'appliquerait à app.config["DEBUG"], et
    # l'API cesserait de renvoyer le code OTP (`debug_code`) dont les faux
    # utilisateurs ont besoin. Débogueur interactif et rechargement coupés.
    app.run("127.0.0.1", args.port, threaded=True, use_debugger=False, use_reloader=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
