import base64
import json
from pathlib import Path

import pytest

from filmflow import __version__
from filmflow.cli import main
from filmflow.config import FilmflowError
from filmflow.media import assemble
from filmflow.providers import fake
from filmflow.providers.base import Price, ProviderError
from filmflow.providers.fake import Fake


def run_json(project, capsys, *args):
    code = project.cli(*args)
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    return code, data, captured.err, captured.out


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert __version__ in captured.out
    assert captured.err == ""


def test_qa_json_uses_the_reports_for_each_take(project, monkeypatch, capsys):
    monkeypatch.setattr(fake, "_frame_size", lambda resolution, ratio: (160, 90))
    project.shot("zeta", checks=["faces"])
    project.shot("alpha")
    assert project.cli("run", "--next", "2", "--live") == 0
    capsys.readouterr()
    takes = [project.draft("alpha"), project.draft("zeta")]
    code, data, err, _ = run_json(project, capsys, "qa", *(take.id for take in takes), "--json")
    assert code == 0 and not err
    assert [row["take_id"] for row in data["takes"]] == [take.id for take in takes]
    for row in data["takes"]:
        path = Path(row["path"])
        assert path == project.root / project.state().take(row["take_id"]).qa
        report = json.loads(path.read_text())
        assert row["warnings"] == [warning["message"] for warning in report["warnings"]]
        assert row["metrics"] == report["metrics"]
    assert data["takes"][1]["warnings"] == ["Review face continuity manually"]


def test_sheet_json_includes_path_take_and_sample_times(fast, capsys):
    fast.shot()
    assert fast.cli("run", "intro", "--live") == 0
    capsys.readouterr()
    take_id = fast.draft().id
    code, data, err, _ = run_json(fast, capsys, "sheet", take_id, "--times", "0,0.25", "--json")
    path = Path(data["path"])
    assert code == 0 and not err
    assert path == fast.root / ".filmflow" / "qa" / take_id / "studio-a" / "contact.jpg"
    assert path.is_file()
    assert data == {"path": str(path), "take_id": take_id, "times": [0, 0.25]}


def test_review_json_includes_path_and_counts(fast, capsys):
    fast.shot()
    assert fast.cli("run", "intro", "--live") == 0
    capsys.readouterr()
    code, data, err, _ = run_json(fast, capsys, "review", "--json")
    path = Path(data["path"])
    assert code == 0 and not err
    assert path.name == "index.html" and fast.draft().id in path.read_text()
    assert data == {"path": str(path), "shot_count": 1, "take_count": 1}


def test_assemble_json_includes_cut_metadata_and_sends_progress_to_stderr(project, capsys, monkeypatch):
    monkeypatch.setattr(assemble, "DEFAULT_HEIGHT", 54)
    project.shot("zeta")
    project.shot("alpha", mode="chain", first=None, after="zeta")
    code, data, err, _ = run_json(project, capsys, "assemble", "--out", "cut.mp4", "--json")
    path = project.root / "cut.mp4"
    assert code == 0 and path.is_file()
    assert "Warning: alpha: using the planned keyframe from zeta" in err
    assert data == {"path": str(path), "duration": 1, "fps": 24, "size": [96, 54],
                    "shot_order": ["zeta", "alpha"]}


@pytest.mark.parametrize("args,message", [
    (["qa"], "required: TAKE"),
    (["sheet", "take", "--times", "wrong"], "argument --times"),
    (["review", "--batch", "0"], "argument --batch"),
    (["assemble", "--unknown"], "unrecognized arguments: --unknown"),
])
def test_media_json_argument_errors(args, message, capsys):
    with pytest.raises(SystemExit) as exc:
        main([*args, "--json"])
    assert exc.value.code == 2
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data.keys() == {"error"} and message in data["error"]
    assert captured.err == ""


@pytest.mark.parametrize("args", [["qa", "missing"], ["sheet", "missing"],
                                  ["review", "missing"], ["assemble", "--from", "missing"]])
def test_media_json_runtime_errors(project, args, capsys):
    code, data, _, _ = run_json(project, capsys, *args, "--json")
    assert code == 1
    assert data.keys() == {"error"} and "missing" in data["error"]


