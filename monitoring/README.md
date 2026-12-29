# Monitoring — Prometheus & Grafana (Assistant IA EMSI)

Ce dossier regroupe la configuration complète de surveillance de l’application **Assistant IA EMSI** à l’aide de **Prometheus**, **Grafana**, **postgres-exporter** et **cAdvisor**.

## 1. Architecture de monitoring

```text
                        ┌─────────────────────────────┐
                        │       Grafana (3001)        │
                        │  4 dashboards provisionnés  │
                        └──────────────┬──────────────┘
                                       │ PromQL (réseau Docker interne)
                                       ▼
                        ┌─────────────────────────────┐
                        │      Prometheus (9090)      │
                        │   scrape toutes les 15 s    │
                        └───┬──────────┬──────────┬───┘
                            │          │          │
        ┌───────────────────┘          │          └───────────────────┐
        ▼                              ▼                              ▼
┌───────────────────┐     ┌────────────────────────┐     ┌────────────────────────┐
│ backend:8000      │     │ postgres-exporter:9187 │     │ cadvisor:8080          │
│ GET /metrics      │     │ métriques PostgreSQL   │     │ CPU/RAM/réseau Docker  │
│ (Bearer token)    │     │ (réseau interne seul)  │     │ (réseau interne seul)  │
└───────────────────┘     └────────────┬───────────┘     └────────────────────────┘
                                       │
                                       ▼
                          ┌────────────────────────┐
                          │ postgres:5432          │
                          │ (pgvector/pgvector:16) │
                          └────────────────────────┘
```

Les interfaces web de monitoring sont publiées **uniquement sur `127.0.0.1`** afin d’éviter toute exposition publique sur Internet ou sur une VM Azure :
- **Grafana** : `http://127.0.0.1:3001` (port hôte `3001` pour éviter tout conflit avec le frontend Next.js sur `3000`).
- **Prometheus** : `http://127.0.0.1:9090`.
- **postgres-exporter** et **cAdvisor** : accessibles uniquement sur le réseau Docker interne (aucun port hôte publié).

## 2. Rôle des composants

- **Prometheus (`prom/prometheus:v3.2.1`)** : collecte périodiquement les métriques (toutes les 15 s), les stocke avec une rétention de 15 jours dans le volume `prometheus_data` et expose l’API PromQL. Configuration : [`prometheus/prometheus.yml`](prometheus/prometheus.yml).
- **Grafana (`grafana/grafana:11.5.2`)** : visualise les métriques via la source de données Prometheus provisionnée automatiquement ([`grafana/provisioning/datasources/prometheus.yml`](grafana/provisioning/datasources/prometheus.yml)) et charge les dashboards JSON depuis `grafana/dashboards/`. Données persistantes dans `grafana_data`.
- **`postgres-exporter` (`prometheuscommunity/postgres-exporter:v0.16.0`)** : interroge PostgreSQL (`pg_up`, connexions totales/actives, `max_connections`, transactions, cache hit ratio, lignes traitées, taille des bases).
- **`cadvisor` (`gcr.io/cadvisor/cadvisor:v0.55.1`)** : expose l’utilisation CPU, RAM et trafic réseau des conteneurs Docker.
- **`prometheus-client` (backend FastAPI)** : instrumente l’API via un middleware ASGI léger dans `backend/app/metrics.py` et expose `GET /metrics`.

> **Remarque concernant `node-exporter` et Windows Docker Desktop** : `node-exporter` n’est pas activé par défaut car sous Windows Docker Desktop il ne remonte que les métriques de la VM Linux WSL2 et non celles de l’hôte Windows. Sur une VM Linux (ex. Azure), `cadvisor` couvre déjà les ressources des conteneurs.

## 3. Métriques exposées par le backend (`GET /metrics`)

Labels utilisés : uniquement `method`, `endpoint` (modèle de route FastAPI, ou `unmatched` pour les 404) et `status_code`. Aucun identifiant utilisateur, prompt, paramètre dynamique ni donnée personnelle n’est collecté.

| Métrique | Type | Description |
| --- | --- | --- |
| `emsi_http_requests_total` | Counter | Nombre total de requêtes HTTP (`method`, `endpoint`, `status_code`) |
| `emsi_http_request_errors_total` | Counter | Nombre de réponses en erreur, statut `>= 400` (`method`, `endpoint`, `status_code`) |
| `emsi_http_request_duration_seconds` | Histogram | Durée de traitement des requêtes en secondes (`method`, `endpoint`) |
| `emsi_http_requests_in_progress` | Gauge | Requêtes HTTP actuellement en cours (`method`) |
| `emsi_backend_up` | Gauge | État du processus backend (`1` = actif) |
| `emsi_database_up` | Gauge | Dernier état PostgreSQL vérifié par `/health` (`1` = OK, `0` = KO) |
| `process_*` / `python_*` | Standard | Ressources du processus Python (mémoire RSS, CPU, GC) |

L’endpoint `/metrics` est exclu du comptage HTTP afin d’éviter le bruit d’auto-scraping.

### Sécurité de `/metrics`

