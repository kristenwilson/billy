"""
transaction.py - Transaction creation and validation.

This module handles the creation and validation of both ILLiad and Alma transaction payloads.
Functions map citation data (from CSV or RIS) into transaction templates, then validate
that required fields are populated before submission.

Both systems can be targeted together ('both'), separately ('illiad' or 'alma'), or by default
based on configuration.

Notes:
- create_transaction now returns a 5-tuple to support both ILLiad and Alma transactions,
  plus metadata (title, author) for results file reporting.
- validate_transaction now has separate validation for each system (validate_illiad_transaction,
  validate_alma_transaction).
- System selection is flexible and can be overridden at the transaction level.

Author: Kristen Wilson, NC State Libraries, kmblake@ncsu.edu
Editor: Aditi Singh, NC State Libraries, asingh39@ncsu.edu
"""

from typing import Dict, Optional, Tuple
from transaction_templates import (
    get_transaction_templates_csv,
    get_transaction_templates_ris,
)
from alma_transaction_templates import (
    get_alma_transaction_templates_csv,
    get_alma_transaction_templates_ris,
)


def create_transaction(
    filetype: str,
    transaction_type: str,
    illiad_request_type: str,
    illiad_doc_type: str,
    email: str,
    pickup: str,
    entry: Dict,
    system: str = "illiad",
) -> Tuple[Optional[Dict], Optional[Dict], Optional[str], str, str]:
    """
    Create transaction payload(s) from a citation entry.

    This function maps citation fields from a CSV or RIS entry into transaction templates
    for one or more systems (ILLiad, Alma, or both). If the citation type is recognized,
    transactions are populated with values from the entry; unrecognized types return None
    with an error message. Title and author are extracted for inclusion in the results file.

    Args:
        filetype: Either 'csv' or 'ris'.
        transaction_type: Standardized transaction type (ILLiad template key: JOUR, BOOK, etc.).
        illiad_request_type: ILLiad request type (e.g., 'Article', 'Loan').
        illiad_doc_type: ILLiad document type (e.g., 'Book', 'Journal').
        email: User email.
        pickup: Pickup location.
        entry: Dict representing a single citation row (from CSV or RIS).
        system: Target system(s) - 'illiad', 'alma', or 'both'. Defaults to 'illiad'.

    Returns:
        Tuple (illiad_transaction, alma_transaction, error_message, title, author).
        - illiad_transaction: Dict with ILLiad transaction fields, or None if not targeted or unrecognized.
        - alma_transaction: Dict with Alma transaction fields, or None if not targeted or unrecognized.
        - error_message: None if successful, or a string describing the error.
        - title: Citation title (for results reporting).
        - author: Citation author (for results reporting).

    Notes:
        - If filetype is 'csv', title/author are retrieved from standard CSV columns.
        - If filetype is 'ris', title/author are retrieved from RIS-mapped keys.
        - If system is 'illiad', only illiad_transaction is populated.
        - If system is 'alma', only alma_transaction is populated.
        - If system is 'both', both transactions are populated.
        - Authors from RIS may be a list; kept as-is for later formatting.
    """
    # Extract title and author based on filetype
    if filetype == 'csv':
        title = entry.get('Title', '')
        author = entry.get('Author', '')
    elif filetype == 'ris':
        title = entry.get('primary_title', '')
        author = entry.get('authors', '')
    else:
        return None, None, "Unknown file type.", "", ""

    if system not in ('illiad', 'alma', 'both'):
        return None, None, f"Unknown system: {system}", title, author

    illiad_transaction = None
    alma_transaction = None
    error_message = None

    # Create ILLiad transaction if requested
    if system in ('illiad', 'both'):
        illiad_transaction, error_message = _create_illiad_transaction(
            filetype, transaction_type, email, pickup, entry, illiad_request_type, illiad_doc_type
        )
        if error_message:
            return None, None, error_message, title, author

    # Create Alma transaction if requested
    if system in ('alma', 'both'):
        alma_transaction, error_message = _create_alma_transaction(
            filetype, email, pickup, entry, illiad_request_type, illiad_doc_type
        )
        if error_message:
            return None, None, error_message, title, author

    return illiad_transaction, alma_transaction, None, title, author


