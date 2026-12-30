import textwrap

from flake8_type_checking.constants import TC002, TC003
from tests.conftest import _get_error


def test_strict_mode():
    """
    Assert that imports are flagged for TC00[1-3] on a per-module basis by default,
    but individually when --type-checking-strict is set to true.
    """
    example = textwrap.dedent('''
        from x import Y, Z

        a = Y
        b: Z
        ''')
    assert _get_error(example, error_code_filter='TC002', type_checking_strict=False) == set()
    assert _get_error(example, error_code_filter='TC002', type_checking_strict=True) == {
        '2:0 ' + TC002.format(module='x.Z')
    }


def test_unrelated_plain_imports_are_checked_separately():
    example = textwrap.dedent('''
        import datetime
        import uuid

        created: datetime.date
        identifier = uuid.uuid4()
        ''')
    expected = {'2:0 ' + TC003.format(module='datetime')}
    assert _get_error(example, error_code_filter='TC003') == expected
    assert _get_error(example, error_code_filter='TC003', type_checking_strict=True) == expected


def test_plain_import_uses_the_same_module_as_from_import():
    example = textwrap.dedent('''
        import datetime as dt
        from datetime import date

        created: date
        now = dt.datetime.now()
        ''')
    assert _get_error(example, error_code_filter='TC003') == set()
    assert _get_error(example, error_code_filter='TC003', type_checking_strict=True) == {
        '3:0 ' + TC003.format(module='datetime.date')
    }
