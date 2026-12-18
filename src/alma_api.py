#!/usr/bin/env python3
"""
alma_api.py - Alma API helpers.

This module provides wrappers around requests to verify user credentials and submit
transactions to the Alma API. Functions raise domain exceptions (from exceptions.py)
for callers to handle.

Alma API communication differs from ILLiad:
- TODO: Confirm Alma authentication method (header format, parameter names)
- TODO: Verify user lookup endpoint and response structure
- TODO: Verify transaction submission endpoint and expected response
- TODO: Document Alma-specific error codes and messages

Notes:
- Checks for authentication and user validation errors to raise specific domain exceptions
- Network/JSON errors are re-raised with original context preserved
- Logging is intended for diagnostic context; user-visible messages are produced by callers

Author: Kristen Wilson, NC State Libraries, kmblake@ncsu.edu
"""

import logging
from typing import List, Tuple, Optional, Dict

import requests

from exceptions import (
    APIError,
    APIAuthenticationError,
    UserNotFoundError,
    TransactionSubmissionError,
)

logger = logging.getLogger(__name__)


def check_user_alma(user_id: str, api_base: str, api_key: str, messages: List[str]) -> List[str]:
    """
    Verify that a user exists in Alma and is authorized to place requests.

    Args:
        user_id: Alma user identifier (email or institutional ID - TODO: confirm).
        api_base: Base URL of the Alma API (e.g., https://api-eu.hosted.exlibrisgroup.com/almaws/v1).
        api_key: API key for Alma authentication.
        messages: List to append status messages for the caller.

    Returns:
        The updated messages list.

    Raises:
        APIAuthenticationError: when the API returns 401 (invalid credentials).
        UserNotFoundError: when the API returns 404 for the user.
        APIError: for other API / network / response issues.

    Notes:
        - TODO: Confirm Alma user endpoint path and parameter format
        - TODO: Confirm expected response structure indicating user is authorized
        - TODO: Document any Alma-specific "cleared" or authorization status equivalent
    """

    # TODO: Verify correct endpoint and parameter format for Alma
    api_url = f"{api_base}/users/{user_id}"
    
    # TODO: Confirm Alma authentication header format and parameter names
    # Placeholder assumes similar structure to ILLiad, but needs verification
    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {api_key}'  # TODO: Confirm Bearer token vs ApiKey format
    }

    try:
        logger.debug("Checking Alma user: %s", api_url)
        response = requests.get(api_url, headers=headers, timeout=10)

        # Check common status codes first for clearer domain errors
        if response.status_code == 401:
            logger.error("Alma API authentication failed (401)")
            raise APIAuthenticationError(
                "Invalid Alma API key. Check the API credentials in config.py",
                status_code=401
            )
        
        if response.status_code == 404:
            logger.error("Alma user not found: %s", user_id)
            raise UserNotFoundError(f"User {user_id} not found in Alma.", status_code=404)
        
        # Convert other 4xx/5xx into HTTPError so we can handle uniformly below
        response.raise_for_status()

        data = response.json()
        
        # TODO: Confirm Alma response structure and authorization status field
        # Placeholder checks for a 'status' field; adjust based on actual Alma API
        status = data.get('status')
        if status and status.lower() == 'active':
            messages.append(f'Alma user {user_id} confirmed and active.')
            return messages
        else:
            logger.warning("Alma user %s found but status is not active: %s", user_id, status)
            messages.append(f'Alma user {user_id} found but may not be active.')
            return messages

    except requests.exceptions.Timeout as e:
        logger.error("Alma API request timed out for %s", api_url)
        raise APIError(f"Alma API request timed out: {str(e)}") from e
    except requests.exceptions.RequestException as e:
        logger.error("Alma API request failed: %s", str(e))
        raise APIError(f"Alma API request error: {str(e)}") from e
    except (ValueError, KeyError) as e:
        logger.error("Error parsing Alma API response: %s", str(e))
        raise APIError(f"Error parsing Alma API response: {str(e)}") from e


