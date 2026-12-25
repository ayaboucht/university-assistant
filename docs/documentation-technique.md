# Documentation Technique — Assistant IA EMSI

Ce document présente l’architecture technique du projet, les interactions entre les modules, le stack technologique, la référence complète de l’API FastAPI et le workflow détaillé du moteur RAG.

---

## 1. Architecture globale et liaison entre les modules

L’application suit une architecture **3-tiers découplée** avec un **Backend-for-Frontend (BFF)** Next.js qui relaie les requêtes vers FastAPI :

![Architecture globale](architecture.png)

### Comment les couches communiquent
1. **Navigateur ↔ Next.js (`frontend/src/`)** :
   - Les composants React (`useBackendChat`, `DocumentsPanel`, formulaires auth) appellent uniquement les routes internes Next.js (`/api/...`).
   - Next.js stocke le jeton JWT côté serveur dans un cookie `HttpOnly` (`session.ts` via `startSession()`) — le JWT n’est jamais exposé au JavaScript client.
2. **Next.js ↔ FastAPI (`frontend/src/lib/api.ts`)** :
   - Les routes proxy Next.js (`forwardBackend()` / `fetchBackend()`, timeout `120 s`) lisent le cookie de session et ajoutent l’en-tête `Authorization: Bearer <JWT>` vers `API_URL` (`http://backend:8000` dans Docker, `http://127.0.0.1:8000` en local).
3. **FastAPI ↔ PostgreSQL (`backend/app/db.py`, `backend/app/models/`)** :
   - SQLAlchemy 2 + `psycopg 3` gère les tables relationnelles (`users`, `documents`, `conversations`, `messages`, `registration_invitations`, `password_reset_tokens`, etc.).
   - Alembic gère les migrations de schéma (`alembic upgrade head` exécuté automatiquement au démarrage du conteneur `backend`).
4. **FastAPI ↔ Moteur RAG (`backend/app/rag_bridge.py`)** :
   - `EmsiRagGateway` sert d’adaptateur entre FastAPI et deux modules indépendants :
     - `backend/eduai_pipeline/` : extraction et découpage hiérarchique (porté depuis *EduAI Nexus*).
     - `rag/emsi_rag/` : embeddings, stockage vectoriel `PgVectorStore` (`rag_chunks`), recherche hybride et génération LLM.

---

## 2. Stack technologique et rôle de chaque outil

| Couche | Technologie | Rôle précis |
| --- | --- | --- |
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript | Rendu des pages, routage, proxy BFF (`/api/...`) et gestion du cookie `HttpOnly` |
| **UI & Icônes** | Tailwind CSS v4, `lucide-react` | Mise en page responsive et icônes |
| **API Backend** | FastAPI, Uvicorn, Pydantic v2, `pydantic-settings` | Routes REST, validation des schémas JSON, gestion des erreurs (`ApiError`) et configuration `.env` |
| **ORM & Migrations** | SQLAlchemy 2, `psycopg[binary]` 3, Alembic | Requêtes typées, pool de connexions et versioning du schéma PostgreSQL |
| **Sécurité & Auth** | `argon2-cffi`, `PyJWT`, `msal`, `smtplib` | Hachage Argon2id des mots de passe, signature/vérification JWT, SSO Microsoft optionnel, envoi SMTP |
| **Base de données & Vecteurs** | PostgreSQL 16 + `pgvector` (HNSW cosinus) | Persistance relationnelle + stockage et recherche des vecteurs 384 dimensions (`rag_chunks`) |
| **Extraction & Chunking** | `PyMuPDF` (`fitz`), `ftfy`, `eduai_pipeline`, `pypdf`, `pdfplumber`, `python-docx` | Extraction texte PDF/TXT, nettoyage typographique, découpage hiérarchique par chapitres/sections |
| **Embeddings** | `sentence-transformers` (`intfloat/multilingual-e5-small`) + PyTorch CPU | Vectorisation sémantique multilingue (dimension 384) ; `HashingEmbedder` en mode test hors-ligne |
| **LLM** | Google Gemini (`OpenAICompatibleLLM`) | Génération de réponses sourcées en français ; `ExtractiveLLM` en repli sans clé API |
| **Qualité & Tests** | `pytest`, `pytest-cov`, `ruff`, `black`, ESLint, `tsc`, SonarQube | Tests unitaires/intégration (120+ tests), couverture, lint, formatage et audit qualité |
| **Conteneurisation & CI/CD** | Docker, Docker Compose, GitHub Actions | Orchestration multi-conteneurs (`postgres`, `backend`, `frontend`) et pipeline CI/CD vers Azure VM |

