"""Echantillonne des positions regulierement dans chaque partie."""
import argparse
import csv
import hashlib
import random
import sys
from pathlib import Path


def row_weight(row: dict[str, str]) -> float:
    return float(row.get("sample_weight") or 1)


def sample_game(rows: list[dict[str, str]], limit: int, rng: random.Random) -> list[dict[str, str]]:
    count = len(rows)
    if count <= limit:
        segments = [(index, index + 1) for index in range(count)]
    else:
        segments = [
            (stratum * count // limit, (stratum + 1) * count // limit)
            for stratum in range(limit)
        ]

    selected = []
    for start, end in segments:
        segment = rows[start:end]
        weights = [row_weight(row) for row in segment]
        chosen = rng.choices(segment, weights=weights, k=1)[0]
        selected.append({**chosen, "sample_weight": f"{sum(weights):.6f}".rstrip("0").rstrip(".")})
    return selected


def keep_game(row: dict[str, str], seed: int, fraction: float) -> bool:
    if fraction >= 1:
        return True
    move_number = int(row["move_number"])
    phase = "<=39" if move_number <= 39 else "40-49" if move_number <= 49 else "50-59" if move_number <= 59 else "60+"
    key = "\0".join((str(seed), row["source"], row["game_number"], row.get("result", "*"), phase))
    value = int.from_bytes(hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest(), "big")
    return value < int(fraction * (1 << 64))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results/lichess_10_pieces_positions_unique.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/lichess_10_pieces_positions_2_per_game.csv"))
    parser.add_argument("--max-per-game", type=int, default=2)
    parser.add_argument("--game-fraction", type=float, default=1.0, help="fraction deterministe de parties a conserver")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    if args.max_per_game < 1:
        parser.error("--max-per-game doit etre au moins 1")
    if not 0 < args.game_fraction <= 1:
        parser.error("--game-fraction doit etre dans l'intervalle ]0, 1]")
    if args.input.resolve() == args.output.resolve():
        parser.error("le fichier de sortie doit etre different du fichier d'entree")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    rng = random.Random(args.seed)
    input_rows = output_rows = games = games_kept = 0
    current_key = None
    game_rows: list[dict[str, str]] = []

    with args.input.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        required = {"source", "game_number", "ply", "result", "move_number"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            parser.error(f"CSV invalide : colonnes requises {', '.join(sorted(required))}")
        fields = list(reader.fieldnames)
        if "sample_weight" not in fields:
            fields.append("sample_weight")

        with args.output.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=fields)
            writer.writeheader()

            def write_game(rows: list[dict[str, str]]) -> int:
                if not rows:
                    return 0
                sampled_rows = sample_game(rows, args.max_per_game, rng)
                if not keep_game(sampled_rows[0], args.seed, args.game_fraction):
                    return 0
                for sampled_row in sampled_rows:
                    sampled_row["sample_weight"] = f"{float(sampled_row['sample_weight']) / args.game_fraction:.6f}".rstrip("0").rstrip(".")
                    writer.writerow(sampled_row)
                nonlocal games_kept
                games_kept += 1
                return min(len(rows), args.max_per_game)

            for row in reader:
                input_rows += 1
                key = (row["source"], row["game_number"])
                if current_key is not None and key != current_key:
                    output_rows += write_game(game_rows)
                    games += 1
                    game_rows = []
                current_key = key
                game_rows.append(row)

                if input_rows % 100000 == 0:
                    output_file.flush()
                    print(f"Positions lues : {input_rows}; parties traitees : {games}", file=sys.stderr)

            output_rows += write_game(game_rows)
            if game_rows:
                games += 1

    print(f"Positions lues : {input_rows}")
    print(f"Parties conservees : {games_kept} / {games}")
    print(f"Positions selectionnees : {output_rows}")
    print(f"Selection : {args.output}")


if __name__ == "__main__":
    main()