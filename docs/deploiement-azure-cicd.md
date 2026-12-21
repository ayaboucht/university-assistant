# Guide de Déploiement Azure & Pipeline CI/CD — Assistant IA EMSI

Ce document récapitule toutes les étapes suivies pour déployer l’application conteneurisée sur **Microsoft Azure (offre Étudiant)** et automatiser les tests et le déploiement via **GitHub Actions**.

---

## 1. Architecture déployée

L’application tourne sur une Machine Virtuelle Ubuntu via **Docker Compose** avec 3 services reliés sur un réseau interne Docker :

| Service | Image / Stack | Port hôte | Rôle |
| --- | --- | --- | --- |
| `postgres` | `pgvector/pgvector:pg16` | `5433:5432` | Base relationnelle + index vectoriel HNSW (`rag_chunks`) |
| `backend` | FastAPI + Uvicorn + `emsi_rag` + `eduai_pipeline` | `8000:8000` | API REST, authentification JWT, ingestion PDF et moteur RAG |
| `frontend` | Next.js 16 (Node 22 Alpine) | `3000:3000` | Interface utilisateur (Chat, Documents, Administration) |

Les données restent persistantes grâce à 3 volumes Docker :
- `postgres_data` : base PostgreSQL et vecteurs `pgvector`
- `backend_uploads` : fichiers PDF/TXT importés
- `hf_cache` : cache du modèle d’embeddings `intfloat/multilingual-e5-small`

---

## 2. Création de la VM sur Azure for Students

### 2.1 Vérifier les régions autorisées sur l’abonnement
L’abonnement *Azure for Students* restreint le déploiement à certaines régions. Pour obtenir la liste exacte depuis **Azure Cloud Shell** (`>_` en haut du portail Azure, mode Bash) :

```bash
az policy assignment list --query "[].parameters.listOfAllowedLocations.value" -o json
```

Régions autorisées constatées : `spaincentral`, `denmarkeast`, `germanywestcentral`, `switzerlandnorth`, `belgiumcentral`.  
Choix retenu : **`Spain Central`** (plus proche géographiquement).

### 2.2 Paramètres de la VM
Dans le service **Machines virtuelles** (et non *Free account virtual machine*) → **Créer → Machine virtuelle Azure** :
- **Groupe de ressources** : `rg-emsi-assistant`
- **Nom** : `vm-emsi-assistant`
- **Région** : `(Europe) Spain Central`
- **Image** : `Ubuntu Server 24.04 LTS - x64 Gen2`
- **Taille** : `Standard_B2s_v2` (2 vCPU, 8 Go RAM — ~0,0912 USD/h déduits des 100 $ de crédits)
- **Disque OS** : ≥ 30 Go SSD
- **Authentification** : Clé publique SSH, utilisateur `azureuser`, paire de clés téléchargée (`vm-emsi-assistant_key.pem`)

### 2.3 Ouverture des ports réseau (Pare-feu Azure)
Dans la fiche de la VM → **Mise en réseau → Paramètres réseau → Créer une règle de port entrant** :
- `22` (SSH — administration et GitHub Actions CD)
- `3000,8000` en TCP (Frontend Next.js et API FastAPI)

---

## 3. Connexion SSH et installation de Docker sur la VM

### 3.1 Se connecter en SSH depuis PowerShell (Windows)
```powershell
ssh -i "$env:USERPROFILE\Desktop\EMSI\5e Année\Dév App intelligentes\projet\vm-emsi-assistant_key.pem" -o ServerAliveInterval=15 -o ServerAliveCountMax=5 azureuser@68.221.161.208
```
*(Si une session SSH se fige sous Windows : taper `Entrée` puis `~.` pour la fermer.)*

