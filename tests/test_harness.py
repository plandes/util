import sys
import types
from pathlib import Path

from zensols.cli import CliHarness
from logutil import LogTestCase


def probe_function() -> None:
    pass


class ProbeClass:
    def __init__(self) -> None:
        pass


HERE: Path = Path(__file__).resolve()


class TestInferMainFile(LogTestCase):
    """Test inference of the ``__main__`` file used by the
    ``infer_main_file`` switch of :class:`.CliHarness`.

    """
    def setUp(self):
        super().setUp()
        # make the probes appear to be defined by __main__ as app objects are
        self._functions = [probe_function]
        self._classes = [ProbeClass]
        for obj in self._functions + self._classes:
            obj.__module__ = '__main__'

    def tearDown(self):
        for obj in self._functions + self._classes:
            obj.__module__ = TestInferMainFile.__module__
        super().tearDown()

    def test_infer_from_function(self) -> None:
        mod = types.ModuleType('__main__')
        mod.probe = probe_function
        self.assertEqual(HERE, CliHarness.infer_main_file_path(mod))

    def test_infer_from_class(self) -> None:
        mod = types.ModuleType('__main__')
        mod.ProbeClass = ProbeClass
        self.assertEqual(HERE, CliHarness.infer_main_file_path(mod))

    def test_ignore_imported_objects(self) -> None:
        import dataclasses
        mod = types.ModuleType('__main__')
        mod.dataclass = dataclasses.dataclass
        mod.ProbeClass = ProbeClass
        self.assertEqual(HERE, CliHarness.infer_main_file_path(mod))

    def test_string_compiled(self) -> None:
        mod = types.ModuleType('__main__')
        exec(compile('def str_fn(): pass', '<string>', 'exec'), mod.__dict__)
        self.assertIsNone(CliHarness.infer_main_file_path(mod))

    def test_no_code(self) -> None:
        self.assertIsNone(
            CliHarness.infer_main_file_path(types.ModuleType('__main__')))

    def test_set_missing_main_file(self) -> None:
        main = sys.modules['__main__']
        fake = types.ModuleType('__main__')
        fake.probe = probe_function
        sys.modules['__main__'] = fake
        try:
            CliHarness()._CliHarness__infer_main_file()
            self.assertEqual(str(HERE), fake.__file__)
        finally:
            sys.modules['__main__'] = main

    def test_keep_existing_main_file(self) -> None:
        main = sys.modules['__main__']
        fake = types.ModuleType('__main__')
        fake.__file__ = '/tmp/keep-me'
        fake.probe = probe_function
        sys.modules['__main__'] = fake
        try:
            CliHarness()._CliHarness__infer_main_file()
            self.assertEqual('/tmp/keep-me', fake.__file__)
        finally:
            sys.modules['__main__'] = main
