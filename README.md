# Assistant IA EMSI

L’Assistant IA EMSI aide les étudiants à poser des questions sur les études, la scolarité et les démarches administratives. Le projet vise à exploiter les documents officiels de l’école pour produire des réponses sourcées avec un moteur de recherche et de génération (RAG).

## État actuel

- **Comptes académiques** avec inscription par code e-mail ou sur invitation, connexion par mot de passe et rôles Étudiant et Administrateur.
- **Chat** avec suggestions, copie des messages et modification des questions de la session. Les réponses et les sources affichées sont simulées dans le frontend.
- **Historique** avec création, renommage et suppression des conversations. Les titres et la liste sont conservés dans PostgreSQL. Les échanges simulés restent en mémoire jusqu’au rechargement de la page ou à la déconnexion.
- **Administration** avec gestion des invitations et des rôles, import PDF/TXT, consultation du statut des documents et désactivation. Les fichiers importés restent au statut `uploaded` en attendant l’indexation.

Les prochaines étapes du projet couvrent l’indexation des documents, le raccordement du RAG au chat et la préparation du déploiement avec Docker Compose et n8n.

## Architecture

| Couche | Technologies | Rôle |
| --- | --- | --- |
| Interface | Next.js, React, TypeScript, Tailwind CSS | Inscription, chat, historique, profil et administration |
| API | FastAPI, Uvicorn, Pydantic v2 | Comptes, droits, conversations et documents |
| Persistance | PostgreSQL, SQLAlchemy 2, psycopg 3, Alembic | Données de l’application et migrations |
| Authentification | Argon2id, PyJWT, SMTP | Mots de passe hachés, sessions et vérification par e-mail |

Le navigateur communique avec Next.js. Next.js conserve le JWT dans un cookie `HttpOnly` et transmet le jeton à FastAPI. FastAPI contrôle le rôle et vérifie la propriété des conversations sur les routes concernées.

## Structure du dépôt

```text
university-assistant/
├── backend/
│   ├── app/                  # API FastAPI et modèles
│   ├── alembic/              # Migrations PostgreSQL
│   ├── tests/               # Tests de l’API
│   ├── .env.example
│   └── pyproject.toml
├── frontend/
│   ├── src/app/              # Pages Next.js et routes qui relaient l’API
│   ├── src/components/       # Interface du chat et de l’administration
│   ├── public/               # Images et ressources statiques
│   └── .env.example
├── data/                     # Corpus et inventaire documentaire
├── scripts/                  # Audit du corpus
├── src/                      # Composants et expérimentations RAG
├── notebooks/
├── tests/                    # Tests du code Python à la racine et jeu de questions
└── docs/
```

Le backend a son propre environnement virtuel et ses propres dépendances. Le `pyproject.toml` à la racine sert au code Python et aux expérimentations RAG.

## Démarrage local avec PowerShell

### Prérequis

- Git, Python 3.11 à 3.13 (Python 3.12 recommandé) et Node.js ≥ 20.9 avec npm.
- Un serveur PostgreSQL local avec une base vide, par exemple `emsi_backend`, et un utilisateur autorisé à y créer les tables.

Cloner le dépôt et ouvrir le dossier du projet dans PowerShell.

```powershell
git clone https://github.com/ayaboucht/university-assistant.git
Set-Location university-assistant
```

### Backend

Installer le backend depuis la racine du dépôt, dans un premier terminal PowerShell.