### 3.2 Installer Docker et Docker Compose sur Ubuntu
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
```

---

## 4. Déploiement initial de l’application sur la VM

### 4.1 Cloner le dépôt et configurer `.env`
```bash
git clone -b feature/devops https://github.com/ayaboucht/university-assistant.git
cd university-assistant
cp .env.docker.example .env
```

Générer les clés aléatoires (`JWT_SECRET` et `ADMIN_SETUP_CODE`) :
```bash
python3 -c "from secrets import token_urlsafe; print('JWT_SECRET=' + token_urlsafe(32)); print('ADMIN_SETUP_CODE=' + token_urlsafe(32))"
```

Éditer `.env` (`nano .env`) et renseigner :
- `JWT_SECRET` et `ADMIN_SETUP_CODE`
- `FRONTEND_URL=http://68.221.161.208:3000`
- `GEMINI_API_KEY=...` et `RAG_THRESHOLD=0.65`
- *(Optionnel)* Paramètres SMTP Gmail (`smtp.gmail.com`, port `587`, `starttls`, mot de passe d’application à 16 caractères)

*(Astuce : il est aussi possible d’envoyer son `.env` local via `scp` :)*
```powershell
scp -i "chemin\vers\vm-emsi-assistant_key.pem" .env azureuser@68.221.161.208:~/university-assistant/.env
```

### 4.2 Construire et démarrer les conteneurs
```bash
docker compose up --build -d
docker compose ps
```

### 4.3 Créer le premier compte Administrateur
```bash
docker compose exec backend python -m app.manage_users --email votre.nom@emsi-edu.ma --role admin --first-name Prenom --name Nom
```

Vérification de l’application en ligne :
- Frontend : `http://68.221.161.208:3000`
- API Healthcheck : `http://68.221.161.208:8000/health`

### 4.4 Point technique résolu lors du déploiement HTTP
- Dans `frontend/src/lib/session.ts`, le cookie de session utilisait `secure: process.env.NODE_ENV === "production"`, ce qui empêchait la connexion sur `http://68.221.161.208:3000` (sans HTTPS).
- Corrigé en `secure: process.env.FRONTEND_URL?.startsWith("https://") ?? false`.

---

## 5. Pipeline CI/CD automatique (GitHub Actions)

Le workflow est défini dans [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

### 5.1 Secrets configurés dans GitHub
Dans **GitHub → Settings → Secrets and variables → Actions** :
- `AZURE_VM_HOST` : `68.221.161.208`
- `AZURE_VM_USER` : `azureuser`
- `AZURE_VM_SSH_KEY` : contenu complet du fichier `vm-emsi-assistant_key.pem`

*(Pour copier la clé `.pem` dans le presse-papier Windows :)*
```powershell
Get-Content "chemin\vers\vm-emsi-assistant_key.pem" -Raw | Set-Clipboard
```

### 5.2 Déroulement automatique à chaque push/merge sur `main`
1. **`backend-quality-and-tests`** : `ruff check`, `black --check`, `pytest --cov=app`, `pytest tests/unit/test_corpus_index.py`.
2. **`frontend-lint-and-build`** : `npm ci`, `npm run lint`, `npm run build`.
3. **`docker-compose-validate`** : `docker compose config`.
4. **`deploy`** (exécuté uniquement sur `main` si les 3 jobs CI réussissent) : se connecte en SSH à la VM via `appleboy/ssh-action@v1.2.0` et exécute :
   ```bash
   set -e
   cd ~/university-assistant
   git fetch origin
   git checkout -B main origin/main
   docker compose up --build -d
   docker image prune -f
   ```

---

## 6. Gestion des coûts et commandes utiles pour la soutenance

- **Économiser les crédits Azure** : cliquer sur **Arrêter** (*Stop*) sur la VM dans le portail Azure entre les séances de travail (la facturation horaire tombe à `0 $/h`, les données et conteneurs restent conservés).
- **Attention au redémarrage de la VM** : vérifier si l’IP publique a changé ; si oui, mettre à jour `AZURE_VM_HOST` dans GitHub Secrets et `FRONTEND_URL` dans `.env` sur la VM.
- **Commandes de vérification sur la VM** :
  ```bash
  # État des conteneurs et logs backend
  docker compose ps
  docker compose logs -f backend

  # Vérifier les documents et chunks indexés dans pgvector
  docker compose exec -T postgres psql -U emsi -d emsi_backend -c "SELECT document_name, count(*) AS nb_chunks FROM rag_chunks GROUP BY document_name;"
  ```
