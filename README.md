# SecureShip

SecureShip est un projet de démonstration DevSecOps autour d'une petite API de gestion de tâches. L'objectif est de tester le code, détecter les vulnérabilités et contrôler l'image Docker avec GitHub Actions.

## Ce que contient le projet

- Une API FastAPI pour créer, lister, rechercher, terminer et supprimer des tâches.
- Une base SQLite locale (`tasks.db`).
- HashiCorp Vault pour charger les paramètres de l'application via AppRole.
- Des tests pytest, un Dockerfile et des contrôles de sécurité automatisés.
- Un [chart Helm Kubernetes](infra/k8s/secureship), des politiques Kyverno et des règles personnalisées pour Falco.

La recherche par titre utilise volontairement une requête vulnérable aux injections SQL pour la démonstration SAST. Ce projet est un laboratoire, pas une application prête pour la production.

## Lancer en local

Prérequis : Python 3.11, Docker avec Compose, Bash, le CLI Vault et OpenSSL. Les commandes ci-dessous utilisent Bash ; sous Windows, utiliser WSL avec ces outils installés.

### 1. Installer les dépendances

```bash
git clone https://github.com/fouratjebali/CI-CD-SecureShip.git
cd CI-CD-SecureShip
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. Préparer Vault

```bash
docker compose -f docker-compose.vault.yml up -d
```

Attendre que Vault réponde sur http://localhost:8200, puis initialiser les secrets et le rôle AppRole :

```bash
bash infra/vault/setup-vault.sh
```

Le script affiche `VAULT_ROLE_ID` et `VAULT_SECRET_ID`. Copier leurs valeurs dans un fichier `.env` à la racine :

```dotenv
VAULT_ADDR=http://localhost:8200
VAULT_ROLE_ID=<role_id_affiche>
VAULT_SECRET_ID=<secret_id_affiche>
```

Le fichier `.env` est ignoré par Git. Vault tourne en mode développement avec des identifiants de démonstration ; ses secrets sont perdus au redémarrage. Relancer alors le script et actualiser `.env`. Le Secret ID expire aussi après 24 heures.

Le Compose démarre également PostgreSQL et pgAdmin, mais l'API utilise actuellement SQLite. L'URL PostgreSQL chargée depuis Vault n'est pas encore utilisée par la couche de données.

### 3. Démarrer l'API

```bash
python -m uvicorn app.main:app --reload
```

L'API est accessible sur http://localhost:8000 et la documentation interactive sur http://localhost:8000/docs. Utiliser cette page pour essayer les routes `/tasks`.

### 4. Exécuter les tests

Dans un autre terminal, avec l'environnement Python activé et Vault en cours d'exécution :

```bash
python -m pytest tests/ -v --tb=short
```

Les tests vérifient l'accueil, la création et la liste des tâches. Ils utilisent la base locale et nécessitent les identifiants Vault du fichier `.env`.

## Pipeline CI

Le [workflow principal](.github/workflows/devsecops-pipeline.yml) se déclenche sur les push vers `main` et `dev`, les pull requests vers `main`, ou manuellement.

Après les tests, cinq jobs s'exécutent en parallèle :

| Contrôle | Outils |
| --- | --- |
| Analyse du code | SonarQube et Semgrep |
| Dépendances | OWASP Dependency-Check |
| Image Docker | Trivy |
| Configuration d'infrastructure | Checkov |
| Secrets dans Git | Gitleaks et TruffleHog |

Le job final attend la réussite de ces jobs. Semgrep est configuré pour laisser continuer le pipeline en cas d'échec. Le workflow s'arrête à ce contrôle : aucun déploiement automatique n'est implémenté.

Configurer les secrets GitHub `VAULT_ADDR`, `VAULT_ROLE_ID`, `VAULT_SECRET_ID`, `SONAR_HOST_URL` et `SONAR_TOKEN`. Vault et SonarQube doivent être accessibles depuis le runner ; une adresse `localhost` sur votre machine ne suffit pas. Pour essayer SonarQube en local :

```bash
docker compose -f docker-compose.sonar.yml up -d
```

SonarQube est alors disponible sur http://localhost:9000.

## Points à terminer

- Corriger la tabulation devant `run` dans l'étape Vault du workflow : elle rend le YAML invalide.
- Fournir les variables Vault à l'étape pytest ; elles sont actuellement limitées à l'étape qui récupère les secrets.
- Préparer le chart Helm avant déploiement : image disponible sur le cluster, Vault accessible, identifiants AppRole renseignés et stockage SQLite inscriptible. Le chart active actuellement un système de fichiers en lecture seule sans volume de données.

ArgoCD et Prometheus/Grafana ne sont pas encore implémentés dans ce dépôt.
