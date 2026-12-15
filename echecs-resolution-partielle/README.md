# Analyse de parties Lichess à 10 pièces

Le flux actuel utilise des parties réelles exportées de Lichess. Pour chaque partie PGN, le programme rejoue les coups sans limite de longueur et conserve chaque position où l'échiquier contient exactement 10 pièces, avec le résultat final de la partie. Il sauvegarde les FEN et les métadonnées en CSV, sans analyse Stockfish.

Les anciennes expériences sur positions générées et le solveur borné sont conservés comme travaux historiques; leurs résultats sont archivés dans [`docs/RESULTATS_HISTORIQUES.md`](docs/RESULTATS_HISTORIQUES.md).

## Niveaux de « résolution »

| Niveau | Signification | Échecs |
|---|---|---|
| Ultra-faible | connaître la valeur théorique de la position initiale | non résolu |
| Faible | valeur + stratégie depuis la position initiale | non résolu |
| Forte | valeur de **toute** position légale | résolu seulement pour ≤ 7 pièces, partiellement pour 8 |
| Pratique (ce projet) | verdict « avantage décisif » sous un seuil d'oracle, validé par des tables | à explorer |

## Utilisation

```bash
python -m pip install -e ".[dev]"
python -m pytest -q

# Parcourt récursivement les PGN du dossier et extrait les positions à 10 pièces.
python -m echecs_solver.analyze_lichess --pgn data_lichess_2025
```

Le fichier produit par défaut est `results/lichess_10_pieces_positions.csv`. Les PGN sont lus en flux et ne sont pas copiés dans le dépôt. L'avancement est affiché tous les 10 000 jeux lus.

## Modèle seq2seq expérimental

Un Transformer encodeur-décodeur générique est disponible dans `echecs_solver.transformer_model`. Il est optionnel et indépendant du pipeline Stockfish :

```powershell
python -m pip install -e ".[ml]"
```

Le modèle attend des tenseurs d'identifiants de tokens `src` et `tgt`, de forme `(batch, sequence)`, et renvoie des logits de forme `(batch, longueur_cible, vocabulaire)`. Pour l'utiliser avec `transformers.AutoTokenizer`, passe `len(tokenizer)` comme taille du vocabulaire afin d'inclure ses éventuels tokens ajoutés. Le code fournit le modèle, pas les données ni la boucle d'entraînement.

Pour lancer le pipeline complet (évaluation Stockfish puis rapport HTML interactif), installe d'abord Plotly :

```powershell
python -m pip install -e ".[reports]"
python -m echecs_solver.pipeline `
  --input results/lichess_10_pieces_positions_half.csv `
  --stockfish stockfish/stockfish-windows-x86-64-universal.exe `
  --time 0.1
```

Le pipeline utilise par défaut le CSV réduit `results/lichess_10_pieces_positions_half.csv`. Il produit `results/lichess_10_pieces_positions_half_scored.csv` et `results/lichess_10_pieces_positions_half_report.html`. Le rapport comprend les distributions par résultat, les scores selon le numéro de coup et un tableau des joueurs présents. Le temps par position est de 0,1 seconde par défaut; augmente `--time` pour une évaluation plus approfondie. Les scores sont du point de vue des Blancs. La cadence n'est pas enregistrée dans le CSV actuel.

## Statistiques de seuil par partie

Pour étudier les parties complètes, avec les évaluations déjà présentes dans le PGN :

```powershell
python -m pip install -e ".[reports]"
python -m echecs_solver.game_stats `
  --pgn data_lichess/lichess_maitre_évalué_classique_60min.pgn `
  --games results/lichess_master_game_stats_games.csv `
  --thresholds results/lichess_master_game_stats_thresholds.csv `
  --report results/lichess_master_game_stats_report.html `
  --max-k 1000 `
  --step-k 25 `
  --zeitnot-seconds 300
```

