"""
config.py - Typed application configuration loader.

This module loads runtime configuration from environment variables (and an optional .env file),
validates required values, and exposes a single, typed Settings object for the application to use.

Supports both ILLiad and Alma transaction systems. Configuration can specify which system(s)
to target for transaction submission.

Notes:
- Provide a single source of truth (Settings) to simplify imports across the codebase.
- Fail fast with ConfigError for missing/invalid configuration so callers can map to exit codes.
- Compute filesystem paths relative to the package to avoid leaking assumptions to callers.

"""

from dataclasses import dataclass
import os
from typing import Dict, List, Tuple, Optional
from dotenv import load_dotenv
import yaml
from exceptions import ConfigError


load_dotenv()

@dataclass(frozen=True)
class Settings:
    """
    Immutable container for application settings.

    Attributes:
        illiad_api_base: Base URL for the ILLiad API.
        illiad_api_key: API key used to authenticate to the ILLiad API.
        alma_enabled: Whether to enable Alma transaction submission.
        alma_api_base: Base URL for the Alma API (if alma_enabled).
        alma_api_key: API key used to authenticate to the Alma API (if alma_enabled).
        default_system: Default system to target ('illiad' or 'alma').
        pickup_locations: Display labels mapped to ILLiad and Alma pickup codes.
        data_files_dir: Absolute path to the data_files directory.
        results_dir: Absolute path to the results directory (test/normal mode).
        test_results_dir: Absolute path to the test results directory (dev mode).
    """

    illiad_api_base: str
    illiad_api_key: str
    alma_enabled: bool
    alma_api_base: Optional[str]
    alma_api_key: Optional[str]
    default_system: str
    pickup_locations: Dict[str, Dict[str, Optional[str]]]
    data_files_dir: str
    results_dir: str
    test_results_dir: str

def _compute_paths() -> Tuple[str, str, str]:
    """
    Compute canonical filesystem paths used by the application.

    Returns:
        Tuple of (data_files_dir, results_dir, test_results_dir), all absolute paths.
    """

    package_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_files_dir = os.path.join(package_root, "data_files")
    results_dir = os.path.join(data_files_dir, "results")
    test_results_dir = os.path.join(package_root, "test", "data", "actual")
    return (data_files_dir, results_dir, test_results_dir)


def _load_pickup_locations(path: str) -> Dict[str, Dict[str, Optional[str]]]:
    try:
        with open(path, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except (OSError, yaml.YAMLError) as e:
        raise ConfigError(f"Unable to load pickup locations from {path}: {e}") from e

    locations = config.get("pickup_locations") if isinstance(config, dict) else None
    if not isinstance(locations, list) or not locations:
        raise ConfigError(
            f"{path} must define a non-empty 'pickup_locations' list."
        )

    configured_locations: Dict[str, Dict[str, Optional[str]]] = {}
    for index, location in enumerate(locations, start=1):
        if not isinstance(location, dict):
            raise ConfigError(f"Pickup location entry {index} must be a mapping.")

        label = location.get("label")
        if not isinstance(label, str) or not label.strip():
            raise ConfigError(f"Pickup location entry {index} needs a non-empty label.")
        label = label.strip()
        if label in configured_locations:
            raise ConfigError(f"Duplicate pickup location label: {label}")

        system_codes: Dict[str, Optional[str]] = {}
        for system in ("illiad", "alma"):
            code = location.get(system)
            if code is not None and (not isinstance(code, str) or not code.strip()):
                raise ConfigError(
                    f"Pickup location '{label}' has an invalid {system} code."
                )
            system_codes[system] = code.strip() if isinstance(code, str) else None

        if not any(system_codes.values()):
            raise ConfigError(
                f"Pickup location '{label}' needs an ILLiad or Alma code."
            )
        configured_locations[label] = system_codes

    return configured_locations

def _load_settings(env_path: Optional[str] = None) -> Settings:
    """
    Read environment variables, validate them, and return a Settings instance.

    Args:
        env_path: Optional path to a .env file to load (if provided, load_dotenv is called on it).

    Raises:
        ConfigError: If any required configuration is missing or malformed.

    Notes:
        - Pickup locations are loaded from PICKUP_LOCATIONS_FILE.
        - Alma configuration is optional; if ALMA_ENABLED is not set, Alma is disabled.
        - DEFAULT_SYSTEM defaults to 'illiad' if not set.
        - This function raises ConfigError so callers can map the error
          to a specific exit code and user-facing message.
    """
    # Allow explicit .env path for testing; otherwise rely on previously loaded env.
    if env_path:
        load_dotenv(env_path)

    # ILLiad configuration
    illiad_api_base = (os.getenv("ILLIAD_API_BASE") or "").strip()
    illiad_api_key = (os.getenv("ILLIAD_API_KEY") or "").strip()
    # Alma configuration (optional)
    alma_enabled_str = (os.getenv("ALMA_ENABLED") or "false").strip().lower()
    if alma_enabled_str not in ("true", "1", "yes", "false", "0", "no"):
        raise ConfigError("ALMA_ENABLED must be true or false")
    alma_enabled = alma_enabled_str in ("true", "1", "yes")
    alma_api_base = (os.getenv("ALMA_API_BASE") or "").strip() if alma_enabled else None
    alma_api_key = (os.getenv("ALMA_API_KEY") or "").strip() if alma_enabled else None
    default_system = (os.getenv("DEFAULT_SYSTEM") or "illiad").strip().lower()
    
    if default_system not in ("illiad", "alma"):
        raise ConfigError("DEFAULT_SYSTEM must be 'illiad' or 'alma'")
    if default_system == "alma" and not alma_enabled:
        raise ConfigError("DEFAULT_SYSTEM is alma but ALMA_ENABLED is not true")
    
    package_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    pickup_locations_path = (os.getenv("PICKUP_LOCATIONS_FILE") or "pickup_locations.yaml").strip()
    if not os.path.isabs(pickup_locations_path):
        pickup_locations_path = os.path.join(package_root, pickup_locations_path)
    pickup_locations = _load_pickup_locations(pickup_locations_path)
    
    data_files_dir, results_dir, test_results_dir = _compute_paths()
    
    return Settings(
        illiad_api_base=illiad_api_base,
        illiad_api_key=illiad_api_key,
        alma_enabled=alma_enabled,
        alma_api_base=alma_api_base,
        alma_api_key=alma_api_key,
        default_system=default_system,
        pickup_locations=pickup_locations,
        data_files_dir=os.path.abspath(data_files_dir),
        results_dir=os.path.abspath(results_dir),
        test_results_dir=os.path.abspath(test_results_dir),
    )


# Single source of truth for application configuration.
# Other modules should import `settings` and reference its attributes.
settings: Settings = _load_settings()