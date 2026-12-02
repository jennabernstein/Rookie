import pytest

from engine.compare import compare_players
from engine.data import find_player


# --- Player lookup -----------------------------------------------------------

def test_find_player_ignores_case_and_accents(players):
    assert find_player("zoë ángel", players)["PLAYER_ID"] == 4
    assert find_player("ZOE ANGEL", players)["PLAYER_ID"] == 4


def test_find_player_partial_name(players):
    assert find_player("bench", players)["PLAYER_NAME"] == "Bench Guy"


def test_find_player_ambiguous_name_is_an_error(players):
    with pytest.raises(ValueError, match="several players"):
        find_player("zoe", players)


def test_find_player_unknown_name_is_an_error(players):
    with pytest.raises(ValueError, match="No player found"):
        find_player("Michael Jordan", players)


# --- Comparisons -------------------------------------------------------------

def test_clear_edge_picks_higher_projection(players, logs):
    result = compare_players("Steady Star", "Bench Guy", players, logs)
    assert result["pick"] == "Steady Star"
    assert result["verdict"] == "clear edge"


def test_toss_up_prefers_the_steadier_player(players, logs):
    # Projections: Steady 33.5 vs Boom Bust 0.6*34.2 + 0.4*35.0 = 34.5
    # Boom Bust leads by 1.0 (< 1.5 margin), so the steadier player gets the nod.
    result = compare_players("Steady Star", "Boom Bust", players, logs)
    assert result["verdict"] == "toss-up"
    assert result["pick"] == "Steady Star"


def test_order_of_players_does_not_change_the_pick(players, logs):
    ab = compare_players("Steady Star", "Bench Guy", players, logs)
    ba = compare_players("Bench Guy", "Steady Star", players, logs)
    assert ab["pick"] == ba["pick"]
    assert ab["margin"] == ba["margin"]


def test_projection_blends_season_and_recent(players, logs):
    profile = compare_players("Bench Guy", "Steady Star", players, logs)["players"]["Bench Guy"]
    assert profile["season_fpts"] == 12.3
    assert profile["recent_fpts"] == 25.0
    assert profile["projection"] == round(0.6 * 12.3 + 0.4 * 25.0, 1)  # 17.4
    assert profile["trend_label"] == "heating up"


def test_consistency_factor_favors_lower_swing(players, logs):
    result = compare_players("Steady Star", "Boom Bust", players, logs)
    consistency = next(f for f in result["factors"] if f["factor"].startswith("Consistency"))
    assert consistency["winner"] == "Steady Star"


def test_player_without_recent_games_uses_season_only(players, logs):
    # Zoë Ángel has no game logs.
    profile = compare_players("Zoë Ángel", "Steady Star", players, logs)["players"]["Zoë Ángel"]
    assert profile["recent_fpts"] == profile["season_fpts"]
    assert profile["consistency_spread"] is None


def test_same_player_twice_is_an_error(players, logs):
    with pytest.raises(ValueError, match="two different"):
        compare_players("Steady Star", "steady star", players, logs)


# --- Real data sanity check ---------------------------------------------------

def test_real_data_loads_and_compares():
    from engine.data import load_players
    real = load_players()
    assert len(real) > 300
    assert real["FPTS"].notna().all()
    top_two = real.nlargest(2, "FPTS")["PLAYER_NAME"].tolist()
    result = compare_players(*top_two)
    assert result["pick"] in top_two
