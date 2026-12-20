"""
The behavior of all TC000 errors should be opt-out.

The behavior of TC100 and TC200 errors should be opt-in.
"""

import ast
import os
import re
from importlib.metadata import version
from textwrap import dedent


def test_version(flake8_path):
    """Stolen from flake8-comprehensions to check flake8 is picking up our plugin."""
    result = flake8_path.run_flake8(['--version'])
    version_regex = r'flake8-type-checking:( )*' + version('flake8-type-checking')
    unwrapped = ''.join(result.out_lines)
    assert re.search(version_regex, unwrapped)


def test_tc_is_enabled_with_config(flake8_path):
    (flake8_path / 'setup.cfg').write_text('[flake8]\nselect = TC')
    (flake8_path / 'example.py').write_text(dedent('''
        from x import Y

        x: Y[str, int] = 1
    '''))
    result = flake8_path.run_flake8()
    assert result.out_lines == [
        f".{os.sep}example.py:2:1: TC002 Move third-party import 'x.Y' into a type-checking block"
    ]


def test_tc1_and_tc2_are_disabled_by_default(flake8_path):
    (flake8_path / 'setup.cfg').write_text('')
    (flake8_path / 'example.py').write_text(dedent('''
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            from typing import Union

        x: Union[str, int]
    '''))
    result = flake8_path.run_flake8()
    assert result.out_lines == []


def test_tc1_and_tc2_are_disabled_by_default_when_tc_is_enabled(flake8_path):
    (flake8_path / 'setup.cfg').write_text('[flake8]\nselect = TC')
    (flake8_path / 'example.py').write_text(dedent('''
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            from typing import Union

        x: Union[str, int]
    '''))
    result = flake8_path.run_flake8()
    assert result.out_lines == []


def test_tc1_works_when_opted_in(flake8_path):
    (flake8_path / 'setup.cfg').write_text('[flake8]\nselect = TC1')
    (flake8_path / 'example.py').write_text(dedent('''
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            from typing import Union

        x: Union[str, int]
    '''))
    result = flake8_path.run_flake8()
    assert result.out_lines == [f".{os.sep}example.py:1:1: TC100 Add 'from __future__ import annotations' import"]


def test_tc2_works_when_opted_in(flake8_path):
    (flake8_path / 'setup.cfg').write_text(dedent("""\
            [flake8]
            select = TC2
            """))
    (flake8_path / 'example.py').write_text(dedent('''
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            from typing import Union

        x: Union[str, int]
    '''))
    result = flake8_path.run_flake8()
    assert result.out_lines == [
        f".{os.sep}example.py:7:4: TC200 Annotation 'Union' needs to be made into a string literal"
    ]


def test_pyi_ignored(flake8_path):
    (flake8_path / 'example.pyi').write_text(dedent('''
        import pandas
        x: pandas.DataFrame
    '''))
    result = flake8_path.run_flake8()
    assert result.out_lines == []


def test_unselected_optional_rule_is_logged_at_debug_level(caplog):
    import logging
    from types import SimpleNamespace

    from flake8_type_checking.plugin import Plugin

    options = SimpleNamespace(select=['TC'], extended_default_select=[], enable_extensions=[], extend_select=[])
    plugin = Plugin(tree=ast.parse(''), filename='example.py', options=options)

    with caplog.at_level(logging.DEBUG, logger='flake8.type_checking'):
        assert plugin.should_warn(options, 'TC200') is False

    records = [r for r in caplog.records if 'TC200' in r.getMessage() and 'not selected' in r.getMessage()]
    assert [r.levelno for r in records] == [logging.DEBUG]
    assert 'Optional warning' not in records[0].getMessage()


def test_should_warn_memoizes_the_whole_decision_per_options_object(caplog):
    """Repeated calls with the same options and rule do no work and log nothing."""
    import logging
    from types import SimpleNamespace

    from flake8_type_checking.plugin import Plugin

    options = SimpleNamespace(select=['TC1'], extended_default_select=[], enable_extensions=[], extend_select=[])

    with caplog.at_level(logging.DEBUG, logger='flake8.type_checking'):
        assert Plugin.should_warn(options, 'TC200') is False
    first = len([r for r in caplog.records if 'Received code' in r.getMessage()])
    assert first == 1
    assert options._flake8_type_checking_should_warn_memo == {'TC200': False}

    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger='flake8.type_checking'):
        assert Plugin.should_warn(options, 'TC200') is False
    assert [r for r in caplog.records if 'Received code' in r.getMessage()] == []

    # A different options object is a different decision, even with the same selections.
    other = SimpleNamespace(select=['TC200'], extended_default_select=[], enable_extensions=[], extend_select=[])
    assert Plugin.should_warn(other, 'TC200') is True
    assert other._flake8_type_checking_should_warn_memo == {'TC200': True}


def test_should_warn_memo_does_not_keep_options_alive():
    """Each run's options object and memo can be collected after the run is discarded."""
    import gc

    from flake8_type_checking.plugin import Plugin

    class Options:
        alive = 0

        def __init__(self):
            self.select = ['TC1']
            self.extended_default_select = []
            self.enable_extensions = []
            self.extend_select = []
            Options.alive += 1

        def __del__(self):
            Options.alive -= 1

    for _ in range(1000):
        options = Options()
        assert Plugin.should_warn(options, 'TC200') is False
        del options

    gc.collect()
    assert Options.alive == 0


def test_should_warn_works_with_options_that_reject_new_attributes():
    """Options objects that cannot hold a memo still get the right answer on every call."""
    from flake8_type_checking.plugin import Plugin

    class SlottedOptions:
        __slots__ = ('select', 'extended_default_select', 'enable_extensions', 'extend_select')

        def __init__(self, select):
            self.select = select
            self.extended_default_select = []
            self.enable_extensions = []
            self.extend_select = []

    options = SlottedOptions(['TC1'])
    assert Plugin.should_warn(options, 'TC200') is False
    assert Plugin.should_warn(options, 'TC200') is False
    assert Plugin.should_warn(SlottedOptions(['TC2']), 'TC200') is True
    assert Plugin.should_warn(SlottedOptions(['TC200']), 'TC200') is True
