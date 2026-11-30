# Volet IA : qualité de la lecture des prix

Nombre d'annonces évaluées : 30

## 1. Comparaison des prétraitements OCR

| Prétraitement | Prix correctement lus | Taux de lecture | Temps moyen |
|---|---:|---:|---:|
| brut | 28/30 | 93.3% | 0.462 s |
| agrandi | 27/30 | 90.0% | 0.702 s |
| binarise **(RETENU)** | 28/30 | 93.3% | 0.348 s |
| agrandi_binarise | 28/30 | 93.3% | 0.497 s |
| recadre_bandeau | 1/30 | 3.3% | 0.372 s |

**Meilleur prétraitement sélectionné : binarise**

La méthode retenue est enregistrée dans le fichier de configuration de méthode utilisé par la Vigie.

## 2. Matrice de confusion : annonces suspectes

| Réalité / Prédiction | Prédit suspecte | Prédit conforme |
|---|---:|---:|
| Réellement suspecte | 6 | 0 |
| Réellement conforme | 2 | 22 |

- Vrais positifs (VP) : 6
- Faux positifs (FP) : 2
- Faux négatifs (FN) : 0
- Vrais négatifs (VN) : 22
- Annonces non évaluées : 0

## 3. Indicateurs de détection

- **Précision : 75.0%**
- **Rappel : 100.0%**

## 4. Méthodologie et limites

Les étiquettes non renseignées ont été générées automatiquement à partir de la comparaison entre le prix de référence et le prix saisi, ainsi que de la détection pHash des photos similaires.

Ces étiquettes sont provisoires et ne constituent pas une vérité terrain indépendante. Les indicateurs de précision et de rappel mesurent donc la cohérence avec ces règles automatiques.

Les prix de référence générés par OCR doivent également être considérés comme provisoires.