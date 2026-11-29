"""TOML configuration with XDG defaults."""

import dataclasses
import os
import pathlib
import tomllib

APP_NAME = "scanpipeline"
CONFIG_NAME = "config.toml"
DEFAULT_POP3_PORT = 995
DEFAULT_LANGUAGES = ["deu", "eng", "fra", "kor", "nld"]
DEFAULT_BLANK_INK_COVERAGE = 0.005


def _xdg(env_var: str, fallback: str) -> pathlib.Path:
    """XDG base dir: the env var when absolute, else a home-relative fallback."""
    value = os.environ.get(env_var, "")
    return pathlib.Path(value) if value.startswith("/") else pathlib.Path.home() / fallback


def default_config_path() -> pathlib.Path:
    """Default config file location under XDG_CONFIG_HOME."""
    return _xdg("XDG_CONFIG_HOME", ".config") / APP_NAME / CONFIG_NAME


def default_data_root() -> pathlib.Path:
    """Default vault location under XDG_DATA_HOME."""
    return _xdg("XDG_DATA_HOME", ".local/share") / APP_NAME


def default_cache_dir() -> pathlib.Path:
    """Default cache location under XDG_CACHE_HOME."""
    return _xdg("XDG_CACHE_HOME", ".cache") / APP_NAME


def default_surface_root() -> pathlib.Path:
    """Default staging surface location."""
    return pathlib.Path.home() / "Documents" / "Scan-Eingang"


@dataclasses.dataclass
class Pop3:
    """POP3 mailbox settings; the password lives only in the config file."""

    host: str | None = None
    port: int = DEFAULT_POP3_PORT
    user: str | None = None
    password: str | None = None
    sender_filter: str | None = None


@dataclasses.dataclass
class Thresholds:
    """Processing thresholds; calibration lands with the processor."""

    blank_ink_coverage: float = DEFAULT_BLANK_INK_COVERAGE


@dataclasses.dataclass
class Config:
    """Resolved configuration: vault/surface/cache locations and settings."""

    data_root: pathlib.Path
    surface_root: pathlib.Path
    cache_dir: pathlib.Path
    languages: list[str] = dataclasses.field(default_factory=lambda: list(DEFAULT_LANGUAGES))
    pop3: Pop3 = dataclasses.field(default_factory=Pop3)
    thresholds: Thresholds = dataclasses.field(default_factory=Thresholds)


def _path(data: dict, key: str, default: pathlib.Path) -> pathlib.Path:
    if key not in data:
        return default
    value = data[key]
    if not isinstance(value, str):
        # Config files are user input: a wrong type is a user error, hence ValueError.
        raise ValueError(f"config key {key!r} must be a string path")  # noqa: TRY004
    return absolute(pathlib.Path(value).expanduser(), key)


def absolute(path: pathlib.Path, what: str) -> pathlib.Path:
    """Require an absolute path — a relative one silently means the CWD."""
    if not path.is_absolute():
        raise ValueError(f"{what} must be an absolute path (got {str(path)!r})")
    return path


def _languages(data: dict) -> list[str]:
    value = data.get("languages", DEFAULT_LANGUAGES)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("config key 'languages' must be a list of language codes")
    return list(value)


def _pop3(data: dict) -> Pop3:
    entry = data.get("pop3", {})
    if not isinstance(entry, dict):
        raise ValueError("config key 'pop3' must be a table")  # noqa: TRY004
    settings = Pop3()
    for key in ("host", "user", "password", "sender_filter"):
        value = entry.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError(f"config key 'pop3.{key}' must be a string")  # noqa: TRY004
        setattr(settings, key, value)
    port = entry.get("port", DEFAULT_POP3_PORT)
    if not isinstance(port, int) or isinstance(port, bool):
        raise ValueError("config key 'pop3.port' must be an integer")  # noqa: TRY004
    settings.port = port
    return settings


def _thresholds(data: dict) -> Thresholds:
    entry = data.get("thresholds", {})
    if not isinstance(entry, dict):
        raise ValueError("config key 'thresholds' must be a table")  # noqa: TRY004
    value = entry.get("blank_ink_coverage", DEFAULT_BLANK_INK_COVERAGE)
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise ValueError("config key 'thresholds.blank_ink_coverage' must be a number")  # noqa: TRY004
    coverage = float(value)
    if not 0.0 <= coverage <= 1.0:
        raise ValueError("config key 'thresholds.blank_ink_coverage' must be between 0 and 1")
    return Thresholds(blank_ink_coverage=coverage)


def load(path: os.PathLike | str | None = None) -> Config:
    """Load configuration from path (default: the XDG config location)."""
    path = default_config_path() if path is None else pathlib.Path(path)
    data: dict = {}
    if path.is_file():
        with path.open("rb") as stream:
            data = tomllib.load(stream)
    return Config(
        data_root=_path(data, "data_root", default_data_root()),
        surface_root=_path(data, "surface_root", default_surface_root()),
        cache_dir=_path(data, "cache_dir", default_cache_dir()),
        languages=_languages(data),
        pop3=_pop3(data),
        thresholds=_thresholds(data),
    )
