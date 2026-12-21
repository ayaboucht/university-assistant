# Assistant IA EMSI

L’Assistant IA EMSI aide les étudiants à poser des questions sur les études, la scolarité et les démarches administratives. Le projet vise à exploiter les documents officiels de l’école pour produire des réponses sourcées avec un moteur de recherche et de génération (RAG).

## État actuel

- **Comptes académiques** avec demande d’accès, validation par l’administration, identifiants provisoires par e-mail et profils Étudiant, Administrateur et Super administrateur.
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
| Authentification | Argon2id, PyJWT, SMTP | Mots de passe hachés, sessions et envoi des identifiants provisoires |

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

### Demande d’accès des étudiants

1. Depuis la page de connexion, cliquer sur **Demander un compte**.
2. Saisir son adresse académique `@emsi-edu.ma` et cliquer sur **Envoyer ma demande**.
3. La demande arrive dans la boîte Gmail de l’application. L’administrateur décide de l’accepter.
4. Après acceptation, l’étudiant reçoit son adresse de connexion et son mot de passe provisoire dans sa boîte académique Outlook. Il les utilise sur la page de connexion.
5. À sa première connexion, il doit choisir un nouveau mot de passe d’au moins 8 caractères avant d’accéder à l’assistant.

Pour les connexions suivantes, utiliser son adresse académique et le mot de passe choisi pour l’assistant.

### Changement et récupération du mot de passe

Depuis **Profil** ou **Paramètres → Sécurité**, choisir **Changer le mot de passe**. Saisir le mot de passe actuel, le nouveau mot de passe et sa confirmation. Le serveur révoque les anciennes sessions et ouvre une nouvelle session pour l’utilisateur connecté.

