import re

import pytest
import yaml

from filmflow import config, manifest, preflight
from filmflow.cli import main
from filmflow.providers import ark_seedance
from filmflow.providers.base import Request


def test_init_and_root_discovery(tmp_path, monkeypatch):
    root = tmp_path / "with spaces"
    root.mkdir()
    (root / ".gitignore").write_text("notes.txt")
    assert main(["init", str(root)]) == 0
    assert main(["init", str(root)]) == 1
    assert (root / ".gitignore").read_text() == "notes.txt\n.filmflow/\n"
    assert (root / "keyframes").is_dir()
    assert (root / "prompts" / "video").is_dir()
    monkeypatch.chdir(root / "prompts" / "video")
    assert config.find_root(None) == root.resolve()
    assert main(["status"]) == 0
    assert config.load(root).redo_limit == 2
    assert config.load(root).banned_terms == {}


def test_machine_default_is_short_hash(monkeypatch):
    monkeypatch.delenv("FILMFLOW_MACHINE")
    monkeypatch.setattr(config.socket, "gethostname", lambda: "workstation.local")
    assert re.fullmatch("[0-9a-f]{12}", config.machine_id())
    monkeypatch.setenv("FILMFLOW_MACHINE", "../escape")
    with pytest.raises(config.FilmflowError, match="FILMFLOW_MACHINE"):
        config.machine_id()


def test_manifest_order_defaults_and_shards(project):
    main = project.shot("zeta")
    beta = project.shot("beta", mode="chain", after="zeta", first=None)
    alpha = project.shot("alpha", mode="chain", after="beta", first=None)
    project.manifest["shots"] = [main]
    project.manifest["defaults"]["ratio"] = "4:3"
    project.save()
    folder = project.root / "manifest.d"
    folder.mkdir()
    for name, shot in (("20.yaml", alpha), ("10.yaml", beta), ("10.sync-conflict-1.yaml", beta)):
        data = {"version": 1, "defaults": {"audio": name == "10.yaml"}, "shots": [shot]}
        (folder / name).write_text(yaml.safe_dump(data))
    shots = manifest.load(config.load(project.root))
    assert list(shots) == ["zeta", "beta", "alpha"]
    assert shots["beta"].ratio == "4:3"
    assert shots["beta"].audio and not shots["alpha"].audio
    assert shots["beta"].edit_seconds == 0.5


@pytest.mark.parametrize(("changes", "match"), [
    ({"id": "../bad"}, "unique"),
    ({"mode": "chain", "first": None, "after": "future"}, "earlier"),
    ({"mode": "first_last"}, "last"),
    ({"first": None}, "requires first"),
    ({"first": "../outside.png"}, "project-relative"),
    ({"gen_seconds": True}, "finite number"),
    ({"gen_seconds": float("nan")}, "finite number"),
    ({"ratio": 1.77}, "ratio"),
    ({"audio": 1}, "boolean"),
    ({"provider": "unknown"}, "configured provider"),
    ({"checks": "static_camera"}, "checks"),
    ({"text_regions": [[0.8, 0.2, 0.3, 0.1]]}, "normalized"),
    ({"unknown": 1}, "unknown field"),
])
def test_manifest_validation(project, changes, match):
    row = project.shot()
    row.update(changes)
    project.save()
    with pytest.raises(config.FilmflowError, match=match):
        project.state()


def test_manifest_duplicate_and_default_validation(project):
    row = project.shot()
    project.manifest["shots"].append(row)
    project.save()
    with pytest.raises(config.FilmflowError, match="unique"):
        project.state()
    project.manifest["shots"] = []
    project.manifest["defaults"]["audio"] = "no"
    project.save()
    with pytest.raises(config.FilmflowError, match="boolean"):
        project.state()


def test_repeated_yaml_mapping_key_is_refused(project):
    config_path = project.root / "filmflow.yaml"
    config_path.write_text(config_path.read_text() + "budget: {currency: CNY, total: 99, per_run_max: 99}\n")
    with pytest.raises(config.FilmflowError, match="Duplicate key 'budget'"):
        project.state()


def test_generation_hash_ignores_editorial_fields_and_tracks_inputs(project):
    shot = project.shot()
    state = project.state()
    original = preflight.prepare(state, state.shot("intro")).hash
    shot.update(title="Changed", edit_seconds=0.25, note="Editor note")
    project.save()
    state.reload()
    assert preflight.prepare(state, state.shot("intro")).hash == original
    shot["audio"] = True
    project.save()
    state.reload()
    assert preflight.prepare(state, state.shot("intro")).hash != original
    shot["audio"] = False
    project.save()
    (project.root / shot["prompt"]).write_text("A different motion.")
    state.reload()
    assert preflight.prepare(state, state.shot("intro")).hash != original