def submit_transaction_alma(
    transaction: Dict,
    api_base: str,
    api_key: str,
    messages: List[str]
) -> Tuple[bool, str]:
    """
    Submit a transaction request to the Alma API.

    Args:
        transaction: Dict containing the Alma transaction payload.
        api_base: Base URL of the Alma API.
        api_key: API key for Alma authentication.
        messages: List to append status messages for the caller.

    Returns:
        Tuple (success, transaction_id).
        - success: True if submission was successful, False otherwise.
        - transaction_id: Alma request ID if successful, or error message if failed.

    Notes:
        - TODO: Confirm Alma transaction submission endpoint path
        - TODO: Confirm expected request payload format (may need transformation)
        - TODO: Confirm successful response structure and transaction ID field name
        - TODO: Document Alma-specific error codes and appropriate handling
        - Errors are logged but not raised; allow caller to decide how to handle failures
    """

    # TODO: Verify correct endpoint path for Alma transaction submission
    api_url = f"{api_base}/requests"
    
    # TODO: Confirm Alma authentication header format
    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}'  # TODO: Confirm Bearer token vs ApiKey format
    }

    try:
        logger.debug("Submitting Alma transaction to %s", api_url)
        
        # TODO: Confirm transaction payload format matches Alma API requirements
        # May need to transform alma_transaction_templates output to Alma's expected format
        response = requests.post(
            api_url,
            json=transaction,
            headers=headers,
            timeout=10
        )

        # Check status codes
        if response.status_code == 401:
            logger.error("Alma API authentication failed (401) during submission")
            error_msg = "Alma API authentication error. Check credentials."
            messages.append(error_msg)
            return False, error_msg

        # TODO: Confirm Alma's successful response code (201, 200, etc.)
        if response.status_code not in [200, 201]:
            logger.warning("Alma API returned status %d", response.status_code)
            error_msg = f"Alma API error (HTTP {response.status_code})"
            messages.append(error_msg)
            return False, error_msg

        data = response.json()
        
        # TODO: Confirm the response field name for transaction/request ID
        transaction_id = data.get('id') or data.get('request_id') or data.get('transaction_id')
        
        if transaction_id:
            success_msg = f"Transaction submitted to Alma: {transaction_id}"
            logger.info(success_msg)
            messages.append(success_msg)
            return True, transaction_id
        else:
            logger.warning("Alma API response missing transaction ID: %s", data)
            warning_msg = "Alma transaction submitted but no ID returned."
            messages.append(warning_msg)
            return True, "UNKNOWN"  # Success but missing transaction ID

    except requests.exceptions.Timeout as e:
        logger.error("Alma API request timed out")
        error_msg = f"Alma API request timed out: {str(e)}"
        messages.append(error_msg)
        return False, error_msg
    except requests.exceptions.RequestException as e:
        logger.error("Alma API request failed: %s", str(e))
        error_msg = f"Alma API request error: {str(e)}"
        messages.append(error_msg)
        return False, error_msg
    except (ValueError, KeyError) as e:
        logger.error("Error parsing Alma API response: %s", str(e))
        error_msg = f"Error parsing Alma API response: {str(e)}"
        messages.append(error_msg)
        return False, error_msg


def validate_alma_credentials(api_base: str, api_key: str) -> Tuple[bool, str]:
    """
    Test Alma API connectivity and credentials.

    Args:
        api_base: Base URL of the Alma API.
        api_key: API key for Alma authentication.

    Returns:
        Tuple (success, message).
        - success: True if credentials are valid and API is reachable, False otherwise.
        - message: Status message describing the result.

    Notes:
        - TODO: Identify a lightweight Alma endpoint to validate credentials
        - This is intended for pre-flight validation before processing transactions
        - Similar to but separate from check_user_alma, which validates a specific user
    """

    # TODO: Identify a suitable Alma endpoint for credential validation
    # Possibly the Alma "ping" or status endpoint, or a simple list endpoint with 0 results
    api_url = f"{api_base}/users"  # Placeholder - adjust based on Alma capabilities
    
    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {api_key}'  # TODO: Confirm Bearer token vs ApiKey format
    }

    try:
        logger.debug("Validating Alma credentials with %s", api_url)
        response = requests.get(api_url, headers=headers, timeout=10)

        if response.status_code == 401:
            return False, "Alma API authentication failed: Invalid API key"

        if response.status_code == 200:
            return True, "Alma API credentials validated successfully"

        return False, f"Alma API returned unexpected status {response.status_code}"

    except requests.exceptions.Timeout:
        return False, "Alma API request timed out"
    except requests.exceptions.RequestException as e:
        return False, f"Alma API request error: {str(e)}"
    except Exception as e:
        return False, f"Unexpected error validating Alma credentials: {str(e)}"
