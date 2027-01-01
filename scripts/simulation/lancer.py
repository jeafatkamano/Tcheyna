"""Simule Tcheyna avec de faux utilisateurs, sur ce poste uniquement.

Fonctionne sous Windows (cmd) comme sous Linux ou macOS :

    python scripts/simulation/lancer.py                      # mode histoire
    python scripts/simulation/lancer.py histoire --locataires 50 --jours 15
    python scripts/simulation/lancer.py charge               # Locust, http://127.0.0.1:8089
    python scripts/simulation/lancer.py charge --headless -u 100 -r 5 -t 3m --html rapport/charge.html

Démarre la vraie API sur une base SQLite jetable (dossier temporaire, effacé
à la fin) avec un faux CinetPay, lance les faux utilisateurs, puis arrête
tout. Rapport dans scripts/simulation/rapport/.

Prérequis : l'environnement du backend (bash scripts/agent-setup.sh backend,
ou sous Windows : cd backend, py -3.12 -m venv .venv,
.venv\\Scripts\\pip install -r requirements.txt).
"""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[1]
WINDOWS = os.name == "nt"


def python_de(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WINDOWS else "bin/python")


def preparer_outils() -> Path:
    """Locust et requests dans scripts/simulation/.venv, jamais dans le backend.

    Le témoin `.installe` n'est écrit qu'après une installation complète : un
    `pip install` coupé par le réseau est repris au lancement suivant.
    """
    venv = ICI / ".venv"
    py = python_de(venv)
    temoin = venv / ".installe"
    if not temoin.exists() or temoin.read_text() != (ICI / "requirements.txt").read_text():
        print("── Installation des outils de simulation", flush=True)
        if not py.exists():
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "--quiet", "--upgrade", "pip"], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "--quiet", "-r",
                        str(ICI / "requirements.txt")], check=True)
        temoin.write_text((ICI / "requirements.txt").read_text())
    return py


def port_occupe(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=2):
            return True
    except OSError:
        return False


def attendre_api(url: str, processus: subprocess.Popen, journal: Path) -> None:
    for _ in range(90):
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as r:
                if r.status == 200:
                    return
        except OSError:
            pass
        if processus.poll() is not None:
            sys.exit("⛔ L'API n'a pas démarré :\n" + journal.read_text(encoding="utf-8",
                                                                      errors="replace")[-3000:])
        time.sleep(1)
    sys.exit("⛔ L'API ne répond pas après 90 s.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    mode = args.pop(0) if args and args[0] in ("histoire", "charge") else "histoire"

    py_backend = python_de(RACINE / "backend" / ".venv")
    if not py_backend.exists():
        sys.exit("⛔ Environnement du backend absent : voir l'en-tête de lancer.py.")
    py_outils = preparer_outils()

    port = int(os.environ.get("SIMU_PORT", "5055"))
    port_cinetpay = int(os.environ.get("SIMU_PORT_CINETPAY", "5056"))
    url = f"http://127.0.0.1:{port}"
    if port_occupe(url):
        sys.exit(f"⛔ Un serveur répond déjà sur {url} (ancienne simulation, ou l'API "
                 "lancée à la main ?). Arrêtez-le, ou choisissez un autre port : SIMU_PORT=5065.")
    env = dict(os.environ,
               SIMU_ADMIN_EMAIL="admin@simulation.test",
               # Neufs à chaque lancement : mot de passe de l'admin de simulation,
               # et jeton qui prouve aux faux utilisateurs qu'ils parlent à
               # l'API de CE lancement (simu/garde.py).
               SIMU_ADMIN_MDP="simu-" + secrets.token_urlsafe(12),
               SIMU_JETON=secrets.token_urlsafe(24),
               # Un proxy système ne doit pas intercepter les appels locaux.
               NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost",
               PYTHONIOENCODING="utf-8")

    with tempfile.TemporaryDirectory(prefix="tcheyna-simu-", ignore_cleanup_errors=True) as dossier:
        journal = Path(dossier) / "api.log"
        with journal.open("w", encoding="utf-8") as sortie:
            api = subprocess.Popen(
                [str(py_backend), str(ICI / "serveur_simulation.py"), "--dossier", dossier,
                 "--port", str(port), "--port-cinetpay", str(port_cinetpay)],
                stdout=sortie, stderr=subprocess.STDOUT, env=env)
            try:
                print(f"── API de simulation sur {url} (base jetable : {dossier})", flush=True)
                attendre_api(url, api, journal)
                (ICI / "rapport").mkdir(exist_ok=True)
                if mode == "histoire":
                    commande = [str(py_outils), "histoire.py", "--sortie", "rapport", *args, "--api", url]
                else:
                    print("── Locust : ouvrez http://127.0.0.1:8089 (Ctrl+C pour arrêter)", flush=True)
                    commande = [str(py_outils), "-m", "locust", "-f", "locustfile.py",
                                "--web-host", "127.0.0.1", *args, "--host", url]
                enfant = subprocess.Popen(commande, cwd=ICI, env=env)
                try:
                    code = enfant.wait()
                except KeyboardInterrupt:
                    # Locust et histoire.py reçoivent aussi le Ctrl+C : on les
                    # laisse finir leur bilan et leur rapport.
                    try:
                        code = enfant.wait(timeout=30)
                    except (subprocess.TimeoutExpired, KeyboardInterrupt):
                        enfant.kill()
                        code = 130
            finally:
                api.terminate()
                try:
                    api.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    api.kill()
        # Journal de l'API gardé avec le rapport : la cause d'une anomalie 500.
        (ICI / "rapport").mkdir(exist_ok=True)
        shutil.copyfile(journal, ICI / "rapport" / "api.log")
    return code


if __name__ == "__main__":
    sys.exit(main())