def test_status_json_manifest_order_all_and_stderr_warnings(fast, capsys, monkeypatch):
    fast.shot("zeta")
    fast.shot("alpha")
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    assert fast.cli("run", "zeta", "--live") == 0
    capsys.readouterr()

    # Add a sync conflict file so a warning is emitted to stderr, never stdout.
    (fast.root / "manifest.d").mkdir()
    (fast.root / "manifest.d" / "01.sync-conflict-copy.yaml").write_text("conflict", encoding="utf-8")

    code, data, err, _ = run_json(fast, capsys, "status", "--json")
    assert code == 0
    assert "sync conflict" in err
    assert data["machine"] == "studio-a"
    assert [shot["id"] for shot in data["shots"]] == ["zeta", "alpha"]
    zeta, alpha = data["shots"]
    assert set(zeta) == {"id", "status", "reason", "take_count", "latest_take_id", "cost", "currency", "draft_expiry"}
    assert zeta["status"] == "review"
    assert zeta["take_count"] == 1
    assert zeta["latest_take_id"] == fast.draft("zeta").id
    assert zeta["cost"] == 5.0
    assert zeta["currency"] == "CNY"
    assert zeta["draft_expiry"] is not None and zeta["draft_expiry"].endswith("Z")
    assert alpha["status"] == "todo"
    assert alpha["take_count"] == 0
    assert alpha["latest_take_id"] is None
    assert alpha["cost"] == 0.0
    assert alpha["draft_expiry"] is None

    code, full, err, _ = run_json(fast, capsys, "status", "--all", "--json")
    assert code == 0
    assert "sync conflict" in err
    assert len(full["shots"][0]["takes"]) == 1
    take_row = full["shots"][0]["takes"][0]
    assert set(take_row) == {"id", "kind", "status", "verdict", "cost", "orphan", "video"}
    assert take_row["id"] == fast.draft("zeta").id
    assert take_row["kind"] == "draft"
    assert take_row["status"] == "succeeded"
    assert take_row["verdict"] is None
    assert take_row["cost"] == 5.0
    assert take_row["orphan"] is False
    assert full["shots"][1]["takes"] == []


def test_ledger_and_due_json(fast, capsys, monkeypatch):
    fast.shot("intro")
    fast.shot("outro")
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(20 if res == "1080p" else 10, 1000000))

    code, empty_due, _, _ = run_json(fast, capsys, "due", "--json")
    assert code == 0
    assert empty_due == {"takes": []}

    code, initial_ledger, _, _ = run_json(fast, capsys, "ledger", "--json")
    assert code == 0
    assert set(initial_ledger) == {
        "currency", "total", "per_run_max", "drafts", "finals",
        "settled", "estimated", "reserved", "remaining", "by_day",
    }
    assert initial_ledger["currency"] == "CNY"
    assert initial_ledger["total"] == 100.0
    assert initial_ledger["per_run_max"] == 50.0
    assert initial_ledger["remaining"] == 100.0
    assert initial_ledger["by_day"] == {}

    assert fast.cli("run", "intro", "--live") == 0
    capsys.readouterr()

    code, due_data, _, _ = run_json(fast, capsys, "due", "--json")
    assert code == 0
    assert len(due_data["takes"]) == 1
    due_item = due_data["takes"][0]
    assert set(due_item) == {"take_id", "shot", "verdict", "expiry", "hours_remaining", "level"}
    assert due_item["take_id"] == fast.draft("intro").id
    assert due_item["shot"] == "intro"
    assert due_item["verdict"] is None
    assert due_item["expiry"].endswith("Z")
    assert due_item["level"] == "scheduled"

    assert fast.cli("decide", fast.draft("intro").id, "select") == 0
    assert fast.cli("quote", "--all-selected") == 0
    qid = next(iter(fast.state().quotes))
    assert fast.cli("promote", "--quote", qid, "--live", "--yes") == 0
    capsys.readouterr()

    # Create an uncertain take on outro to verify reserved funds appear in ledger.
    fast.settings["providers"]["fake"]["script"] = ["accept", "accept", "lost"]
    fast.save()
    monkeypatch.setattr(Fake, "list_recent", lambda *a: (_ for _ in ()).throw(ProviderError("uncertain", "incomplete")))
    assert fast.cli("run", "outro", "--live") == 1
    capsys.readouterr()

    code, ledger, _, _ = run_json(fast, capsys, "ledger", "--json")
    assert code == 0
    assert ledger["currency"] == "CNY"
    assert ledger["total"] == 100.0
    assert ledger["per_run_max"] == 50.0
    assert ledger["drafts"] == 5.0
    assert ledger["finals"] == 10.0
    assert ledger["settled"] == 15.0
    assert ledger["reserved"] == 5.0
    assert ledger["remaining"] == 80.0
    assert sum(ledger["by_day"].values()) == 15.0

    # Promoted draft is no longer due.
    code, after_promote_due, _, _ = run_json(fast, capsys, "due", "--json")
    assert code == 0
    assert after_promote_due == {"takes": []}


