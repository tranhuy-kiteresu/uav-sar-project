from pathlib import Path


def test_target_benchmark_pairs_only_matching_successes(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from run_sar_target_benchmark import paired_time, summarize

    reference = [10, 40, 30, None, None]
    challenger = [5, 50, None, 20, None]
    rows = [
        dict(map_id=f"SAR-{index:04d}", strategy=strategy, time_at_target_s=time,
             detected=5 if time is not None else 1, returned=True,
             all_found_and_returned=index == 0, elapsed_s=90)
        for strategy, times in (("sweep", reference), ("priority", challenger))
        for index, time in enumerate(times)
    ]
    result = paired_time(rows, "sweep", "priority", samples=100, seed=42)
    assert result["pairs"] == 5 and result["both"] == 2
    assert result["only_baseline"] == result["only_challenger"] == result["neither"] == 1
    assert result["mean_delta_s"] == 2.5
    assert result["baseline_faster"] == result["challenger_faster"] == 1

    group = summarize([row for row in rows if row["strategy"] == "priority"])
    assert group["maps"] == 5 and group["reached"] == 3
    assert group["mean_time_at_target_s"] == 25
    assert group["all_found_and_returned"] == 1 and group["mean_full_return_s"] == 90
