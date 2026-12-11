from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
from dataclasses import replace
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request as HTTPRequest, build_opener, urlopen

from ..config import ENV_NAME, FilmflowError, fields, integer, number, string
from .base import Capabilities, Price, ProviderError, Request, TASK_STATES, Task

TASK_URL = "https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks"
PRICING_URL = "https://www.volcengine.com/docs/82379/1099320"
CAPABILITIES = Capabilities(4, 15, ("480p", "1080p"), "480p", True, True, 3,
                            "1080p", 14 * 24, False, False, 1, whole_seconds=True)


def _price_value(data: dict, key: str, path: str):
    value = data.get(key)
    if value is None:
        raise FilmflowError(f"Missing {path}.{key} in filmflow.yaml. See Volcengine Ark pricing at {PRICING_URL}")
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirect refused", headers, fp)


API_OPENER = build_opener(NoRedirect())


def classify(http: int | None, code: str) -> str:
    if http is None or http >= 500:
        return "uncertain"
    if http == 429:
        return "rate"
    if http in (401, 402, 403):
        return "auth_or_balance"
    if "InputImageSensitiveContentDetected" in code:
        return "filter_image"
    if "InputTextSensitiveContentDetected" in code:
        return "filter_text"
    return "param" if 400 <= http < 500 else "uncertain"


def body(request: Request) -> dict:
    common = {"model": request.model, "resolution": request.resolution, "watermark": False,
              "return_last_frame": CAPABILITIES.returns_last_frame}
    if request.draft_task is not None:
        return {**common, "content": [{"type": "draft_task", "draft_task": {"id": request.draft_task}}]}
    content = [{"type": "text", "text": request.prompt}]
    for role, image in (("first_frame", request.first), ("last_frame", request.last)):
        if image:
            encoded = base64.b64encode(image.data).decode("ascii")
            content.append({"type": "image_url", "role": role, "image_url": {"url": f"data:{image.mime};base64,{encoded}"}})
    return {**common, "content": content, "draft": True, "ratio": request.ratio,
            "duration": int(request.seconds), "generate_audio": request.audio}


def parse_task(data: dict, *, listing: bool = False) -> Task:
    try:
        task_id = string(data["id"], "Task ID")
        status = data["status"]
        if status not in TASK_STATES:
            raise ValueError
        created = number(data["created_at"], "Task creation time", 0.001)
        content = data.get("content") or {}
        tokens = (data.get("usage") or {}).get("completion_tokens")
        if tokens is not None and (type(tokens) is not int or tokens < 0):
            raise ValueError
        model, seconds, resolution = data.get("model"), data.get("duration"), data.get("resolution")
        if seconds is not None:
            seconds = number(seconds, "Task duration", 0.001)
        last_frame = content.get("last_frame_url")
        if last_frame is not None and not isinstance(last_frame, str):
            raise ValueError
        ratio, mode = data.get("ratio"), data.get("mode")
        audio = data.get("generate_audio", data.get("audio"))
        first_hash, content_hash = data.get("first_frame_hash"), data.get("content_hash")
        if listing and (any(item is not None and not isinstance(item, str)
                            for item in (model, resolution, ratio, mode, first_hash, content_hash))
                        or (audio is not None and type(audio) is not bool)):
            raise ValueError
        return Task(task_id, status, created, model, seconds, resolution, tokens, content.get("video_url"),
                    last_frame, ratio=ratio, mode=mode, audio=audio, first_frame_hash=first_hash,
                    content_hash=content_hash)
    except (AttributeError, KeyError, TypeError, ValueError, FilmflowError):
        raise ProviderError("uncertain", "Ark returned invalid task metadata") from None


