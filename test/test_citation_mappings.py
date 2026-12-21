import json
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from alma_api import submit_transaction_alma
from alma_transaction_templates import (
    get_alma_citation_type,
    get_alma_transaction_templates_csv,
    get_alma_transaction_templates_ris,
)
from transaction_templates import map_citation_type


class CitationMappingTests(unittest.TestCase):
    def test_illiad_citation_mappings_remain_available(self):
        self.assertEqual(map_citation_type('JOUR'), ('JOUR', 'Article', 'Article'))
        self.assertEqual(map_citation_type('book'), ('BOOK', 'Loan', 'Book'))
        self.assertEqual(map_citation_type('unrecognized_type'), (None, None, None))

    def test_alma_mappings_and_templates(self):
        for request_type, citation_type, format_type in (
            ('Article', 'CR', 'DIGITAL'),
            ('Loan', 'BK', 'PHYSICAL'),
        ):
            with self.subTest(request_type=request_type):
                self.assertEqual(
                    get_alma_citation_type(request_type), (citation_type, format_type)
                )
                for get_templates in (
                    get_alma_transaction_templates_csv,
                    get_alma_transaction_templates_ris,
                ):
                    templates = get_templates('user@example.edu', 'Library', {}, request_type, 'Book')
                    self.assertEqual(set(templates), {citation_type})
                    self.assertEqual(templates[citation_type]['citation_type'], {'value': citation_type})
                    self.assertEqual(templates[citation_type]['format'], {'value': format_type})

    def test_unknown_alma_request_type(self):
        with self.assertLogs('alma_transaction_templates', level='WARNING'):
            self.assertEqual(get_alma_citation_type('Unknown'), (None, None))

    def test_alma_submission_payload_output(self):
        payload = {
            'user_id': 'user@example.edu',
            'title': 'A title',
            'author': 'An author',
            'pickup_location': 'Hill',
            'pickup_location_type': 'LIBRARY',
            'citation_type': {'value': 'CR'},
            'format': {'value': 'DIGITAL'},
        }

        response = Mock(status_code=201)
        response.json.return_value = {'request_id': 'alma-test-123'}

        with patch('alma_api.requests.post', return_value=response) as post:
            success, transaction_id = submit_transaction_alma(
                payload,
                'https://alma.example.test/almaws/v1',
                'test-api-key',
                'user@example.edu',
                [],
            )

        sent_payload = post.call_args.kwargs['json']
        print('\nAlma transaction payload:')
        print(json.dumps(sent_payload, indent=2, sort_keys=True))

        self.assertTrue(success)
        self.assertEqual(transaction_id, 'alma-test-123')
        self.assertIs(sent_payload, payload)


if __name__ == '__main__':
    unittest.main()
