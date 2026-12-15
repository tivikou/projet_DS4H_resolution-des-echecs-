import csv
import io
from pathlib import Path

import chess
import chess.pgn
import pytest

from echecs_solver.game_stats import (
    apply_adjudication_overrides,
    calculate_threshold_rows,
    read_game_summaries,
    summarize_game,
)
from echecs_solver.game_stats_report import build_game_report


SAN_MOVES = (
    "e4",
    "e5",
    "Nf3",
    "Nc6",
    "Bb5",
    "a6",
    "Ba4",
    "Nf6",
    "O-O",
    "Be7",
    "Re1",
    "b5",
)


def make_game(
    scores_cp: list[int],
    result: str,
    clock_seconds: list[int | None] | None = None,
    missing_eval_at: int | None = None,
    mate_at: int | None = None,
    mate_for: str = "white",
    mate_in: int = 2,
) -> chess.pgn.Game:
    if clock_seconds is None:
        clock_seconds = [1200] * len(scores_cp)
    game = chess.pgn.Game()
    game.headers.update(
        {
            "Event": "Test event",
            "Variant": "Standard",
            "Result": result,
            "White": "White player",
            "Black": "Black player",
            "WhiteTitle": "FM",
            "BlackTitle": "WGM",
            "TimeControl": "5400+30",
            "GameURL": "https://lichess.org/example",
        }
    )
    board = game.board()
    node = game
    for index, score_cp in enumerate(scores_cp):
        move = board.parse_san(SAN_MOVES[index])
        node = node.add_variation(move)
        if index == mate_at:
            mate_score = mate_in if mate_for == "white" else -mate_in
            node.comments.append(f"[%eval #{mate_score}]")
        elif index != missing_eval_at:
            node.comments.append(f"[%eval {score_cp / 100:.2f}]")
        if clock_seconds[index] is not None:
            seconds = clock_seconds[index]
            hours, remainder = divmod(seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            node.comments.append(f"[%clk {hours}:{minutes:02d}:{seconds:02d}]")
        board.push(move)
    return game


def summarize(game: chess.pgn.Game, game_number: int):
    pgn_text = game.accept(chess.pgn.StringExporter(headers=True, comments=True))
    parsed_game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert parsed_game is not None
    return summarize_game(
        parsed_game,
        source=Path("sample.pgn"),
        game_number=game_number,
        zeitnot_seconds=300,
    )


def test_threshold_cases_partition_games_and_find_case_two_all_win_floor():
    reached_win = summarize(make_game([50, 75, 250], "1-0"), 1)
    reached_draw = summarize(make_game([50, 75, 250], "1/2-1/2"), 2)
    reached_loss = summarize(make_game([50, 75, 250], "0-1"), 3)
    both_sides_reach = summarize(make_game([250, -300, 100], "0-1"), 4)
    below_k_win = summarize(make_game([50, 75, 150], "1-0"), 5)
    below_k_loss = summarize(make_game([50, 120, 100], "0-1"), 6)
    below_k_draw = summarize(make_game([50, 75, 90], "1/2-1/2"), 7)
    tied_peak = summarize(make_game([80, -80, 60], "1-0"), 8)

    row = calculate_threshold_rows(
        [
            reached_win,
            reached_draw,
            reached_loss,
            both_sides_reach,
            below_k_win,
            below_k_loss,
            below_k_draw,
            tied_peak,
        ],
        max_k=200,
        step_k=200,
    )[0]

    assert row["case1_games"] == 4
    assert row["case1_first_side_wins"] == 1
    assert row["case1_first_side_draws"] == 1
    assert row["case1_first_side_losses"] == 2
    assert row["case1_both_sides_crossed"] == 1
    assert row["case1_one_side_crossed_and_won"] == 1
    assert row["case1_one_side_crossed_and_won_pct"] == "25.000000"
    assert row["case2_games"] == 4
    assert row["case2_draws"] == 1
    assert row["case2_peak_side_wins"] == 1
    assert row["case2_peak_side_losses"] == 1
    assert row["case2_no_clear_peak"] == 1
    assert row["case2_all_wins_floor_cp"] == 121
    assert row["case2_all_wins_floor_games"] == 1
    assert row["normal_clock_case1_games"] == 3
    assert row["normal_clock_case1_one_side_crossed_and_won"] == 1
    assert row["normal_clock_case1_one_side_crossed_and_won_pct"] == "33.333333"


def test_low_clock_at_first_threshold_crossing_is_separated():
    game = make_game(
        [50, 75, 250],
        "1-0",
        clock_seconds=[1200, 1200, 240],
    )
    summary = summarize(game, 1)

    row = calculate_threshold_rows([summary], max_k=200, step_k=200)[0]

    assert row["case1_games"] == 1
    assert row["case1_clock_zeitnot"] == 1
    assert row["normal_clock_case1_games"] == 0


def test_stockfish_mate_overrides_recorded_result_for_all_thresholds():
    game = make_game(
        [50, 75, 250],
        "1/2-1/2",
        mate_at=2,
        mate_for="black",
        mate_in=2,
    )
    summary = summarize(game, 1)

    row = calculate_threshold_rows([summary], max_k=200, step_k=200)[0]

    assert summary.result == "1/2-1/2"
    assert summary.stockfish_mate_side == "black"
    assert summary.stockfish_mate_ply == 3
    assert summary.adjudicated_result == "0-1"
    assert row["case1_first_side_wins"] == 1
    assert row["case1_first_side_draws"] == 0


def test_syzygy_adjudication_override_replaces_pgn_result_and_keeps_source(tmp_path):
    game = summarize(make_game([50, 75, 250], "1/2-1/2"), 1)
    adjudications_path = tmp_path / "adjudications.csv"
    with adjudications_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=(
                "game_number",
                "pgn_result",
                "first_decisive_source",
                "theoretical_winner",
                "decisive_ply",
                "syzygy_category",
                "adjudicated_result",
            ),
        )
        writer.writeheader()
        writer.writerow(
            {
                "game_number": 1,
                "pgn_result": "1/2-1/2",
                "first_decisive_source": "syzygy",
                "theoretical_winner": "black",
                "decisive_ply": 2,
                "syzygy_category": "loss",
                "adjudicated_result": "0-1",
            }
        )

    updated = apply_adjudication_overrides([game], adjudications_path)[0]

    assert updated.result == "1/2-1/2"
    assert updated.adjudicated_result == "0-1"
    assert updated.adjudication_source == "syzygy"
    assert updated.adjudication_ply == 2
    assert updated.syzygy_category == "loss"


