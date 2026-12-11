import csv
import random
import sys
import chess
import chess.engine
import chess.pgn

from echecs_solver import analyze_lichess
from echecs_solver import benchmark
from echecs_solver import score_positions
from echecs_solver import sample_positions
from echecs_solver.unique_positions import position_key
from echecs_solver.sample_positions import keep_game, sample_game
from echecs_solver.report import build_report
from echecs_solver.benchmark import classify_principal_variation, write_threshold_report
from echecs_solver.analyze_lichess import iter_ten_piece_positions


def test_finds_every_position_with_ten_pieces():
    board = chess.Board("r2q2k1/p5p1/8/4p3/8/8/4R3/KNBQ4 w - - 0 1")
    game = chess.pgn.Game.from_board(board)
    node = game.add_variation(chess.Move.from_uci("e2e5"))
    node = node.add_variation(chess.Move.from_uci("g8h8"))
    node.add_variation(chess.Move.from_uci("e5e6"))

    found = list(iter_ten_piece_positions(game))

    assert [ply for _, ply in found] == [1, 2, 3]
    assert all(position.occupied.bit_count() == 10 for position, _ in found)


def test_cli_writes_each_position_with_the_game_result(tmp_path, monkeypatch):
    board = chess.Board("r2q2k1/p5p1/8/4p3/8/8/4R3/KNBQ4 w - - 0 1")
    game = chess.pgn.Game.from_board(board)
    game.headers.update(
        {
            "LichessURL": "https://lichess.org/example",
            "White": "Alice",
            "Black": "Bob",
            "Result": "1-0",
        }
    )
    node = game.add_variation(chess.Move.from_uci("e2e5"))
    node = node.add_variation(chess.Move.from_uci("g8h8"))
    node.add_variation(chess.Move.from_uci("e5e6"))
    pgn_file = tmp_path / "game.pgn"
    pgn_file.write_text(game.accept(chess.pgn.StringExporter()), encoding="utf-8")
    output = tmp_path / "results.csv"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "sys.argv",
        ["analyze_lichess", "--pgn", str(pgn_file), "--output", str(output)],
    )
    analyze_lichess.main()

    with output.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 3
    assert all(row["result"] == "1-0" for row in rows)
    assert all(row["lichess_url"] == "https://lichess.org/example" for row in rows)
    assert [row["ply"] for row in rows] == ["1", "2", "3"]
    assert "score_white_cp" not in rows[0]


def test_score_positions_adds_stockfish_column_without_changing_input(tmp_path, monkeypatch):
    input_file = tmp_path / "positions.csv"
    output_file = tmp_path / "scored.csv"
    input_file.write_text(
        "fen,result,white,black,move_number,score_white_cp\n"
        '"4k3/8/8/8/8/8/8/Q3K3 w - - 0 1",1-0,Alice,Bob,40,700\n',
        encoding="utf-8",
    )
    original_input = input_file.read_text(encoding="utf-8")

    class FakeOracle:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def analyse(self, board):
            assert board.is_valid()
            return {
                "score": chess.engine.PovScore(chess.engine.Cp(875), chess.WHITE),
                "pv": [chess.Move.from_uci("a1a2")],
            }

    monkeypatch.setattr(score_positions, "Oracle", FakeOracle)
    monkeypatch.setattr(
        sys,
        "argv",
        ["score_positions", "--input", str(input_file), "--output", str(output_file)],
    )

    score_positions.main()

    with output_file.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["score_white_cp"] == "700"
    assert rows[0]["analysis_score_white_cp"] == "875"
    assert rows[0]["score_mate_white"] == ""
    assert rows[0]["pv_uci"] == "a1a2"
    assert rows[0]["result"] == "1-0"
    assert input_file.read_text(encoding="utf-8") == original_input


def test_position_key_ignores_fen_move_counters():
    first = "8/8/8/8/8/8/4k3/4K3 w - - 0 1"
    same_position_later = "8/8/8/8/8/8/4k3/4K3 w - - 12 77"

    assert position_key(first) == position_key(same_position_later)


def test_sample_game_spreads_positions_and_weights_back_to_full_game():
    rows = [{"ply": str(ply)} for ply in range(1, 13)]

    sampled = sample_game(rows, 5, random.Random(0))

    assert len(sampled) == 5
    assert sum(int(row["sample_weight"]) for row in sampled) == len(rows)
    assert len({row["ply"] for row in sampled}) == 5
    assert [int(row["ply"]) for row in sampled] == sorted(int(row["ply"]) for row in sampled)


def test_sample_game_keeps_all_short_games_with_unit_weights():
    rows = [{"ply": "1"}, {"ply": "3"}]

    sampled = sample_game(rows, 5, random.Random(0))

    assert [row["sample_weight"] for row in sampled] == ["1", "1"]


def test_sample_game_sums_existing_weights_when_reducing_to_one_position():
    rows = [{"ply": "1", "sample_weight": "7"}, {"ply": "9", "sample_weight": "13"}]

    sampled = sample_game(rows, 1, random.Random(0))

    assert len(sampled) == 1
    assert sampled[0]["sample_weight"] == "20"


def test_keep_game_is_reproducible_and_stratified():
    rows = [
        {"source": "month.pgn", "game_number": str(number), "result": result, "move_number": "45"}
        for result in ("1-0", "0-1", "1/2-1/2")
        for number in range(1000)
    ]

    first_pass = [keep_game(row, 0, 0.8) for row in rows]
    second_pass = [keep_game(row, 0, 0.8) for row in rows]

    assert first_pass == second_pass
    for offset in range(0, len(rows), 1000):
        assert 750 <= sum(first_pass[offset:offset + 1000]) <= 850


