from datetime import date, timedelta

from kqtrueskill.scenes import Play, play_scenes

D0 = date(2026, 1, 1)


def _locals(pid, cabinet, n, extra=()):
    """n weekly casual nights for pid on cabinet, with a few regulars who claim the cabinet's scene."""
    return [Play(D0 + timedelta(days=7 * i), [pid, *extra], cabinet) for i in range(n)]


def test_stale_hivemind_scene_gives_way_to_home_play():
    regulars = [10, 11, 12]
    hm = {1: "LOU", 10: "DFW", 11: "DFW", 12: "DFW"}
    scene, why = play_scenes(_locals(1, "kqntx", 12, regulars), hm)
    assert scene[1] == "DFW" and why[1]["hivemind"] == "LOU" and why[1]["days"] == 12
    assert scene[10] == "DFW" and 10 not in why


def test_travel_events_are_not_home_play():
    # a NYC field drawn from five scenes: the PHL player's days there don't make them NYC
    hm = {1: "PHL", 2: "NYC", 3: "BMOR", 4: "DC", 5: "SF"}
    games = [Play(D0 + timedelta(days=30 * i + j), [1, 2, 3, 4, 5], f"coro{j}", f"Coronation {i}", "nyc")
             for i in range(8) for j in range(2)]
    scene, why = play_scenes(games, hm)
    assert scene[1] == "PHL" and not why


def test_a_few_home_days_are_not_enough():
    hm = {1: "SEA", 10: "PDX", 11: "PDX", 12: "PDX"}
    scene, why = play_scenes(_locals(1, "groundkontrol", 5, [10, 11, 12]) * 4, hm)
    assert scene[1] == "SEA" and not why
