# Feuille de route

## Flux actuel

- [x] Lire les parties Lichess au format PGN en flux, sans charger les fichiers entiers en mémoire.
- [x] Parcourir chaque partie entière, sans limite de coups.
- [x] Retenir toutes les positions avec exactement 10 pièces.
- [x] Enregistrer chaque FEN avec le résultat final et les métadonnées de la partie en CSV, sans Stockfish.
- [x] Garder les anciennes expériences dans [`RESULTATS_HISTORIQUES.md`](RESULTATS_HISTORIQUES.md).
- [ ] Lancer l'analyse sur les fichiers PGN locaux et vérifier le nombre de parties et positions retenues.
- [ ] Ajouter les scores Stockfish depuis le CSV, sans modifier le CSV brut.
- [x] Orchestrer le scoring et le rapport visuel dans une commande pipeline.
- [x] Générer un rapport HTML autonome avec tableaux et graphiques.
- [ ] Comparer les scores selon le résultat final, les joueurs et le numéro de coup.
- [ ] Ajouter la cadence au CSV avant de comparer les contrôles de temps.
- [x] Produire un échantillon stratifié de deux positions au plus par partie, avec poids d'échantillonnage.
- [x] Produire une sélection réduite d'environ 50 %, une position pour 80 % des parties, stratifiée par résultat et phase.
- [x] Générer la sélection réduite : 468 197 lignes depuis 953 868 positions.
- [ ] Fixer les paramètres reproductibles : version Stockfish, temps par position, threads et hash.

## Exécution

Les PGN volumineux et les CSV produits restent locaux et ne sont pas ajoutés au dépôt. Les parties sont lues en flux et parcourues jusqu'à leur fin; aucun plafond de numéro de coup ni analyse Stockfish n'est appliqué.

```powershell
python -m echecs_solver.analyze_lichess `
	--pgn data_lichess_2025 `
	--output results/lichess_10_pieces_positions.csv
```

## Reproductibilité et limites

- Noter la version exacte de Stockfish, le temps d'analyse, Threads, Hash et les fichiers PGN analysés.
- Chaque position de la partie où il reste exactement 10 pièces est retenue, avec le résultat PGN de la partie.
- Le temps total dépend du volume des fichiers PGN et du nombre de coups à rejouer.
- Le solveur borné et la calibration sur positions générées sont conservés comme références historiques, mais ne font plus partie du flux actif.