---

## 3. Organisation des modules

### Backend (`backend/app/`)
- `main.py` : fabrique `create_app()`, configure les gestionnaires d’erreurs globaux, enregistre tous les routeurs et expose `GET /health`.
- `config.py` : classe `Settings` (`BaseSettings`) chargeant `.env` / variables d’environnement (`DATABASE_URL`, `JWT_SECRET`, `RAG_*`, `LLM_*`, `SMTP_*`).
- `dependencies.py` : dépendances FastAPI `get_settings`, `get_current_user` (décodage JWT + vérification compte actif en base), `require_admin`.
- `auth.py`, `local_accounts.py`, `security.py`, `passwords.py` : connexion locale, vérification Argon2id, limitation anti-bruteforce, génération JWT, changement de mot de passe.
- `registration.py`, `registration_mail.py`, `academic_email.py`, `admin_accounts.py`, `password_recovery.py` : demandes d’accès, invitations admin, promotion de rôles, gestion des comptes, réinitialisation de mot de passe, envoi d’e-mails SMTP.
- `documents.py`, `uploads.py` : upload sécurisé PDF/TXT (déduplication SHA-256), listing paginé, désactivation, suppression et synchronisation des chunks RAG.
- `conversations.py` : CRUD des conversations privées (`owned_conversation`), chargement de l’historique (10 derniers messages), appel RAG et persistance des échanges.
- `rag_bridge.py` : passerelle `EmsiRagGateway` / `RagGateway` reliant FastAPI à `eduai_pipeline` et `emsi_rag`.

---

## 4. Référence de l’API FastAPI

Toutes les erreurs retournent un format JSON homogène : `{"detail": "...", "code": "..."}`.

### 4.1 Santé du service
| Méthode & Route | Fonction | Rôle & Paramètres | Réponse |
| --- | --- | --- | --- |
| `GET /health` | `health()` (`main.py`) | Public. Exécute `SELECT 1` sur PostgreSQL | `200 {"status": "ok"}` ou `503 DATABASE_UNAVAILABLE` |

### 4.2 Authentification & Mots de passe (`/auth`)
| Méthode & Route | Fonction | Rôle & Paramètres | Réponse |
| --- | --- | --- | --- |
| `POST /auth/login` | `login()` (`auth.py`) | Public. Body : `email`, `password` | `200 TokenResponse` (`access_token`, `user`) ou `401` |
| `GET /auth/me` | `me()` (`auth.py`) | Authentifié (`get_current_user`). Retourne le profil courant | `200 UserResponse` |
| `POST /auth/change-password` | `change_temporary_password()` (`auth.py`) | Authentifié. Body : `new_password` (remplacement du mot de passe provisoire) | `200 TokenResponse` |
| `POST /auth/password/change` | `change_password()` (`auth.py`) | Authentifié. Body : `current_password`, `new_password` | `204 No Content` |
| `POST /auth/password/forgot` | `forgot_password()` (`password_recovery.py`) | Public. Body : `email`. Envoie un lien temporaire par SMTP | `202 Accepted` |
| `POST /auth/password/reset` | `reset_password()` (`password_recovery.py`) | Public. Body : `token`, `new_password` | `204 No Content` |
| `POST /auth/access-requests` | `request_access()` (`registration.py`) | Public. Body : `email`, `first_name`, `name` | `202 Accepted` |
| `GET /auth/microsoft/login` | `microsoft_login()` (`microsoft.py`) | Public. Query : `code_challenge` (PKCE). Redirige vers Microsoft Entra | `303 See Other` |
| `GET /auth/microsoft/callback` | `microsoft_callback()` (`microsoft.py`) | Callback OAuth2 Microsoft | `303 See Other` |
| `POST /auth/token` | `exchange_microsoft_code()` (`microsoft.py`) | Échange le code PKCE contre un JWT applicatif | `200 TokenResponse` |

