import sys
import types
from io import StringIO
from pathlib import Path

from zensols.cli import CliHarness
from zensols.util import stdwrite
from logutil import LogTestCase


def probe_function() -> None:
    pass


class ProbeClass:
    def __init__(self) -> None:
        pass


HERE: Path = Path(__file__).resolve()


class TestActionDispatch(LogTestCase):
    """Exercise public and prototype actions through the application harness."""

    def _create_harness(self, *methods: str) -> CliHarness:
        """Reuse existing action fixtures with isolated CLI metadata."""
        config = """\
[cli]
apps = list: log_action, app, prototype

[log_action]
class_name = mockapp.log.LogConfigurator

[log_action_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: config
option_includes = set: level
first_pass = True

[app]
class_name = mockapp.app.TestPositionalArguments

[app_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: %(methods)s

[prototype]
class_name = mockapp.app.TestPositionalArguments

[prototype_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: one_arg
mnemonic_overrides = dict: {'one_arg': 'develop'}
is_usage_visible = False
is_prototype = True
"""
        return CliHarness(
            package_resource='zensols.util',
            app_config_resource=StringIO(config % {
                'methods': ', '.join(methods or ('no_arg',))}))

    def test_public_action_dispatch(self) -> None:
        """Execute each public signature as actions are added to the app."""
        methods = ('no_arg', 'one_arg', 'two_arg')
        calls = (('noarg', [], {}),
                 ('onearg', ['develop'], {'first': 'develop'}),
                 ('twoarg', ['onearg', 'noarg'],
                  {'first': 'onearg', 'second': 'noarg'}))
        for count in (1, 2, 3):
            harness = self._create_harness(*methods[:count])
            for name, values, expected in calls[:count]:
                with self.subTest(count=count, action=name):
                    args = ([] if count == 1 else [name]) + values
                    result = harness.execute(['--level', 'info', *args])
                    self.assertEqual(expected, result.result)
            with self.subTest(count=count, action='develop'):
                result = harness.proto(['--level', 'info', 'develop', 'x'])
                self.assertEqual({'first': 'x'}, result.result)

    def test_public_action_errors(self) -> None:
        """Report dispatch and arity errors in terms of the public syntax."""
        methods = ('no_arg', 'one_arg', 'two_arg')
        for count in (1, 2, 3):
            harness = self._create_harness(*methods[:count])
            if count == 1:
                errors = [('noarg', "the 'noarg' action is implicit"),
                          ('bogus', "unexpected positional argument: 'bogus'")]
            else:
                errors = [('', 'no action given'),
                          ('bogus', 'no such action: bogus'),
                          ('noarg extra', "action 'noarg' expects 0"),
                          ('onearg', "action 'onearg' expects at least 1")]
                if count == 3:
                    errors.append(('twoarg one',
                                   "action 'twoarg' expects at least 2"))
            for args, message in errors:
                with self.subTest(count=count, args=args):
                    output = StringIO()
                    with stdwrite(stdout=output, stderr=output):
                        harness.execute(args)
                    self.assertIn(f'error: {message}', output.getvalue())

    def test_implicit_singleton_with_hidden_prototype(self) -> None:
        """Hidden prototypes do not require the visible action's name."""
        harness = self._create_harness()
        for args in ('', '--level info'):
            with self.subTest(args=args):
                result = harness.proto(args)
                self.assertEqual({}, result.result)

    def test_explicit_prototype_with_global_options(self) -> None:
        """Select the registered prototype after global option parsing."""
        harness = self._create_harness()
        for args in ('develop value', '--level info develop value',
                     'develop value --level info'):
            with self.subTest(args=args):
                result = harness.proto(args)
                self.assertEqual({'first': 'value'}, result.result)

    def test_invalid_then_successful_proto(self) -> None:
        """A bad prototype invocation must not exit the interpreter."""
        harness = self._create_harness()
        output = StringIO()
        with stdwrite(stdout=output, stderr=output):
            harness.proto(['--level', 'info', 'develop'])
        self.assertIn(
            "error: action 'develop' expects at least 1 positional "
            'parameter(s) but got 0', output.getvalue())
        self.assertEqual({'first': 'value'},
                         harness.proto('develop value').result)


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