@pytest.mark.parametrize(("prompt", "expected"), [
    ("TODO: revise the prompt", "TODO"),
    ("0.2–0.9 seconds: rack focus", "exceeds gen_seconds"),
    ("Render a marker.", "suggested replacement"),
])
def test_preflight_prompt_checks(project, capsys, prompt, expected):
    shot = project.shot()
    project.settings["rules"] = {"banned_terms": {"Marker": "label"}}
    project.save()
    (project.root / shot["prompt"]).write_text(prompt)
    assert project.cli("preflight", "intro") == 1
    assert expected in capsys.readouterr().err


def test_ark_dry_run_and_payload_preserve_image_bytes(project, ark_options, capsys):
    import base64

    shot = project.shot(gen_seconds=4, audio=True)
    project.settings["providers"] = {"video": ark_options}
    project.manifest["defaults"]["provider"] = "video"
    project.save()
    assert project.cli("run", "intro") == 0
    output = capsys.readouterr().out
    assert "configured-model" in output and "4.0000 CNY" in output
    assert ark_options["api_key_env"] not in output and "base64" not in output
    state = project.state()
    request = preflight.prepare(state, state.shot("intro")).request
    payload = ark_seedance.body(request)
    assert payload["draft"] and payload["return_last_frame"] and payload["generate_audio"]
    locator = payload["content"][1]["image_url"]["url"]
    assert locator.startswith("data:image/png;base64,")
    assert base64.b64decode(locator.split(",")[1]) == (project.root / shot["first"]).read_bytes()
    upgrade = ark_seedance.body(Request("configured-model", "first", 4, "16:9", True, "1080p", draft_task="test-task"))
    assert set(upgrade) == {"model", "content", "resolution", "watermark", "return_last_frame"}
    assert upgrade["content"] == [{"type": "draft_task", "draft_task": {"id": "test-task"}}]


@pytest.mark.parametrize("missing", [
    "prices", "prices.480p", "prices.1080p",
    "prices.480p.tokens_per_second", "prices.1080p.per_million_tokens",
])
def test_ark_requires_explicit_rates_for_preflight_and_run(project, ark_options, capsys, missing):
    row = ark_options
    keys = missing.split(".")
    for key in keys[:-1]:
        row = row[key]
    del row[keys[-1]]
    project.shot(gen_seconds=4, provider="video")
    project.settings["providers"]["video"] = ark_options
    project.save()
    for command in ("preflight", "run"):
        assert project.cli(command) == 1
        assert capsys.readouterr().err.strip() == (
            f"Error: Missing providers.video.{missing} in filmflow.yaml. "
            "See Volcengine Ark pricing at https://www.volcengine.com/docs/82379/1099320"
        )
    assert not (project.root / ".filmflow").exists()


def test_ark_capability_defaults_and_overrides(ark_options):
    defaults = ark_seedance.ArkSeedance(ark_options, "CNY").capabilities
    configured = ark_seedance.ArkSeedance(
        {**ark_options, "max_in_flight": 4, "first_last_tail_frames": 0}, "CNY").capabilities
    assert (defaults.max_in_flight, defaults.end_pop_frames) == (1, 3)
    assert (configured.max_in_flight, configured.end_pop_frames) == (4, 0)


@pytest.mark.parametrize(("key", "value", "bound"), [
    ("max_in_flight", 0, 1),
    ("max_in_flight", True, 1),
    ("first_last_tail_frames", -1, 0),
])
def test_ark_rejects_invalid_provider_limits(ark_options, key, value, bound):
    path = re.escape(f"providers.video.{key} must be an integer ≥ {bound}")
    with pytest.raises(config.FilmflowError, match=f"^{path}$"):
        ark_seedance.ArkSeedance({**ark_options, key: value}, "CNY", name="video")


@pytest.mark.parametrize(("status", "code", "category"), [
    (400, "InputImageSensitiveContentDetected.PrivacyInformation", "filter_image"),
    (400, "InputTextSensitiveContentDetected", "filter_text"),
    (400, "InvalidParameter", "param"),
    (401, "", "auth_or_balance"),
    (403, "", "auth_or_balance"),
    (429, "", "rate"),
    (503, "", "uncertain"),
    (None, "", "uncertain"),
])
def test_ark_classifies_provider_errors(status, code, category):
    assert ark_seedance.classify(status, code) == category


def test_ark_list_pages_and_rejects_incomplete_data(ark_options, monkeypatch):
    from filmflow.providers.base import ProviderError

    instance = ark_seedance.ArkSeedance(ark_options, "CNY")
    rows = [{"id": str(n), "status": "queued", "model": instance.model, "created_at": 100 + n,
             "duration": 4, "resolution": "480p"} for n in range(21)]
    replies = iter([{"total": 21, "items": rows[:20]}, {"total": 21, "items": rows[20:]}])
    monkeypatch.setattr(instance, "_call", lambda *args: next(replies))
    assert [task.id for task in instance.list_recent(119)] == ["19", "20"]
    monkeypatch.setattr(instance, "_call", lambda *args: {"total": 5, "items": rows[:1]})
    with pytest.raises(ProviderError, match="incomplete"):
        instance.list_recent(0)
