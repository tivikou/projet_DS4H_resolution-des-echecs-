"""Extrait les positions Lichess avec exactement 10 pieces et le resultat final."""
import argparse
import csv
import sys
from pathlib import Path

import chess
import chess.pgn

FIELDS = (
    "source",
    "game_number",
    "lichess_url",
    "date",
    "white",
    "black",
    "result",
    "ply",
    "move_number",
    "side_to_move",
    "fen",
)


def iter_ten_piece_positions(game: chess.pgn.Game):
    board = game.board()
    if board.occupied.bit_count() == 10:
        yield board.copy(), 0

    for ply, move in enumerate(game.mainline_moves(), start=1):
        board.push(move)
        if board.occupied.bit_count() == 10:
            yield board.copy(), ply


def pgn_files(sources: list[Path]) -> list[Path]:
    files = []
    for source in sources:
        if source.is_file() and source.suffix.lower() == ".pgn":
            files.append(source)
        elif source.is_dir():
            files.extend(path for path in source.rglob("*") if path.is_file() and path.suffix.lower() == ".pgn")
        else:
            raise FileNotFoundError(f"Source PGN introuvable ou extension non prise en charge : {source}")
    return sorted(set(files))


def iter_positions(files: list[Path]):
    for path in files:
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            game_number = 0
            while (game := chess.pgn.read_game(stream)) is not None:
                game_number += 1
                if game.errors:
                    print(f"Partie ignorée (PGN invalide) : {path}, partie {game_number}", file=sys.stderr)
                    continue

                for board, ply in iter_ten_piece_positions(game):
                    yield path, game_number, game.headers, board, ply
                if game_number % 10000 == 0:
                    print(f"{path.name} : {game_number} parties parcourues", file=sys.stderr)
            print(f"{path.name} : lecture terminée ({game_number} parties)", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pgn", nargs="+", type=Path, default=[Path("data_lichess_2025")], help="fichier(s) ou dossier(s) PGN")
    parser.add_argument("--output", type=Path, default=Path("results/lichess_10_pieces_positions.csv"))
    args = parser.parse_args()

    files = pgn_files(args.pgn)
    if not files:
        parser.error("aucun fichier .pgn trouve")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    positions_found = 0
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        for path, game_number, headers, board, ply in iter_positions(files):
            positions_found += 1
            writer.writerow(
                {
                    "source": path.as_posix(),
                    "game_number": game_number,
                    "lichess_url": headers.get("LichessURL", ""),
                    "date": headers.get("UTCDate", headers.get("Date", "")),
                    "white": headers.get("White", ""),
                    "black": headers.get("Black", ""),
                    "result": headers.get("Result", "*"),
                    "ply": ply,
                    "move_number": board.fullmove_number,
                    "side_to_move": "white" if board.turn == chess.WHITE else "black",
                    "fen": board.fen(),
                }
            )
            if positions_found % 1000 == 0:
                output.flush()

    print(f"PGN lus : {len(files)} fichiers; positions a 10 pieces extraites : {positions_found}.")
    print(f"Resultats : {args.output}")


if __name__ == "__main__":
    main()