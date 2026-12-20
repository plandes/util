from typing import Tuple, Dict, Any
from io import StringIO
from logutil import LogTestCase
import mockapp.app as ma
from zensols.cli import (
    CommandLineError, CommandActionSet,
    ApplicationResult, ActionResult, ApplicationFactory, CliHarness
)


class TestActionSecondPass(LogTestCase):
    def setUp(self):
        self.cli = ApplicationFactory(
            'zensols.testapp', 'test-resources/test-app-posarg.conf')

    def _test_help(self):
        print()
        self.cli.parser.write_help()
        self.config_logging('zensols.cli')

    def _test(self, args: str, should: Any):
        aset: CommandActionSet = self.cli.create(args.split())
        app_res: ApplicationResult = aset.invoke()
        self.assertEqual(ApplicationResult, type(app_res))
        self.assertEqual(1, len(app_res))
        action_res: ActionResult = app_res[0]
        self.assertEqual(ActionResult, type(action_res))
        self.assertEqual(ma.TestPositionalArguments, type(action_res.instance))
        res: Any = action_res.result
        self.assertEqual(should, res)

    def _err(self, name: str, expect: int, got: int):
        return f"^Action '{name}' expects at least {expect} positional parameter\\(s\\) but got {got}$"

    def test_pos(self):
        self._test('noarg', {})

        self._test('onearg farg', {'first': 'farg'})
        with self.assertRaisesRegex(CommandLineError, self._err('onearg', 1, 0)):
            self._test('onearg', {})
        self._test('twoarg farg sarg', {'first': 'farg', 'second': 'sarg'})

        with self.assertRaisesRegex(CommandLineError, self._err('twoarg', 2, 0)):
            self._test('twoarg', {})

        with self.assertRaisesRegex(CommandLineError, self._err('twoarg', 2, 1)):
            self._test('twoarg sarg', {})

    def test_multi(self):
        self._test('multiargs', {'margs': ()})
        self._test('multiargs foo', {'margs': ('foo',)})
        self._test('multiargs foo bar', {'margs': ('foo', 'bar')})

    def test_pos_multi(self):
        self._test('multiargswfirst first', {'first': 'first', 'margs': ()})
        self._test('multiargswfirst first foo',
                   {'first': 'first', 'margs': ('foo',)})
        self._test('multiargswfirst first foo bar',
                   {'first': 'first', 'margs': ('foo', 'bar')})
        with self.assertRaisesRegex(CommandLineError,
                                    self._err('multiargswfirst', 1, 0)):
            self._test('multiargswfirst', {})

    def test_pos_multi_loc(self):
        def multarg(name: str, margcmd: str, margs: Tuple[str, ...]):
            self._test(f'{name} first sarg {margcmd}',
                       {'first': 'first',
                        'second': 'sarg',
                        'margs': margs})

        multarg('multiargswsecond', '', ())
        multarg('multiargswsecond', 'baz', ('baz',))
        multarg('multiargswsecond', 'foo bar', ('foo', 'bar'))
        with self.assertRaisesRegex(CommandLineError,
                                    self._err('multiargswsecond', 2, 0)):
            self._test('multiargswsecond', {})
        with self.assertRaisesRegex(CommandLineError,
                                    self._err('multiargswsecond', 2, 1)):
            self._test('multiargswsecond some', {})

        multarg('multiargsmargloc', '', ())
        multarg('multiargsmargloc', 'foo', ('foo',))
        multarg('multiargsmargloc', 'foo bar', ('foo', 'bar'))

        multarg('multiargsmargloc2', '', ())
        multarg('multiargsmargloc2', 'foo', ('foo',))
        multarg('multiargsmargloc2', 'foo bar', ('foo', 'bar'))

    def _test_multi_opt(self, name: str, expect: bool = False):
        def test_expect(args: str, should: Dict[str, str]):
            if expect:
                with self.assertRaisesRegex(
                        CommandLineError,
                        f"^Action '{name}' positional 'args' expected at least one argument but got 0"):
                    self._test(args, should)
            else:
                self._test(args, should)
        should = {
            'val': 'defaultval',
            'vdef': 'defaultdef',
            'first': 'farg',
            'second': 'sarg',
            'args': ()}

        test_expect(f'{name} farg sarg', should)
        test_expect(f'{name} farg sarg --val aval', should | {'val': 'aval'})
        test_expect(f'{name} --val aval farg sarg', should | {'val': 'aval'})
        test_expect(f'{name} farg --val aval sarg', should | {'val': 'aval'})
        test_expect(f'{name} farg --val aval --vdef adef sarg',
                    should | {'val': 'aval', 'vdef': 'adef'})
        test_expect(f'{name} --vdef adef farg --val aval sarg',
                    should | {'val': 'aval', 'vdef': 'adef'})

        self._test(f'{name} farg sarg one', should | {'args': ('one',)})
        self._test(f'{name} farg sarg one --val aval',
                   should | {'args': ('one',), 'val': 'aval'})
        self._test(f'{name} farg --val aval sarg one',
                   should | {'args': ('one',), 'val': 'aval'})
        self._test(f'{name} --val aval farg sarg one',
                   should | {'args': ('one',), 'val': 'aval'})

        self._test(f'{name} farg sarg one two', should | {'args': ('one', 'two')})
        self._test(f'{name} farg sarg one --val aval two',
                   should | {'args': ('one', 'two'), 'val': 'aval'})
        self._test(f'{name} farg --val aval sarg one two',
                   should | {'args': ('one', 'two'), 'val': 'aval'})
        self._test(f'{name} --val aval farg sarg one two',
                   should | {'args': ('one', 'two'), 'val': 'aval'})

    def test_multi_opt(self):
        self._test_multi_opt('mutiwdef')
        self._test_multi_opt('mutiwdef2')
        self._test_multi_opt('mutiwminone', True)


