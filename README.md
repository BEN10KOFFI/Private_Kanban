# Kanban Studio

Un MVP léger de gestion de projet qui associe un tableau Kanban en glisser-déposer à un assistant IA. L'utilisateur peut organiser son travail sur un tableau persistant et demander à l'assistant de répondre à des questions ou de modifier le tableau directement.

## 🚀 Fonctionnalités

- Interface avec un écran de connexion.
- Tableau Kanban avec colonnes et cartes modifiables.
- Déplacement des cartes par glisser-déposer.
- Persistance des données du tableau avec SQLite.
- Chat IA capable de répondre aux questions sur le tableau et de créer, modifier, déplacer ou supprimer des cartes.
- Configuration locale basée sur Docker.

## 🛠️ Technologies utilisées

- **Frontend :** Next.js, React, TypeScript
- **Backend :** Python, FastAPI
- **Base de données :** SQLite
- **Intelligence Artificielle :** API Groq utilisant `openai/gpt-oss-120b`
- **Tests :** Vitest, Playwright, pytest

## 💻 Lancement en local

### Prérequis

- Docker et Docker Compose
- Une clé API Groq pour utiliser l'assistant IA

Créez un fichier `.env` à la racine du projet :

```env
GROQ_API_KEY=votre_cle_api_groq
```

Lancez l'application sur Windows (PowerShell) :

```powershell
.\scripts\start.ps1
```

Sur macOS ou Linux :

```bash
./scripts/start.sh
```

Ouvrez [http://localhost:8001](http://localhost:8001) et connectez-vous avec les identifiants du MVP :

- **Identifiant :** `user`
- **Mot de passe :** `password`

Pour arrêter l'application, utilisez `.\scripts\stop.ps1` sur Windows ou `./scripts/stop.sh` sur macOS/Linux.

Les données du tableau sont stockées dans un volume Docker et persistent même lorsque le conteneur est reconstruit.

## 📄 Documentation du projet

- [Plan d'implémentation](docs/PLAN.md)
- [Conception et cycle de vie de la base de données](docs/DATABASE.md)

  <img width="2235" height="1587" alt="image" src="https://github.com/user-attachments/assets/f3dc2804-ae74-4237-85dd-6cf98c88631f" />


