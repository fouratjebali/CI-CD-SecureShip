# SecureShip

SecureShip est une démo DevSecOps : une API de tâches FastAPI, une base PostgreSQL partagée et un pipeline qui teste le code avant de publier et déployer l'image Docker.

## Ce qui est en place

- Routes de création, recherche, lecture, suppression et validation des tâches.
- Clé API dans Vault, requêtes SQL paramétrées et validation des entrées.
- Tests isolés sur SQLite et tests d'intégration avec Vault et PostgreSQL temporaires.
- Conteneur non-root, système de fichiers en lecture seule et chart Helm à deux réplicas.
- Politiques Kyverno, détection Falco, métriques Prometheus et tableau de bord Grafana.

## Lancer l'application

Prérequis : Python 3.11 et Docker Desktop démarré avec les conteneurs Linux. Exemple sous PowerShell :

```powershell
git clone https://github.com/fouratjebali/CI-CD-SecureShip.git
cd CI-CD-SecureShip
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-dev.txt
python scripts/dev_setup.py
python -m uvicorn app.main:app --reload
```

Sous Linux, activer l'environnement avec `source .venv/bin/activate`.

Ouvrir http://localhost:8000/docs. Dans **Authorize**, saisir la valeur `SECURESHIP_API_KEY` du fichier `.env` généré par le script. Les routes `/tasks` demandent l'en-tête `X-API-Key` ; l'accueil, `/health/ready` et `/metrics` sont publics.

Pour lancer également l'API en conteneur : `python scripts/dev_setup.py --start-api`, après avoir arrêté Uvicorn.

## Tester

```powershell
python -m pytest -m "not integration" --cov=app --cov-fail-under=85
```

Ces tests utilisent des bases temporaires et ne demandent aucun Vault actif. La CI ajoute les tests d'intégration : authentification AppRole, droits Vault et accès PostgreSQL depuis une connexion indépendante.

## CI et déploiement

Le [workflow](.github/workflows/devsecops-pipeline.yml) s'exécute sur les push vers `main` et `dev`, les pull requests vers `main`, ou manuellement.

| Contrôle | Outil |
| --- | --- |
| Tests et couverture minimale de 85 % | pytest |
| Code et qualité | Semgrep et SonarQube |
| Dépendances Python | pip-audit |
| Image Docker | Trivy |
| Manifests Helm et Dockerfile | Checkov |
| Secrets | Gitleaks et TruffleHog |

Vault et SonarQube sont créés dans le runner puis supprimés. Aucun serveur externe n'est nécessaire. Les erreurs bloquent la publication.

Après un push sur `main` validé, l'image analysée est publiée dans `ghcr.io/fouratjebali/secureship-app`. Le déploiement utilise son digest SHA-256. Helm attend que les réplicas soient prêts ; les vérifications après déploiement testent l'authentification et les opérations en base. En cas d'échec, le script tente de revenir à la révision précédente.

## Cluster local et supervision

Installer les CLI `kind`, `kubectl` et Helm 3, puis créer le cluster :

```powershell
kind create cluster --name secureship
python scripts/kube_setup.py
```

Construire l'image avec `docker build --provenance=false --sbom=false -t secureship-app:local .`, puis récupérer sa référence avec `docker image inspect secureship-app:local --format '{{index .RepoDigests 0}}'`. La passer au script :

```powershell
python scripts/deploy_local.py --image secureship-app@sha256:<digest>
python scripts/install_observability.py
python scripts/verify_policies.py
python scripts/verify_runtime.py
python scripts/local_access.py
python scripts/verify_monitoring.py
python scripts/verify_network.py
```

| Service | Adresse locale | Accès |
| --- | --- | --- |
| Documentation API | http://localhost:8000/docs | Clé dans `.tools/kubernetes.env` |
| Grafana | http://localhost:3000 | Identifiants dans `.tools/grafana.env` |
| Prometheus | http://localhost:9090 | Interface locale |

Le dashboard **SecureShip API** affiche le trafic, les codes HTTP, la latence et les réplicas disponibles. Les règles Prometheus signalent une API indisponible ou des erreurs serveur ; aucun destinataire de notification externe n'est configuré.

Pour automatiser les déploiements, enregistrer un runner GitHub Actions Windows dans `.tools/actions-runner` avec le label `secureship-local`, puis lancer `scripts/start_runner.ps1` et définir la variable du dépôt `ENABLE_LOCAL_DEPLOY=true`. Ce runner ne reçoit les déploiements qu'après validation d'un push sur `main`.

## Limites de la démo

Vault reste en mode développement : ses secrets sont perdus à son redémarrage et les Secret IDs expirent après 24 heures. Relancer le setup puis le déploiement. PostgreSQL conserve ses données dans un volume ; aucune sauvegarde automatique n'est configurée.

La règle réseau autorise les namespaces applicatifs et de supervision, ainsi que le réseau Docker local identifié au déploiement. Son application dépend du CNI du cluster. ArgoCD et une configuration Vault persistante avec TLS restent des évolutions possibles.

Si un antivirus intercepte le certificat Kubernetes sous Windows, utiliser `$env:SECURESHIP_DOCKER_KUBE='1'` et `scripts/start_runner.ps1 -DockerKube`. Les outils parlent alors à l'API vérifiée depuis le nœud Docker. Pour une autorité HTTPS locale, Docker accepte `--secret id=pip_ca,src=<bundle.pem>` lors du build. Les fichiers `.env` et `.tools/` sont ignorés par Git.