def test_sampler_preserves_existing_weight_column_once(tmp_path, monkeypatch):
    input_file = tmp_path / "weighted.csv"
    output_file = tmp_path / "reduced.csv"
    input_file.write_text(
        "source,game_number,ply,result,move_number,sample_weight\n"
        "month.pgn,1,80,1-0,40,3\n"
        "month.pgn,1,81,1-0,41,7\n"
        "month.pgn,2,90,0-1,55,4\n"
        "month.pgn,2,91,0-1,56,6\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sample_positions",
            "--input",
            str(input_file),
            "--output",
            str(output_file),
            "--max-per-game",
            "1",
            "--game-fraction",
            "1",
        ],
    )

    sample_positions.main()

    with output_file.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        assert reader.fieldnames.count("sample_weight") == 1
    assert len(rows) == 2
    assert sum(float(row["sample_weight"]) for row in rows) == 20


def test_report_builds_html_from_scored_csv(tmp_path):
    input_file = tmp_path / "scored.csv"
    output_file = tmp_path / "report.html"
    input_file.write_text(
        "result,white,black,move_number,score_white_cp,sample_weight\n"
        "1-0,Alice,Bob,40,250,2\n"
        "0-1,Carol,Dave,55,-180,1\n",
        encoding="utf-8",
    )

    rows = build_report(input_file, output_file)

    assert rows == 2
    assert output_file.exists()
    assert "Plotly.newPlot" in output_file.read_text(encoding="utf-8")


def test_benchmark_detects_mate_from_single_analysis():
    board = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")

    result = classify_principal_variation(board, "", 0, None)

    assert result == ("mate", "white", "", 0)


def test_benchmark_uses_syzygy_net_wdl_for_winner():
    board = chess.Board("4k3/8/8/8/8/8/8/Q3K3 b - - 0 1")

    class Tablebase:
        def get_wdl(self, position):
            return -2

    result = classify_principal_variation(board, "", None, Tablebase())

    assert result == ("syzygy", "white", "win", 0)


def test_benchmark_does_not_count_cursed_wdl_as_a_win():
    board = chess.Board("4k3/8/8/8/8/8/8/Q3K3 b - - 0 1")

    class Tablebase:
        def get_wdl(self, position):
            return -1

    result = classify_principal_variation(board, "", None, Tablebase())

    assert result == ("syzygy", "draw", "draw", 0)


def test_benchmark_only_probes_wdl_after_zeroing_move():
    board = chess.Board("4k3/8/8/8/8/8/8/Q3K3 b - - 1 1")

    class Tablebase:
        def get_wdl(self, position):
            raise AssertionError("WDL must not be probed before a zeroing move")

    result = classify_principal_variation(board, "", None, Tablebase())

    assert result == ("other", "unknown", "", 0)


def test_benchmark_finds_syzygy_along_principal_variation():
    board = chess.Board("4k3/p7/8/8/8/3q4/4R1n1/4K3 w - - 0 1")
    move = chess.Move.from_uci("e2g2")

    class Tablebase:
        def get_wdl(self, position):
            if position.occupied.bit_count() > 5:
                return None
            assert position.occupied.bit_count() == 5
            return -2

    result = classify_principal_variation(board, move.uci(), None, Tablebase())

    assert result == ("syzygy", "white", "win", 1)


def test_benchmark_stops_at_end_of_principal_variation_without_playing_more():
    board = chess.Board()
    move = chess.Move.from_uci("e2e4")
    result = classify_principal_variation(board, move.uci(), None, None)

    assert result == ("other", "unknown", "", 1)


def test_threshold_report_writes_interactive_html(tmp_path):
    thresholds = tmp_path / "thresholds.csv"
    report = tmp_path / "thresholds.html"
    thresholds.write_text(
        "k_cp,simulated_win_rate,wilson95_lower,effective_n\n"
        "100,0.98,0.95,150\n"
        "200,1.00,0.98,120\n",
        encoding="utf-8",
    )

    write_threshold_report(thresholds, report, 0.99, None)

    assert report.exists()
    assert "Plotly.newPlot" in report.read_text(encoding="utf-8")


def test_benchmark_reuses_saved_pv_without_starting_stockfish(tmp_path, monkeypatch):
    input_file = tmp_path / "scored_with_pv.csv"
    output_file = tmp_path / "benchmark.csv"
    threshold_file = tmp_path / "thresholds.csv"
    table_dir = tmp_path / "syzygy"
    table_dir.mkdir()
    (table_dir / "KQvK.rtbw").touch()
    input_file.write_text(
        "fen,result,source,game_number,score_white_cp,score_mate_white,pv_uci\n"
        '"r2q2k1/p5p1/8/4p3/8/8/4R3/KNBQ4 w - - 0 1",1-0,month.pgn,1,125,,\n',
        encoding="utf-8",
    )

    class FakeTablebase:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    def unexpected_oracle(*args, **kwargs):
        raise AssertionError("saved PV must bypass Stockfish")

    monkeypatch.setattr(benchmark, "Oracle", unexpected_oracle)
    monkeypatch.setattr(benchmark.chess.syzygy, "open_tablebase", lambda _: FakeTablebase())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmark",
            "--input",
            str(input_file),
            "--output",
            str(output_file),
            "--thresholds",
            str(threshold_file),
            "--syzygy",
            str(table_dir),
            "--max-k",
            "1",
            "--step-k",
            "1",
            "--min-effective-n",
            "1",
        ],
    )

    benchmark.main()

    with output_file.open(encoding="utf-8", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["score_white_cp"] == "125"
    assert row["pv_uci"] == ""
    assert row["termination"] == "other"