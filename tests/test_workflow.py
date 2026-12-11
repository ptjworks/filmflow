import json
from dataclasses import replace

import pytest

from filmflow import events, preflight, workflow
from filmflow.providers.base import Price, ProviderError
from filmflow.providers.fake import Fake


def scripted(project, *outcomes, **options):
    project.settings["providers"]["fake"].update(script=list(outcomes), **options)
    project.save()


def platform(project):
    return project.state().adapter("fake")._read()


def select(project, sid="intro", *flags):
    draft = project.draft(sid)
    assert project.cli("decide", draft.id, "select", *flags) == 0
    return draft


def quote(project):
    assert project.cli("quote", "--all-selected") == 0
    return next(reversed(project.state().quotes))


def test_dry_run_is_read_only_then_live_creates_one_task(fast):
    fast.shot()
    assert fast.cli("run", "--next", "1") == 0
    assert not (fast.root / ".filmflow").exists()
    assert fast.cli("run", "--next", "1", "--live") == 0
    assert platform(fast)["posts"] == 1
    take = fast.draft()
    assert take.status == "succeeded"
    assert take.last_frame_source == "provider"
    assert (fast.root / take.video).is_file()


def test_take_id_is_safe_as_a_cli_argument(fast):
    fast.shot("-opening")
    assert fast.cli("run", "--live") == 0
    select(fast, "-opening")


def test_identical_image_retries_charge_only_once(fast, monkeypatch, capsys):
    fast.shot()
    scripted(fast, "filter_image", "filter_image", "filter_image", "accept")
    monkeypatch.setattr(Fake, "price", lambda self, resolution: Price(10, 1000000))
    original = Fake.submit
    requests = []

    def observe(self, request):
        requests.append(request)
        return original(self, request)

    monkeypatch.setattr(Fake, "submit", observe)
    assert fast.cli("run", "intro", "--live") == 0
    assert len(requests) == 4 and all(request is requests[0] for request in requests)
    assert len(platform(fast)["tasks"]) == 1
    assert fast.draft().cost == 5
    assert fast.cli("ledger") == 0
    assert "Settled: 5.0000" in capsys.readouterr().out


def test_filter_retry_limit(fast):
    fast.shot()
    scripted(fast, *["filter_image"] * 12)
    assert fast.cli("run", "intro", "--live") == 1
    assert platform(fast)["posts"] == 6
    assert not platform(fast)["tasks"]


@pytest.mark.parametrize("rejection", ["filter_text", "param", "auth_or_balance"])
def test_definitive_rejections_stop_this_request(fast, rejection):
    fast.shot()
    scripted(fast, rejection, "accept")
    assert fast.cli("run", "intro", "--live") == 1
    assert platform(fast)["posts"] == 1
    assert fast.draft().cost == 0


def test_lost_response_reconciles_without_resubmitting(fast):
    fast.shot()
    scripted(fast, "lost")
    assert fast.cli("run", "intro", "--live") == 0
    assert fast.draft().status == "succeeded"
    assert platform(fast)["posts"] == len(platform(fast)["tasks"]) == 1
    assert '"type": "assigned"' in fast.state().own_log.read_text()


def test_untrustworthy_listing_requires_manual_assignment(fast, monkeypatch):
    fast.shot()
    scripted(fast, "lost")

    def incomplete(*args):
        raise ProviderError("uncertain", "incomplete task list")

    monkeypatch.setattr(Fake, "list_recent", incomplete)
    assert fast.cli("run", "intro", "--live") == 1
    take = fast.draft()
    assert take.status == "uncertain"
    assert fast.cli("run", "intro", "--live") == 1
    assert fast.cli("resume") == 1
    assert platform(fast)["posts"] == 1
    task_id = next(iter(platform(fast)["tasks"]))
    assert fast.cli("resume", "--assign", take.id, task_id) == 0
    assert fast.draft().status == "succeeded"


def test_unidentified_list_entry_keeps_lost_response_uncertain(fast, monkeypatch):
    fast.shot()
    scripted(fast, "lost")
    original = Fake.list_recent

    def list_tasks(self, since):
        tasks = original(self, since)
        return [*tasks, replace(tasks[0], id="unidentified", seconds=None)]

    monkeypatch.setattr(Fake, "list_recent", list_tasks)
    assert fast.cli("run", "intro", "--live") == 1
    assert fast.draft().status == "uncertain"
    assert platform(fast)["posts"] == 1


