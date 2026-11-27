import pandas as pd

from src.pipeline import nettoyer, valider


def test_dates_iso_et_francaises_bien_lues():
    df = pd.DataFrame({
        "numero_facture": ["A", "B"], "date_vente": ["2026-09-02", "03/09/2026"],
        "produit": ["riz", "riz"], "ville": ["bz", "PN"],
        "montant": ["1 000", "2000 FCFA"], "vendeur": ["x", "y"],
    })
    propre, _ = nettoyer(df)
    assert list(propre["date_vente"].dt.strftime("%Y-%m-%d")) == ["2026-09-02", "2026-09-03"]
    assert list(propre["montant"]) == [1000, 2000]
    assert list(propre["ville"]) == ["Brazzaville", "Pointe-Noire"]


def test_montant_negatif_rejete():
    df = pd.DataFrame({
        "numero_facture": ["A"], "date_vente": [pd.Timestamp("2026-09-02")],
        "produit": ["riz"], "ville": ["Brazzaville"], "montant": [-500.0], "vendeur": ["x"],
    })
    propres, rejets = valider(df)
    assert propres.empty
    assert rejets.iloc[0]["raison"] == "montant négatif ou nul"
