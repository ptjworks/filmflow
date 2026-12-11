from filmflow import events, workflow
from filmflow.providers.fake import Fake


def test_claim_skips_to_next_shot_and_inflight_cannot_be_forced(fast, monkeypatch, capsys):
    fast.shot("first")
    fast.shot("second")
    fast.shot("third")
    with monkeypatch.context() as session:
        session.setenv("FILMFLOW_MACHINE", "studio-b")
        state = fast.state()
        state.record("claim", shot="first", until=events.now() + 3600)
    assert fast.cli("run", "--next", "1", "--live") == 0
    assert fast.draft("second").machine == "studio-a"
    assert "Skipping first: studio-b" in capsys.readouterr().out
    with monkeypatch.context() as session:
        session.setenv("FILMFLOW_MACHINE", "studio-b")
        session.setattr(Fake, "submit", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt))
        assert fast.cli("run", "first", "--live") == 130
    assert fast.cli("run", "first", "--force", "--why", "Verify hand-off", "--live") == 1
    assert fast.cli("resume", "--release", fast.draft("first").id) == 1
    assert "owned by this machine" in capsys.readouterr().err


def test_earlier_claim_arriving_after_preflight_wins(fast, monkeypatch, capsys):
    fast.shot()
    original = workflow.submit

    def late_claim(state, *args):
        other = state.config.runtime / "events" / "studio-b.jsonl"
        earlier = events.now() - 10
        events.append(other, {"type": "claim", "machine": "studio-b", "shot": "intro",
                              "at": earlier, "until": earlier + 3600})
        return original(state, *args)

    monkeypatch.setattr(workflow, "submit", late_claim)
    assert fast.cli("run", "intro", "--live") == 1
    assert not fast.state().takes
    assert "studio-b holds an active claim" in capsys.readouterr().out


def test_foreign_log_blocks_auto_reconciliation_and_owns_quote(fast, monkeypatch):
    fast.shot()
    with monkeypatch.context() as session:
        session.setenv("FILMFLOW_MACHINE", "studio-b")
        fast.state().record("note", why="Confirmed storyboard")
    fast.settings["providers"]["fake"]["script"] = ["lost"]
    fast.save()
    assert fast.cli("run", "intro", "--live") == 1
    state = fast.state()
    draft = fast.draft()
    assert draft.status == "uncertain"
    task = next(iter(state.adapter("fake")._read()["tasks"]))
    assert fast.cli("resume", "--assign", draft.id, task) == 0
    assert fast.cli("decide", draft.id, "select") == 0
    assert fast.cli("quote", "--all-selected") == 0
    qid = next(iter(fast.state().quotes))
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-b")
    assert fast.cli("quote", "--all-selected") == 1
    assert fast.cli("promote", "--quote", qid, "--live", "--yes") == 1
    assert fast.cli("resume") == 0


def test_corrupt_rows_quarantined_only_by_owner(fast, monkeypatch, capsys):
    fast.shot()
    state = fast.state()
    state.own_log.parent.mkdir(parents=True)
    state.own_log.write_bytes(b'{"bad": true}\n{"type": "partial"')
    other = state.own_log.with_name("studio-b.jsonl")
    other.write_text("garbage\n")
    assert fast.cli("run", "intro", "--live") == 1
    assert "Event logs need repair" in capsys.readouterr().err
    assert fast.cli("resume", "--repair") == 1
    assert "Quarantined 2" in capsys.readouterr().out
    assert other.read_text() == "garbage\n"
    quarantine = state.config.runtime / "events.quarantine.studio-a.jsonl"
    assert len(quarantine.read_text().splitlines()) == 2
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-b")
    assert fast.cli("resume", "--repair") == 0
    assert not fast.state().problems
    assert fast.cli("run", "intro", "--live") == 0


def test_sync_conflicts_block_live_and_resume(fast, capsys):
    fast.shot()
    (fast.root / "manifest.d").mkdir()
    (fast.root / "manifest.d" / "01.sync-conflict-copy.yaml").write_text("unreadable")
    assert fast.cli("status") == 0
    assert "sync conflict" in capsys.readouterr().err
    assert fast.cli("run", "intro", "--live") == 1
    assert fast.cli("resume", "--repair") == 1
    assert not fast.state().takes


def test_one_event_writer_per_machine(fast):
    fast.shot()
    state = fast.state()
    with events.locked(state.config, state.machine):
        assert fast.cli("run", "intro", "--live") == 1
    assert not fast.state().takes


def test_cross_machine_decision_replays_after_intent_despite_clock_skew(fast, monkeypatch):
    fast.shot()
    assert fast.cli("run", "intro", "--live") == 0
    take = fast.draft()
    past = events.now() - 3600
    monkeypatch.setattr(events, "now", lambda: past)
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-b")
    assert fast.cli("decide", take.id, "select", "--range", "0.1-0.4") == 0
    state = fast.state()
    assert not state.problems
    assert state.selected("intro").decision["range"] == [0.1, 0.4]


def test_resume_does_not_download_foreign_take(fast, monkeypatch):
    fast.shot()
    assert fast.cli("run", "intro", "--live") == 0
    take = fast.draft()
    (fast.root / take.video).unlink()
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-b")
    assert fast.cli("resume") == 0
    assert not (fast.root / take.video).exists()
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-a")
    assert fast.cli("resume") == 0
    assert (fast.root / take.video).exists()
