"""Oracle Stockfish : score en centipions du point de vue des Blancs."""
import chess
import chess.engine

MATE = 100_000  # valeur attribuée à un mat forcé


class Oracle:
    def __init__(
        self,
        path: str = "stockfish",
        depth: int | None = 14,
        threads: int = 1,
        hash_mb: int = 128,
        time_limit: float | None = None,
    ):
        self.engine = chess.engine.SimpleEngine.popen_uci(path)
        self.engine.configure({"Threads": threads, "Hash": hash_mb})
        if depth is None:
            if time_limit is None or time_limit <= 0:
                raise ValueError("time_limit doit être positif quand depth=None")
            self.limit = chess.engine.Limit(time=time_limit)
        else:
            self.limit = chess.engine.Limit(depth=depth)

    def cp(self, board: chess.Board) -> int:
        return self.analyse(board)["score"].white().score(mate_score=MATE)

    def analyse(self, board: chess.Board) -> dict:
        return self.engine.analyse(board, self.limit)

    def best_move(self, board: chess.Board) -> chess.Move | None:
        return self.engine.play(board, self.limit).move

    def close(self) -> None:
        self.engine.quit()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
