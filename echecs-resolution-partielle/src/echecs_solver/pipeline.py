"""Score les positions sélectionnées puis prépare le rapport visuel."""
import argparse
from pathlib import Path

from .report import build_report
from .score_positions import score_csv


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results/lichess_10_pieces_positions_half.csv"))
    parser.add_argument("--scored", type=Path, default=Path("results/lichess_10_pieces_positions_half_scored.csv"))
    parser.add_argument("--report", type=Path, default=Path("results/lichess_10_pieces_positions_half_report.html"))
    parser.add_argument("--stockfish", default="stockfish", help="chemin du binaire Stockfish")
    parser.add_argument("--time", type=float, default=0.1, help="secondes Stockfish par position")
    args = parser.parse_args()

    paths = {args.input.resolve(), args.scored.resolve(), args.report.resolve()}
    if len(paths) != 3:
        parser.error("les chemins d'entree, du CSV score et du rapport doivent etre distincts")
    if args.time <= 0:
        parser.error("--time doit etre strictement positif")

    try:
        count = score_csv(args.input, args.scored, args.stockfish, args.time)
        build_report(args.scored, args.report)
    except ValueError as error:
        parser.error(str(error))
    print(f"Pipeline termine : {count} positions scorees")
    print(f"CSV score : {args.scored}")
    print(f"Rapport : {args.report}")


if __name__ == "__main__":
    main()