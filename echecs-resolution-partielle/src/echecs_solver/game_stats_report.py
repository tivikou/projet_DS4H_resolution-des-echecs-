"""Construit le rapport visuel des statistiques par partie."""
import csv
from pathlib import Path


def build_game_report(
    games_path: Path,
    thresholds_path: Path,
    output_path: Path,
    max_k: int,
    step_k: int,
    zeitnot_seconds: float,
) -> None:
    if output_path.resolve() in {games_path.resolve(), thresholds_path.resolve()}:
        raise ValueError("Le rapport doit avoir un chemin different des CSV")

    with games_path.open(encoding="utf-8-sig", newline="") as games_file:
        games = list(csv.DictReader(games_file))
    with thresholds_path.open(encoding="utf-8-sig", newline="") as thresholds_file:
        thresholds = list(csv.DictReader(thresholds_file))
    if not games:
        raise ValueError("Le CSV des parties est vide")
    if not thresholds:
        raise ValueError("Le CSV des seuils est vide")

    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    k_values = [int(row["k_cp"]) for row in thresholds]
    figure = make_subplots(
        rows=2,
        cols=2,
        specs=[[{"secondary_y": True}, {}], [{}, {"secondary_y": True}]],
        subplot_titles=(
            "Cas 1 · résultat du premier camp à atteindre k",
            "Cas 2 · résultat sans franchissement de k",
            "Avantage maximal par partie et résultat retenu",
            "Cas 2 · avantage minimal observé pour 100 % de victoires",
        ),
        vertical_spacing=0.15,
        horizontal_spacing=0.12,
    )

    case1_series = (
        ("case1_first_side_wins_pct", "Le premier camp gagne"),
        ("case1_first_side_draws_pct", "Nulle"),
        ("case1_first_side_losses_pct", "Le premier camp perd"),
    )
    for field, name in case1_series:
        figure.add_trace(
            go.Scatter(
                x=k_values,
                y=[float(row[field]) / 100 if row[field] else None for row in thresholds],
                mode="lines",
                name=name,
                customdata=[[int(row["case1_games"])] for row in thresholds],
                hovertemplate=(
                    "k=%{x} cp<br>parties dans le cas 1=%{customdata[0]}"
                    "<br>sous-cas=%{y:.1%}<extra>%{fullData.name}</extra>"
                ),
            ),
            row=1,
            col=1,
            secondary_y=False,
        )
    normal_case1_series = (
        ("normal_clock_case1_first_side_wins_pct", "Horloges normales · le premier camp gagne"),
        ("normal_clock_case1_first_side_draws_pct", "Horloges normales · nulle"),
        ("normal_clock_case1_first_side_losses_pct", "Horloges normales · le premier camp perd"),
    )
    for field, name in normal_case1_series:
        figure.add_trace(
            go.Scatter(
                x=k_values,
                y=[float(row[field]) / 100 if row[field] else None for row in thresholds],
                mode="lines",
                line={"dash": "dash"},
                name=name,
                customdata=[[int(row["normal_clock_case1_games"])] for row in thresholds],
                hovertemplate=(
                    "k=%{x} cp<br>parties, horloges normales=%{customdata[0]}"
                    "<br>sous-cas=%{y:.1%}<extra>%{fullData.name}</extra>"
                ),
            ),
            row=1,
            col=1,
            secondary_y=False,
        )
    one_side_win_series = (
        (
            "case1_one_side_crossed_and_won_pct",
            "case1_one_side_crossed_and_won",
            "case1_games",
            "Un seul camp atteint k et gagne",
        ),
        (
            "normal_clock_case1_one_side_crossed_and_won_pct",
            "normal_clock_case1_one_side_crossed_and_won",
            "normal_clock_case1_games",
            "Horloges normales · un seul camp atteint k et gagne",
        ),
    )
    for field, count_field, games_field, name in one_side_win_series:
        figure.add_trace(
            go.Scatter(
                x=k_values,
                y=[float(row[field]) / 100 if row[field] else None for row in thresholds],
                mode="lines",
                line={"dash": "dashdot"},
                name=name,
                customdata=[
                    [int(row[games_field]), int(row[count_field])]
                    for row in thresholds
                ],
                hovertemplate=(
                    "k=%{x} cp<br>parties dans le cas 1=%{customdata[0]}"
                    "<br>parties concernées=%{customdata[1]}"
                    "<br>part des parties du cas 1=%{y:.1%}<extra>%{fullData.name}</extra>"
                ),
            ),
            row=1,
            col=1,
            secondary_y=False,
        )
    figure.add_trace(
        go.Scatter(
            x=k_values,
            y=[float(row["case1_pct_of_all"]) / 100 for row in thresholds],
            mode="lines",
            line={"dash": "dot"},
            name="Part des parties avec seuil atteint",
            hovertemplate="k=%{x} cp<br>part de toutes les parties=%{y:.1%}<extra></extra>",
        ),
        row=1,
        col=1,
        secondary_y=True,
    )

    case2_series = (
        ("case2_draws_pct", "Nulle"),
        ("case2_peak_side_wins_pct", "Le camp au plus grand avantage gagne"),
        ("case2_peak_side_losses_pct", "Le camp au plus grand avantage perd"),
        ("case2_no_clear_peak_pct", "Pas de camp clairement en tête"),
    )
    for field, name in case2_series:
        figure.add_trace(
            go.Scatter(
                x=k_values,
                y=[float(row[field]) / 100 if row[field] else None for row in thresholds],
                mode="lines",
                name=name,
                customdata=[[int(row["case2_games"])] for row in thresholds],
                hovertemplate=(
                    "k=%{x} cp<br>parties dans le cas 2=%{customdata[0]}"
                    "<br>sous-cas=%{y:.1%}<extra>%{fullData.name}</extra>"
                ),
            ),
            row=1,
            col=2,
        )
    normal_case2_series = (
        ("normal_clock_case2_draws_pct", "Horloges normales · nulle"),
        ("normal_clock_case2_peak_side_wins_pct", "Horloges normales · le camp en tête gagne"),
        ("normal_clock_case2_peak_side_losses_pct", "Horloges normales · le camp en tête perd"),
        ("normal_clock_case2_no_clear_peak_pct", "Horloges normales · pas de camp clairement en tête"),
    )
    for field, name in normal_case2_series:
        figure.add_trace(
            go.Scatter(
                x=k_values,
                y=[float(row[field]) / 100 if row[field] else None for row in thresholds],
                mode="lines",
                line={"dash": "dash"},
                name=name,
                customdata=[[int(row["normal_clock_case2_games"])] for row in thresholds],
                hovertemplate=(
                    "k=%{x} cp<br>parties, horloges normales=%{customdata[0]}"
                    "<br>sous-cas=%{y:.1%}<extra>%{fullData.name}</extra>"
                ),
            ),
            row=1,
            col=2,
        )

    result_labels = (
        ("1-0", "Victoire blanche retenue"),
        ("1/2-1/2", "Nulle retenue"),
        ("0-1", "Victoire noire retenue"),
    )
    for result, label in result_labels:
        peaks = [
            min(int(row["peak_advantage_cp"]), max_k)
            for row in games
            if row["adjudicated_result"] == result
        ]
        figure.add_trace(
            go.Histogram(
                x=peaks,
                name=label,
                xbins={"start": 0, "end": max_k + step_k, "size": step_k},
                hovertemplate="avantage maximal=%{x} cp<br>parties=%{y}<extra>%{fullData.name}</extra>",
            ),
            row=2,
            col=1,
        )

    floor_fields = (
        ("case2_all_wins_floor_cp", "Toutes les parties · seuil observé"),
        ("normal_clock_case2_all_wins_floor_cp", "Horloges normales · seuil observé"),
    )
    for field, name in floor_fields:
        figure.add_trace(
            go.Scatter(
                x=k_values,
                y=[int(row[field]) if row[field] else None for row in thresholds],
                mode="lines+markers",
                name=name,
                customdata=[
                    [
                        int(row["case2_all_wins_floor_games"])
                        if field == "case2_all_wins_floor_cp"
                        else int(row["normal_clock_case2_all_wins_floor_games"])
                    ]
                    for row in thresholds
                ],
                hovertemplate=(
                    "k=%{x} cp<br>avantage minimal=%{y} cp"
                    "<br>parties gagnantes dans cette tranche=%{customdata[0]}<extra></extra>"
                ),
            ),
            row=2,
            col=2,
            secondary_y=False,
        )

    figure.add_trace(
        go.Scatter(
            x=k_values,
            y=[int(row["case2_all_wins_floor_games"]) for row in thresholds],
            mode="lines",
            line={"dash": "dot"},
            name="Nombre de parties au-dessus du seuil",
            hovertemplate="k=%{x} cp<br>parties=%{y}<extra></extra>",
        ),
        row=2,
        col=2,
        secondary_y=True,
    )

    figure.update_layout(
        title=(
            f"Statistiques par partie · {len(games):,} parties · "
            f"zeitnot : moins de {zeitnot_seconds:g} s"
        ),
        template="plotly_white",
        height=1000,
        barmode="overlay",
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.1},
    )
    figure.update_xaxes(title_text="Seuil k (centipions)", row=1, col=1)
    figure.update_yaxes(title_text="Pourcentage dans le cas 1", tickformat=".0%", range=[0, 1], row=1, col=1)
    figure.update_yaxes(
        title_text="Part de toutes les parties",
        tickformat=".0%",
        range=[0, 1],
        row=1,
        col=1,
        secondary_y=True,
    )
    figure.update_xaxes(title_text="Seuil k (centipions)", row=1, col=2)
    figure.update_yaxes(title_text="Pourcentage dans le cas 2", tickformat=".0%", range=[0, 1], row=1, col=2)
    figure.update_xaxes(title_text=f"Avantage maximal (cp, plafonne a {max_k})", row=2, col=1)
    figure.update_yaxes(title_text="Nombre de parties", row=2, col=1)
    figure.update_xaxes(title_text="Seuil k (centipions)", row=2, col=2)
    figure.update_yaxes(title_text="Avantage minimal (cp)", row=2, col=2)
    figure.update_yaxes(title_text="Nombre de parties gagnantes", row=2, col=2, secondary_y=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(output_path, full_html=True, include_plotlyjs=True, config={"responsive": True})
