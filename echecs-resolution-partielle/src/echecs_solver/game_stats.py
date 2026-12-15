"""Calcule des statistiques de seuil a l'echelle des parties PGN."""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, replace
from pathlib import Path

import chess
import chess.pgn

from .game_stats_report import build_game_report

MASTER_TITLES = {"FM", "IM", "GM", "WFM", "WIM", "WGM"}
RESULTS = {"1-0", "0-1", "1/2-1/2"}
MATE_SCORE_CP = 100_000
GAME_FIELDS = (
    "source",
    "game_number",
    "game_url",
    "event",
    "date",
    "round",
    "white",
    "white_title",
    "white_elo",
    "white_fide_id",
    "black",
    "black_title",
    "black_elo",
    "black_fide_id",
    "result",
    "stockfish_mate_side",
    "stockfish_mate_ply",
    "adjudication_source",
    "adjudication_ply",
    "syzygy_category",
    "adjudicated_result",
    "time_control",
    "plies",
    "clocked_plies",
    "white_peak_cp",
    "black_peak_cp",
    "peak_advantage_cp",
    "peak_side",
    "peak_ply",
    "peak_clock_status",
    "peak_white_clock_seconds",
    "peak_black_clock_seconds",
)


@dataclass(frozen=True)
class PlyObservation:
    ply: int
    score_white_cp: int
    clock_white_seconds: float | None
    clock_black_seconds: float | None
    clock_status: str
    clock_tag_present: bool


@dataclass(frozen=True)
class GameSummary:
    source: str
    game_number: int
    game_url: str
    event: str
    date: str
    round: str
    white: str
    white_title: str
    white_elo: str
    white_fide_id: str
    black: str
    black_title: str
    black_elo: str
    black_fide_id: str
    result: str
    stockfish_mate_side: str
    stockfish_mate_ply: int | None
    adjudication_source: str
    adjudication_ply: int | None
    syzygy_category: str
    adjudicated_result: str
    time_control: str
    plies: tuple[PlyObservation, ...]
    white_peak_cp: int
    black_peak_cp: int
    peak_advantage_cp: int
    peak_side: str
    peak_ply: int
    peak_clock_status: str
    peak_white_clock_seconds: float | None
    peak_black_clock_seconds: float | None
    clocked_plies: int


@dataclass(frozen=True)
class ThresholdClassification:
    case: int
    outcome: str
    clock_status: str
    both_sides_crossed: bool
    peak_advantage_cp: int
    peak_side: str


CASE1_OUTCOMES = (
    ("first_side_wins", "win"),
    ("first_side_draws", "draw"),
    ("first_side_losses", "loss"),
)
CASE2_OUTCOMES = (
    ("draws", "draw"),
    ("peak_side_wins", "peak_side_won"),
    ("peak_side_losses", "peak_side_lost"),
    ("no_clear_peak", "no_clear_peak"),
)


def _clock_status(
    clocks: dict[chess.Color, float | None],
    zeitnot_seconds: float,
) -> str:
    values = tuple(clocks.values())
    if any(value is not None and value < zeitnot_seconds for value in values):
        return "zeitnot"
    if all(value is not None for value in values):
        return "normal"
    return "unknown"


def _winner(result: str) -> str | None:
    if result == "1-0":
        return "white"
    if result == "0-1":
        return "black"
    return None


def _side_result(result: str, side: str) -> str:
    winner = _winner(result)
    if winner is None:
        return "draw"
    return "win" if winner == side else "loss"


