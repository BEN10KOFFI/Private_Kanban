# Kanban Studio

Application de gestion de projet avec tableau Kanban et assistant IA. Les cartes peuvent être créées, modifiées et déplacées ; le tableau est sauvegardé dans SQLite.

**Technologies :** Next.js, TypeScript, FastAPI, SQLite, Groq.

## Lancer l’application

Prérequis : Docker et une clé API Groq. Ajoutez `GROQ_API_KEY` dans un fichier `.env` à la racine du projet, puis lancez :

```powershell
.\scripts\start.ps1
