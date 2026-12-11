"""Construit un rapport HTML interactif depuis un CSV de positions scorees."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots


def build_report(input_path: Path, output_path: Path) -> int:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("le rapport doit avoir un chemin different du CSV")

    results = defaultdict(lambda: [0.0, 0.0, 0.0])
    histogram = defaultdict(lambda: [0.0] * 40)
    phases = defaultdict(lambda: [0.0, 0.0])
    players = defaultdict(lambda: [0.0, 0.0])
    result_order = ("1-0", "1/2-1/2", "0-1", "*")
    phase_order = ("<=39", "40-49", "50-59", "60+")
    total_rows = 0

    with input_path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        required = {"result", "white", "black", "move_number", "score_white_cp"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"CSV invalide : colonnes requises {', '.join(sorted(required))}")

        for row in reader:
            outcome = row["result"] if row["result"] in result_order else "*"
            score = int(row["score_white_cp"])
            weight = float(row.get("sample_weight") or 1)
            move_number = int(row["move_number"])
            result_stats = results[outcome]
            result_stats[0] += weight
            result_stats[1] += score * weight
            result_stats[2] += abs(score) * weight

            clipped_score = max(-2000, min(1999, score))
            histogram[outcome][(clipped_score + 2000) // 100] += weight

            phase = "<=39" if move_number <= 39 else "40-49" if move_number <= 49 else "50-59" if move_number <= 59 else "60+"
            phases[(phase, outcome)][0] += weight
            phases[(phase, outcome)][1] += score * weight

            for name, player_score in ((row["white"], score), (row["black"], -score)):
                player_stats = players[name]
                player_stats[0] += weight
                player_stats[1] += player_score * weight
            total_rows += 1

    if not total_rows:
        raise ValueError("le CSV ne contient aucune position")

    figure = make_subplots(
        rows=2,
        cols=2,
        specs=[[{"type": "table"}, {"type": "xy"}], [{"type": "xy"}, {"type": "table"}]],
        subplot_titles=("Résultats", "Distribution des évaluations", "Évaluation par phase", "Joueurs présents"),
        vertical_spacing=0.16,
        horizontal_spacing=0.1,
    )

    summary_labels, position_counts, mean_scores, mean_absolute_scores = [], [], [], []
    for outcome in result_order:
        count, score_sum, absolute_sum = results[outcome]
        if count:
            summary_labels.append(outcome)
            position_counts.append(round(count))
            mean_scores.append(round(score_sum / count, 1))
            mean_absolute_scores.append(round(absolute_sum / count, 1))
    figure.add_trace(
        go.Table(
            header={"values": ["Résultat", "Positions pondérées", "Score moyen blancs (cp)", "|Score| moyen (cp)"], "align": "left"},
            cells={"values": [summary_labels, position_counts, mean_scores, mean_absolute_scores], "align": "left"},
        ),
        row=1,
        col=1,
    )

    bin_centers = list(range(-1950, 2000, 100))
    for outcome in result_order:
        if outcome in histogram:
            figure.add_trace(
                go.Bar(x=bin_centers, y=histogram[outcome], name=outcome),
                row=1,
                col=2,
            )

    for outcome in result_order:
        x_values, y_values = [], []
        for phase in phase_order:
            count, score_sum = phases[(phase, outcome)]
            if count:
                x_values.append(phase)
                y_values.append(score_sum / count)
        if x_values:
            figure.add_trace(go.Scatter(x=x_values, y=y_values, mode="lines+markers", name=outcome), row=2, col=1)

    top_players = sorted(players.items(), key=lambda item: item[1][0], reverse=True)[:20]
    figure.add_trace(
        go.Table(
            header={"values": ["Joueur", "Positions pondérées", "Score moyen joueur (cp)"], "align": "left"},
            cells={
                "values": [
                    [name for name, _ in top_players],
                    [round(stats[0]) for _, stats in top_players],
                    [round(stats[1] / stats[0], 1) for _, stats in top_players],
                ],
                "align": "left",
            },
        ),
        row=2,
        col=2,
    )

    figure.update_layout(
        title=f"Analyse des positions à 10 pièces · {total_rows:,} lignes",
        barmode="overlay",
        height=900,
        template="plotly_white",
        legend={"orientation": "h", "y": 1.08},
    )
    figure.update_xaxes(title_text="Score Stockfish (cp, limité visuellement à ±2000)", row=1, col=2)
    figure.update_yaxes(title_text="Positions pondérées", row=1, col=2)
    figure.update_xaxes(title_text="Numéro de coup", row=2, col=1)
    figure.update_yaxes(title_text="Score moyen blancs (cp)", row=2, col=1)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(output_path, full_html=True, include_plotlyjs=True, config={"responsive": True})
    return total_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results/lichess_10_pieces_scored.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/lichess_10_pieces_report.html"))
    args = parser.parse_args()
    try:
        count = build_report(args.input, args.output)
    except ValueError as error:
        parser.error(str(error))
    print(f"Rapport créé pour {count} lignes : {args.output}")


if __name__ == "__main__":
    main()