def summarize_game(
    game: chess.pgn.Game,
    source: Path,
    game_number: int,
    zeitnot_seconds: float,
) -> GameSummary:
    if game.errors:
        details = "; ".join(str(error) for error in game.errors)
        raise ValueError(f"PGN invalide, partie {game_number} : {details}")

    headers = game.headers
    if headers.get("Variant") != "Standard":
        raise ValueError(f"Variante non Standard, partie {game_number}")
    if headers.get("WhiteTitle") not in MASTER_TITLES or headers.get("BlackTitle") not in MASTER_TITLES:
        raise ValueError(f"Titres de maitre manquants ou non pris en charge, partie {game_number}")
    result = headers.get("Result", "")
    if result not in RESULTS:
        raise ValueError(f"Resultat de partie manquant ou invalide, partie {game_number} : {result!r}")

    board = game.board()
    node = game
    clocks: dict[chess.Color, float | None] = {chess.WHITE: None, chess.BLACK: None}
    observations: list[PlyObservation] = []
    stockfish_mate_side = ""
    stockfish_mate_ply: int | None = None
    while node.variations:
        node = node.variations[0]
        move = node.move
        if move is None or move not in board.legal_moves:
            raise ValueError(f"Coup illegal, partie {game_number}, demi-coup {len(observations) + 1}")
        board.push(move)
        if not board.is_valid():
            raise ValueError(f"Position invalide, partie {game_number}, demi-coup {len(observations) + 1}")

        evaluation = node.eval()
        if evaluation is None:
            raise ValueError(f"Evaluation Stockfish absente, partie {game_number}, demi-coup {len(observations) + 1}")
        score_white_cp = evaluation.pov(chess.WHITE).score(mate_score=MATE_SCORE_CP)
        if score_white_cp is None:
            raise ValueError(f"Evaluation illisible, partie {game_number}, demi-coup {len(observations) + 1}")
        mate_distance = evaluation.pov(chess.WHITE).mate()
        if not stockfish_mate_side and mate_distance is not None:
            if mate_distance > 0:
                stockfish_mate_side = "white"
            elif mate_distance < 0:
                stockfish_mate_side = "black"
            elif board.is_checkmate():
                stockfish_mate_side = "black" if board.turn == chess.BLACK else "white"
            if stockfish_mate_side:
                stockfish_mate_ply = len(observations) + 1

        mover = not board.turn
        clock = node.clock()
        clocks[mover] = clock
        observations.append(
            PlyObservation(
                ply=len(observations) + 1,
                score_white_cp=score_white_cp,
                clock_white_seconds=clocks[chess.WHITE],
                clock_black_seconds=clocks[chess.BLACK],
                clock_status=_clock_status(clocks, zeitnot_seconds),
                clock_tag_present=clock is not None,
            )
        )

    if not observations:
        raise ValueError(f"Partie sans coups, partie {game_number}")

    white_peak = max(0, max(observation.score_white_cp for observation in observations))
    black_peak = max(0, max(-observation.score_white_cp for observation in observations))
    if white_peak > black_peak:
        peak_side = "white"
    elif black_peak > white_peak:
        peak_side = "black"
    elif white_peak:
        peak_side = "tie"
    else:
        peak_side = "none"

    peak_observation = max(observations, key=lambda observation: abs(observation.score_white_cp))
    return GameSummary(
        source=source.as_posix(),
        game_number=game_number,
        game_url=headers.get("GameURL", ""),
        event=headers.get("Event", ""),
        date=headers.get("UTCDate", headers.get("Date", "")),
        round=headers.get("Round", ""),
        white=headers.get("White", ""),
        white_title=headers.get("WhiteTitle", ""),
        white_elo=headers.get("WhiteElo", ""),
        white_fide_id=headers.get("WhiteFideId", ""),
        black=headers.get("Black", ""),
        black_title=headers.get("BlackTitle", ""),
        black_elo=headers.get("BlackElo", ""),
        black_fide_id=headers.get("BlackFideId", ""),
        result=result,
        stockfish_mate_side=stockfish_mate_side,
        stockfish_mate_ply=stockfish_mate_ply,
        adjudication_source="stockfish_mate" if stockfish_mate_side else "",
        adjudication_ply=stockfish_mate_ply,
        syzygy_category="",
        adjudicated_result=(
            "1-0" if stockfish_mate_side == "white" else
            "0-1" if stockfish_mate_side == "black" else
            result
        ),
        time_control=headers.get("TimeControl", ""),
        plies=tuple(observations),
        white_peak_cp=white_peak,
        black_peak_cp=black_peak,
        peak_advantage_cp=max(white_peak, black_peak),
        peak_side=peak_side,
        peak_ply=peak_observation.ply,
        peak_clock_status=peak_observation.clock_status,
        peak_white_clock_seconds=peak_observation.clock_white_seconds,
        peak_black_clock_seconds=peak_observation.clock_black_seconds,
        clocked_plies=sum(observation.clock_tag_present for observation in observations),
    )


def read_game_summaries(pgn_path: Path, zeitnot_seconds: float) -> list[GameSummary]:
    games: list[GameSummary] = []
    with pgn_path.open(encoding="utf-8-sig", errors="strict") as pgn_file:
        game_number = 0
        while (game := chess.pgn.read_game(pgn_file)) is not None:
            game_number += 1
            try:
                games.append(summarize_game(game, pgn_path, game_number, zeitnot_seconds))
            except ValueError as error:
                raise ValueError(f"{pgn_path}, {error}") from error
    if not games:
        raise ValueError(f"Aucune partie trouvee dans {pgn_path}")
    return games