```powershell
Set-Location backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Renseigner `DATABASE_URL` et `JWT_SECRET` dans `backend/.env`. Exemple d’URL à adapter au compte PostgreSQL local.

```dotenv
DATABASE_URL=postgresql+psycopg://UTILISATEUR:MOT_DE_PASSE@127.0.0.1:5432/emsi_backend
```

Pour générer un secret JWT, lancer la commande suivante et enregistrer sa sortie dans `JWT_SECRET`. Le fichier `.env` reste privé. [Configuration backend](backend/.env.example)

```powershell
.\.venv\Scripts\python.exe -c "from secrets import token_urlsafe; print(token_urlsafe(32))"
```

Appliquer les migrations et démarrer l’API depuis `backend/`.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

La route `/health` renvoie `{"status":"ok"}` quand l’API et la base répondent. [État de l’API](http://127.0.0.1:8000/health) · [Documentation interactive](http://127.0.0.1:8000/docs)

### Frontend

Installer et lancer le frontend depuis la racine du dépôt, dans un deuxième terminal PowerShell.

```powershell
Set-Location frontend
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm.cmd ci
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Le frontend ouvre la page de connexion sur le port 3000. `API_URL` indique à Next.js où joindre FastAPI et `FRONTEND_URL` indique l’adresse du frontend. Les fichiers `backend/.env` et `frontend/.env.local` sont ignorés par Git. [Page de connexion](http://127.0.0.1:3000/login) · [Configuration frontend](frontend/.env.example)

## Inscription et connexion

### Inscription autonome des étudiants

1. Depuis la page de connexion, cliquer sur **Créer un compte**.
2. Saisir son adresse académique `@emsi-edu.ma` et cliquer sur **Envoyer un code par e-mail**.
3. Ouvrir le message dans sa boîte académique Outlook, puis revenir sur la page de l’assistant et coller le code dans **Code reçu**. Le code est valable 15 minutes et s’utilise une seule fois.
4. Choisir un mot de passe pour l’assistant, d’au moins 8 caractères, puis cliquer sur **Créer mon compte**. Le serveur attribue le rôle **Étudiant** par défaut.

Pour les connexions suivantes, utiliser son adresse académique et le mot de passe choisi pour l’assistant.

### Envoi du code par e-mail

L’inscription autonome utilise un expéditeur SMTP pour toute l’application. Renseigner les paramètres du relais dans `backend/.env` puis redémarrer FastAPI.

| Variable | Valeur attendue |
| --- | --- |
| `SMTP_HOST` et `SMTP_PORT` | Hôte et port du relais d’envoi |
| `SMTP_SECURITY` | `starttls` ou `ssl`, selon le relais |
| `SMTP_FROM` | Adresse expéditrice autorisée |
| `SMTP_USERNAME` et `SMTP_PASSWORD` | Identifiants si le relais les exige |
| `ALLOWED_DOMAINS` | Domaines académiques autorisés, `emsi-edu.ma` par défaut |

Outlook est la boîte de réception de l’étudiant. L’envoi depuis l’assistant reste indisponible tant que le relais SMTP est en attente de configuration. `SMTP_SECURITY=none` est réservé à un relais local sans authentification en `ENV=dev`.

### Invitation manuelle depuis Comptes

1. L’administrateur ouvre **Comptes → Inviter une personne**, saisit l’adresse académique et choisit **Étudiant** ou **Administrateur**.
2. Il clique sur **Générer le code**. L’application affiche le **Code à transmettre** et l’administrateur le partage avec la personne invitée.
3. La personne choisit **Créer un compte → J’ai déjà un code**, saisit l’adresse invitée, colle le code dans **Code reçu** et choisit son mot de passe.

Le code d’invitation est lié à l’adresse et au rôle choisis. Il s’utilise une seule fois, dans un délai de 7 jours. Le panneau **Ajouter un admin déjà inscrit** permet d’attribuer le rôle Administrateur à un compte actif existant.

### Premier administrateur

**Lors de la remise à l’EMSI**, configurer `ENV=prod`, le relais SMTP et `ADMIN_EMAILS` sur le serveur avant la première inscription. Renseigner l’adresse académique de la personne désignée, ou plusieurs adresses séparées par des virgules. Chaque adresse listée reçoit le rôle **Administrateur** après validation du code envoyé à sa propre boîte académique.

**Pour un essai local**, en `ENV=dev`, générer un code distinct du secret JWT avec la commande Python ci-dessus et le renseigner dans `ADMIN_SETUP_CODE`. Le premier administrateur local peut utiliser ce code une seule fois dans **Créer un compte → J’ai déjà un code**. Le backend ignore ce code de test en production.

Les routes Microsoft Entra existent en option. Leur utilisation nécessite une application Entra autorisée et les variables `MS_*`. Le formulaire de connexion actuel utilise l’adresse et le mot de passe de l’assistant. [Variables d’authentification](backend/.env.example)

## Utilisation et API

- **Assistant** permet de démarrer une conversation ou de l’ouvrir depuis l’historique. Le menu **⋯** permet de la renommer ou de la supprimer après confirmation.
- **Documents** permet à un administrateur d’importer un PDF ou un TXT et de consulter ses métadonnées. La désactivation conserve le fichier et le retire du corpus actif. Les doublons sont détectés par empreinte SHA-256. Les imports sont stockés dans `backend/uploads/` par défaut, via `UPLOAD_DIR`.
- **Comptes** donne aux administrateurs les commandes d’invitation et d’attribution du rôle Administrateur.
- **Profil** présente le compte et ses droits. **Paramètres** regroupe les préférences de lecture, dont la taille du texte, l’affichage progressif des réponses et l’ouverture des sources. Ces préférences sont stockées dans le navigateur.

| Routes principales | Opérations |
| --- | --- |
| `POST /auth/register/code`, `POST /auth/register` | Demande et validation du code d’inscription |
| `POST /auth/login`, `GET /auth/me` | Connexion et profil connecté |
| `GET /conversations`, `POST /conversations` | Liste privée et création |
| `GET`, `PATCH`, `DELETE /conversations/{id}` | Lecture, renommage et suppression par le propriétaire |
| `GET /documents`, `POST /documents`, `PATCH /documents/{id}` | Liste, import et désactivation par un admin |
| `POST /admin/users/invitations`, `POST /admin/users/promotions` | Invitation et promotion par un admin |

Les erreurs de l’API sont renvoyées sous la forme `{"detail":"…","code":"…"}`.

## Gestion et audit du corpus

Les documents collectés sont rangés dans `data/raw/original_files/` par thématique. Le script d’audit détecte les doublons, vérifie l’extractibilité du texte et signale les indices de données personnelles. En mode mise à jour, il enrichit l’inventaire en préservant les annotations manuelles et les documents en attente. [Inventaire du corpus](data/reference/corpus_index.csv)

Depuis la racine, utiliser un environnement Python dédié au corpus. Les paquets `pypdf` et `python-docx` permettent l’extraction du texte des PDF et DOCX pour l’audit.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pypdf python-docx

# Afficher le rapport seul
.\.venv\Scripts\python.exe scripts/audit_corpus.py --no-update-csv

# Mettre à jour l’inventaire CSV
.\.venv\Scripts\python.exe scripts/audit_corpus.py
```

## Tests et qualité du code

Depuis `backend/`.

```powershell
.\.venv\Scripts\ruff.exe format
.\.venv\Scripts\ruff.exe check
.\.venv\Scripts\python.exe -m pytest
```

Les tests de l’API utilisent une base SQLite en mémoire. Les tests d’inscription simulent l’envoi de mails.

Depuis `frontend/`.

```powershell
npm.cmd run lint
npm.cmd run build
```

Quand l’API change, régénérer les types TypeScript depuis `frontend/` avec FastAPI en cours d’exécution sur le port 8000.

```powershell
npm.cmd run api:types
```

## Convention Git

- `main` est la branche principale stable.
- Les changements sont réalisés dans une branche `feature/*`, puis proposés via une Pull Request relue par un membre de l’équipe.
- Les clés et mots de passe restent dans les fichiers d’environnement privés. Les fichiers d’exemple contiennent les noms des variables et des valeurs fictives.