def test_interrupted_intent_without_task_requires_manual_release(fast, monkeypatch):
    fast.shot()
    original = Fake.submit

    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(Fake, "submit", interrupt)
    assert fast.cli("run", "intro", "--live") == 130
    take = fast.draft()
    assert take.status == "posting"
    assert fast.cli("resume") == 1
    assert not platform(fast)["posts"]
    assert fast.cli("resume", "--release", take.id) == 0
    monkeypatch.setattr(Fake, "submit", original)
    assert fast.cli("run", "intro", "--live") == 0
    assert platform(fast)["posts"] == 1


def test_rate_limit_retries(fast):
    fast.shot()
    scripted(fast, "rate", "accept")
    assert fast.cli("run", "intro", "--live") == 0
    assert platform(fast)["posts"] == 2
    assert len(platform(fast)["tasks"]) == 1


def test_input_change_during_retry_blocks_next_post(fast, monkeypatch):
    shot = fast.shot()
    scripted(fast, "rate", "accept")

    def change(_):
        (fast.root / shot["prompt"]).write_text("The queued prompt changed.")

    monkeypatch.setattr(workflow.time, "sleep", change)
    assert fast.cli("run", "intro", "--live") == 1
    assert platform(fast)["posts"] == 1


def test_shot_order_and_in_flight_cap(fast, monkeypatch):
    ids = ["z-last-alphabetically", "a", "c", "b", "y"]
    for sid in ids:
        fast.shot(sid)
    original = Fake.submit
    max_active = []

    def check(self, request):
        task = original(self, request)
        max_active.append(sum(row["status"] in ("queued", "running") for row in self._read()["tasks"].values()))
        return task

    monkeypatch.setattr(Fake, "submit", check)
    assert fast.cli("run", "--next", "5", "--live") == 0
    assert max(max_active) == 3
    assert [take.shot for take in fast.state().takes.values()] == ids


def test_order_reason_and_chain_require_selected_source(fast, capsys):
    fast.shot("opening")
    fast.shot("continuation", mode="chain", after="opening", first=None)
    fast.shot("insert")
    assert fast.cli("run", "insert", "--live") == 1
    assert "--why" in capsys.readouterr().err
    assert fast.cli("run", "continuation", "--force", "--why", "Continuity check", "--live") == 1
    assert fast.cli("run", "--next", "3", "--live") == 0
    assert len(fast.state().takes) == 1
    select(fast, "opening")
    state = fast.state()
    first, _, warning = preflight.chain_image(state, state.shot("continuation"))
    assert first.data == (fast.root / fast.draft("opening").last_frame).read_bytes()
    assert warning is None
    assert fast.cli("run", "continuation", "--live") == 0
    assert fast.cli("run", "--from", "insert", "--to", "insert", "--live") == 0


def test_logged_reason_for_skipping_blocked_shot(fast):
    fast.shot("opening")
    fast.shot("insert")
    assert fast.cli("run", "insert", "--why", "Independent edit", "--live") == 0
    assert '"why": "Independent edit"' in fast.state().own_log.read_text()


def test_redo_limit_uses_same_input_version_across_machines(fast, monkeypatch):
    shot = fast.shot()
    for machine in ("studio-a", "studio-b"):
        monkeypatch.setenv("FILMFLOW_MACHINE", machine)
        assert fast.cli("run", "intro", "--live") == 0
        assert fast.cli("decide", fast.draft().id, "redo") == 0
    assert fast.cli("run", "intro", "--live") == 1
    assert fast.cli("run", "intro", "--force") == 0
    (fast.root / shot["prompt"]).write_text("Updated motion instruction.")
    assert fast.cli("run", "intro", "--live") == 0
    assert fast.draft().version == 2


def test_download_recovered_on_resume_and_missing_frame_warns(fast, monkeypatch, capsys):
    fast.shot()
    scripted(fast, "accept", last_frame=False)
    original = Fake.download

    def interrupted(self, url, path):
        raise ProviderError("uncertain", "download interrupted")

    monkeypatch.setattr(Fake, "download", interrupted)
    assert fast.cli("run", "intro", "--live") == 1
    assert fast.draft().status == "succeeded" and fast.draft().video is None
    monkeypatch.setattr(Fake, "download", original)
    assert fast.cli("resume") == 0
    assert fast.draft().last_frame_source == "extracted"
    assert "extracting a last frame" in capsys.readouterr().out
    assert platform(fast)["posts"] == 1


