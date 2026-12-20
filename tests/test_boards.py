from pathlib import Path
import sys,unittest
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import boards,signals
from networks import stamp,Failure
from publish_receipts import validate_world

ISO='2026-12-20T09:00:00Z'
NOW=stamp(ISO)
T=int(NOW.timestamp())
ROW=dict(line='4',destination='Station',expected=T+30,scheduled=None,realtime=True)
EMPTY=dict(status='pending',checkedAt=None,lastSuccessAt=None,sample=None)


def result(row):
    return signals.collect('paris','testing-secret',NOW,EMPTY,
        lambda *_:dict(issuedAt=ISO,rows=[row]),boards.verify_board)


class BoardTests(unittest.TestCase):
    def test_save_both_with_independent_failures(self):
        good=result(ROW)
        self.assertEqual(good['status'],'ok')
        def bad(*args):
            raise Failure('rejected')
        failed=signals.collect('paris','test-only',NOW+timedelta(hours=1),good,bad,boards.verify_board)
        self.assertEqual(failed['status'],'rejected')
        self.assertEqual(failed['sample'],good['sample'])
        self.assertEqual(validate_world('web/data/world/boards.json',dict(paris=failed,sweden=good)),NOW+timedelta(hours=1))

    def test_only_allowed_fields_and_times(self):
        for fields in (dict(destination='testing-secret'),dict(private='no'),dict(realtime=False),
                       dict(expected=None),dict(scheduled=1.5),dict(expected=T+3601),dict(expected=T-1)):
            self.assertEqual(result(ROW|fields)['status'],'invalid')
        self.assertEqual(result(ROW|dict(scheduled=T,expected=None,realtime=False))['status'],'ok')

    def test_empty_and_reordered(self):
        sample=dict(checkedAt=ISO,issuedAt=ISO,rows=[])
        boards.verify_board(sample,NOW)
        with self.assertRaises(ValueError):
            boards.verify_board(sample|dict(rows=[ROW,ROW|dict(expected=T+10)]),NOW)
