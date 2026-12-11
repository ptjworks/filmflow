import io
import json
import traceback
from dataclasses import replace
from email.message import Message
from urllib.request import HTTPSHandler, ProxyHandler, build_opener
from urllib.response import addinfourl

import pytest
from PIL import Image

from filmflow import events
from filmflow.providers import ark_seedance
from filmflow.providers.base import Price, ProviderError
from filmflow.providers.fake import Fake

ARK_CALL = ark_seedance.ArkSeedance._call
ARK_DOWNLOAD = ark_seedance.ArkSeedance.download


def test_payment_flags_must_be_spelled_in_full(fast, capsys):
    fast.shot()
    with pytest.raises(SystemExit) as run_error:
        fast.cli("run", "--l")
    assert run_error.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err
    assert fast.state().adapter("fake")._read()["posts"] == 0

    assert fast.cli("run", "--live") == 0
    assert fast.cli("decide", fast.draft().id, "select") == 0
    assert fast.cli("quote", "--all-selected") == 0
    quote = next(iter(fast.state().quotes))
    with pytest.raises(SystemExit) as promote_error:
        fast.cli("promote", "--quote", quote, "--l", "--y")
    assert promote_error.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err
    assert fast.state().adapter("fake")._read()["posts"] == 1


def test_ark_authenticated_transport_refuses_redirects(ark_options, monkeypatch):
    visited = []

    class RedirectStub(HTTPSHandler):
        def https_open(self, request):
            visited.append(request.full_url)
            headers = Message()
            headers["Location"] = "https://redirect.invalid/result"
            response = addinfourl(io.BytesIO(b""), headers, request.full_url, 302)
            response.msg = "Found"
            return response

    opener = build_opener(ProxyHandler({}), RedirectStub(), ark_seedance.NoRedirect())
    monkeypatch.setattr(ark_seedance, "API_OPENER", opener)
    monkeypatch.setattr(ark_seedance.ArkSeedance, "_call", ARK_CALL)
    monkeypatch.setenv(ark_options["api_key_env"], "synthetic-token")
    ark = ark_seedance.ArkSeedance(ark_options, "CNY")
    for method, category in (("POST", "uncertain"), ("GET", "param")):
        with pytest.raises(ProviderError, match=f"redirected an authenticated {method}") as error:
            ark._call(method, ark_seedance.TASK_URL)
        assert error.value.category == category
    assert visited == [ark_seedance.TASK_URL, ark_seedance.TASK_URL]


def test_ark_key_is_absent_from_errors_cli_and_journal(fast, ark_options, monkeypatch, capsys):
    sentinel = "synthetic-credential-sentinel"
    calls = []

    def fail(request, **kwargs):
        calls.append(request.method)
        raise OSError(f"transport detail: {request.get_header('Authorization')}")

    monkeypatch.setattr(ark_seedance.API_OPENER, "open", fail)
    monkeypatch.setattr(ark_seedance.ArkSeedance, "_call", ARK_CALL)
    ark = ark_seedance.ArkSeedance(ark_options, "CNY")
    for invalid in ("", sentinel + " ", sentinel + "\x7f"):
        monkeypatch.setenv(ark_options["api_key_env"], invalid)
        with pytest.raises(ProviderError, match=ark_options["api_key_env"]) as error:
            ark._call("POST", ark_seedance.TASK_URL)
        assert sentinel not in str(error.value)
    assert not calls

    monkeypatch.setenv(ark_options["api_key_env"], sentinel)
    with pytest.raises(ProviderError, match="response was lost") as error:
        ark._call("POST", ark_seedance.TASK_URL)
    assert sentinel not in str(error.value)
    assert sentinel not in "".join(traceback.format_exception(error.value))

    fast.shot(gen_seconds=4)
    fast.settings["providers"] = {"video": ark_options}
    fast.manifest["defaults"]["provider"] = "video"
    fast.save()
    assert fast.cli("run", "--live") == 1
    captured = capsys.readouterr()
    assert sentinel not in captured.out + captured.err
    assert sentinel not in fast.state().own_log.read_text()
    assert calls == ["POST", "POST", "GET"]


