from typing import Any
from dataclasses import dataclass
import sys
from io import StringIO
from pathlib import Path
from zensols.util import stdwrite
from zensols.introspect import IntegerSelection, Kind
from zensols.config import FactoryError
from zensols.cli import (
    ActionResult, CliHarness, ApplicationFactory, ActionMetaData,
    OptionMetaData, PositionalMetaData, UsageActionOptionParser, UsageConfig,
)
from logutil import LogTestCase


CONFIG = """\
[cli]
class_name = zensols.cli.ActionCliManager
apps = list: config_cli, app
cleanups = list: config_cli, app, cli

[config_cli]
class_name = zensols.cli.ConfigurationImporter
%(conf_cli_conf)s

[config_imp_conf]
config_files = list: {config_path}, test-resources/app-config/2.conf

[import]
sections = list: imp_env

[imp_env]
type = environment
section_name = env
includes = set: GITUSER

[app]
class_name = test_app_config.App
val1 = ${some_default_sec:val1}
"""


CONFIG_METH = """\
[cli]
apps = list: app
cleanups = list: app, cli
usage_config = object({'param': {'width': 80}}): zensols.cli.UsageConfig

[app]
class_name = test_app_config.App2
"""


@dataclass
class App(object):
    val1: str

    def run(self):
        return self.val1


@dataclass
class App2(object):
    """Application doc.

    """
    def meth1(self):
        """No-op method."""
        return 'noop'

    def meth2(self, fv: int, sv: int = 5):
        """Invoke a test method.

        :param fv: first param

        :param sv: second param

        """
        return [fv, sv]

    def meth3(self, input_file: Path = Path('a-default.txt')):
        """Invoke a test method with a path default.

        :param input_file: the input file

        """
        return input_file

    def meth4(self, isel: IntegerSelection = IntegerSelection('0')):
        """Invoke an int selection method.

        isel: the integer selection

        """
        return isel


class BarfApplicationFactory(ApplicationFactory):
    def _handle_error(self, ex: Exception):
        raise ex


class TestArgumentParse(LogTestCase):
    def _test_config_param(self, config: str, name: str, should: Any):
        harness = CliHarness(
            app_factory_class=BarfApplicationFactory,
            package_resource='zensols.util',
            app_config_resource=StringIO(config))
        res: ActionResult = harness.execute(
            ['-c', f'test-resources/app-config/{name}.conf'])
        self.assertEqual(should, res.result)

    def test_config_nom(self):
        config = CONFIG % {'conf_cli_conf': '', 'config_files': ''}
        self._test_config_param(config, '1', 1)
        self._test_config_param(config, '2', 'val2')

    def test_bad_config_section(self):
        config = CONFIG % {'conf_cli_conf': 'extraneous_op = 3',
                           'config_files': ''}
        err = r"^Can not create 'config_cli' for class.*'extraneous_op'$"
        with self.assertRaisesRegex(FactoryError, err):
            self._test_config_param(config, '1', 1)

    def test_config_with_section(self):
        config = CONFIG % {
            'conf_cli_conf': "type=import\nsection = config_imp_conf",
            'config_files': '{config_path}, test-resources/app-config/2.conf'}
        # sections are loaded
        self._test_config_param(config, '1', 'val2')


class TestIntegerSel(LogTestCase):
    def test_parse(self):
        arr = list(range(1, 10))

        i = IntegerSelection('3')
        self.assertEqual(3, i.selection)
        self.assertEqual((3,), tuple(i))
        self.assertEqual(Kind.single, i.kind)
        self.assertEqual([4], i.select(arr))

        i = IntegerSelection('3,4')
        self.assertEqual([3, 4], i.selection)
        self.assertEqual((3, 4,), tuple(i))
        self.assertEqual(Kind.list, i.kind)
        self.assertEqual([4, 5], i.select(arr))

        i = IntegerSelection('3,4,5')
        self.assertEqual([3, 4, 5], i.selection)
        self.assertEqual((3, 4, 5), tuple(i))
        self.assertEqual(Kind.list, i.kind)
        self.assertEqual([4, 5, 6], i.select(arr))
        self.assertEqual((3, 4, 5), tuple(i))

        i = IntegerSelection('3:4')
        self.assertEqual((3, 4), i.selection)
        self.assertEqual((3, 4), tuple(i))
        self.assertEqual(Kind.interval, i.kind)
        self.assertEqual([4], i(arr))

        i = IntegerSelection('3:5')
        self.assertEqual((3, 5), i.selection)
        self.assertEqual((3, 4, 5), tuple(i))
        self.assertEqual(Kind.interval, i.kind)
        self.assertEqual([4, 5], i(arr))

        i = IntegerSelection('-1')
        self.assertEqual(-1, i.selection)
        self.assertEqual((-1,), tuple(i))
        self.assertEqual(Kind.single, i.kind)
        self.assertEqual([9], i(arr))


