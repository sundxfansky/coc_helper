import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import quote

from layout_links import VILLAGES, parse_link, resolve
from localization import MessageError


class LayoutLinksTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.archive = Path(directory.name)
        self.identifier = 'TH19:WB:' + 'Aa_-0123' * 4
        self.snapshot = {'layoutId': self.identifier, 'objects': [
            {'global_id': 1000001, 'x': 3, 'y': 3},
            {'global_id': 94000000, 'x': 45, 'y': 45},
            {'global_id': 12000006, 'x': 20, 'y': 15},
        ]}

    def test_forms_and_case_sensitive_token(self):
        encoded = quote(self.identifier)
        for link in [self.identifier, encoded, 'clashofclans://action=OpenLayout&id=' + encoded,
                     r'clashofclans\://action=OpenLayout&id=' + encoded,
                     'https://link.clashofclans.com/zh-CN?id=' + encoded + '&action=OpenLayout',
                     'https://link.clashofclans.com/?action=OpenLayout&id=' + self.identifier]:
            with self.subTest(link=link):
                self.assertEqual(parse_link(link)['layoutId'], self.identifier)
        self.assertNotEqual(parse_link(self.identifier)['key'], parse_link(self.identifier.upper())['key'])

    def test_invalid_forms(self):
        query = 'action=OpenLayout&id=' + self.identifier
        for link in [None, {}, '', self.identifier[:-1], self.identifier.replace('TH19', 'TH20'),
                     self.identifier.replace('WB', 'BB'), self.identifier + '/../../',
                     'clashofclans://action=CopyArmy&id=' + self.identifier,
                     'clashofclans://' + query + '&action=OpenLayout', 'clashofclans://' + query + '&id=',
                     'https://link.clashofclans.com.example.org/?' + query,
                     'https://link.clashofclans.com@other.example/?' + query,
                     'https://link.clashofclans.com/?' + query + '#fragment']:
            with self.subTest(link=link), self.assertRaises(MessageError):
                parse_link(link)

    def test_bundled_snapshots_preserve_all_original_fields(self):
        for row in json.loads((VILLAGES / 'index.json').read_bytes()):
            with self.subTest(key=row['id']):
                result = resolve({'link': row['layoutId']}, self.archive)
                self.assertEqual(result['source'], 'bundled')
                self.assertEqual(result['key'], row['id'])
                self.assertEqual(result['document'], json.loads((VILLAGES / (row['id'] + '.json')).read_bytes()))

    def test_missing_then_archive_and_id_check(self):
        req = {'link': self.identifier}
        missing = resolve(req, self.archive)
        self.assertEqual(missing['status'], 'unresolved')
        self.assertNotIn('document', missing)
        path = self.archive / (missing['key'] + '.json')
        path.write_text(json.dumps(self.snapshot))
        found = resolve(req, self.archive)
        self.assertEqual(found['source'], 'archive')
        doc = found['document']
        self.assertEqual([o['data']['table'] for o in doc['village']['layout']['objects']],
                         ['buildings', 'hero_flags', 'traps'])
        self.assertEqual(resolve(dict(req, snapshot=doc), self.archive)['document'], doc)
        doc['input']['normalized_identifier'] = self.identifier.upper()
        path.write_text(json.dumps(doc))
        with self.assertRaises(MessageError):
            resolve(req, self.archive)

    def test_reject_mismatch_bad_tile_overlap_unknown_and_missing_or_duplicate_hall(self):
        hall, flag, trap = self.snapshot['objects']
        for objects in [[], [flag], [hall, dict(hall, x=8)], [hall, dict(flag, x=46)],
                        [hall, dict(trap, x=True)], [hall, dict(trap, x=6, y=6)],
                        [hall, dict(trap, global_id=123)], [None]]:
            with self.subTest(objects=objects), self.assertRaises(MessageError):
                resolve({'link': self.identifier, 'snapshot': dict(self.snapshot, objects=objects)})
        with self.assertRaises(MessageError):
            resolve({'link': self.identifier.upper(), 'snapshot': self.snapshot})
