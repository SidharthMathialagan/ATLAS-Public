"""Local-only settings shared by credit and equity workspaces."""
import os
from pathlib import Path
import tomllib

LOCAL_SETTINGS = Path.home() / ".config" / "atlas" / "settings.toml"


def sec_contact(override="", *, path=None):
    """Prefer a session override, then environment, then the private file."""
    value = override.strip() or os.getenv("ATLAS_SEC_CONTACT", "").strip()
    if value:
        return value
    settings = path if path is not None else LOCAL_SETTINGS
    try:
        with settings.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        return ""
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError("ATLAS could not read the local SEC settings file. Check its permissions and TOML syntax.") from exc
    value = data.get("sec_contact", "")
    if not isinstance(value, str):
        raise ValueError("The local SEC contact setting must be a quoted email address.")
    return value.strip()
