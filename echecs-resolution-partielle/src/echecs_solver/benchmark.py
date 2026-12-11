"""Benchmarke les positions en jouant les meilleurs coups Stockfish jusqu'au mat ou Syzygy."""
import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Callable

import chess
import chess.syzygy

from .oracle import Oracle


def play_until_resolved(
    board: chess.Board,
    best_move: Callable[[chess.Board], chess.Move | None],
    tablebase,
    tablebase_max_pieces: int = 7,
) -> tuple[str, str, str, int]:
    plies = 0
    while True:
        if board.is_checkmate():
            winner = "black" if board.turn == chess.WHITE else "white"
            return "mate", winner, "", plies

        if board.is_game_over(claim_draw=True):
            return "other", "draw", "", plies

        if (
            not board.castling_rights
            and board.occupied.bit_count() <= tablebase_max_pieces
            and board.halfmove_clock == 0
        ):
            wdl = tablebase.get_wdl(board)
            if wdl is not None:
                white_wdl = wdl if board.turn == chess.WHITE else -wdl
                if abs(white_wdl) == 1:
                    white_wdl = 0
                winner = "white" if white_wdl > 0 else "black" if white_wdl < 0 else "draw"
                white_result = "win" if white_wdl > 0 else "loss" if white_wdl < 0 else "draw"
                return "syzygy", winner, white_result, plies

        move = best_move(board)
        if move is None:
            return "other", "draw", "", plies
        board.push(move)
        plies += 1