Le programme rejoue et valide les coups avec `python-chess`; une partie invalide, non Standard ou sans évaluation à un coup fait échouer le traitement. Si une évaluation Stockfish du PGN annonce un mat forcé, le camp désigné par la première telle évaluation sur la ligne principale est considéré vainqueur, quel que soit le résultat PGN. Le CSV des parties conserve le résultat PGN (`result`) et ajoute le camp de mat, le demi-coup et le résultat retenu (`stockfish_mate_side`, `stockfish_mate_ply`, `adjudicated_result`). Pour chaque seuil `k`, il classe une partie dans le cas 1 si un camp l'atteint, en comparant le résultat retenu au **premier camp** qui franchit `k`. Sinon, elle est dans le cas 2 et le résultat retenu est comparé au camp ayant obtenu le plus grand avantage maximal. Les rapports donnent les comptes et pourcentages des sous-cas, ainsi que l'avantage minimal observé au-dessus duquel toutes les parties du cas 2 ont été gagnées par le camp qui avait le plus grand avantage; le nombre de parties qui soutient ce seuil est indiqué aussi.

Le cas 1 indique aussi le pourcentage des parties où un seul camp atteint `k` et gagne, calculé parmi les parties du cas 1. Le rapport HTML contient cette courbe, celles des deux cas, un histogramme de l'avantage maximal par partie et la courbe du seuil « toutes gagnées ». Les statistiques sont aussi recalculées pour les décisions prises avec les deux horloges connues et au moins le temps donné par `--zeitnot-seconds` (300 secondes par défaut). Les horloges manquantes sont classées comme inconnues, pas comme temps normal. Les fichiers de sortie sont un résumé par partie, un tableau par seuil et un rapport HTML autonome.

Pour réutiliser un CSV de verdicts Stockfish/Syzygy déjà vérifiés, ajoute `--adjudications chemin/vers/verdicts.csv`. Les parties correspondantes gardent leur résultat PGN dans `result`; `adjudicated_result` et les statistiques utilisent le verdict théorique, avec sa source et son demi-coup enregistrés dans le CSV des parties.

Pour supprimer les positions répétées sans modifier le CSV source :

```powershell
python -m echecs_solver.unique_positions `
  --input results/lichess_10_pieces_positions.csv `
  --output results/lichess_10_pieces_positions_unique.csv
```

Les doublons sont déterminés par les quatre premiers champs du FEN; la première occurrence est conservée.

Pour limiter à deux positions représentatives par partie, depuis le CSV dédupliqué :

```powershell
python -m echecs_solver.sample_positions `
  --input results/lichess_10_pieces_positions_unique.csv `
  --output results/lichess_10_pieces_positions_2_per_game.csv `
  --max-per-game 2 `
  --seed 0
```

Chaque partie est découpée en deux segments de sa séquence de positions; une position est tirée dans chaque segment. La colonne `sample_weight` permet de pondérer les analyses et représente le nombre de positions source couvertes par la ligne sélectionnée.

Pour réduire encore le volume à environ la moitié, garder une position par partie et échantillonner 80 % des parties dans chaque groupe résultat/phase :

```powershell
python -m echecs_solver.sample_positions `
  --input results/lichess_10_pieces_positions_2_per_game.csv `
  --output results/lichess_10_pieces_positions_half.csv `
  --max-per-game 1 `
  --game-fraction 0.8 `
  --seed 0
```

La graine rend la sélection reproductible. Les poids sont corrigés pour les positions regroupées et la fraction de parties conservée; utilise `sample_weight` pour les statistiques pondérées.

## Benchmark du seuil de gain

Le CSV scoré conserve le score initial, la distance au mat éventuelle et la PV UCI d'une seule analyse Stockfish. Pour enrichir l'ancien CSV scoré sans remplacer son score initial, utilise-le comme entrée et crée un nouveau fichier :

```powershell
python -m echecs_solver.score_positions `
  --input results/lichess_10_pieces_positions_half_scored.csv `
  --output results/lichess_10_pieces_positions_half_scored_with_pv.csv `
  --stockfish stockfish/stockfish-windows-x86-64-universal.exe `
  --time 0.1

python -m echecs_solver.benchmark `
  --input results/lichess_10_pieces_positions_half_scored_with_pv.csv `
  --syzygy data/syzygy `
  --target-win-rate 0.99
```