En cas d’oubli, cliquer sur **Mot de passe oublié ?** sur la page de connexion, puis saisir son adresse académique. Lorsqu’un compte local actif correspond à l’adresse, le Gmail de l’application transmet un lien de réinitialisation à usage unique valable 30 minutes. Si le message est absent d’Outlook, consulter la [quarantaine Microsoft](https://security.microsoft.com/quarantine). L’utilisateur ouvre le lien et choisit un nouveau mot de passe, puis se reconnecte. Le lien utilise `FRONTEND_URL` et la récupération s’effectue depuis la machine disposant de cet accès lorsque l’application est hébergée en local. Seule l’empreinte du secret de récupération est stockée en base.

### Configuration de la messagerie

Les demandes d’accès arrivent dans le Gmail dédié à l’application, qui envoie aussi les identifiants aux étudiants. Activer la validation en deux étapes et créer un mot de passe d’application Google. Renseigner les paramètres dans `backend/.env` puis redémarrer FastAPI.

| Variable | Valeur attendue |
| --- | --- |
| `SMTP_HOST` et `SMTP_PORT` | `smtp.gmail.com` et `587` |
| `SMTP_SECURITY` | `starttls` |
| `SMTP_FROM` et `SMTP_USERNAME` | Adresse Gmail dédiée à l’application |
| `SMTP_PASSWORD` | Mot de passe d’application Google |
| `ALLOWED_DOMAINS` | Domaines académiques autorisés, `emsi-edu.ma` par défaut |

Outlook est la boîte de réception de l’étudiant. L’envoi depuis l’assistant reste indisponible tant que le relais SMTP est en attente de configuration. `SMTP_SECURITY=none` est réservé à un relais local sans authentification en `ENV=dev`.

Si un message envoyé par Gmail est absent d’Outlook, vérifier [la quarantaine Microsoft](https://security.microsoft.com/quarantine) avec le compte académique du destinataire. L’étudiant peut demander la libération du courriel légitime si nécessaire. Le lien vers la quarantaine apparaît dans la confirmation de la demande d’accès ainsi que dans le courriel contenant les identifiants.

### Invitation par e-mail depuis Comptes

1. Pour les étudiants, l’administrateur consulte la demande reçue dans le Gmail de l’application. Un administrateur peut être invité directement par le Super administrateur à partir de son adresse académique.
2. L’administrateur ouvre **Comptes → Inviter une personne**. Le Super administrateur choisit le rôle Étudiant ou Administrateur. Les autres administrateurs invitent les étudiants.
3. Il saisit l’adresse académique puis clique sur **Envoyer les coordonnées**. Le compte reçoit le rôle sélectionné et un mot de passe provisoire généré aléatoirement dont seule l’empreinte est stockée en base.
4. La personne invitée reçoit ses identifiants et choisit son mot de passe définitif à la première connexion. Le lien de connexion est inclus lorsque `FRONTEND_URL` désigne une adresse HTTPS publique. Une panne d’envoi SMTP annule la création pour permettre de réessayer.

Le tableau **Tous les comptes académiques** se met à jour après l’envoi et présente aussi le Super administrateur initial. La recherche et les filtres par origine, rôle, statut et date facilitent la consultation des comptes. Le titre de la colonne de date permet de changer l’ordre de tri. **Actualiser** recharge le tableau.

**Renvoyer** permet de générer et transmettre un nouveau mot de passe provisoire à un compte invité qui ne s’est encore jamais connecté. Le mot de passe précédent devient invalide après l’envoi réussi. Le Super administrateur gère les rôles et les comptes des autres administrateurs. Les administrateurs ordinaires gèrent les comptes étudiants et les documents. Les actions de désactivation, réactivation et suppression restent réservées aux comptes que chaque administrateur peut gérer. La suppression efface les conversations et messages du compte. Les comptes qui ont importé des documents peuvent être désactivés afin de préserver la référence vers leur corpus. Le compte Super administrateur est protégé. Après le changement obligatoire du mot de passe, le mot de passe provisoire et les sessions provisoires deviennent invalides.

### Premier administrateur

La migration identifie le premier administrateur académique actif comme Super administrateur. Lors d’une installation neuve à l’EMSI, la personne chargée du déploiement initialise ce premier compte une seule fois, après les migrations. Dans `backend/`, exécuter la commande suivante avec l’adresse de la personne désignée et saisir son mot de passe dans le terminal.

```powershell
.\.venv\Scripts\python.exe -m app.manage_users --email responsable@emsi-edu.ma --role admin
```

Ce premier compte reçoit automatiquement le statut Super administrateur. Il peut ensuite inviter des administrateurs directement par e-mail, ainsi que gérer les rôles depuis le tableau. Le backend conserve les rôles de base `student` et `admin` et identifie le Super administrateur par le champ `is_super_admin`.

Les routes Microsoft Entra existent en option. Leur utilisation nécessite une application Entra autorisée et les variables `MS_*`. Le formulaire de connexion actuel utilise l’adresse et le mot de passe de l’assistant. [Variables d’authentification](backend/.env.example)

## Utilisation et API

- **Assistant** permet de démarrer une conversation ou de l’ouvrir depuis l’historique. Les questions sont affichées à droite et les réponses de l’assistant à gauche. Le menu **⋯** permet de la renommer ou de la supprimer après confirmation.
- **Documents** permet à un administrateur d’importer un PDF ou un TXT et de consulter ses métadonnées. La liste est paginée et filtrable par recherche, catégorie, format, statut d’indexation et état actif. La désactivation conserve le fichier et le retire du corpus actif. La suppression définitive retire le document, ses chunks associés en base et son fichier importé, après confirmation. Les doublons sont détectés par empreinte SHA-256. Les imports sont stockés dans `backend/uploads/` par défaut, via `UPLOAD_DIR`.
- **Comptes** donne aux administrateurs les commandes de création, de filtrage et de gestion des rôles, des accès et des comptes.
- **Profil** présente le compte et ses droits. **Paramètres** regroupe les préférences de lecture, dont la taille du texte, l’affichage progressif des réponses et l’ouverture des sources. Ces préférences sont stockées dans le navigateur.

| Routes principales | Opérations |
| --- | --- |
| `POST /auth/access-requests` | Transmission de la demande d’accès à la boîte Gmail de l’application |
| `POST /auth/login`, `GET /auth/me` | Connexion et profil connecté |
| `POST /auth/change-password` | Remplacement obligatoire du mot de passe provisoire |
| `POST /auth/password/change` | Changement du mot de passe après vérification du mot de passe actuel |
| `POST /auth/password/forgot`, `POST /auth/password/reset` | Envoi et validation d’un lien temporaire de récupération |
| `GET /conversations`, `POST /conversations` | Liste privée et création |
| `GET`, `PATCH`, `DELETE /conversations/{id}` | Lecture, renommage et suppression par le propriétaire |
| `GET /documents`, `POST /documents`, `PATCH /documents/{id}` | Liste, import et désactivation par un admin |
| `GET /documents/page` | Recherche, filtres et pagination documentaire par un admin |
| `DELETE /documents/{id}` | Suppression définitive du document et de ses chunks |
| `POST /admin/users/invitations`, `POST /admin/users/promotions` | Invitation et promotion par un admin |
| `POST /admin/users/invitations/resend` | Renvoi des identifiants provisoires avant la première connexion |
| `GET /admin/users/invitations/accepted` | Historique des comptes créés sur invitation |
| `GET /admin/users`, `POST /admin/users` | Liste académique et création par invitation |
| `PATCH /admin/users/{id}`, `DELETE /admin/users/{id}` | Modification du rôle, activation, désactivation et suppression d’un compte |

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

Les tests de l’API utilisent une base SQLite en mémoire. Les tests des demandes d’accès, de l’envoi des identifiants et de la première connexion simulent l’envoi de mails.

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
