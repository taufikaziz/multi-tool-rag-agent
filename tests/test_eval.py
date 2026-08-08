from app.eval.metrics import compute_metrics
from app.eval.experiment import LocalExperimentTracker


def test_metrics_grounded_and_high():
    query = "annual leave policy?"
    context = "Employees get 20 days of paid annual leave per year. Request via HR portal."
    answer = "Employees get 20 days of paid annual leave per year, per the HR portal."
    gt = "Employees get 20 days of paid annual leave per year."
    m = compute_metrics(query, [context], answer, gt)
    assert m.faithfulness > 0.8
    assert m.context_precision > 0.5
    assert m.context_recall > 0.8
    assert 0.0 <= m.overall <= 1.0


def test_metrics_low_faithfulness_for_off_answer():
    query = "how many leave days?"
    context = "Budget approval is required above 2500 USD."
    answer = "The answer is 42 and nothing else matters."
    m = compute_metrics(query, [context], answer, None)
    assert m.faithfulness < 0.35
    assert 0.0 <= m.overall <= 1.0


def test_metrics_empty_inputs():
    m = compute_metrics("", [], "", None)
    assert m.overall == 0.0


def test_local_experiment_tracker(tmp_path):
    tracker = LocalExperimentTracker(str(tmp_path))
    run_id = tracker.log_run("eval-demo", {"top_k": 4}, {"overall": 0.9}, {"report": "x"})
    assert run_id
    assert (tmp_path / run_id / "params.json").exists()
    assert (tmp_path / run_id / "metrics.json").exists()
    assert (tmp_path / run_id / "artifacts" / "report.txt").exists()
    runs = tracker.list_runs(5)
    assert runs and runs[0]["run_id"] == run_id