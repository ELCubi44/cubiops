import tempfile
import unittest
from pathlib import Path
import app


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        app.DATA = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_unknown_does_not_count_as_zero_or_complete(self):
        app.save('owned', [{'appid': 1, 'name': 'Test', 'playtime_forever': 60}])
        g = app.games()[0]
        self.assertIsNone(g['total'])
        self.assertIsNone(g['progress'])
        self.assertEqual(app.stats()['unavailable'], 1)

    def test_no_achievements_is_distinct(self):
        app.save('owned', [{'appid': 2, 'name': 'Test'}])
        app.save('progress:2', {'status': 'no_achievements', 'achievements': []})
        self.assertEqual(app.games()[0]['total'], 0)
        self.assertIsNone(app.games()[0]['progress'])
        self.assertEqual(app.stats()['completed'], 0)

    def test_real_progress_calculation(self):
        app.save('owned', [{'appid': 3, 'name': 'Test'}])
        app.save('progress:3', {'status': 'ok', 'achievements': [dict(unlocked=True, unlockedAt=100), dict(unlocked=False, unlockedAt=None)]})
        self.assertEqual(app.games()[0]['progress'], 50)
        self.assertEqual(app.stats()['missing'], 1)

    def test_password_hash_salted(self):
        self.assertEqual(app.password_hash('test', 'salt'), app.password_hash('test', 'salt'))
        self.assertNotEqual(app.password_hash('test', 'salt'), app.password_hash('test', 'other'))


if __name__ == '__main__':
    unittest.main()