- Si `METRICS_TOKEN` est défini dans `.env`, `GET /metrics` exige l’en-tête `Authorization: Bearer <METRICS_TOKEN>` (comparaison à temps constant). Prometheus injecte automatiquement ce jeton au démarrage via un fichier temporaire (`/tmp/metrics_token`, droits `600`) — aucun secret n’est versionné dans Git.
- Si `METRICS_TOKEN` est vide :
  - En `ENV=prod` (valeur par défaut du backend), `GET /metrics` répond `403 Forbidden` (fail-closed).
  - En `ENV=dev`, l’accès reste autorisé pour simplifier les tests locaux.
- `METRICS_ENABLED=false` désactive complètement la route (`404 Not Found`).

## 4. Dashboards Grafana provisionnés

Les 4 dashboards sont chargés automatiquement dans le dossier **Assistant IA EMSI** :

1. **EMSI - API Monitoring** (`api-monitoring.json`) : requêtes totales, RPS, taux d’erreurs %, temps de réponse moyen et P95, répartition des statuts HTTP, trafic par méthode et par endpoint.
2. **EMSI - Backend Monitoring** (`backend-monitoring.json`) : disponibilité FastAPI (`up{job="backend"}` et `emsi_backend_up`), état PostgreSQL vu par `/health` (`emsi_database_up`), requêtes en cours, erreurs 4xx/5xx, P95 par endpoint, mémoire RSS et CPU du processus.
3. **EMSI - Infrastructure Monitoring** (`infrastructure-monitoring.json`) : statut `up` des cibles Prometheus, nombre de conteneurs supervisés, utilisation CPU, RAM et trafic réseau Rx/Tx par conteneur (cAdvisor).
4. **EMSI - PostgreSQL Monitoring** (`postgresql-monitoring.json`) : disponibilité `pg_up`, connexions totales, actives et max, connexions par état, commits/rollbacks par seconde, cache hit ratio %, opérations sur les lignes et taille des bases.

## 5. Guide d’utilisation (Windows PowerShell)

### 5.1 Préparer le fichier `.env`

Depuis la racine du dépôt `university-assistant` :

```powershell
# Copier le modèle si .env n'existe pas encore
Copy-Item .env.docker.example .env

# Générer des secrets aléatoires à reporter dans .env
python -c "from secrets import token_urlsafe; print('JWT_SECRET=' + token_urlsafe(32)); print('METRICS_TOKEN=' + token_urlsafe(32)); print('GRAFANA_ADMIN_PASSWORD=' + token_urlsafe(24))"
```

Éditer `.env` et renseigner `JWT_SECRET`, `METRICS_TOKEN`, `GRAFANA_ADMIN_USER` (par défaut `admin`) et `GRAFANA_ADMIN_PASSWORD`.

### 5.2 Valider et démarrer les services

```powershell
# Valider la configuration Docker Compose
docker compose config --quiet

# Construire et démarrer toute la stack (application + monitoring)
docker compose up --build -d

# Vérifier l'état et les healthchecks des conteneurs
docker compose ps
```

### 5.3 Accéder aux interfaces

- **Frontend** : `http://localhost:3000`
- **API Backend (`/health`)** : `http://localhost:8000/health`
- **Prometheus** : `http://127.0.0.1:9090` (vérifier les cibles dans **Status → Targets**)
- **Grafana** : `http://127.0.0.1:3001` (identifiants `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`, dashboards dans **Dashboards → Assistant IA EMSI**)

### 5.4 Vérifier les endpoints et les métriques

```powershell
# Vérifier le healthcheck du backend
Invoke-RestMethod http://localhost:8000/health

# Vérifier /metrics (remplacer VOTRE_METRICS_TOKEN par la valeur définie dans .env)
Invoke-RestMethod http://localhost:8000/metrics -Headers @{ Authorization = "Bearer VOTRE_METRICS_TOKEN" } | Select-String "emsi_"

# Vérifier que Prometheus est sain et voir l'état de ses cibles
Invoke-RestMethod http://127.0.0.1:9090/-/healthy
(Invoke-RestMethod http://127.0.0.1:9090/api/v1/targets).data.activeTargets |
    Select-Object @{Name="Job";Expression={$_.labels.job}}, scrapeUrl, health

# Vérifier la santé de Grafana
Invoke-RestMethod http://127.0.0.1:3001/api/health
```

### 5.5 Importer ou modifier les dashboards

- **Modifier un dashboard existant** : éditer son fichier JSON dans `monitoring/grafana/dashboards/`, puis attendre jusqu’à 30 s (rechargement automatique via `updateIntervalSeconds: 30`) ou redémarrer Grafana :
  ```powershell
  docker compose restart grafana
  ```
- **Modifier dans l’interface puis versionner** : après édition dans Grafana, ouvrir **Share → Export → Save to file** et remplacer le fichier JSON correspondant dans `monitoring/grafana/dashboards/`.
- **Importer un nouveau dashboard** : copier le fichier `.json` dans `monitoring/grafana/dashboards/` (en utilisant le datasource UID `prometheus`) ou passer par **Dashboards → New → Import** dans l’interface Grafana.

### 5.6 Consulter les logs de monitoring

```powershell
docker compose logs -f prometheus grafana postgres-exporter cadvisor
```

### 5.7 Arrêter les services

```powershell
# Arrêter les conteneurs en conservant les volumes (base, uploads, métriques, Grafana)
docker compose down

# Arrêter et supprimer aussi les volumes persistants (ATTENTION : efface les données !)
docker compose down -v
```
