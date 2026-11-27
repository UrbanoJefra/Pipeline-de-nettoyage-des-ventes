# Pipeline de nettoyage des ventes

Transforme un export de ventes sale (doublons, formats mixtes, villes mal saisies) en une table PostgreSQL fiable, en traçant chaque ligne rejetée avec sa raison.

## Architecture

```
CSV brut ──> extraire ──> nettoyer ──> valider ──> charger ──> PostgreSQL
                                          │                    ├─ ventes_propres
                                          └──> rejets (raison) ┴─ rejets
```

| Étape | Rôle |
|---|---|
| extraire | Lit le fichier en texte, sans interprétation |
| nettoyer | Doublons, texte, villes (référentiel), montants, dates (formats explicites) |
| valider | Règles métier ; chaque rejet reçoit une raison |
| contrôler | Prouve `brut = doublons + rejets + propres` |
| charger | Types exacts (`NUMERIC(12,2)`, `DATE`), idempotent |

## Installation

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # puis renseigner les identifiants
```

Placer le fichier source dans `data/raw/ventes_brutes.csv`.

## Lancement

```bash
python -m src.pipeline   # exécute le pipeline
pytest                   # lance les tests
```

## Résultats sur le jeu d'exemple

- 23 lignes brutes : 3 doublons, 5 rejets, 15 lignes propres
- Chiffre d'affaires propre : 210 700 FCFA

| Facture | Raison du rejet |
|---|---|
| F017 | montant manquant ou illisible |
| F023 | ville manquante ou inconnue |
| F024 | montant négatif ou nul |
| F027 | date dans le futur |
| F028 | montant manquant ou illisible |

## Points d'attention

- Les dates arrivent en deux formats (`AAAA-MM-JJ` et `JJ/MM/AAAA`) ; chacun est lu explicitement, car une lecture « automatique » inverse jour et mois en silence.
- F024 (−12 000) est probablement un remboursement : son traitement est une décision comptable à valider avec le client.

## Stack

Python · Pandas · SQLAlchemy · PostgreSQL · Docker · pytest
