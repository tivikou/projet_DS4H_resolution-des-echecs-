"""Cree un CSV sans positions d'echecs dupliquees."""
import argparse
import csv
import sys
from pathlib import Path


def position_key(fen: str) -> str:
    fields = fen.split()
    if len(fields) != 6:
        raise ValueError(f"FEN invalide : {fen}")
    return " ".join(fields[:4])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results/lichess_10_pieces_positions.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/lichess_10_pieces_positions_unique.csv"))
    args = parser.parse_args()

    if args.input.resolve() == args.output.resolve():
        parser.error("le fichier de sortie doit etre different du fichier d'entree")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    seen = set()
    total = duplicates = 0
    with args.input.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames or "fen" not in reader.fieldnames:
            parser.error("le CSV doit contenir une colonne fen")

        with args.output.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=reader.fieldnames)
            writer.writeheader()
            for row in reader:
                total += 1
                key = position_key(row["fen"])
                if key in seen:
                    duplicates += 1
                    continue

                seen.add(key)
                writer.writerow(row)
                if total % 100000 == 0:
                    output_file.flush()
                    print(f"Lignes lues : {total}; doublons : {duplicates}", file=sys.stderr)

    print(f"Positions lues : {total}")
    print(f"Doublons supprimes : {duplicates}")
    print(f"Positions uniques : {total - duplicates}")
    print(f"Selection : {args.output}")


if __name__ == "__main__":
    main()