class TestActionPositionalCompatibility(LogTestCase):
    """Keep action-like values intact as visible actions are added."""

    def _create_harness(self, method: str, count: int) -> CliHarness:
        """Configure existing fixtures with visible siblings and a prototype."""
        methods = (method, 'no_arg', 'one_arg')[:count]
        config = """\
[cli]
apps = list: app, prototype

[app]
class_name = mockapp.app.TestPositionalArguments

[app_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: {methods}

[prototype]
class_name = mockapp.app.TestPositionalArguments

[prototype_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: one_arg
mnemonic_overrides = dict: {{'one_arg': 'develop'}}
is_usage_visible = False
is_prototype = True
"""
        return CliHarness(
            package_resource='zensols.util',
            app_config_resource=StringIO(config.format(
                methods=', '.join(methods))))

    def test_tuple_action_names(self) -> None:
        """Only the selector is consumed; later names remain tuple values."""
        for count in (1, 2, 3):
            harness = self._create_harness('multi_args', count)
            selector = [] if count == 1 else ['multiargs']
            for values in ((), ('multiargs',), ('multiargs', 'multiargs'),
                           ('onearg', 'multiargs', 'develop') * 32,
                           ('noarg', 'onearg', 'noarg', 'develop',
                            'multiargs', 'develop')):
                with self.subTest(count=count, values=values):
                    result = harness.proto([*selector, *values])
                    self.assertIsInstance(result, ActionResult)
                    self.assertEqual({'margs': values}, result.result)
            with self.subTest(count=count, separator=True):
                values = ('develop', '--help', '', 'two words', 'noarg',
                          '--', 'multiargs', 'develop')
                result = harness.proto([*selector, '--', *values])
                self.assertIsInstance(result, ActionResult)
                self.assertEqual({'margs': values}, result.result)

    def test_fixed_scalars_before_tuple(self) -> None:
        """Fill scalars first even with a tuple declared first or middle."""
        for method in ('multi_args_margloc2', 'multi_args_margloc'):
            name = method.replace('_', '')
            for count in (1, 2, 3):
                harness = self._create_harness(method, count)
                selector = [] if count == 1 else [name]
                for values in ((), (name, 'noarg', 'develop', name)):
                    with self.subTest(method=method, count=count,
                                      values=values):
                        result = harness.proto(
                            [*selector, name, 'noarg', *values])
                        self.assertIsInstance(result, ActionResult)
                        self.assertEqual(
                            {'first': name, 'second': 'noarg',
                             'margs': values}, result.result)

    def test_action_names_as_option_values(self) -> None:
        """Option values must not select actions or enter the tuple."""
        for count in (1, 2, 3):
            harness = self._create_harness('muti_w_def2', count)
            selector = [] if count == 1 else ['mutiwdef2']
            for value in ('mutiwdef2', 'noarg', 'onearg', 'develop'):
                for options_first in (False, True):
                    with self.subTest(count=count, value=value,
                                      options_first=options_first):
                        options = ['--val', value, '--vdef', 'develop']
                        args = [*selector, 'mutiwdef2', 'noarg',
                                'develop', 'mutiwdef2', 'noarg']
                        args = (options + args if options_first else
                                args + options)
                        result = harness.execute(args)
                        self.assertIsInstance(result, ActionResult)
                        self.assertEqual(
                            {'first': 'mutiwdef2', 'second': 'noarg',
                             'args': ('develop', 'mutiwdef2', 'noarg'),
                             'val': value, 'vdef': 'develop'}, result.result)