def test_preflight_and_dry_run_json_exclude_prompt_and_base64(fast, capsys, monkeypatch):
    sentinel_prompt = "SENTINEL_SECRET_PROMPT_PHRASE_42"
    fast.shot("opening", mode="first_last", last="frames/end.png")
    fast.shot("continuation", mode="chain", after="opening", first=None)
    (fast.root / "prompts" / "opening.txt").write_text(sentinel_prompt, encoding="utf-8")
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    start_b64 = base64.b64encode((fast.root / "frames" / "start.png").read_bytes()).decode("ascii")

    for argv in (("preflight", "opening", "--json"), ("run", "opening", "--json")):
        code, data, err, raw = run_json(fast, capsys, *argv)
        assert code == 0
        assert data["dry_run"] is True
        assert data["currency"] == "CNY"
        assert data["total_estimate"] == 5.0
        assert len(data["shots"]) == 1
        shot = data["shots"][0]
        assert set(shot) == {
            "id", "provider", "model", "mode", "seconds", "ratio", "audio",
            "resolution", "estimate", "first", "last", "prompt_path", "blocked",
        }
        assert shot["id"] == "opening"
        assert shot["provider"] == "fake"
        assert shot["model"] == "fake"
        assert shot["mode"] == "first_last"
        assert shot["seconds"] == 0.5
        assert shot["resolution"] == "480p"
        assert shot["estimate"] == 5.0
        assert shot["first"] == "frames/start.png"
        assert shot["last"] == "frames/end.png"
        assert shot["prompt_path"] == "prompts/opening.txt"
        assert shot["blocked"] is None
        assert sentinel_prompt not in raw and sentinel_prompt not in err
        assert "base64" not in raw.lower()
        assert "data:image" not in raw.lower()
        assert start_b64 not in raw
        assert not (fast.root / ".filmflow").exists()

    # Preflight across all shots reports ready and blocked shots together and exits non-zero.
    code, preflight_all, err, raw = run_json(fast, capsys, "preflight", "--json")
    assert code == 1
    assert preflight_all["dry_run"] is True
    assert preflight_all["total_estimate"] == 5.0
    assert "error" in preflight_all
    assert [s["id"] for s in preflight_all["shots"]] == ["opening", "continuation"]
    assert preflight_all["shots"][0]["blocked"] is None
    assert "opening" in preflight_all["shots"][1]["blocked"]
    assert sentinel_prompt not in raw and sentinel_prompt not in err

    # Dry-run with --next 2 plans opening and reports continuation as blocked.
    code, dry_next, err, raw = run_json(fast, capsys, "run", "--next", "2", "--json")
    assert code == 0
    assert dry_next["dry_run"] is True
    assert dry_next["total_estimate"] == 5.0
    assert [s["id"] for s in dry_next["shots"]] == ["opening", "continuation"]
    assert dry_next["shots"][0]["blocked"] is None
    assert "opening" in dry_next["shots"][1]["blocked"]
    assert "Blocked at continuation" in err
    assert sentinel_prompt not in raw and start_b64 not in raw


