"""Pipeline de nettoyage des ventes : extraire -> nettoyer -> valider -> charger."""

import logging
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.types import Date, Numeric, String

# --- Configuration ----------------------------------------------------------
RACINE = Path(__file__).resolve().parent.parent
FICHIER_SOURCE = RACINE / "data" / "raw" / "ventes_brutes.csv"
DOSSIER_REJETS = RACINE / "data" / "rejected"

VILLES_OFFICIELLES = ["Brazzaville", "Pointe-Noire", "Dolisie"]
CORRESPONDANCE_VILLES = {
    "brazzaville": "Brazzaville", "brazza": "Brazzaville", "bz": "Brazzaville",
    "pointe-noire": "Pointe-Noire", "pointe noire": "Pointe-Noire", "pn": "Pointe-Noire",
    "dolisie": "Dolisie",
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("pipeline_ventes")


# --- 1. Extraire ------------------------------------------------------------
def extraire(chemin: Path) -> pd.DataFrame:
    """Lit le fichier brut en texte, sans rien interpréter."""
    df = pd.read_csv(chemin, dtype=str)
    log.info("Extraction : %d lignes lues depuis %s", len(df), chemin.name)
    return df


# --- 2. Nettoyer ------------------------------------------------------------
def nettoyer(df_brut: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Supprime les doublons et normalise texte, montants et dates."""
    nb_doublons = int(df_brut.duplicated().sum())
    df = df_brut.drop_duplicates().copy()
    log.info("Nettoyage : %d doublons supprimés", nb_doublons)

    df["produit"] = df["produit"].str.strip().str.lower()
    df["vendeur"] = df["vendeur"].str.strip()

    ville_brute = df["ville"].str.strip().str.lower()
    df["ville"] = ville_brute.map(CORRESPONDANCE_VILLES)
    inconnues = ville_brute[df["ville"].isna() & ville_brute.fillna("").ne("")]
    if not inconnues.empty:
        log.warning("Villes inconnues à ajouter au référentiel : %s", sorted(inconnues.unique()))

    montant_texte = (df["montant"].str.upper()
                     .str.replace("FCFA", "", regex=False)
                     .str.replace(" ", "", regex=False)
                     .str.strip())
    df["montant"] = pd.to_numeric(montant_texte, errors="coerce")

    # Chaque format est essayé explicitement : jamais de devinette sur jour/mois.
    date_iso = pd.to_datetime(df["date_vente"], format="%Y-%m-%d", errors="coerce")
    date_fr = pd.to_datetime(df["date_vente"], format="%d/%m/%Y", errors="coerce")
    df["date_vente"] = date_iso.fillna(date_fr)

    return df, nb_doublons


# --- 3. Valider -------------------------------------------------------------
def valider(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sépare les lignes propres des rejets, chaque rejet avec sa raison."""
    aujourd_hui = pd.Timestamp.today().normalize()
    regles = {
        "montant manquant ou illisible": df["montant"].isna(),
        "montant négatif ou nul": df["montant"] <= 0,
        "ville manquante ou inconnue": df["ville"].isna(),
        "date illisible": df["date_vente"].isna(),
        "date dans le futur": df["date_vente"] > aujourd_hui,
    }
    df = df.copy()
    df["raison"] = None
    for raison, masque in regles.items():
        df.loc[masque & df["raison"].isna(), "raison"] = raison

    rejets = df[df["raison"].notna()].copy()
    propres = df[df["raison"].isna()].drop(columns="raison").copy()

    for raison, nb in rejets["raison"].value_counts().items():
        log.warning("Rejet : %d ligne(s) -> %s", nb, raison)
    return propres, rejets


def controler(nb_brut: int, nb_doublons: int, propres: pd.DataFrame, rejets: pd.DataFrame) -> None:
    """Prouve qu'aucune ligne n'a disparu et que les données propres respectent les règles."""
    assert nb_brut == nb_doublons + len(rejets) + len(propres), "Des lignes ont disparu !"
    assert propres["numero_facture"].is_unique, "Numéro de facture en double"
    assert propres["ville"].isin(VILLES_OFFICIELLES).all(), "Ville hors référentiel"
    assert (propres["montant"] > 0).all(), "Montant non positif"
    log.info("Contrôles OK : %d = %d doublons + %d rejets + %d propres",
             nb_brut, nb_doublons, len(rejets), len(propres))


# --- 4. Charger -------------------------------------------------------------
def creer_connexion():
    """Construit la connexion à partir du fichier .env : aucun secret dans le code."""
    load_dotenv(RACINE / ".env")
    url = (f"postgresql://{os.environ['DB_USER']}:{os.environ['DB_PASSWORD']}"
           f"@{os.environ['DB_HOST']}:{os.environ['DB_PORT']}/{os.environ['DB_NAME']}")
    return create_engine(url)


def charger(propres: pd.DataFrame, rejets: pd.DataFrame, engine) -> None:
    """Charge dans PostgreSQL avec des types exacts ; idempotent grâce à 'replace'."""
    types_sql = {"numero_facture": String(20), "date_vente": Date(), "montant": Numeric(12, 2)}
    propres.to_sql("ventes_propres", engine, if_exists="replace", index=False, dtype=types_sql)
    rejets.to_sql("rejets", engine, if_exists="replace", index=False, dtype=types_sql)
    rejets.to_csv(DOSSIER_REJETS / "rejets.csv", index=False)
    log.info("Chargement : %d lignes dans ventes_propres, %d dans rejets", len(propres), len(rejets))


# --- Orchestration ----------------------------------------------------------
def main() -> None:
    log.info("Début du pipeline")
    df_brut = extraire(FICHIER_SOURCE)
    df, nb_doublons = nettoyer(df_brut)
    propres, rejets = valider(df)
    controler(len(df_brut), nb_doublons, propres, rejets)
    charger(propres, rejets, creer_connexion())
    log.info("Fin du pipeline : chiffre d'affaires propre = %s FCFA",
             f"{propres['montant'].sum():,.0f}".replace(",", " "))


if __name__ == "__main__":
    main()
