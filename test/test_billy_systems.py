import ast
import csv
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

with patch.dict(os.environ, {
    'ILLIAD_API_BASE': 'https://illiad.example.test',
    'ILLIAD_API_KEY': 'illiad-test-key',
    'PICKUP_LOCATIONS_FILE': os.path.abspath(
        os.path.join(os.path.dirname(__file__), '..', 'pickup_locations.yaml')
    ),
    'ALMA_ENABLED': 'false',
    'DEFAULT_SYSTEM': 'illiad',
}):
    import billy
    import config
    import file_utils


def response(data, status=200):
    result = Mock(status_code=status)
    result.json.return_value = data
    return result


class BillySystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = replace(
            billy.settings,
            illiad_api_base='https://illiad.example.test',
            illiad_api_key='illiad-test-key',
            alma_enabled=True,
            alma_api_base='https://alma.example.test',
            alma_api_key='alma-test-key',
            default_system='illiad',
            pickup_locations={'Hill': {'illiad': 'Hill', 'alma': 'DHHILL'}},
            data_files_dir=str(self.root),
            results_dir=str(self.root / 'results'),
            test_results_dir=str(self.root / 'dev-results'),
        )
        self.patches = [
            patch.object(billy, 'settings', self.settings),
            patch.object(file_utils, 'settings', self.settings),
            patch.object(billy, 'setup_logging'),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def write_csv(self, rows):
        with (self.root / 'input.csv').open('w', newline='', encoding='utf-8') as file:
            writer = csv.DictWriter(file, fieldnames=['Item Type', 'Title', 'Author'])
            writer.writeheader()
            writer.writerows(rows)

    def run_main(self, system, *, filename='input.csv', test_mode=False, dev_mode=False):
        with redirect_stdout(io.StringIO()):
            billy.main('user@example.test', filename, 'Hill', test_mode, dev_mode, system)

    def results(self, dev=False):
        directory = self.root / ('dev-results' if dev else 'results')
        files = list(directory.glob('*.csv'))
        self.assertEqual(len(files), 1)
        with files[0].open(newline='', encoding='utf-8') as file:
            return list(csv.DictReader(file))

    def test_alma_csv_test_mode_does_not_submit(self):
        self.write_csv([
            {'Item Type': 'journalArticle', 'Title': 'A title', 'Author': 'Author'},
            {'Item Type': 'book', 'Title': 'A book', 'Author': 'Author'},
        ])
        with patch('alma_api.requests.get', return_value=response({
            'status': {'desc': 'Active', 'value': 'ACTIVE'}
        })) as get, patch('alma_api.requests.post') as post, \
                patch.object(billy, 'check_user') as illiad_check:
            self.run_main('alma', test_mode=True)
        get.assert_called_once()
        post.assert_not_called()
        illiad_check.assert_not_called()
        rows = self.results()
        self.assertEqual([row['Entry number'] for row in rows], ['1', '2'])
        self.assertEqual([row['Error'] for row in rows], ['No errors', 'No errors'])
        payloads = [ast.literal_eval(row['Transaction']) for row in rows]
        self.assertEqual(payloads[0]['citation_type'], {'value': 'CR'})
        self.assertEqual(payloads[0]['format'], {'value': 'DIGITAL'})
        self.assertEqual(payloads[0]['pickup_location'], {'value': 'DHHILL'})
        self.assertEqual(payloads[1]['citation_type'], {'value': 'BK'})
        self.assertEqual(payloads[1]['format'], {'value': 'PHYSICAL'})

    def test_alma_ris_dev_mode_uses_nested_fields(self):
        (self.root / 'input.ris').write_text(
            'TY  - JOUR\nTI  - A title\nAU  - An author\nER  - \n',
            encoding='utf-8',
        )
        with patch('alma_api.requests.get', return_value=response({
            'status': {'value': 'ACTIVE'}
        })), patch('alma_api.requests.post') as post:
            self.run_main('alma', filename='input.ris', dev_mode=True)
        post.assert_not_called()
        payload = ast.literal_eval(self.results(dev=True)[0]['Transaction'])
        self.assertEqual(payload['citation_type'], {'value': 'CR'})
        self.assertEqual(payload['format'], {'value': 'DIGITAL'})
        self.assertEqual(payload['author'], 'An author')

    def test_alma_submission_and_missing_id_report(self):
        self.write_csv([
            {'Item Type': 'journalArticle', 'Title': 'One', 'Author': 'Author'},
            {'Item Type': 'book', 'Title': 'Two', 'Author': 'Author'},
        ])
        with patch('alma_api.requests.get', return_value=response({
            'status': {'value': 'ACTIVE'}
        })), patch('alma_api.requests.post', side_effect=[
            response({'request_id': 'alma-123'}, 201), response({}, 201)
        ]) as post, patch.object(billy, 'submit_transaction') as illiad_submit:
            with self.assertRaises(SystemExit) as exit_code:
                self.run_main('alma')
        self.assertEqual(exit_code.exception.code, 5)
        illiad_submit.assert_not_called()
        self.assertEqual(post.call_count, 2)
        self.assertEqual(
            post.call_args_list[0].args[0],
            'https://alma.example.test/users/user@example.test/resource-sharing-requests',
        )
        rows = self.results()
        self.assertEqual(rows[0]['Transaction number'], 'alma-123')
        self.assertEqual(rows[0]['Error'], 'No errors')
        self.assertEqual(rows[1]['Transaction number'], '')
        self.assertIn('verify its status before retrying', rows[1]['Error'])

    def test_illiad_submission_still_works(self):
        self.write_csv([{'Item Type': 'book', 'Title': 'A book', 'Author': 'Author'}])
        with patch.object(billy, 'check_user', side_effect=lambda *args: args[-1]), \
                patch.object(billy, 'submit_transaction', return_value=('123', 'No errors')) as submit, \
                patch.object(billy, 'check_user_alma') as alma_check, \
                patch.object(billy, 'submit_transaction_alma') as alma_submit:
            self.run_main('illiad')
        alma_check.assert_not_called()
        alma_submit.assert_not_called()
        self.assertEqual(submit.call_count, 1)
        row = self.results()[0]
        self.assertEqual(row['Transaction number'], '123')
        self.assertEqual(ast.literal_eval(row['Transaction'])['ItemInfo4'], 'Hill')

    def test_validation_error_is_reported_without_submission(self):
        self.write_csv([
            {'Item Type': 'book', 'Title': 'A book', 'Author': 'Author'},
            {'Item Type': 'book', 'Title': '', 'Author': 'Author'},
        ])
        with patch('alma_api.requests.get', return_value=response({
            'status': {'value': 'ACTIVE'}
        })), patch('alma_api.requests.post', return_value=response({'request_id': 'first'}, 201)) as post:
            with self.assertRaises(SystemExit) as exit_code:
                self.run_main('alma')
        self.assertEqual(exit_code.exception.code, 5)
        post.assert_called_once()
        rows = self.results()
        self.assertEqual(rows[0]['Transaction number'], 'first')
        self.assertEqual(rows[1]['Transaction number'], '')
        self.assertIn('title', rows[1]['Error'])

    def test_literal_values_are_not_reinterpreted_as_column_names(self):
        entry = {'Title': 'Author', 'Author': 'Someone'}
        _, transaction, error, _, _ = billy.create_transaction(
            'csv', 'JOUR', 'Article', 'Article', 'user@example.test', 'Library',
            entry, system='alma'
        )
        self.assertIsNone(error)
        self.assertEqual(transaction['title'], 'Author')

    def test_invalid_nested_alma_fields_fail_validation(self):
        error = billy.validate_transaction({
            'user_id': 'user', 'title': 'Title',
            'citation_type': {'value': ''}, 'format': {'value': 'DIGITAL'},
        }, system='alma')
        self.assertIn('citation_type', error)

    def test_cli_selects_one_system(self):
        with patch.object(sys, 'argv', [
            'billy.py', 'user@example.test', 'input.csv', '--system', 'alma', '-t'
        ]):
            self.assertEqual(billy.get_args()[-1], 'alma')

    def test_alma_only_configuration_does_not_require_illiad_credentials(self):
        with patch.dict(os.environ, {
            'PICKUP_LOCATIONS': 'Hill',
            'ALMA_ENABLED': 'true',
            'ALMA_API_BASE': 'https://alma.example.test',
            'ALMA_API_KEY': 'alma-test-key',
            'DEFAULT_SYSTEM': 'alma',
        }, clear=True):
            settings = config._load_settings()
        self.assertEqual(settings.default_system, 'alma')
        self.assertEqual(settings.illiad_api_base, '')

    def test_pickup_location_file_configures_codes_per_system(self):
        pickup_file = self.root / 'pickup_locations.yaml'
        pickup_file.write_text(
            'pickup_locations:\n'
            '  - label: Main Library\n'
            '    illiad: Main\n'
            '    alma: MAIN\n'
            '  - label: Annex\n'
            '    illiad: Annex\n'
            '    alma: null\n',
            encoding='utf-8',
        )
        with patch.dict(os.environ, {
            'PICKUP_LOCATIONS_FILE': str(pickup_file),
            'ALMA_ENABLED': 'false',
            'DEFAULT_SYSTEM': 'illiad',
        }, clear=True):
            loaded_settings = config._load_settings()

        self.assertEqual(
            loaded_settings.pickup_locations,
            {
                'Main Library': {'illiad': 'Main', 'alma': 'MAIN'},
                'Annex': {'illiad': 'Annex', 'alma': None},
            },
        )

    def test_missing_system_pickup_mapping_fails_before_user_check(self):
        self.write_csv([{'Item Type': 'book', 'Title': 'A book', 'Author': 'Author'}])
        settings_without_alma_code = replace(
            self.settings,
            pickup_locations={'Hill': {'illiad': 'Hill', 'alma': None}},
        )
        with patch.object(billy, 'settings', settings_without_alma_code), \
                patch('alma_api.requests.get') as get:
            with self.assertRaises(SystemExit) as exit_code:
                self.run_main('alma')

        self.assertEqual(exit_code.exception.code, 3)
        get.assert_not_called()

    def test_configuration_rejects_disabled_alma_before_requests(self):
        with patch.object(billy, 'settings', replace(self.settings, alma_enabled=False)), \
                patch('alma_api.requests.get') as get:
            with self.assertRaises(SystemExit) as exit_code:
                self.run_main('alma')
        self.assertEqual(exit_code.exception.code, 6)
        get.assert_not_called()

    def test_rejects_both_before_requests(self):
        with patch.object(billy, 'check_user') as illiad_check, \
                patch.object(billy, 'check_user_alma') as alma_check:
            with self.assertRaises(SystemExit) as exit_code:
                self.run_main('both')
        self.assertEqual(exit_code.exception.code, 6)
        illiad_check.assert_not_called()
        alma_check.assert_not_called()


if __name__ == '__main__':
    unittest.main()