L'enrichissement demande une analyse Stockfish par position pour récupérer la PV manquante; l'ancien score `score_white_cp` est conservé comme seuil `k`. Le benchmark suivant réutilise score et PV sans Stockfish. Il ne fait pas jouer une partie complète. Si la PV ne trouve ni mat ni table applicable, la position reste « autre/non résolue ». Les sorties du benchmark sont `results/lichess_10_pieces_positions_half_benchmark.csv`, `results/lichess_10_pieces_positions_half_thresholds.csv` et `results/lichess_10_pieces_positions_half_thresholds.html`. Le plus petit `k` est retenu si sa borne basse de Wilson à 95 % atteint la cible et si l'effectif pondéré est au moins 100; cible et effectif sont configurables.

Le WDL Syzygy est sondé uniquement à cinq pièces ou moins et juste après une capture ou un coup de pion. Les valeurs cursed/blessed ne sont pas distinguées ni comptées comme des gains; elles sont traitées comme des nulles. Les conclusions mesurent le résultat d'une partie Stockfish contre Stockfish, pas une preuve de gain parfait.

La sélection réduite utilisée pour le pipeline Stockfish est créée ainsi :

```powershell
python -m echecs_solver.sample_positions `
  --input results/lichess_10_pieces_positions_2_per_game.csv `
  --output results/lichess_10_pieces_positions_half.csv `
  --max-per-game 1 `
  --game-fraction 0.8 `
  --seed 0
```

Tu peux aussi passer directement un ou plusieurs fichiers :

```python
python -m echecs_solver.analyze_lichess --pgn partie1.pgn partie2.pgn --output results/mes_positions.csv
```

## Structure du dépôt

```
src/echecs_solver/
  analyze_lichess.py  extraction des positions à 10 pièces et résultats PGN
  game_stats.py       statistiques des seuils Stockfish par partie
  game_stats_report.py graphiques et rapport HTML par partie
  score_positions.py  ajout des évaluations Stockfish au CSV d'entrée
  report.py           tableaux et graphiques HTML interactifs
  pipeline.py         orchestration score puis rapport
   oracle.py           enveloppe Stockfish (score en centipions, vue des Blancs)
   solver.py           ancien solveur borné, conservé pour référence
   calibrate.py        ancienne calibration sur positions générées
tests/                tests du solveur historique et de l'extraction PGN
data_lichess_2025/    PGN locaux, non nécessaires dans le dépôt
results/              CSV produits localement, ignorés par Git
data/syzygy/          tables de finales locales, ignorées par Git
docs/
  ETAT_DE_L_ART.md  niveaux de résolution, chiffres, tables de finales, 8 pièces
  METHODES.md       analyse rétrograde, alpha-bêta, proof-number search, approche hybride
  SEUIL_ORACLE.md   le cœur du sujet : choisir et valider le seuil
  PLAN.md           feuille de route, livrables, risques, questions ouvertes
  RESSOURCES.md     liens, outils, dépôts, articles (avec niveau de vérification)
```

## État de l'art en quelques chiffres

| Fait | Valeur |
|---|---|
| Positions à 8 pièces | ≈ 3,8 × 10¹⁶ |
| Syzygy 7 pièces (DTZ) | 18,4 To (2018) |
| Lomonosov 7 pièces (DTM) | 140 To (2012), hors ligne depuis 2021 |
| Op1, 8 pièces partiel (Lichess, 2025) | 63 TiB, ≈ 1,3 % des positions à 8 pièces |
| Échelle des scores Stockfish récents | +1,00 ≈ 50 % de probabilité de gain (pas une valeur de matériel) |

Détails et sources dans [`docs/ETAT_DE_L_ART.md`](docs/ETAT_DE_L_ART.md).

## Limites

- Toutes les positions de la partie avec exactement 10 pièces sont retenues.
- Le résultat enregistré est celui du PGN; les parties sans résultat final sont marquées `*`.
- Le solveur à profondeur bornée et la calibration aléatoire restent disponibles, mais ne font plus partie du flux d'analyse des parties réelles.

## Licence

MIT, voir [`LICENSE`](LICENSE).