class TestMethodParse(LogTestCase):
    def setUp(self):
        self.harness = CliHarness(
            package_resource='zensols.util',
            app_config_resource=StringIO(CONFIG_METH))
        self.maxDiff = sys.maxsize

    def test_singleton_help_with_hidden_support(self) -> None:
        """A hidden support action does not leak into singleton help."""
        visible = ActionMetaData(
            'run', options=(OptionMetaData('output', 'o', dtype=str),),
            positional=(PositionalMetaData('input', str),))
        hidden = ActionMetaData(
            'proto', options=(OptionMetaData('secret', 's', dtype=str),),
            positional=(PositionalMetaData('private', str),),
            is_usage_visible=False)
        for actions in ((visible,), (hidden, visible)):
            for form in ('short', 'long'):
                with self.subTest(hidden=len(actions) == 2, form=form):
                    parser = UsageActionOptionParser(
                        actions=actions, options=(),
                        usage_config=UsageConfig(width=80))
                    sio = StringIO()
                    parser.print_help(file=sio, action_format=form)
                    help_text = sio.getvalue()
                    self.assertIn('<input>', help_text)
                    self.assertIn('-o', help_text)
                    self.assertNotIn('<action>', help_text)
                    self.assertNotIn('[action options]', help_text)
                    self.assertNotIn('proto', help_text)
                    self.assertNotIn('secret', help_text)
                    self.assertNotIn('private', help_text)

    def test_action_local_options(self) -> None:
        """Bind an option to its action, not to a sibling action."""
        methods = ('meth2', 'meth3', 'meth1')
        for count in (1, 2, 3):
            config = CONFIG_METH + (
                '\n[app_decorator]\nclass_name = zensols.cli.ActionCli\n'
                f"mnemonic_includes = set: {', '.join(methods[:count])}\n")
            harness = CliHarness(package_resource='zensols.util',
                                 app_config_resource=StringIO(config))
            mnemonic = [] if count == 1 else ['meth2']
            for args, expected in (([*mnemonic, '7'], [7, 5]),
                                   (['-s', '9', *mnemonic, '7'], [7, 9]),
                                   ([*mnemonic, '7', '--sv', '8'], [7, 8])):
                with self.subTest(count=count, args=args):
                    result = harness.execute(args)
                    assert isinstance(result, ActionResult)
                    self.assertEqual(expected, result.result)
            if count > 1:
                with self.subTest(count=count, action='meth3'):
                    result = harness.execute(['meth3', '--inputfile', 'x'])
                    assert isinstance(result, ActionResult)
                    self.assertEqual(Path('x'), result.result)
                    output = StringIO()
                    with stdwrite(stdout=output, stderr=output):
                        harness.execute(['meth3', '--sv', '8'])
                    self.assertIn('no such option: --sv', output.getvalue())

    def test_prototype_only_option(self) -> None:
        """Only an explicit prototype invocation may use its private flag."""
        config = """
[cli]
apps = list: app, prototype

[app]
class_name = mockapp.app.TestPositionalArguments

[app_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: no_arg

[prototype]
class_name = test_app_config.App2

[prototype_decorator]
class_name = zensols.cli.ActionCli
mnemonic_includes = set: meth2
is_usage_visible = False
is_prototype = True
"""
        harness = CliHarness(package_resource='zensols.util',
                             app_config_resource=StringIO(config))
        result = harness.proto(['meth2', '2', '--sv', '7'])
        assert isinstance(result, ActionResult)
        self.assertEqual([2, 7], result.result)
        output = StringIO()
        with stdwrite(stdout=output, stderr=output):
            harness.execute(['--sv', '7'])
        self.assertIn('no such option: --sv', output.getvalue())

    def _test_meth_primitive(self):
        harness = self.harness
        res: ActionResult = harness.execute('meth1')
        self.assertEqual('noop', res.result)

        res: ActionResult = harness.execute('meth2 1')
        self.assertEqual([1, 5], res.result)

        res: ActionResult = harness.execute('meth2 1 -s 2')
        self.assertEqual([1, 2], res.result)

        res: ActionResult = harness.execute('meth2 1 --sv 2')
        self.assertEqual([1, 2], res.result)

        res: ActionResult = harness.execute('meth2 1 --sv 2')
        self.assertEqual([1, 2], res.result)

    def _test_path(self):
        harness = self.harness
        res: ActionResult = harness.execute('meth3')
        self.assertEqual(Path('a-default.txt'), res.result)

        res: ActionResult = harness.execute('meth3 -i a.txt')
        self.assertEqual(Path('a.txt'), res.result)

        res: ActionResult = harness.execute('meth3 --inputfile b.txt')
        self.assertEqual(Path('b.txt'), res.result)

    def test_long_help(self):
        sio = StringIO()
        with stdwrite(stdout=sio, stderr=sio):
            self.harness.execute('--help')
        if False:
            print(f'should = <{sio.getvalue()}>')
            return
        should = """\
Usage: python -m unittest <meth1|meth2|meth3|meth4> [options]:

Application doc.

Options:
  -h, --help [actions]                    show this help message and exit
  --version                               show the program version and exit

Actions:
meth1                                     no-op method

meth2 <fv>                                invoke a test method
  fv INT                                  first param
  -s, --sv INT               5            second param

meth3                                     invoke a test method with a path
                                          default
  -i, --inputfile FILE       a-defaul...  the input file with default
                                          a-default.txt

meth4                                     invoke an int selection method. isel:
                                          the integer selection
  -e, --isel INT[,INT|:INT]  0
exit: 0\n"""
        self.assertEqual(should, sio.getvalue())

    def test_short_help(self):
        sio = StringIO()
        with stdwrite(stdout=sio, stderr=sio):
            self.harness.execute('-h')
        if False:
            print()
            print(f'should = <{sio.getvalue()}>')
            return
        should = """\
Usage: python -m unittest [-h|--help] [--version]
       python -m unittest <action> [action options]
       python -m unittest meth1
       python -m unittest meth2 <fv> [-s INT]
       python -m unittest meth3 [-i FILE]
       python -m unittest meth4 [-e INT[,INT|:INT]]
exit: 0\n"""
        self.assertEqual(should, sio.getvalue())

    def test_integer_selection(self):
        harness = self.harness
        res: ActionResult = harness.execute('meth4')
        self.assertTrue(isinstance(res.result, IntegerSelection))
        self.assertEqual(0, res.result.selection)
        self.assertEqual(Kind.single, res.result.kind)

        res: ActionResult = harness.execute('meth4 -e 3')
        self.assertTrue(isinstance(res.result, IntegerSelection))
        self.assertEqual(3, res.result.selection)
        self.assertEqual(Kind.single, res.result.kind)

        res: ActionResult = harness.execute('meth4 --isel 3,4')
        self.assertTrue(isinstance(res.result, IntegerSelection))
        self.assertEqual([3, 4], res.result.selection)
        self.assertEqual(Kind.list, res.result.kind)

        res: ActionResult = harness.execute('meth4 --isel 3,4,5')
        self.assertTrue(isinstance(res.result, IntegerSelection))
        self.assertEqual([3, 4, 5], res.result.selection)
        self.assertEqual(Kind.list, res.result.kind)

        res: ActionResult = harness.execute('meth4 --isel 3:4')
        self.assertTrue(isinstance(res.result, IntegerSelection))
        self.assertEqual((3, 4), res.result.selection)
        self.assertEqual(Kind.interval, res.result.kind)