class ArkSeedance:
    poll_interval = 15.0
    scope = "ark_seedance"

    def __init__(self, options: dict, currency: str, *, name: str = "ark_seedance"):
        path = f"providers.{name}"
        fields(options, "adapter model api_key_env prices max_in_flight first_last_tail_frames", path)
        self.model = string(options.get("model"), "Ark model")
        self.api_key_env = string(options.get("api_key_env"), "Ark api_key_env")
        if not ENV_NAME.fullmatch(self.api_key_env):
            raise FilmflowError("Ark api_key_env must be an environment variable name")
        if currency != "CNY":
            raise FilmflowError("Ark Seedance prices are in CNY; set budget.currency to CNY")
        self.capabilities = replace(
            CAPABILITIES,
            max_in_flight=integer(options.get("max_in_flight", CAPABILITIES.max_in_flight),
                                  f"{path}.max_in_flight", 1),
            end_pop_frames=integer(options.get("first_last_tail_frames", CAPABILITIES.end_pop_frames),
                                   f"{path}.first_last_tail_frames"))
        prices_path = f"{path}.prices"
        prices = fields(_price_value(options, "prices", path),
                        " ".join(self.capabilities.resolutions), prices_path)
        self.prices = {}
        for resolution in self.capabilities.resolutions:
            row_path = f"{prices_path}.{resolution}"
            row = fields(_price_value(prices, resolution, prices_path),
                         "tokens_per_second per_million_tokens", row_path)
            self.prices[resolution] = Price(
                number(_price_value(row, "tokens_per_second", row_path), f"{row_path}.tokens_per_second"),
                number(_price_value(row, "per_million_tokens", row_path), f"{row_path}.per_million_tokens"))

    def price(self, resolution: str) -> Price:
        return self.prices[resolution]

    def _call(self, method: str, locator: str, payload: dict | None = None) -> dict:
        key = os.environ.get(self.api_key_env)
        if not key or any(char.isspace() or not char.isprintable() for char in key):
            raise ProviderError("auth_or_balance",
                                f"Set {self.api_key_env} to a nonempty key without whitespace or control characters")
        data = json.dumps(payload).encode() if payload is not None else None
        try:
            request = HTTPRequest(locator, data=data, method=method,
                                  headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            with API_OPENER.open(request, timeout=120) as response:
                result = json.load(response)
            if not isinstance(result, dict):
                raise ValueError
            return result
        except HTTPError as exc:
            if 300 <= exc.code < 400:
                category = "uncertain" if method == "POST" else "param"
                raise ProviderError(category, f"Ark redirected an authenticated {method} request (HTTP {exc.code})") from None
            code = ""
            try:
                code = json.loads(exc.read(65536)).get("error", {}).get("code", "")
            except (ValueError, AttributeError, OSError, HTTPException):
                pass
            retry = exc.headers.get("Retry-After", "")
            delay = float(retry) if re.fullmatch(r"\d{1,6}", retry) else None
            category = classify(exc.code, str(code))
            raise ProviderError(category, f"Ark HTTP {exc.code} ({category})", delay) from None
        except (OSError, ValueError, HTTPException):
            raise ProviderError("uncertain", "Ark response was lost or invalid") from None

    def submit(self, request: Request) -> str:
        data = self._call("POST", TASK_URL, body(request))
        task = data.get("id")
        if not isinstance(task, str) or not task.strip():
            raise ProviderError("uncertain", "Ark did not return a task ID")
        return task

    def poll(self, task_id: str) -> Task:
        return parse_task(self._call("GET", f"{TASK_URL}/{quote(task_id, safe='')}"))

    def list_recent(self, since: float) -> list[Task]:
        found: dict[str, Task] = {}
        size, page, total = 20, 1, None
        while total is None or len(found) < total:
            query = urlencode({"page_num": page, "page_size": size})
            data = self._call("GET", f"{TASK_URL}?{query}")
            items, count = data.get("items"), data.get("total")
            if (type(count) is not int or count < 0 or not isinstance(items, list)
                    or (total is not None and total != count)
                    or len(items) != min(size, max(0, count - len(found)))):
                raise ProviderError("uncertain", "Ark task listing is incomplete or changed during pagination")
            total = count
            for item in items:
                task = parse_task(item, listing=True)
                if task.id in found:
                    raise ProviderError("uncertain", "Ark task listing repeated a task")
                found[task.id] = task
            page += 1
        return [task for task in found.values() if math.floor(since) <= task.created_at]

    def download(self, locator: str, target: Path) -> None:
        if urlsplit(locator).scheme != "https":
            raise ProviderError("param", "Ark media URL must use HTTPS")
        try:
            with urlopen(locator, timeout=120) as response, target.open("wb") as output:
                shutil.copyfileobj(response, output)
                length = response.headers.get("Content-Length")
                if length is not None and (not length.isdecimal() or output.tell() != int(length)):
                    raise ProviderError("uncertain", "Ark media size did not match Content-Length")
        except (OSError, HTTPException) as exc:
            raise ProviderError("uncertain", "Ark media download failed") from exc