### 4.3 Administration des utilisateurs (`/admin/users`) — `require_admin`
| Méthode & Route | Fonction | Rôle & Paramètres | Réponse |
| --- | --- | --- | --- |
| `GET /admin/users` | `list_accounts()` (`admin_accounts.py`) | Liste les comptes académiques (filtres/statuts) | `200 list[AdminAccountResponse]` |
| `PATCH /admin/users/{user_id}` | `update_account()` (`admin_accounts.py`) | Path : `user_id` (`UUID`). Body : `role`, `is_active` | `200 AdminAccountResponse` |
| `DELETE /admin/users/{user_id}` | `delete_account()` (`admin_accounts.py`) | Path : `user_id` (`UUID`). Supprime le compte | `204 No Content` |
| `POST /admin/users/invitations` | `invite_user()` (`registration.py`) | Alias `POST /admin/users`. Body : `email`, `role`, `first_name`, `name` | `201 InvitationResponse` |
| `POST /admin/users/invitations/resend` | `resend_invitation()` (`registration.py`) | Renvoie les identifiants provisoires avant 1re connexion | `200` |
| `GET /admin/users/invitations/accepted` | `list_accepted_invitations()` (`registration.py`) | Historique des invitations acceptées | `200` |
| `POST /admin/users/promotions` | `promote_user()` (`registration.py`) | Attribue le rôle `admin` à un compte existant | `200` |

### 4.4 Gestion documentaire (`/documents`) — `require_admin`
| Méthode & Route | Fonction | Rôle & Paramètres | Réponse |
| --- | --- | --- | --- |
| `GET /documents` | `list_documents()` (`documents.py`) | Liste complète des documents triés par date | `200 list[DocumentResponse]` |
| `GET /documents/page` | `list_document_page()` (`documents.py`) | Query : `page`, `page_size`, filtres (`status`, `is_active`, `q`) | `200 DocumentPage` |
| `POST /documents` | `upload_document()` (`documents.py`) | Form-data : `file` (PDF/TXT) + métadonnées (`category`, `academic_year`, `program`, `semester`, `valid_until`, `version`). Stocke le fichier et déclenche l’indexation RAG | `201 DocumentResponse` (`status`: `indexed`/`failed`/`uploaded`) |
| `PATCH /documents/{document_id}` | `deactivate_document()` (`documents.py`) | Body : `{"is_active": false}`. Désactive le document et supprime ses vecteurs dans `rag_chunks` | `200 DocumentResponse` |
| `DELETE /documents/{document_id}` | `delete_document()` (`documents.py`) | Supprime le document, son fichier disque et ses vecteurs `rag_chunks` | `204 No Content` |