def _create_illiad_transaction(
    filetype: str,
    transaction_type: str,
    email: str,
    pickup: str,
    entry: Dict,
    illiad_request_type: str,
    illiad_doc_type: str,
) -> Tuple[Optional[Dict], Optional[str]]:
    """
    Create an ILLiad transaction payload.

    Args:
        filetype: Either 'csv' or 'ris'.
        transaction_type: Standardized transaction type (JOUR, BOOK, CHAP, THES, CONF).
        email: User email.
        pickup: Pickup location.
        entry: Citation entry dict.
        illiad_request_type: ILLiad request type.
        illiad_doc_type: ILLiad document type.

    Returns:
        Tuple (transaction, error_message).
        - transaction: Dict with ILLiad fields, or None if error.
        - error_message: Error message if transaction_type not supported, None otherwise.
    """
    if filetype == 'csv':
        transaction_templates = get_transaction_templates_csv(
            email, pickup, entry, illiad_request_type, illiad_doc_type
        )
    elif filetype == 'ris':
        transaction_templates = get_transaction_templates_ris(
            email, pickup, entry, illiad_request_type, illiad_doc_type
        )
    else:
        return None, "Unknown file type."

    if transaction_type not in transaction_templates:
        return None, f'The Type field contains an unsupported citation type (ILLiad).'

    transaction = {
        k: entry.get(v, v)
        for k, v in transaction_templates[transaction_type].items()
    }
    return transaction, None


def _create_alma_transaction(
    filetype: str,
    email: str,
    pickup: str,
    entry: Dict,
    illiad_request_type: str,
    illiad_doc_type: str,
) -> Tuple[Optional[Dict], Optional[str]]:
    """
    Create an Alma transaction payload.

    Alma uses a simpler template structure with one template per citation type (CR or BK),
    regardless of specific document type.

    Args:
        filetype: Either 'csv' or 'ris'.
        email: User email.
        pickup: Pickup location.
        entry: Citation entry dict.
        illiad_request_type: ILLiad request type (used to determine Alma citation type).
        illiad_doc_type: ILLiad document type (not used for Alma template selection).

    Returns:
        Tuple (transaction, error_message).
        - transaction: Dict with Alma fields, or None if error.
        - error_message: Error message if mapping fails, None otherwise.
    """
    if filetype == 'csv':
        templates = get_alma_transaction_templates_csv(
            email, pickup, entry, illiad_request_type, illiad_doc_type
        )
    elif filetype == 'ris':
        templates = get_alma_transaction_templates_ris(
            email, pickup, entry, illiad_request_type, illiad_doc_type
        )
    else:
        return None, "Unknown file type."

    # Alma templates are keyed by citation type (CR or BK), not by document subtype
    if not templates:
        return None, f'The Type field contains an unsupported citation type (Alma).'

    # Get the single template from the dict (keyed by Alma citation type)
    template = next(iter(templates.values()))

    return template.copy(), None


def validate_illiad_transaction(transaction: Dict) -> Optional[str]:
    """
    Validate that an ILLiad transaction contains all required fields.

    This function checks for mandatory ILLiad transaction fields. The set of required
    fields depends on the request type. Field names are translated to user-friendly names 
    in error messages for clarity.

    Args:
        transaction: Dict representing an ILLiad transaction payload.

    Returns:
        None if validation passes - all required fields present and non-empty.
        A readable error message string if validation fails.

    Notes:
        - 'ItemInfo4' field (pickup location) is renamed to 'Pickup Location' in errors.
        - Empty strings and None values are treated as missing.
    """
    required_fields = ['ExternalUserId', 'RequestType', 'ProcessType']
    
    if transaction.get('RequestType') == 'Loan':
        required_fields.append('ItemInfo4')

    missing_fields = [
        field
        for field in required_fields
        if field not in transaction or not transaction[field]
    ]

    if 'ItemInfo4' in missing_fields:
        missing_fields.remove('ItemInfo4')
        missing_fields.append('Pickup Location')

    if missing_fields:
        error_message = f'[ILLiad] The following required fields are missing: {", ".join(missing_fields)}.'
        return error_message
    
    return None


def validate_alma_transaction(transaction: Dict) -> Optional[str]:
    """
    Validate that an Alma transaction contains all required fields.

    This function checks for mandatory Alma transaction fields. Required fields are based
    on the citation_type (CR or BK).

    Args:
        transaction: Dict representing an Alma transaction payload.

    Returns:
        None if validation passes - all required fields present and non-empty.
        A readable error message string if validation fails.

    Notes:
        - Required fields may vary based on format (DIGITAL vs PHYSICAL).
    """

    required_fields = ['user_id', 'title', 'citation_type', 'format']

    missing_fields = [
        field
        for field in required_fields
        if field not in transaction or not transaction[field]
    ]

    for field in ('citation_type', 'format'):
        if field not in missing_fields:
            value = transaction[field]
            if not isinstance(value, dict) or not value.get('value'):
                missing_fields.append(field)

    if missing_fields:
        error_message = f'[Alma] The following required fields are missing: {", ".join(missing_fields)}.'
        return error_message
    
    return None


def validate_transaction(transaction: Dict, system: str = 'illiad') -> Optional[str]:
    """
    Validate a transaction for the specified system.

    Args:
        transaction: Dict representing a transaction payload.
        system: Target system - 'illiad' or 'alma'.

    Returns:
        None if validation passes, error message string otherwise.
    """
    if system == 'illiad':
        return validate_illiad_transaction(transaction)
    elif system == 'alma':
        return validate_alma_transaction(transaction)
    else:
        return f"Unknown system: {system}"