def test_terminal_poll_without_usage_retains_the_reported_charge(fast, monkeypatch):
    fast.shot()
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    original = Fake.poll

    def poll(self, task_id):
        task = original(self, task_id)
        return replace(task, tokens=8 if task.status == "running" else None)

    monkeypatch.setattr(Fake, "poll", poll)
    assert fast.cli("run", "--live") == 0
    take = fast.draft()
    assert take.status == "succeeded"
    assert take.tokens == 8
    assert take.cost == 8


def test_repair_keeps_paid_orphan_and_blocks_duplicate_submission(fast, monkeypatch, capsys):
    fast.shot()
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(20 if res == "1080p" else 10, 1000000))
    assert fast.cli("run", "--live") == 0
    before = fast.draft()
    log = fast.state().own_log
    original = log.read_text()

    def damage_intent(history, take_id, legacy):
        rows = []
        for line in history.splitlines():
            event = json.loads(line)
            if event["type"] == "intent" and event.get("take_id") == take_id:
                rows.append("{corrupt intent\n")
            else:
                if legacy and event["type"] == "submitted" and event["take_id"] == take_id:
                    event.pop("intent")
                rows.append(json.dumps(event) + "\n")
        log.write_text("".join(rows))

    for legacy in (False, True):
        damage_intent(original, before.id, legacy)
        assert fast.cli("resume", "--repair") == 0
        assert not fast.state().problems
        recovered = fast.state().take(before.id)
        assert recovered.orphan and recovered.task_id == before.task_id and recovered.cost == before.cost
        assert fast.cli("status") == 0
        assert "blocked: orphan take" in capsys.readouterr().out
        assert fast.cli("run", "--live") == 1
        assert fast.state().adapter("fake")._read()["posts"] == 1
        if legacy:
            assert fast.cli("resume", "--release", recovered.id) == 0
        else:
            assert fast.cli("resume", "--assign", recovered.id, recovered.task_id) == 0
        assert not fast.draft().orphan
        assert fast.draft().cost == before.cost

    log.write_text(original)
    assert fast.cli("decide", before.id, "select") == 0
    assert fast.cli("quote", "--all-selected") == 0
    quote = next(iter(fast.state().quotes))
    assert fast.cli("promote", "--quote", quote, "--live", "--yes") == 0
    final = fast.state().for_shot("intro", "final")[0]
    damage_intent(log.read_text(), final.id, legacy=True)
    assert fast.cli("resume", "--repair") == 0
    recovered = fast.state().take(final.id)
    assert recovered.orphan and recovered.kind == "final"
    assert recovered.cost == final.cost == 10
    assert recovered.from_draft == before.id and recovered.quote_id == quote


def test_reconciliation_requires_matching_ratio_audio_and_complete_metadata(fast, monkeypatch):
    fast.shot()
    fast.settings["providers"]["fake"]["script"] = ["lost"]
    fast.save()
    monkeypatch.setattr(Fake, "price", lambda self, res: Price(10, 1000000))
    original = Fake.list_recent
    changes = {"ratio": "4:3", "audio": True}

    def listing(self, since):
        return [replace(task, **changes) for task in original(self, since)]

    monkeypatch.setattr(Fake, "list_recent", listing)
    assert fast.cli("run", "--live") == 1
    assert fast.draft().status == "uncertain"
    changes.clear()
    changes["audio"] = None
    assert fast.cli("resume") == 1
    assert fast.draft().task_id is None
    assert fast.draft().cost == fast.draft().estimate == 5
    assert fast.state().adapter("fake")._read()["posts"] == 1


def test_project_submission_lock_serializes_different_machine_ids(fast, monkeypatch, capsys):
    fast.shot("one")
    fast.shot("two")
    original = Fake.submit

    def submit(self, request):
        if self.path.stem == "studio-a":
            with monkeypatch.context() as peer:
                peer.setenv("FILMFLOW_MACHINE", "studio-b")
                assert fast.cli("run", "--from", "two", "--live") == 1
                assert fast.state().adapter("fake")._read()["posts"] == 0
        return original(self, request)

    monkeypatch.setattr(Fake, "submit", submit)
    assert fast.cli("run", "--from", "one", "--live") == 0
    assert "submitting for this project" in capsys.readouterr().err
    assert len(fast.state().takes) == 1