def classify_game(game: GameSummary, threshold_cp: int) -> ThresholdClassification:
    white_crossings = [
        observation for observation in game.plies if observation.score_white_cp >= threshold_cp
    ]
    black_crossings = [
        observation for observation in game.plies if observation.score_white_cp <= -threshold_cp
    ]
    both_sides_crossed = bool(white_crossings and black_crossings)

    first_crossing: PlyObservation | None = None
    first_side = ""
    candidates = []
    if white_crossings:
        candidates.append((white_crossings[0], "white"))
    if black_crossings:
        candidates.append((black_crossings[0], "black"))
    if candidates:
        first_crossing, first_side = min(candidates, key=lambda item: item[0].ply)
        return ThresholdClassification(
            case=1,
            outcome=_side_result(game.adjudicated_result, first_side),
            clock_status=first_crossing.clock_status,
            both_sides_crossed=both_sides_crossed,
            peak_advantage_cp=game.peak_advantage_cp,
            peak_side=game.peak_side,
        )

    if game.adjudicated_result == "1/2-1/2":
        outcome = "draw"
    elif game.peak_side in {"white", "black"}:
        outcome = (
            "peak_side_won"
            if _winner(game.adjudicated_result) == game.peak_side
            else "peak_side_lost"
        )
    else:
        outcome = "no_clear_peak"
    return ThresholdClassification(
        case=2,
        outcome=outcome,
        clock_status=game.peak_clock_status,
        both_sides_crossed=False,
        peak_advantage_cp=game.peak_advantage_cp,
        peak_side=game.peak_side,
    )


def _percentage(count: int, denominator: int) -> str:
    return f"{100 * count / denominator:.6f}" if denominator else ""


def _add_case_stats(
    row: dict[str, int | str],
    prefix: str,
    classifications: list[ThresholdClassification],
    case: int,
    outcomes: tuple[tuple[str, str], ...],
    total_games: int,
) -> None:
    selected = [classification for classification in classifications if classification.case == case]
    row[f"{prefix}_games"] = len(selected)
    row[f"{prefix}_pct_of_all"] = _percentage(len(selected), total_games)
    for field, outcome in outcomes:
        count = sum(classification.outcome == outcome for classification in selected)
        row[f"{prefix}_{field}"] = count
        row[f"{prefix}_{field}_pct"] = _percentage(count, len(selected))
    for status in ("normal", "zeitnot", "unknown"):
        row[f"{prefix}_clock_{status}"] = sum(
            classification.clock_status == status for classification in selected
        )
    if case == 1:
        both = sum(classification.both_sides_crossed for classification in selected)
        row[f"{prefix}_both_sides_crossed"] = both
        row[f"{prefix}_both_sides_crossed_pct"] = _percentage(both, len(selected))
        one_side_wins = sum(
            not classification.both_sides_crossed and classification.outcome == "win"
            for classification in selected
        )
        row[f"{prefix}_one_side_crossed_and_won"] = one_side_wins
        row[f"{prefix}_one_side_crossed_and_won_pct"] = _percentage(one_side_wins, len(selected))


def _all_wins_floor(
    classifications: list[ThresholdClassification],
    threshold_cp: int,
) -> tuple[int | str, int]:
    eligible = [
        classification
        for classification in classifications
        if classification.case == 2 and classification.peak_advantage_cp > 0
    ]
    if not eligible:
        return "", 0

    failed_peaks = [
        classification.peak_advantage_cp
        for classification in eligible
        if classification.outcome != "peak_side_won"
    ]
    floor_cp = max(failed_peaks, default=0) + 1
    if floor_cp >= threshold_cp:
        return "", 0
    remaining = [
        classification
        for classification in eligible
        if classification.peak_advantage_cp >= floor_cp
    ]
    if not remaining or any(classification.outcome != "peak_side_won" for classification in remaining):
        return "", 0
    return floor_cp, len(remaining)


