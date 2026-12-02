"""Policy mappings catalog loader with fail-closed CatalogNotFoundError."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

DEFAULT_CATALOG_PATH = Path("config/policy_mappings.json")


class CatalogNotFoundError(RuntimeError):
    """Raised when config/policy_mappings.json is missing, unreadable, or corrupted."""


class PolicyCatalogEntry(BaseModel):
    """Immutable policy catalog mapping entry."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    policy_type: str = Field(min_length=1)
    display_name: str = Field(min_length=1)
    default_coverage_limit_usd: float = Field(ge=0.0)
    default_deductible_usd: float = Field(ge=0.0)
    default_coinsurance_pct: float = Field(default=1.0, gt=0.0, le=1.0)
    standard_exclusions: tuple[str, ...] = ()


def normalize_nfkc(value: str) -> str:
    """Normalize text with Unicode NFKC, strip whitespace, and casefold."""
    return unicodedata.normalize("NFKC", value).strip().casefold()


def load_policy_catalog(catalog_path: Path | None = None) -> dict[str, PolicyCatalogEntry]:
    """Load and validate config/policy_mappings.json; raise CatalogNotFoundError on failure."""
    target = catalog_path or DEFAULT_CATALOG_PATH
    if not target.exists() or not target.is_file():
        raise CatalogNotFoundError(
            f"Policy catalog missing at '{target}'; refusing silent $0.0 payout default."
        )
    try:
        raw_text = target.read_text(encoding="utf-8")
        raw_data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CatalogNotFoundError(
            f"Policy catalog unreadable or corrupted at '{target}': {exc}"
        ) from exc

    if not isinstance(raw_data, dict) or not raw_data:
        raise CatalogNotFoundError(f"Policy catalog at '{target}' must be a non-empty JSON object.")

    catalog: dict[str, PolicyCatalogEntry] = {}
    for key, entry_data in raw_data.items():
        if not isinstance(key, str) or not isinstance(entry_data, dict):
            raise CatalogNotFoundError(
                f"Corrupted policy catalog entry for key '{key}' in '{target}'."
            )
        try:
            entry = PolicyCatalogEntry.model_validate(entry_data)
        except ValidationError as exc:
            raise CatalogNotFoundError(
                f"Invalid policy catalog schema for '{key}' in '{target}': {exc}"
            ) from exc
        catalog[normalize_nfkc(key)] = entry
    return catalog


def lookup_policy_mapping(
    policy_type: str,
    catalog_path: Path | None = None,
) -> PolicyCatalogEntry:
    """Look up a policy_type in the catalog; raise ValueError if unknown."""
    catalog = load_policy_catalog(catalog_path=catalog_path)
    normalized = normalize_nfkc(policy_type)
    if normalized not in catalog:
        raise ValueError(f"Unknown policy_type '{policy_type}' not in policy catalog.")
    return catalog[normalized]
