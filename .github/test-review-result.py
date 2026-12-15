import json
from pathlib import Path
import subprocess
import sys
import unittest

from review_result import valid

note = dict(severity='note', file='', line=0, detail='Harmless')
good = dict(verdict='ready', summary='OK', footprint='Draws only', findings=[note], checked='All')


class Review(unittest.TestCase):
    def test_classification(self):
        self.assertTrue(valid(good))
        for bad in ('issue', 'blocker'):
            findings = [dict(note, severity=bad)]
            self.assertFalse(valid(dict(good, findings=findings)))
            self.assertTrue(valid(dict(good, findings=findings, verdict='needs-changes')))

    def test_shape(self):
        for change in (dict(extra=1), dict(checked=' '), dict(verdict='ok'), dict(findings='none'),
                       dict(findings=[dict(note, line=True)]), dict(findings=[dict(note, line=-1)]),
                       dict(findings=[dict(note, severity='minor')])):
            self.assertFalse(valid(dict(good, **change)))
        for field in good:
            self.assertFalse(valid({k:v for k,v in good.items() if k != field}))

    def test_cli_rejects_a_malformed_last_answer(self):
        def invoke(answers):
            body = {'steps':[{'type':'model_output','content':[{'type':'text','text':json.dumps(x)} for x in answers]}]}
            return subprocess.run([sys.executable, '-B', Path(__file__).with_name('review_result.py')],
                                  input=json.dumps(body), capture_output=True, text=True)
        self.assertEqual(json.loads(invoke([good]).stdout), good)
        for bad in ([good, {}], [], [dict(good, findings=[dict(note, severity='blocker')])]):
            result = invoke(bad)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
