#!/usr/bin/env python3
"""
alma_transaction_templates.py - Alma transaction template management.

This module provides transaction payload templates for different citation types
tailored for Alma API submission. It mirrors the structure of transaction_templates.py
but uses Alma-specific field names and request types.

Templates are structured as nested dicts mapping citation type combinations to field
mappings. Field mappings define how entry fields map to Alma transaction fields.

Alma uses a different set of fields and enums than ILLiad:
- citation_type and format are derived from alma_mappings.yaml
- Alma request types use different codes/enums than ILLiad
- Required fields vary by document type and format (Electronic vs Physical)

Notes:
- Alma field names and enums need to be verified against API documentation
- Citation type mapping uses the request types defined in alma_mappings.yaml
- Authors from RIS are converted to comma-separated strings for compatibility with Alma templates

Author: Kristen Wilson, NC State Libraries, kmblake@ncsu.edu
"""

import yaml
import logging
import os
from typing import Dict, Optional, Tuple, Union

logger = logging.getLogger(__name__)


def get_alma_citation_type(illiad_request_type: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Map ILLiad request type to Alma citation_type and format.

    This function loads the mappings from alma_mappings.yaml and matches
    the provided ILLiad request type to retrieve the corresponding Alma citation_type
    and format. The mapping is simple: Article request types map to CR/DIGITAL, and
    Loan request types map to BK/PHYSICAL, regardless of the specific document type.

    Args:
        illiad_request_type: ILLiad request type (e.g., 'Article', 'Loan').

    Returns:
        Tuple (alma_citation_type, alma_format).
        - alma_citation_type: Alma citation type ('CR' for articles, 'BK' for books).
        - alma_format: Alma format ('DIGITAL' for articles, 'PHYSICAL' for loans).
        Returns (None, None) if the request type is not recognized.

    Notes:
        - Mapping is case-sensitive and expects exact ILLiad request type strings.
        - If no mapping exists, returns (None, None) and logs a warning.
    """
    try:
        with open(os.path.join(os.path.dirname(__file__), "alma_mappings.yaml"), "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except (FileNotFoundError, yaml.YAMLError) as e:
        logger.error("Failed to load alma_mappings.yaml: %s", str(e))
        return None, None

    # Retrieve the mapping from the simplified structure
    alma_mappings = config.get('by_illiad_request_type', {})
    mapping = alma_mappings.get(illiad_request_type)

    if mapping:
        return mapping.get('citation_type'), mapping.get('format')
    else:
        logger.warning("No Alma mapping found for illiad_request_type=%s", illiad_request_type)
        return None, None


def get_alma_transaction_templates_csv(
    email: str, pickup: str, row: Dict, illiad_request_type: str, illiad_doc_type: str
) -> Dict[str, Dict[str, Union[str, Dict[str, str]]]]:
    """
    Generate Alma transaction template for CSV-sourced citations.

    This function returns a dict with a single transaction template keyed by Alma citation type.
    Alma uses only two citation types (CR for articles, BK for books), so a single template
    per type is sufficient. The template is a field mapping that defines how to populate Alma
    transaction fields from CSV row data.

    Args:
        email: User email (Alma user identifier).
        pickup: Pickup location (required for physical/PHYSICAL requests).
        row: Dict representing a single CSV row (column names as keys).
        illiad_request_type: ILLiad request type (e.g., 'Article', 'Loan').
        illiad_doc_type: ILLiad document type (not used for template selection, but kept for API compatibility).

    Returns:
        Dict with a single transaction template.
        Key is the Alma citation type (CR or BK), value is the field mapping dict.

    Notes:
        - Templates assume standard Zotero CSV column names (Title, Author, Publication Title, etc.)
        - Pickup location is included for all templates; Alma will handle whether it's needed
        - Citation type and format are derived from illiad_request_type only
    """
    
    # Get Alma citation type and format for this request type
    alma_citation_type, alma_format = get_alma_citation_type(illiad_request_type)
    
    if not alma_citation_type or not alma_format:
        logger.warning(
            "No Alma citation type mapping for request_type=%s",
            illiad_request_type
        )
        return {}

    # Return a single template keyed by Alma citation type
    return {
        alma_citation_type: {
            'user_id': email,
            'title': row.get('Title', ''),
            'author': row.get('Author', ''),
            'journal_title': row.get('Publication Title', ''),
            'volume': row.get('Volume', ''),
            'issue': row.get('Issue', ''),
            'year': row.get('Publication Year', ''),
            'pages': row.get('Pages', ''),
            'publisher': row.get('Publisher', ''),
            'isbn': row.get('ISBN', ''),
            'issn': row.get('ISSN', ''),
            'doi': row.get('DOI', ''),
            'pickup_location_type': "LIBRARY",
            'pickup_location': {
                'value': pickup
            },
            'citation_type': {
                "value": alma_citation_type
            },
            'format': {
                'value': alma_format
            },
        }
    }


def get_alma_transaction_templates_ris(
    email: str, pickup: str, entry: Dict, illiad_request_type: str, illiad_doc_type: str
) -> Dict[str, Dict[str, Union[str, Dict[str, str]]]]:
    """
    Generate Alma transaction template for RIS-sourced citations.

    This function returns a dict with a single transaction template keyed by Alma citation type.
    Alma uses only two citation types (CR for articles, BK for books), so a single template
    per type is sufficient. The template uses RIS field names (mapped to standardized keys by
    rispy_mapping.py) to populate Alma fields. RIS author lists are converted to comma-separated
    strings for compatibility.

    Args:
        email: User email (Alma user identifier).
        pickup: Pickup location (required for physical/PHYSICAL requests).
        entry: Dict representing a single RIS entry (with standardized RIS field names).
        illiad_request_type: ILLiad request type (e.g., 'Article', 'Loan').
        illiad_doc_type: ILLiad document type (not used for template selection, but kept for API compatibility).

    Returns:
        Dict with a single transaction template.
        Key is the Alma citation type (CR or BK), value is the field mapping dict.

    Notes:
        - RIS entries have authors as a list; templates expect a comma-separated string
        - Page ranges are constructed by concatenating start_page and end_page with a hyphen
        - RIS field names are standardized by rispy_mapping.map_rispy() before reaching this function
    """
    
    # Get Alma citation type and format for this request type
    alma_citation_type, alma_format = get_alma_citation_type(illiad_request_type)
    
    if not alma_citation_type or not alma_format:
        logger.warning(
            "No Alma citation type mapping for request_type=%s",
            illiad_request_type
        )
        return {}

    # Return a single template keyed by Alma citation type
    return {
        alma_citation_type: {
            'user_id': email,
            'title': entry.get('primary_title', ''),
            'author': ', '.join(entry.get('authors', '')) if isinstance(entry.get('authors', ''), list) else entry.get('authors', ''),
            'journal_title': entry.get('secondary_title', ''),
            'volume': entry.get('volume', ''),
            'issue': entry.get('number', ''),
            'year': entry.get('year', ''),
            'pages': entry.get('start_page', '') + '-' + entry.get('end_page', ''),
            'publisher': entry.get('publisher', ''),
            'isbn': entry.get('isbn', ''),
            'issn': entry.get('issn', ''),
            'doi': entry.get('doi', ''),
            'pickup_location_type': "LIBRARY",
            'pickup_location': {
                'value': pickup
            },            
            'citation_type': {'value': alma_citation_type},
            'format': {'value': alma_format},
        }
    }
