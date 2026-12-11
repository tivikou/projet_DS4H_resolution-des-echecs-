"""Ajoute un score Stockfish a chaque position d'un CSV Lichess."""
import argparse
import csv
import sys
from pathlib import Path

import chess

from .oracle import MATE, Oracle

REQUIRED_FIELDS = {"fen", "result", "white", "black", "move_number"}


def score_csv(input_path: Path, output_path: Path, stockfish: str, time_limit: float) -> int:
    if input_path.resolve() == output_path.resolve():
        raise ValueError("le fichier de sortie doit etre different du fichier d'entree")
    if time_limit <= 0:
        raise ValueError("time_limit doit etre strictement positif")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with input_path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames or not REQUIRED_FIELDS.issubset(reader.fieldnames):
            raise ValueError(f"CSV invalide : colonnes requises {', '.join(sorted(REQUIRED_FIELDS))}")

        fields = list(reader.fieldnames)
        for field in ("score_white_cp", "analysis_score_white_cp", "score_mate_white", "pv_uci"):
            if field not in fields:
                fields.append(field)
        positions_scored = 0
        with output_path.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=fields)
            writer.writeheader()
            with Oracle(stockfish, depth=None, time_limit=time_limit) as oracle:
                for row in reader:
                    board = chess.Board(row["fen"])
                    analysis = oracle.analyse(board)
                    white_score = analysis["score"].white()
                    mate = white_score.mate()
                    analysis_score = white_score.score(mate_score=MATE)
                    row.update(
                        {
                            "score_white_cp": row.get("score_white_cp") or analysis_score,
                            "analysis_score_white_cp": analysis_score,
                            "score_mate_white": "" if mate is None else mate,
                            "pv_uci": " ".join(move.uci() for move in (analysis.get("pv") or [])),
                        }
                    )
                    writer.writerow(row)
                    positions_scored += 1
                    if positions_scored % 100 == 0:
                        output_file.flush()
                    if positions_scored % 1000 == 0:
                        print(f"Positions evaluees : {positions_scored}", file=sys.stderr)
    return positions_scored


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results/lichess_10_pieces_positions.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/lichess_10_pieces_scored.csv"))
    parser.add_argument("--stockfish", default="stockfish", help="chemin du binaire Stockfish")
    parser.add_argument("--time", type=float, default=0.1, help="secondes Stockfish par position")
    args = parser.parse_args()

    try:
        positions_scored = score_csv(args.input, args.output, args.stockfish, args.time)
    except ValueError as error:
        parser.error(str(error))

    print(f"Positions evaluees : {positions_scored}")
    print(f"Resultats : {args.output}")


if __name__ == "__main__":
    main()