def test_live_run_decide_quote_and_promote_json(fast, capsys, monkeypatch):
    fast.shot("intro")
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(20 if res == "1080p" else 10, 1000000))

    code, run_data, err, _ = run_json(fast, capsys, "run", "intro", "--live", "--json")
    assert code == 0
    assert "submitted as" in err
    assert run_data["dry_run"] is False
    assert run_data["currency"] == "CNY"
    assert run_data["total_charge"] == 5.0
    assert run_data["total_reserved"] == 0.0
    assert len(run_data["takes"]) == 1
    draft_row = run_data["takes"][0]
    assert set(draft_row) == {"take_id", "shot", "kind", "status", "charge", "reserved", "video"}
    assert draft_row["take_id"] == fast.draft("intro").id
    assert draft_row["shot"] == "intro"
    assert draft_row["kind"] == "draft"
    assert draft_row["status"] == "succeeded"
    assert draft_row["charge"] == 5.0
    assert draft_row["reserved"] == 0.0
    assert draft_row["video"] is not None

    code, decided, err, _ = run_json(
        fast, capsys, "decide", draft_row["take_id"], "select", "--range", "0.1-0.4", "--reason", "good motion", "--json"
    )
    assert code == 0
    assert err == ""
    assert decided == {
        "take_id": draft_row["take_id"],
        "shot": "intro",
        "verdict": "select",
        "range": [0.1, 0.4],
        "reason": "good motion",
    }

    code, quoted, err, _ = run_json(fast, capsys, "quote", "--all-selected", "--json")
    assert code == 0
    assert err == ""
    assert set(quoted) == {"quote_id", "currency", "valid_until", "total_estimate", "items"}
    assert quoted["currency"] == "CNY"
    assert quoted["valid_until"].endswith("Z")
    assert quoted["total_estimate"] == 10.0
    assert len(quoted["items"]) == 1
    assert set(quoted["items"][0]) == {"shot", "take_id", "resolution", "seconds", "estimate", "draft_expiry"}
    assert quoted["items"][0]["shot"] == "intro"
    assert quoted["items"][0]["take_id"] == draft_row["take_id"]
    assert quoted["items"][0]["resolution"] == "1080p"
    assert quoted["items"][0]["estimate"] == 10.0

    # Dry-run promote
    code, promo_dry, _, _ = run_json(fast, capsys, "promote", "--quote", quoted["quote_id"], "--json")
    assert code == 0
    assert promo_dry["dry_run"] is True
    assert promo_dry["quote_id"] == quoted["quote_id"]
    assert promo_dry["currency"] == "CNY"
    assert promo_dry["total_estimate"] == 10.0
    assert len(promo_dry["shots"]) == 1
    assert promo_dry["shots"][0]["id"] == "intro"
    assert promo_dry["shots"][0]["from_draft"] == draft_row["take_id"]
    assert promo_dry["shots"][0]["resolution"] == "1080p"
    assert promo_dry["shots"][0]["estimate"] == 10.0
    assert promo_dry["shots"][0]["blocked"] is None

    # Live promote
    code, promo_live, err, _ = run_json(
        fast, capsys, "promote", "--quote", quoted["quote_id"], "--live", "--yes", "--json"
    )
    assert code == 0
    assert "submitted as" in err
    assert promo_live["dry_run"] is False
    assert promo_live["quote_id"] == quoted["quote_id"]
    assert promo_live["currency"] == "CNY"
    assert promo_live["total_charge"] == 10.0
    assert promo_live["total_reserved"] == 0.0
    assert len(promo_live["takes"]) == 1
    final_row = promo_live["takes"][0]
    assert set(final_row) == {"take_id", "shot", "from_draft", "kind", "status", "charge", "reserved", "video"}
    assert final_row["shot"] == "intro"
    assert final_row["from_draft"] == draft_row["take_id"]
    assert final_row["kind"] == "final"
    assert final_row["status"] == "succeeded"
    assert final_row["charge"] == 10.0
    assert final_row["reserved"] == 0.0
    assert final_row["video"] is not None


def test_resume_json_reconcile_assign_and_repair(fast, capsys, monkeypatch):
    fast.shot("intro")
    code, idle, err, _ = run_json(fast, capsys, "resume", "--json")
    assert code == 0
    assert err == ""
    assert idle == {"repaired": 0, "takes": [], "in_flight": 0, "total_charge": 0.0, "total_reserved": 0.0}

    fast.settings["providers"]["fake"]["script"] = ["lost"]
    fast.save()
    original_list = Fake.list_recent
    monkeypatch.setattr(Fake, "list_recent", lambda *a: (_ for _ in ()).throw(ProviderError("uncertain", "incomplete")))
    assert fast.cli("run", "intro", "--live") == 1
    capsys.readouterr()

    take = fast.draft("intro")
    code, still_open, err, _ = run_json(fast, capsys, "resume", "--json")
    assert code == 1
    assert "uncertain" in err
    assert still_open["repaired"] == 0
    assert still_open["in_flight"] == 1
    assert len(still_open["takes"]) == 1
    assert still_open["takes"][0]["take_id"] == take.id
    assert still_open["takes"][0]["status"] == "uncertain"

    monkeypatch.setattr(Fake, "list_recent", original_list)
    task_id = next(iter(fast.state().adapter("fake")._read()["tasks"]))
    code, resolved, err, _ = run_json(fast, capsys, "resume", "--assign", take.id, task_id, "--json")
    assert code == 0
    assert "succeeded" in err
    assert resolved["repaired"] == 0
    assert resolved["in_flight"] == 0
    assert len(resolved["takes"]) == 1
    assert resolved["takes"][0]["take_id"] == take.id
    assert resolved["takes"][0]["status"] == "succeeded"
    assert resolved["takes"][0]["orphan"] is False

    # Corrupt line repair
    with fast.state().own_log.open("ab") as handle:
        handle.write(b"{corrupt\n")
    code, repaired, err, _ = run_json(fast, capsys, "resume", "--repair", "--json")
    assert code == 0
    assert "Quarantined 1" in err
    assert repaired == {"repaired": 1, "takes": [], "in_flight": 0, "total_charge": 0.0, "total_reserved": 0.0}