def test_missing_mainline_evaluation_is_rejected():
    game = make_game([50, 75, 100], "1-0", missing_eval_at=1)

    with pytest.raises(ValueError, match="Evaluation Stockfish absente"):
        summarize(game, 1)


def test_pipeline_writes_game_csv_threshold_csv_and_html(tmp_path):
    game = make_game([50, 75, 250], "1-0")
    pgn_path = tmp_path / "input.pgn"
    pgn_path.write_text(
        game.accept(chess.pgn.StringExporter(headers=True, comments=True)),
        encoding="utf-8",
    )
    summaries = read_game_summaries(pgn_path, zeitnot_seconds=300)
    games_path = tmp_path / "games.csv"
    thresholds_path = tmp_path / "thresholds.csv"
    report_path = tmp_path / "report.html"

    from echecs_solver.game_stats import write_game_summaries, write_threshold_rows

    write_game_summaries(games_path, summaries)
    rows = calculate_threshold_rows(summaries, max_k=200, step_k=100)
    write_threshold_rows(thresholds_path, rows)
    build_game_report(games_path, thresholds_path, report_path, 200, 100, 300)

    with games_path.open(encoding="utf-8", newline="") as stream:
        game_rows = list(csv.DictReader(stream))
    with thresholds_path.open(encoding="utf-8", newline="") as stream:
        threshold_rows = list(csv.DictReader(stream))
    assert len(game_rows) == 1
    assert game_rows[0]["result"] == "1-0"
    assert game_rows[0]["adjudicated_result"] == "1-0"
    assert len(threshold_rows) == 2
    assert report_path.exists()
    report = report_path.read_text(encoding="utf-8")
    assert "Plotly.newPlot" in report
    assert "Un seul camp atteint k et gagne" in report