def calculate_threshold_rows(
    games: list[GameSummary],
    max_k: int,
    step_k: int,
) -> list[dict[str, int | str]]:
    if step_k < 1 or max_k < step_k:
        raise ValueError("max_k doit etre au moins egal a step_k, qui doit etre positif")

    rows = []
    for threshold_cp in range(step_k, max_k + 1, step_k):
        classifications = [classify_game(game, threshold_cp) for game in games]
        normal_clock = [
            classification
            for classification in classifications
            if classification.clock_status == "normal"
        ]
        row: dict[str, int | str] = {"k_cp": threshold_cp, "games_total": len(games)}
        _add_case_stats(row, "case1", classifications, 1, CASE1_OUTCOMES, len(games))
        _add_case_stats(row, "case2", classifications, 2, CASE2_OUTCOMES, len(games))
        _add_case_stats(
            row,
            "normal_clock_case1",
            normal_clock,
            1,
            CASE1_OUTCOMES,
            len(games),
        )
        _add_case_stats(
            row,
            "normal_clock_case2",
            normal_clock,
            2,
            CASE2_OUTCOMES,
            len(games),
        )
        all_floor, all_floor_games = _all_wins_floor(classifications, threshold_cp)
        normal_floor, normal_floor_games = _all_wins_floor(normal_clock, threshold_cp)
        row["case2_all_wins_floor_cp"] = all_floor
        row["case2_all_wins_floor_games"] = all_floor_games
        row["normal_clock_case2_all_wins_floor_cp"] = normal_floor
        row["normal_clock_case2_all_wins_floor_games"] = normal_floor_games
        rows.append(row)
    return rows


def write_game_summaries(output_path: Path, games: list[GameSummary]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=GAME_FIELDS)
        writer.writeheader()
        for game in games:
            writer.writerow(
                {
                    "source": game.source,
                    "game_number": game.game_number,
                    "game_url": game.game_url,
                    "event": game.event,
                    "date": game.date,
                    "round": game.round,
                    "white": game.white,
                    "white_title": game.white_title,
                    "white_elo": game.white_elo,
                    "white_fide_id": game.white_fide_id,
                    "black": game.black,
                    "black_title": game.black_title,
                    "black_elo": game.black_elo,
                    "black_fide_id": game.black_fide_id,
                    "result": game.result,
                    "stockfish_mate_side": game.stockfish_mate_side,
                    "stockfish_mate_ply": (
                        "" if game.stockfish_mate_ply is None else game.stockfish_mate_ply
                    ),
                    "adjudication_source": game.adjudication_source,
                    "adjudication_ply": (
                        "" if game.adjudication_ply is None else game.adjudication_ply
                    ),
                    "syzygy_category": game.syzygy_category,
                    "adjudicated_result": game.adjudicated_result,
                    "time_control": game.time_control,
                    "plies": len(game.plies),
                    "clocked_plies": game.clocked_plies,
                    "white_peak_cp": game.white_peak_cp,
                    "black_peak_cp": game.black_peak_cp,
                    "peak_advantage_cp": game.peak_advantage_cp,
                    "peak_side": game.peak_side,
                    "peak_ply": game.peak_ply,
                    "peak_clock_status": game.peak_clock_status,
                    "peak_white_clock_seconds": (
                        "" if game.peak_white_clock_seconds is None else game.peak_white_clock_seconds
                    ),
                    "peak_black_clock_seconds": (
                        "" if game.peak_black_clock_seconds is None else game.peak_black_clock_seconds
                    ),
                }
            )


