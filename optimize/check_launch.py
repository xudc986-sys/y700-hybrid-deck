"""Desktop-independent checks for bili_launch.py. No device access."""
import json
from pathlib import Path
import tempfile
import unittest

import bili_launch


class PrepareSearch(unittest.TestCase):
    def write(self, d, data):
        p = d / 'wiliwili_config.json'
        p.write_text(json.dumps(data), encoding='utf-8')
        return p

    def test_sets_false_and_saves_only_search_setting(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            src = self.write(d, {'cookie': {'SESSDATA': 'keep-me'}, 'setting': {'search_tv_mode': True}})
            bili_launch.prepare_search(src, d, running=False)
            data = json.loads(src.read_text(encoding='utf-8'))
            self.assertIs(data['setting']['search_tv_mode'], False)
            self.assertEqual(data['cookie']['SESSDATA'], 'keep-me')
            self.assertEqual(json.loads((d / 'previous-search.json').read_text()), {'search_tv_mode': True})

    def test_already_false_is_noop(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            src = self.write(d, {'setting': {'search_tv_mode': False}})
            before = src.read_bytes()
            bili_launch.prepare_search(src, d, running=False)
            self.assertEqual(json.loads(src.read_text(encoding='utf-8')), {'setting': {'search_tv_mode': False}})
            self.assertFalse((d / 'previous-search.json').exists())

    def test_second_launch_does_not_overwrite_rollback_record(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            src = self.write(d, {'setting': {'search_tv_mode': True}})
            bili_launch.prepare_search(src, d, running=False)
            state = d / 'previous-search.json'
            record = state.read_bytes()
            src.write_text(json.dumps({'setting': {'search_tv_mode': True}}), encoding='utf-8')
            bili_launch.prepare_search(src, d, running=False)
            self.assertEqual(state.read_bytes(), record)

    def test_missing_file_or_symlink_is_left_alone(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            bili_launch.prepare_search(d / 'missing.json', d)
            target = self.write(d, {'setting': {'search_tv_mode': True}})
            link = d / 'link.json'
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest('symlink creation is not permitted on this host')
            bili_launch.prepare_search(link, d, running=False)
            self.assertIs(link.is_symlink(), True)
            self.assertIs(json.loads(target.read_text())['setting']['search_tv_mode'], True)


if __name__ == '__main__':
    unittest.main()