### 4.5 Conversations et Chat RAG (`/conversations`) — `get_current_user`
| Méthode & Route | Fonction | Rôle & Paramètres | Réponse |
| --- | --- | --- | --- |
| `GET /conversations` | `list_conversations()` (`conversations.py`) | Liste les conversations de l’utilisateur connecté (`updated_at DESC`) | `200 list[ConversationSummary]` |
| `POST /conversations` | `create_conversation()` (`conversations.py`) | Body : `{"title": "..."}` | `201 ConversationSummary` |
| `GET /conversations/{conversation_id}` | `get_conversation()` (`conversations.py`) | Charge la conversation (si propriétaire) et ses messages chronologiques | `200 ConversationDetail` |
| `PATCH /conversations/{conversation_id}` | `rename_conversation()` (`conversations.py`) | Body : `{"title": "..."}` (1 à 120 car.) | `200 ConversationSummary` |
| `DELETE /conversations/{conversation_id}` | `delete_conversation()` (`conversations.py`) | Supprime la conversation et ses messages | `204 No Content` |
| `POST /conversations/{conversation_id}/messages` | `create_message()` (`conversations.py`) | Body : `{"content": "..."}` (1 à 4000 car.). Charge les 10 derniers messages, appelle le RAG et persiste question + réponse sourcée | `201 MessageExchangeResponse` (`user_message`, `assistant_message`) ou `503 RAG_UNAVAILABLE` |

---

## 5. Workflow détaillé de la partie RAG

Le moteur RAG est orchestré par `EmsiRagGateway` ([`backend/app/rag_bridge.py`](../backend/app/rag_bridge.py)) sans modifier le package autonome `rag/`.

### 5.1 Phase 1 — Ingestion et Indexation (`POST /documents`)

![Ingestion et Indexation](Architecture_RAG.png)

Points clés :
- Le fichier est stocké sur disque sous `<sha256>.<ext>` (`backend/uploads/`), mais `EmsiRagGateway.ingest_file()` utilise un répertoire temporaire avec le **nom d’origine** (`document.filename`) pour que les sources affichées aux étudiants soient lisibles (ex. `Plaquette-IA2-EMSI-2026-2027.pdf`).
- Chaque chunk produit par `HierarchicalChunker` est préfixé par son fil d’Ariane (`[Chapitre > Section > Sous-section]`) et conserve `page_start`.
- Si le document est déjà indexé auparavant sous ce nom, `delete_document(clean_name)` supprime les anciens vecteurs avant réinsertion.

### 5.2 Phase 2 — Recherche hybride, Contexte et Génération (`POST /conversations/{id}/messages`)

![Recherche hybride, Contexte et Génération](Architecture_RAG_2.png)

### 5.3 Variables de configuration RAG
Définies dans `Settings` (`backend/app/config.py`) et transmises par `docker-compose.yml` :
- `RAG_ENABLED` : active (`true` en Docker) ou désactive (`false` par défaut dans les tests unitaires isolés) le moteur RAG.
- `RAG_EMBEDDER` : `sentence_transformer` (production) ou `hashing` (tests légers hors-ligne).
- `RAG_EMBEDDING_MODEL` : `intfloat/multilingual-e5-small` (384 dimensions).
- `RAG_THRESHOLD` : `0.65` (seuil minimal de similarité cosinus).
- `RAG_TOP_K` : `10` (nombre de passages envoyés au LLM après reclassement).
- `LLM_BASE_URL` : `https://generativelanguage.googleapis.com/v1beta/openai`.
- `GEMINI_API_KEY` / `LLM_API_KEY` : clé API (si absente, repli automatique sur `ExtractiveLLM`).
- `LLM_MODEL` : `gemini-3.5-flash-lite`.

---

## 6. Scénarios de validation et qualité

- **Tests backend (`backend/tests/`)** : 120 tests (`pytest --cov=app`, ~95 % de couverture) couvrant l’authentification, les rôles, l’isolation des conversations, l’upload/désactivation, les pannes SMTP/RAG (`503`) et le suivi multi-tours (10 messages).
- **Tests corpus (`tests/unit/test_corpus_index.py`)** : vérifie la structure de `data/reference/corpus_index.csv` et la présence des fichiers sur disque.
- **Qualité** : `ruff check`, `black --check`, `eslint`, `tsc --noEmit` et analyse **SonarQube** (`sonar-project.properties`, maintenabilité **A**).