def write_threshold_rows(output_path: Path, rows: list[dict[str, int | str]]) -> None:
    if not rows:
        raise ValueError("Aucun seuil a ecrire")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def apply_adjudication_overrides(
    games: list[GameSummary],
    adjudications_path: Path,
) -> list[GameSummary]:
    games_by_number = {game.game_number: game for game in games}
    overrides: dict[int, GameSummary] = {}
    required_fields = {
        "game_number",
        "pgn_result",
        "first_decisive_source",
        "theoretical_winner",
        "decisive_ply",
        "syzygy_category",
        "adjudicated_result",
    }

    with adjudications_path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if reader.fieldnames is None or not required_fields.issubset(reader.fieldnames):
            raise ValueError(f"Colonnes d'adjudication manquantes dans {adjudications_path}")

        for line_number, row in enumerate(reader, 2):
            source = row["first_decisive_source"].strip()
            if not source:
                continue
            try:
                game_number = int(row["game_number"])
                ply = int(row["decisive_ply"])
            except ValueError as error:
                raise ValueError(
                    f"Numero de partie ou demi-coup invalide, ligne {line_number}"
                ) from error
            if game_number not in games_by_number:
                raise ValueError(f"Partie {game_number} absente du PGN source")
            if game_number in overrides:
                raise ValueError(f"Verdict duplique pour la partie {game_number}")

            game = games_by_number[game_number]
            if row["pgn_result"] != game.result:
                raise ValueError(f"Resultat PGN different pour la partie {game_number}")
            if source not in {"stockfish_mate", "syzygy"}:
                raise ValueError(f"Source d'adjudication inconnue, ligne {line_number}: {source}")
            if row["theoretical_winner"] not in {"white", "black"} or ply < 1:
                raise ValueError(f"Verdict gagnant invalide, ligne {line_number}")
            if source == "syzygy" and row["syzygy_category"] not in {"win", "loss"}:
                raise ValueError(f"Categorie Syzygy non decisive, ligne {line_number}")

            adjudicated_result = "1-0" if row["theoretical_winner"] == "white" else "0-1"
            if row["adjudicated_result"] != adjudicated_result:
                raise ValueError(f"Resultat theorique incoherent, ligne {line_number}")
            overrides[game_number] = replace(
                game,
                adjudication_source=source,
                adjudication_ply=ply,
                syzygy_category=row["syzygy_category"],
                adjudicated_result=adjudicated_result,
            )

    return [overrides.get(game.game_number, game) for game in games]


def run_pipeline(
    pgn_path: Path,
    games_path: Path,
    thresholds_path: Path,
    report_path: Path,
    max_k: int,
    step_k: int,
    zeitnot_seconds: float,
    adjudications_path: Path | None = None,
) -> tuple[int, int]:
    paths = {pgn_path.resolve(), games_path.resolve(), thresholds_path.resolve(), report_path.resolve()}
    if adjudications_path is not None:
        if adjudications_path.resolve() in paths:
            raise ValueError("Le fichier d'adjudication doit avoir un chemin distinct")
        paths.add(adjudications_path.resolve())
    if len(paths) != 4 + (adjudications_path is not None):
        raise ValueError("Les chemins entree et sorties doivent etre distincts")
    if zeitnot_seconds <= 0:
        raise ValueError("zeitnot_seconds doit etre strictement positif")

    games = read_game_summaries(pgn_path, zeitnot_seconds)
    if adjudications_path is not None:
        games = apply_adjudication_overrides(games, adjudications_path)
    threshold_rows = calculate_threshold_rows(games, max_k, step_k)
    write_game_summaries(games_path, games)
    write_threshold_rows(thresholds_path, threshold_rows)
    build_game_report(
        games_path,
        thresholds_path,
        report_path,
        max_k,
        step_k,
        zeitnot_seconds,
    )
    return len(games), len(threshold_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pgn",
        type=Path,
        default=Path("data_lichess/lichess_maitre_évalué_classique_60min.pgn"),
    )
    parser.add_argument("--games", type=Path, default=Path("results/lichess_master_game_stats_games.csv"))
    parser.add_argument("--thresholds", type=Path, default=Path("results/lichess_master_game_stats_thresholds.csv"))
    parser.add_argument("--report", type=Path, default=Path("results/lichess_master_game_stats_report.html"))
    parser.add_argument(
        "--adjudications",
        type=Path,
        help="CSV optionnel de verdicts Stockfish/Syzygy à appliquer aux résultats PGN",
    )
    parser.add_argument("--max-k", type=int, default=1000, help="seuil maximal, en centipions")
    parser.add_argument("--step-k", type=int, default=25, help="pas entre les seuils, en centipions")
    parser.add_argument(
        "--zeitnot-seconds",
        type=float,
        default=300,
        help="temps restant minimal pour inclure une decision dans les statistiques sans zeitnot",
    )
    args = parser.parse_args()

    try:
        games, thresholds = run_pipeline(
            args.pgn,
            args.games,
            args.thresholds,
            args.report,
            args.max_k,
            args.step_k,
            args.zeitnot_seconds,
            args.adjudications,
        )
    except ValueError as error:
        parser.error(str(error))

    print(f"Parties analysees : {games}")
    print(f"Seuils calcules : {thresholds}")
    print(f"Resume des parties : {args.games}")
    print(f"Statistiques des seuils : {args.thresholds}")
    print(f"Rapport HTML : {args.report}")


if __name__ == "__main__":
    main()
