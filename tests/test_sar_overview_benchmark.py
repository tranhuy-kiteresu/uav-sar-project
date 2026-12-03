from scripts.run_sar_overview_benchmark import summarize


def test_benchmark_uses_separate_denominators_for_search_and_return():
    rows = [
        dict(detected=8, targets=8, completed=True, all_detected_s=80, elapsed_s=100),
        dict(detected=8, targets=8, completed=False, all_detected_s=50, elapsed_s=60),
        dict(detected=2, targets=8, completed=False, all_detected_s=None, elapsed_s=120),
        dict(detected=0, targets=8, completed=False, all_detected_s=None, elapsed_s=0),
    ]
    group = summarize(rows)
    assert group["mean_detected"] == 4.5
    assert group["mean_targets"] == 8
    assert group["completed"] == 1
    assert group["mean_completed_s"] == 100
    assert group["mean_all_detected_s"] == 65
    no_success = summarize(rows[2:])
    assert no_success["mean_completed_s"] is None
    assert no_success["mean_all_detected_s"] is None
