"""Offline provider comparison; never changes the existing NLP decision.

Only enumerated fabricated fixtures may reach the replay provider. No HTTP
client, environment credentials, production promotion or tool execution.
"""
from dataclasses import dataclass
import json
from quality_lab.core_nlp import analyze

FIXTURES = {
    "delay": "ما وصل الطلب",
    "mixed": "الطلب جيد لكن تاخر",
    "positive": "ما قصرت",
}
LABELS = frozenset(("positive", "negative", "neutral", "abstain"))
PROVIDERS = frozenset(("minimax", "openai", "anthropic"))

def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result

def _reject_constant(_):
    raise ValueError("nonfinite")

@dataclass(frozen=True)
class Shadow:
    provider: str
    status: str
    sentiment: str | None = None
    evidence: str = "offline_fixture_only"

@dataclass(frozen=True)
class Comparison:
    baseline: dict
    candidate: Shadow
    selected: str = "existing_nlp"
    release_authorized: bool = False

class ReplayProvider:
    """Explicitly local, bounded replay of synthetic outputs."""
    def __init__(self, outputs):
        if type(outputs) is not dict or set(outputs) - set(FIXTURES):
            raise ValueError("unknown fixture")
        self._outputs = dict(outputs)

    def run(self, fixture_id):
        return self._outputs.get(fixture_id)

def compare(text, *, fixture_id=None, provider="minimax", enabled=False, replay=None):
    baseline = analyze(text)
    if type(provider) is not str or provider not in PROVIDERS:
        return Comparison(baseline, Shadow("unknown", "unavailable"))
    if enabled is not True:
        return Comparison(baseline, Shadow(provider, "disabled"))
    if (type(fixture_id) is not str or fixture_id not in FIXTURES
            or type(text) is not str or text != FIXTURES[fixture_id]):
        return Comparison(baseline, Shadow(provider, "denied_nonfixture"))
    if type(replay) is not ReplayProvider:
        return Comparison(baseline, Shadow(provider, "unavailable"))
    try:
        raw = replay.run(fixture_id)
        if raw is None:
            return Comparison(baseline, Shadow(provider, "unavailable"))
        if type(raw) is not str or len(raw.encode("utf8")) > 1024:
            raise ValueError("response")
        data = json.loads(raw, object_pairs_hook=_unique, parse_constant=_reject_constant)
        if (type(data) is not dict or set(data) != {"sentiment"}
                or type(data["sentiment"]) is not str or data["sentiment"] not in LABELS):
            raise ValueError("schema")
        return Comparison(baseline, Shadow(provider, "review_only", data["sentiment"]))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        return Comparison(baseline, Shadow(provider, "invalid_response"))
    except Exception:
        return Comparison(baseline, Shadow(provider, "provider_error"))
