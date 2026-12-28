"""Swappable HTTP brain. Claude now; OpenAI-compatible later. No SDK.

The monthly cap fails closed: the HTTP call runs only when this month's
estimated spend, plus a worst-case charge for this call, is still within
ANTHROPIC_MONTHLY_CAP_USD. A missing cap, an unknown price, or a ledger
that cannot be read or written skips the call.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

# Local runtime state, same idea as .run-state. Not agent-output: that path
# is pushed to main, and the cap only needs to survive on the machine that
# calls the API.
SPEND_PATH = Path(__file__).resolve().parent.parent / ".spend.json"
# Published base rates for claude-haiku-4-5, USD per million tokens.
# https://platform.claude.com/docs/en/about-claude/pricing
_HAIKU_RATES = (1.0, 5.0)
_MAX_TOKENS = 1024


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _cap_usd() -> float | None:
    raw = os.environ.get("ANTHROPIC_MONTHLY_CAP_USD", "").strip()
    try:
        cap = float(raw)
    except ValueError:
        return None
    if cap < 0:
        return None
    return cap


def _rates() -> tuple[float, float] | None:
    """USD per million input tokens, then output. Env overrides win."""
    raw_in = os.environ.get("ANTHROPIC_INPUT_USD_PER_MTOK", "").strip()
    raw_out = os.environ.get("ANTHROPIC_OUTPUT_USD_PER_MTOK", "").strip()
    if raw_in or raw_out:
        try:
            rates = (float(raw_in), float(raw_out))
        except ValueError:
            return None
        if rates[0] < 0 or rates[1] < 0:
            return None
        return rates
    model = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5").strip()
    if model == "claude-haiku-4-5" or model.startswith("claude-haiku-4-5-"):
        return _HAIKU_RATES
    return None


def _usd(input_tokens: float, output_tokens: float, rates: tuple[float, float]) -> float:
    return (input_tokens * rates[0] + output_tokens * rates[1]) / 1_000_000


def _read_spend(path: Path, month: str) -> float | None:
    """This month's USD, 0 when the file is absent or from another month.
    None when the file is present but cannot be trusted."""
    if not path.is_file():
        return 0.0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        if data.get("month") != month:
            return 0.0
        usd = float(data["usd"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    if usd < 0:
        return None
    return usd


def _write_spend(path: Path, month: str, usd: float) -> bool:
    payload = json.dumps({"month": month, "usd": round(usd, 6)}) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False


def reserve(prompt: str, now: datetime, path: Path = SPEND_PATH) -> tuple[str | None, float, float]:
    """Charge a worst case before the request. Returns (skip reason, spent before, reserved)."""
    cap = _cap_usd()
    if cap is None:
        return "monthly spend cap not set", 0.0, 0.0
    rates = _rates()
    if rates is None:
        return "no price for this model", 0.0, 0.0
    month = now.strftime("%Y-%m")
    spent = _read_spend(path, month)
    if spent is None:
        return "spend ledger unreadable", 0.0, 0.0
    reserved = _usd(max(1, len(prompt) // 3), _MAX_TOKENS, rates)
    if spent + reserved > cap:
        return "monthly spend cap reached", spent, reserved
    if not _write_spend(path, month, spent + reserved):
        return "spend ledger unwritable", spent, reserved
    return None, spent, reserved


def settle(body: dict, spent: float, reserved: float, now: datetime, path: Path = SPEND_PATH) -> None:
    """Replace the reservation with billed tokens. Keep it if usage is missing."""
    rates = _rates()
    charge = reserved
    usage = body.get("usage") if isinstance(body, dict) else None
    if rates and isinstance(usage, dict):
        try:
            charge = _usd(int(usage["input_tokens"]), int(usage["output_tokens"]), rates)
        except (KeyError, TypeError, ValueError):
            charge = reserved
    _write_spend(path, now.strftime("%Y-%m"), spent + charge)


# One try, then three retries. Same waits as git pull.
CALL_BACKOFF = (10, 30, 60)


def _transient_network(exc: BaseException) -> bool:
    """Name lookup and connection failures. HTTP replies, including auth, are not these."""
    import requests

    if isinstance(exc, requests.HTTPError):
        return False
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def failed(reply: str) -> bool:
    """True when complete() returned a skip or an error instead of a brief."""
    text = reply.lstrip()
    return text.startswith("(brain skipped:") or text.startswith("(brain error:")


def complete(prompt: str, system: str = "", sleep=time.sleep) -> str:
    """POST /v1/messages. Returns assistant text, or an error string (no raise).

    A name-lookup or connection failure is tried again after 10s, 30s, and 60s.
    An HTTP reply, including a rejected key, is returned on the first attempt.
    A spend-cap skip never reaches the network.
    """
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return "(brain skipped: ANTHROPIC_API_KEY not set)"
    try:
        import requests
    except ImportError:
        return "(brain skipped: requests not installed)"

    now = datetime.now(timezone.utc)
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    model = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-4-5")
    last = ""
    for attempt in range(len(CALL_BACKOFF) + 1):
        if attempt:
            sleep(CALL_BACKOFF[attempt - 1])
        reason, spent, _reserved = reserve(prompt, now)
        if reason:
            return f"(brain skipped: {reason})"
        try:
            r = requests.post(
                f"{base}/v1/messages",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                data=json.dumps(
                    {
                        "model": model,
                        "max_tokens": _MAX_TOKENS,
                        **({"system": system} if system else {}),
                        "messages": [{"role": "user", "content": prompt}],
                    }
                ),
                timeout=60,
            )
            r.raise_for_status()
            body = r.json()
            settle(body, spent, _reserved, now)
            parts = body.get("content") or []
            return "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
        except Exception as e:
            _write_spend(SPEND_PATH, now.strftime("%Y-%m"), spent)
            last = f"(brain error: {e})"
            if not _transient_network(e):
                return last
    return last
