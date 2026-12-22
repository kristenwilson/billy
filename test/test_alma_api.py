import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from alma_api import check_user_alma
from exceptions import APIError, UserNotClearedError


class AlmaUserStatusTests(unittest.TestCase):
    def check_user_with_response(self, data):
        response = Mock(status_code=200)
        response.json.return_value = data
        with patch('alma_api.requests.get', return_value=response):
            return check_user_alma('user', 'https://example.test', 'key', [])

    def test_active_nested_status(self):
        messages = self.check_user_with_response(
            {'status': {'desc': 'Active', 'value': 'ACTIVE'}}
        )
        self.assertEqual(messages, ['Alma user user confirmed and active.'])

    def test_non_active_nested_status_aborts(self):
        with self.assertLogs('alma_api', level='ERROR'):
            with self.assertRaisesRegex(UserNotClearedError, 'is not active'):
                self.check_user_with_response(
                    {'status': {'desc': 'Inactive', 'value': 'INACTIVE'}}
                )

    def test_malformed_or_missing_status_is_an_error(self):
        for data in ({}, {'status': 'ACTIVE'}, {'status': {}}, {'status': {'value': None}}):
            with self.subTest(data=data), self.assertLogs('alma_api', level='ERROR'):
                with self.assertRaises(APIError):
                    self.check_user_with_response(data)


if __name__ == '__main__':
    unittest.main()