@pytest.mark.parametrize("flags", [[], ["--live"], ["--yes"]])
def test_promote_requires_both_gates(fast, flags):
    fast.shot()
    assert fast.cli("run", "intro", "--live") == 0
    select(fast)
    qid = quote(fast)
    assert fast.cli("promote", "--quote", qid, *flags) == 0
    assert platform(fast)["posts"] == 1


def test_promotion_once_and_failed_upgrade_needs_new_quote(fast):
    fast.shot()
    scripted(fast, "accept", "failed", "accept")
    assert fast.cli("run", "intro", "--live") == 0
    select(fast)
    old = quote(fast)
    assert fast.cli("promote", "--quote", old, "--live", "--yes") == 1
    assert fast.cli("promote", "--quote", old, "--live", "--yes") == 0
    assert platform(fast)["posts"] == 2
    new = quote(fast)
    assert fast.cli("promote", "--quote", new, "--live", "--yes") == 0
    assert fast.cli("promote", "--quote", new, "--live", "--yes") == 0
    assert platform(fast)["posts"] == 3


@pytest.mark.parametrize(("age", "error"), [(24 * 3600, "Quote expired"), (14 * 24 * 3600, "less than one hour")])
def test_expired_quote_or_draft_is_blocked(fast, monkeypatch, capsys, age, error):
    fast.shot()
    assert fast.cli("run", "intro", "--live") == 0
    select(fast)
    base = events.now()
    qid = quote(fast)
    if age > 24 * 3600:
        log = fast.state().own_log
        rows = [json.loads(line) for line in log.read_text().splitlines()]
        for row in rows:
            if row["type"] == "status" and row["created_at"]:
                row["created_at"] -= age
        log.write_text("".join(json.dumps(row) + "\n" for row in rows))
    else:
        monkeypatch.setattr(events, "now", lambda: base + age + 1)
    assert fast.cli("promote", "--quote", qid, "--live", "--yes") == 1
    assert error in capsys.readouterr().err
    assert platform(fast)["posts"] == 1


def test_budget_rechecked_before_every_post(fast, monkeypatch, capsys):
    for sid in ("one", "two"):
        fast.shot(sid)
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    monkeypatch.setattr(Fake, "capabilities", replace(Fake.capabilities, max_in_flight=1))
    poll = Fake.poll
    monkeypatch.setattr(Fake, "poll", lambda self, tid: replace(poll(self, tid), tokens=12))
    assert fast.cli("run", "--next", "2", "--max-spend", "10", "--live") == 1
    assert platform(fast)["posts"] == 1
    assert fast.draft("one").cost == 12
    output = capsys.readouterr().out
    assert "actual cost 12.0000 CNY exceeds estimate 5.0000 CNY by more than 10%" in output
    assert "Stopping submissions: Per-run cap exceeded" in output


def test_cap_never_raises_configured_budget(fast, monkeypatch):
    fast.shot()
    fast.settings["budget"]["per_run_max"] = 1
    fast.save()
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    assert fast.cli("run", "intro", "--max-spend", "100", "--live") == 1
    assert platform(fast)["posts"] == 0


def test_synced_peer_spend_counts_toward_project_budget(fast, monkeypatch, capsys):
    fast.shot("first")
    fast.shot("second")
    fast.settings["budget"]["total"] = 7
    fast.save()
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    with monkeypatch.context() as session:
        session.setenv("FILMFLOW_MACHINE", "studio-b")
        assert fast.cli("run", "first", "--live") == 0
    assert fast.cli("run", "--from", "second", "--live") == 1
    assert "Project budget" in capsys.readouterr().err
    assert platform(fast)["posts"] == 0


def test_rate_limit_retry_stops_if_conflict_appears(fast, monkeypatch, capsys):
    fast.shot()
    scripted(fast, "rate", "accept")

    def conflict(_):
        (fast.root / "manifest.sync-conflict-copy.yaml").write_text("conflict")

    monkeypatch.setattr(workflow.time, "sleep", conflict)
    assert fast.cli("run", "intro", "--live") == 1
    assert "Sync conflicts" in capsys.readouterr().out
    assert platform(fast)["posts"] == 1
