#!/usr/bin/env python3
"""
alma_api.py - Alma API helpers.

This module provides wrappers around requests to verify user credentials and submit
transactions to the Alma API. Functions raise domain exceptions (from exceptions.py)
for callers to handle.

Notes:
- Checks for authentication and user validation errors to raise specific domain exceptions
- Network/JSON errors are re-raised with original context preserved
- Logging is intended for diagnostic context; user-visible messages are produced by callers

Author: Kristen Wilson, NC State Libraries, kmblake@ncsu.edu
"""

import logging
from typing import List, Tuple, Optional, Dict
from datetime import date

import requests

from exceptions import (
    APIError,
    APIAuthenticationError,
    UserNotFoundError,
    UserNotClearedError,
    TransactionSubmissionError,
)

logger = logging.getLogger(__name__)


def check_user_alma(user_id: str, api_base: str, api_key: str, messages: List[str]) -> List[str]:
    """
    Verify that a user exists in Alma and check their account status.

    Args:
        user_id: Alma user identifier (email or institutional ID).
        api_base: Base URL of the Alma API (e.g., https://api-eu.hosted.exlibrisgroup.com/almaws/v1).
        api_key: API key for Alma authentication.
        messages: List to append status messages for the caller.

    Returns:
        The updated messages list.

    Raises:
        APIAuthenticationError: when the API returns 401 (invalid credentials).
        UserNotFoundError: when the API returns 404 for the user.
        APIError: for other API / network / response issues.

    """

    api_url = f"{api_base}/users/{user_id}"
    
    headers = {
        'Accept': 'application/json',
        'Authorization': f'apikey {api_key}'
    }

    try:
        logger.debug("Checking Alma user: %s", api_url)
        response = requests.get(api_url, headers=headers, timeout=100)

        response_data = parse_alma_response(response)
        errors = get_alma_errors(response_data)

        if response.status_code >= 400:
            if errors:
                first_error = errors[0]
                error_message = format_alma_errors(errors)
                tracking_id = first_error.get("trackingId")

                logger.error(
                    "Alma error %s: %s; tracking ID: %s",
                    first_error.get("errorCode"),
                    first_error.get("errorMessage"),
                    tracking_id,
                )
            else:
                error_message = response.text or f"Alma API error (HTTP {response.status_code})"
                logger.error("Alma API error (HTTP %s): %s", response.status_code, error_message)

            if response.status_code == 401:
                raise APIAuthenticationError(
                    error_message,
                    status_code=401,
                    response_message=error_message,
                )

            if response.status_code == 404:
                raise UserNotFoundError(
                    error_message,
                    status_code=404,
                    response_message=error_message,
                )

            raise APIError(
                error_message,
                status_code=response.status_code,
                response_message=error_message,
            )

        # No Alma-specific error was found; handle unexpected HTTP failures.
        response.raise_for_status()

        # Check that the user has an active account in Alma.
        status_data = response_data.get('status') if isinstance(response_data, dict) else None
        status = status_data.get('value') if isinstance(status_data, dict) else None
        if not isinstance(status, str) or not status.strip():
            logger.error("Alma user response has an invalid or missing status for %s", user_id)
            raise APIError(f"Invalid or missing Alma user status for {user_id}.")

        if status.upper() == 'ACTIVE':

            # Check that the user's account is not expired.
            expiry_value = response_data.get('expiry_date') if isinstance(response_data, dict) else None
            expiry_date = None
            if isinstance(expiry_value, str) and expiry_value.strip():
                normalized_date = expiry_value.strip().removesuffix('Z')
                expiry_date = date.fromisoformat(normalized_date)

            if expiry_date is not None and expiry_date < date.today():
                logger.error("Alma user %s is expired: %s", user_id, expiry_date)
                raise UserNotClearedError(
                f"Alma user {user_id} expired on {expiry_date}."
                )
            else:
                messages.append(f'Alma user {user_id} confirmed and active.')
                return messages
        else:
            logger.error("Alma user %s is not active: %s", user_id, status)
            raise UserNotClearedError(
                f"Alma user {user_id} is not active (status: {status})."
            )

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
    user_id: str,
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

    """

    api_url = f"{api_base}/users/{user_id}/resource-sharing-requests"
    
    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'Authorization': f'apikey {api_key}'
    }

    try:
        logger.debug("Submitting Alma transaction to %s", api_url)
        
        response = requests.post(
            api_url,
            json=transaction,
            headers=headers,
            timeout=10
        )

        response_data = parse_alma_response(response)
        errors = get_alma_errors(response_data)

        if response.status_code not in [200, 201]:
            logger.warning("Alma API returned status %s", response.status_code)

            if errors:
                first_error = errors[0]
                error_msg = format_alma_errors(errors)
                tracking_id = first_error.get("trackingId")

                logger.error(
                    "Alma submission error %s: %s; tracking ID: %s",
                    first_error.get("errorCode"),
                    first_error.get("errorMessage"),
                    tracking_id,
                )
            else:
                error_msg = response.text or f"Alma API error (HTTP {response.status_code})"
                logger.error("Alma submission error (HTTP %s): %s", response.status_code, error_msg)

            if response.status_code == 401:
                error_msg = f"Alma API authentication error: {error_msg}"

            return False, error_msg

        data = response.json()
        
        transaction_id = data.get('request_id')
        
        if transaction_id:
            success_msg = f"Transaction submitted to Alma: {transaction_id}"
            logger.info(success_msg)
            return True, transaction_id
        else:
            logger.warning("Alma API response missing transaction ID: %s", data)
            warning_msg = "Alma accepted the request but returned no ID; verify its status before retrying."
            return False, warning_msg

    except requests.exceptions.Timeout as e:
        logger.error("Alma API request timed out")
        error_msg = f"Alma API request timed out: {str(e)}"
        return False, error_msg
    except requests.exceptions.RequestException as e:
        logger.error("Alma API request failed: %s", str(e))
        error_msg = f"Alma API request error: {str(e)}"
        return False, error_msg
    except (ValueError, KeyError) as e:
        logger.error("Error parsing Alma API response: %s", str(e))
        error_msg = f"Error parsing Alma API response: {str(e)}"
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
        - This is intended for pre-flight validation before processing transactions
        - Similar to but separate from check_user_alma, which validates a specific user
    """

    api_url = f"{api_base}/users/operation/test"
    
    headers = {
        'Accept': 'application/json',
        'Authorization': f'apikey {api_key}'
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

def parse_alma_response(response: requests.Response) -> Dict:
    try:
        return response.json()
    except ValueError:
        return {'errorList': {'error': [{
            'errorCode': 'NON_JSON_RESPONSE',
            'errorMessage': response.text or 'Unexpected non-JSON response',
            'trackingId': None,
        }]}}

def get_alma_errors(response_data: Dict) -> List[Dict]:
    if not isinstance(response_data, dict):
        return []

    if 'web_service_result' in response_data:
        response_data = response_data['web_service_result']

    error_list = response_data.get('errorList', {})
    if not isinstance(error_list, dict):
        return []

    errors = error_list.get('error', [])
    if isinstance(errors, dict):
        return [errors]
    if isinstance(errors, list):
        return [error for error in errors if isinstance(error, dict)]
    return []

def format_alma_errors(errors: List[Dict]) -> str:
    return "; ".join(
        error.get('errorMessage', 'Unknown Alma error')
        for error in errors
        if isinstance(error, dict)
    )