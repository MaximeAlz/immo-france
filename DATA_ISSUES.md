# Data Issues & Points de vigilance

Problèmes de qualité identifiés lors de l'exploration (`notebooks/01_exploration.ipynb`).
Pour chaque point : **constat → exemple → traitement prévu dans dbt**.

---

## 1. DVF (valeursfoncieres-2024 : 3 505 340 lignes, 43 colonnes)

### 1.1 Pas d'identifiant de vente
- **Constat :** `Identifiant de document` est vide à 100 %. Une vente est éclatée sur plusieurs lignes (un local, une dépendance, une parcelle par ligne).
- **Exemple :** une vente à 58 000 € apparaît sur une ligne « Dépendance », surface 0, avec le prix complet.
- **Traitement :** reconstruire une clé de mutation (date + valeur + département + commune + n° disposition), puis agréger à 1 ligne par vente.

### 1.2 Valeur foncière répétée sur chaque ligne
- **Constat :** le prix affiché est celui de la vente entière, répété sur chaque ligne de la mutation.
- **Risque :** sommer les lignes = compter le prix plusieurs fois.
- **Traitement :** prendre la valeur une seule fois par mutation (`max` ou `any_value`) ; calculer le prix au m² sur la surface bâtie totale de la mutation.

### 1.3 Colonnes vides ou quasi vides
- **Constat :** 7 colonnes vides à 100 % (`Identifiant de document`, `Reference document`, `1 à 5 Articles CGI`, `Identifiant local`). Colonnes lots / Surface Carrez du 3e au 5e lot vides à 98–99,9 %.
- **Traitement :** suppression dès le staging ; on ne garde que les colonnes utiles à l'analyse.

### 1.4 Montants en texte au format français
- **Constat :** `Valeur fonciere` = `"25000,00"` (texte, virgule décimale).
- **Traitement :** `replace(',', '.')` puis cast en `numeric`.

### 1.5 Dates en texte
- **Constat :** `Date mutation` = `"19/01/2024"` (JJ/MM/AAAA).
- **Traitement :** `to_date(..., 'DD/MM/YYYY')`.

### 1.6 Code commune incomplet
- **Constat :** `Code commune` sans zéros à gauche (`"7"`, `"15"`) et séparé du département.
- **Règle de reconstruction du code INSEE (vérifiée) :**
  - département sur 2 caractères (métropole, 2A/2B) → `dep || lpad(commune, 3, '0')` — ex. `31` + `555` → `31555`
  - département sur 3 caractères (DOM) → `dep || lpad(commune, 2, '0')` — ex. `974` + `7` → `97407`
- **Test dbt :** `length(code_insee) = 5` sur toutes les lignes.

### 1.7 Paris : codes d'arrondissement
- **Constat :** pour le 75, les codes commune vont de `101` à `120` → DVF utilise les arrondissements (`75101`–`75120`), pas `75056` (Paris). Probablement idem pour Lyon et Marseille.
- **Traitement :** conserver le détail par arrondissement (voir DECISIONS.md) ; inclure les arrondissements dans le référentiel communes.

### 1.8 Type de local vide
- **Constat :** `Type local` vide → ventes de terrains sans bâti.
- **Traitement :** exclues ; l'analyse porte sur les prix au m² des maisons et appartements.

### 1.9 Dépendances et surfaces à 0
- **Constat :** les lignes « Dépendance » ont une surface bâtie de 0 mais portent le prix de la vente.
- **Traitement :** exclues du calcul de surface ; une mutation est classée selon son local principal (Appartement / Maison).

### 1.10 Ventes en VEFA (neuf)
- **Constat :** `Nature mutation` contient « Vente en l'état futur d'achèvement ».
- **Traitement :** isolées dans une catégorie à part ; les prix du neuf ne sont pas comparables avec l'ancien.

### 1.11 Prix aberrants
- **Constat :** valeurs très basses (ventes à 1 €, cessions symboliques) et très hautes (ventes en bloc d'immeubles).
- **Traitement :** filtrage par percentiles du prix au m² (ex. P1–P99 par département) ; seuils documentés dans DECISIONS.md.

### 1.12 Départements absents
- **Constat :** 57, 67, 68 (Alsace-Moselle) et 976 (Mayotte) absents. Le « 20 » est normal (Corse = 2A/2B). 96 départements présents.
- **Cause :** l'Alsace-Moselle relève du livre foncier, hors du périmètre DVF ; Mayotte n'est pas couverte.
- **Traitement :** aucun possible ; affichés « Données non disponibles » dans Power BI, jamais à 0 €.

---

## 2. INSEE Filosofi 2023 (1 123 173 lignes, 9 colonnes)

### 2.1 Format long
- **Constat :** une ligne par zone **et par indicateur** (27 indicateurs dans `FILOSOFI_MEASURE`).
- **Traitement :** pivot dans dbt → 1 ligne par commune, 1 colonne par indicateur retenu.

### 2.2 Plusieurs niveaux géographiques mélangés
- **Constat :** `GEO_OBJECT` contient COM, ARM, EPCI, DEP, REG, AAV2020, UU2020, etc.
- **Traitement :** garder `COM` + `ARM` (arrondissements, pour la jointure avec DVF à Paris/Lyon/Marseille).

### 2.3 Indicateurs retenus
- `MED_SL` : niveau de vie médian (à confirmer dans le fichier metadata)
- `PR_MD60` : taux de pauvreté à 60 % de la médiane (à confirmer)
- Les 25 autres indicateurs sont écartés.

### 2.4 Valeurs manquantes / secret statistique
- **Constat :** nombreux `OBS_VALUE` vides ; les petites communes sont masquées par le secret statistique.
- **Traitement :** à décider : laisser à null (et l'afficher), ou utiliser la valeur du département en repli. Choix documenté dans DECISIONS.md.

### 2.5 Décalage temporel
- **Constat :** revenus 2023 (dernier millésime publié) vs ventes 2024–2025.
- **Traitement :** utilisés comme approximation ; limite mentionnée dans le README.

### 2.6 Référentiel géographique différent
- **Constat :** données INSEE diffusées en géographie au 1er janvier 2025 ; DVF utilise les codes en vigueur à la date de la vente. Les fusions de communes peuvent casser la jointure.
- **Traitement :** mesurer le taux de codes DVF sans correspondance ; test dbt `relationships` en `warn`.

---

## 3. Référentiel communes (API Géo, 34 969 communes)

- **Constat :** ne contient pas les arrondissements municipaux par défaut.
- **Traitement :** ajouter un appel avec `type=arrondissement-municipal` lors de l'ingestion.