def wilson_lower_bound(success_weight: float, total_weight: float, effective_n: float) -> float:
    if total_weight <= 0 or effective_n <= 0:
        return float("nan")
    z = 1.96
    proportion = success_weight / total_weight
    denominator = 1 + z * z / effective_n
    center = proportion + z * z / (2 * effective_n)
    margin = z * math.sqrt(proportion * (1 - proportion) / effective_n + z**2 / (4 * effective_n**2))
    return max(0.0, (center - margin) / denominator)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results/lichess_10_pieces_positions_half.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/lichess_10_pieces_benchmark.csv"))
    parser.add_argument("--thresholds", type=Path, default=Path("results/lichess_10_pieces_thresholds.csv"))
    parser.add_argument("--stockfish", default="stockfish", help="chemin du binaire Stockfish")
    parser.add_argument("--syzygy", type=Path, default=Path("data/syzygy"))
    parser.add_argument("--time", type=float, default=0.1, help="secondes Stockfish par position/coup")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--hash-mb", type=int, default=128)
    parser.add_argument("--max-k", type=int, default=10000)
    parser.add_argument("--step-k", type=int, default=1)
    parser.add_argument("--target-win-rate", type=float, default=0.99)
    parser.add_argument("--min-effective-n", type=float, default=100)
    parser.add_argument("--max-positions", type=int, help="limite de test; sans limite par defaut")
    args = parser.parse_args()

    report_path = args.thresholds.with_suffix(".html")
    output_paths = {args.input.resolve(), args.output.resolve(), args.thresholds.resolve(), report_path.resolve()}
    if len(output_paths) != 4:
        parser.error("les chemins entree/sorties doivent etre distincts")
    if args.time <= 0 or args.threads < 1 or args.hash_mb < 1:
        parser.error("--time, --threads et --hash-mb doivent etre positifs")
    if args.max_k < args.step_k or args.step_k < 1:
        parser.error("--max-k doit etre au moins egal a --step-k, qui doit etre positif")
    if not 0 < args.target_win_rate <= 1 or args.min_effective_n <= 0:
        parser.error("--target-win-rate doit etre dans ]0, 1] et --min-effective-n positif")
    if args.max_positions is not None and args.max_positions < 1:
        parser.error("--max-positions doit etre positif")
    if not any(args.syzygy.glob("*.rtbw")):
        parser.error(f"aucune table WDL .rtbw trouvee dans {args.syzygy}")

    with args.input.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        required = {"fen", "result", "source", "game_number"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            parser.error(f"CSV invalide : colonnes requises {', '.join(sorted(required))}")
        input_fields = list(reader.fieldnames)

        args.output.parent.mkdir(parents=True, exist_ok=True)
        categories = ("mate_win", "mate_nonwin", "syzygy_win", "syzygy_nonwin", "other")
        thresholds = list(range(args.step_k, args.max_k + 1, args.step_k))
        differences = {category: [0.0] * (len(thresholds) + 1) for category in categories}
        squared_weights = [0.0] * (len(thresholds) + 1)
        processed = 0
        output_fields = [*input_fields]
        for field in ("score_white_cp", "k_cp", "favored_side", "termination", "winner", "favored_won", "syzygy_white_result", "plies_played"):
            if field not in output_fields:
                output_fields.append(field)

        with args.output.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=output_fields)
            writer.writeheader()
            with Oracle(args.stockfish, depth=None, threads=args.threads, hash_mb=args.hash_mb, time_limit=args.time) as oracle:
                with chess.syzygy.open_tablebase(args.syzygy) as tablebase:
                    for row in reader:
                        if args.max_positions and processed >= args.max_positions:
                            break
                        board = chess.Board(row["fen"])
                        score = int(row["score_white_cp"]) if row.get("score_white_cp") else oracle.cp(board)
                        favored = "white" if score > 0 else "black" if score < 0 else "none"
                        termination, winner, syzygy_result, plies = play_until_resolved(
                            board, oracle.best_move, tablebase
                        )
                        favored_won = favored != "none" and winner == favored
                        row.update(
                            {
                                "score_white_cp": score,
                                "k_cp": abs(score),
                                "favored_side": favored,
                                "termination": termination,
                                "winner": winner,
                                "favored_won": str(favored_won).lower() if favored != "none" else "",
                                "syzygy_white_result": syzygy_result,
                                "plies_played": plies,
                            }
                        )
                        writer.writerow(row)

                        category = "other" if termination == "other" else f"{termination}_{'win' if favored_won else 'nonwin'}"
                        weight = float(row.get("sample_weight") or 1)
                        last_threshold = min(len(thresholds) - 1, abs(score) // args.step_k - 1)
                        if last_threshold >= 0:
                            differences[category][0] += weight
                            differences[category][last_threshold + 1] -= weight
                            squared_weights[0] += weight * weight
                            squared_weights[last_threshold + 1] -= weight * weight

                        processed += 1
                        if processed % 25 == 0:
                            output_file.flush()
                        if processed % 100 == 0:
                            print(f"Positions benchmarkees : {processed}", file=sys.stderr)

    args.thresholds.parent.mkdir(parents=True, exist_ok=True)
    best_k = None
    with args.thresholds.open("w", encoding="utf-8", newline="") as thresholds_file:
        fields = (
            "k_cp",
            "weighted_positions",
            "mate_wins",
            "syzygy_wins",
            "nonwins_in_simulation",
            "other",
            "simulated_win_rate",
            "effective_n",
            "wilson95_lower",
            "meets_target",
        )
        writer = csv.DictWriter(thresholds_file, fieldnames=fields)
        writer.writeheader()
        running = {category: 0.0 for category in categories}
        running_squared = 0.0
        for index, threshold in enumerate(thresholds):
            for category in categories:
                running[category] += differences[category][index]
            running_squared += squared_weights[index]
            total = sum(running.values())
            wins = running["mate_win"] + running["syzygy_win"]
            proven_nonwins = running["mate_nonwin"] + running["syzygy_nonwin"]
            effective_n = total * total / running_squared if running_squared else 0.0
            lower_bound = wilson_lower_bound(wins, total, effective_n) if total else float("nan")
            meets_target = effective_n >= args.min_effective_n and lower_bound >= args.target_win_rate
            if best_k is None and meets_target:
                best_k = threshold
            writer.writerow(
                {
                    "k_cp": threshold,
                    "weighted_positions": round(total, 6),
                    "mate_wins": round(running["mate_win"], 6),
                    "syzygy_wins": round(running["syzygy_win"], 6),
                    "nonwins_in_simulation": round(proven_nonwins, 6),
                    "other": round(running["other"], 6),
                    "simulated_win_rate": f"{wins / total:.6f}" if total else "",
                    "effective_n": f"{effective_n:.2f}",
                    "wilson95_lower": f"{lower_bound:.6f}" if total else "",
                    "meets_target": str(meets_target).lower(),
                }
            )

    write_threshold_report(args.thresholds, report_path, args.target_win_rate, best_k)
    print(f"Positions benchmarkees : {processed}")
    print(f"Resultats detailles : {args.output}")
    print(f"Courbe des seuils : {args.thresholds}")
    print(f"Rapport HTML : {report_path}")
    print(f"Plus petit k satisfaisant la cible : {best_k if best_k is not None else 'aucun'} cp")


def write_threshold_report(input_path: Path, output_path: Path, target: float, best_k: int | None) -> None:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    rows = list(csv.DictReader(input_path.open(encoding="utf-8-sig", newline="")))
    thresholds = [int(row["k_cp"]) for row in rows]
    rate = [float(row["simulated_win_rate"]) if row["simulated_win_rate"] else None for row in rows]
    lower = [float(row["wilson95_lower"]) if row["wilson95_lower"] else None for row in rows]
    effective_n = [float(row["effective_n"]) for row in rows]

    figure = make_subplots(specs=[[{"secondary_y": True}]])
    figure.add_trace(go.Scatter(x=thresholds, y=rate, mode="lines", name="Taux simulé"), secondary_y=False)
    figure.add_trace(go.Scatter(x=thresholds, y=lower, mode="lines", name="Borne basse 95 %"), secondary_y=False)
    figure.add_trace(go.Scatter(x=thresholds, y=effective_n, mode="lines", name="Taille effective", line={"dash": "dot"}), secondary_y=True)
    figure.add_hline(y=target, line_dash="dash", line_color="#b45309", annotation_text=f"Cible {target:.1%}")
    if best_k is not None:
        figure.add_vline(x=best_k, line_dash="dot", line_color="#15803d", annotation_text=f"k minimal : {best_k} cp")
    figure.update_layout(
        title="Seuil Stockfish et victoire simulée",
        template="plotly_white",
        height=650,
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.12},
    )
    figure.update_xaxes(title_text="Seuil k (centipawns)")
    figure.update_yaxes(title_text="Taux de victoire simulée", tickformat=".0%", range=[0, 1], secondary_y=False)
    figure.update_yaxes(title_text="Taille effective pondérée", secondary_y=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(output_path, full_html=True, include_plotlyjs=True, config={"responsive": True})


if __name__ == "__main__":
    main()