def test_reject_and_redo_share_the_input_limit(fast):
    fast.shot()
    for verdict in ("redo", "reject"):
        assert fast.cli("run", "--live") == 0
        assert fast.cli("decide", fast.draft().id, verdict) == 0
    assert fast.cli("run", "--live") == 1
    assert fast.state().adapter("fake")._read()["posts"] == 2


def test_superseding_decision_wins_despite_clock_skew(fast, monkeypatch):
    fast.shot()
    assert fast.cli("run", "--live") == 0
    take = fast.draft()
    now = events.now()
    monkeypatch.setattr(events, "now", lambda: now + 3600)
    assert fast.cli("decide", take.id, "select") == 0
    first = fast.draft().decision
    monkeypatch.setenv("FILMFLOW_MACHINE", "studio-b")
    monkeypatch.setattr(events, "now", lambda: now - 3600)
    assert fast.cli("decide", take.id, "reject") == 0
    winner = fast.draft().decision
    assert winner["verdict"] == "reject"
    assert winner["supersedes"] == first["decision_id"]
    assert winner["at"] < first["at"]


def test_truncated_video_is_discarded_and_resume_recovers(fast, ark_options, monkeypatch, capsys):
    fast.shot()
    size = 20

    def short_response(url, **kwargs):
        headers = Message()
        headers["Content-Length"] = str(size)
        return addinfourl(io.BytesIO(b"not a video!!"), headers, url, 200)

    ark = ark_seedance.ArkSeedance(ark_options, "CNY")

    def download(self, locator, path):
        ARK_DOWNLOAD(ark, "https://media.invalid/video", path)

    original = Fake.download
    monkeypatch.setattr(ark_seedance, "urlopen", short_response)
    monkeypatch.setattr(Fake, "download", download)
    assert fast.cli("run", "--live") == 1
    assert "Content-Length" in capsys.readouterr().out
    size = 13
    assert fast.cli("resume") == 1
    assert "ffprobe failed" in capsys.readouterr().out
    assert fast.draft().video is None
    assert not list((fast.root / ".filmflow" / "takes").iterdir())

    monkeypatch.setattr(Fake, "download", original)
    assert fast.cli("resume") == 0
    assert (fast.root / fast.draft().video).is_file()
    assert fast.state().adapter("fake")._read()["posts"] == 1


def test_damaged_last_frame_falls_back_to_local_extraction(fast, monkeypatch, capsys):
    fast.shot()
    original = Fake.download

    def download(self, locator, path):
        if locator.endswith(":image"):
            path.write_bytes(b"\x89PNG\r\n\x1a\n")
        else:
            original(self, locator, path)

    monkeypatch.setattr(Fake, "download", download)
    assert fast.cli("run", "--live") == 0
    take = fast.draft()
    assert "extracting a last frame locally" in capsys.readouterr().out
    assert take.last_frame_source == "extracted"
    with Image.open(fast.root / take.last_frame) as image:
        image.verify()
    with pytest.raises(ProviderError, match="invalid task metadata"):
        ark_seedance.parse_task({"id": "task", "status": "succeeded", "created_at": 100,
                                "content": {"last_frame_url": []}})


def test_repair_quarantines_whitespace_only_partial_tail(fast):
    state = fast.state()
    state.record("note", why="Planning complete")
    with state.own_log.open("ab") as file:
        file.write(b" \t ")
    assert len(fast.state().problems) == 1
    assert fast.cli("resume", "--repair") == 0
    assert not fast.state().problems
    quarantine = state.config.runtime / f"events.quarantine.{state.machine}.jsonl"
    assert json.loads(quarantine.read_text())["raw"] == " \t "


def test_zero_filter_resubmits_stops_at_the_first_rejection(fast):
    fast.shot()
    fast.settings["rules"] = {"filter_resubmits": 0}
    fast.settings["providers"]["fake"]["script"] = ["filter_image", "accept"]
    fast.save()
    assert fast.cli("run", "--live") == 1
    assert fast.state().adapter("fake")._read()["posts"] == 1
