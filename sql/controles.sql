-- Chiffre d'affaires par ville (attendu : Brazzaville 86 500, Pointe-Noire 64 500, Dolisie 59 700)
SELECT ville, SUM(montant) AS chiffre_affaires
FROM ventes_propres
GROUP BY ville
ORDER BY chiffre_affaires DESC;

-- Répartition des rejets par raison
SELECT raison, COUNT(*) AS nb
FROM rejets
GROUP BY raison
ORDER BY nb DESC;