def test_errors_with_json_flag(fast, tmp_path, capsys, monkeypatch):
    # Missing project root
    empty = tmp_path / "no-project"
    empty.mkdir()
    code = main(["--root", str(empty), "status", "--json"])
    captured = capsys.readouterr()
    assert code == 1
    assert json.loads(captured.out) == {"error": f"No filmflow.yaml in {empty.resolve()}"}
    assert captured.err == ""

    fast.shot("one")
    fast.shot("two")
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))

    cases = [
        ("preflight", "missing", "--json"),
        ("run", "two", "--json"),
        ("run", "one", "--max-spend", "1", "--json"),
        ("promote", "--quote", "Q-missing", "--json"),
        ("quote", "--all-selected", "--json"),
        ("decide", "T-missing", "select", "--json"),
    ]
    for argv in cases:
        code, data, _, _ = run_json(fast, capsys, *argv)
        assert code == 1
        assert list(data) == ["error"]
        assert isinstance(data["error"], str) and data["error"]


def test_price_lookup_failure_preserves_text_error_and_nulls_json_estimate(fast, capsys, monkeypatch):
    fast.shot("intro")

    def broken_price(self, resolution):
        raise FilmflowError(f"Missing price for {resolution}")

    monkeypatch.setattr(Fake, "price", broken_price)

    assert fast.cli("run", "intro") == 1
    captured = capsys.readouterr()
    assert captured.err.strip() == "Error: intro: Missing price for 480p"

    code, data, _, _ = run_json(fast, capsys, "preflight", "intro", "--json")
    assert code == 1
    assert data["dry_run"] is True
    assert data["error"] == "intro: Missing price for 480p"
    assert len(data["shots"]) == 1
    shot = data["shots"][0]
    assert shot["id"] == "intro"
    assert shot["estimate"] is None
    assert shot["blocked"] == "Missing price for 480p"


def test_live_run_error_after_submission_includes_hint(fast, capsys, monkeypatch):
    fast.shot("one")
    fast.shot("two")
    fast.settings["providers"]["fake"]["script"] = ["accept", "auth_or_balance"]
    fast.save()
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))

    code, data, _, _ = run_json(fast, capsys, "run", "--next", "2", "--live", "--json")
    assert code == 1
    assert "auth_or_balance" in data["error"]
    assert data["hint"] == "read status --json and ledger --json"
    assert fast.draft("one").task_id is not None


def test_live_promote_error_after_submission_includes_hint(fast, capsys, monkeypatch):
    fast.shot("one")
    fast.shot("two")
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(20 if res == "1080p" else 10, 1000000))
    assert fast.cli("run", "--next", "2", "--live") == 0
    for sid in ("one", "two"):
        assert fast.cli("decide", fast.draft(sid).id, "select") == 0
    assert fast.cli("quote", "--all-selected") == 0
    qid = next(iter(fast.state().quotes))
    capsys.readouterr()

    fast.settings["providers"]["fake"]["script"] = ["accept", "accept", "accept", "auth_or_balance"]
    fast.save()

    code, data, _, _ = run_json(fast, capsys, "promote", "--quote", qid, "--live", "--yes", "--json")
    assert code == 1
    assert "auth_or_balance" in data["error"]
    assert data["hint"] == "read status --json and ledger --json"
    assert len(fast.state().for_shot("one", "final")) == 1

