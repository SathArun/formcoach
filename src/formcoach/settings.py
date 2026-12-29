"""Remember each person's height and bench angle on this computer."""

import json

from . import FormCoachError
from .history import alone, home, write_json


def path():
    return home() / "settings.json"


def _everyone():
    if not path().exists():
        return {}
    try:
        people = json.loads(path().read_text(encoding="utf-8"))["people"]
        if not all(isinstance(v, (int, float)) for saved in people.values() for v in saved.values()):
            raise ValueError("not a number")
        return people
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise FormCoachError(f"The settings file is damaged: {path()}. Rename it to start a new one.") from e


def load(person):
    """What is known about this person: "height" in cm and "bench" in degrees, if they were ever given."""
    return dict(_everyone().get(person, {}))


def save(person, **new):
    """Update this person's settings. None forgets a setting."""
    with alone(path()):
        people = _everyone()
        mine = {k: v for k, v in {**people.get(person, {}), **new}.items() if v is not None}
        if mine != people.get(person, {}):
            write_json(path(), {"version": 1, "people": {**people, person: mine}})


def people():
    """The names of everyone with saved settings."""
    return list(_everyone())
