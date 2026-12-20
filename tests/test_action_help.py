"""Exercise help through argv parsing, independently of the test runner."""
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch
from zensols.cli import (
    ActionMetaData, OptionMetaData, PositionalMetaData, CommandLineConfig,
    CommandLineParser, CommandLineError, UsageConfig,
)


class TestActionHelp(TestCase):
    """Keep visible action counts and targeted documentation truthful."""

    NAMES = ('alpha', 'beta', 'gamma')

    def _parser(self, count: int, positional: bool = True) -> CommandLineParser:
        """Build distinct public, hidden and first-pass metadata."""
        actions = []
        for name in self.NAMES[:count] + ('prototype', 'support'):
            actions.append(ActionMetaData(
                name, doc=f'{name} action documentation',
                options=(OptionMetaData(
                    f'{name}flag', name[0], dtype=bool,
                    doc=f'{name} flag documentation'),),
                positional=(PositionalMetaData(
                    f'{name}input', str,
                    doc=f'{name} positional documentation'),)
                if positional else (),
                is_usage_visible=name in self.NAMES,
                is_prototype=name == 'prototype'))
        actions.insert(0, ActionMetaData(
            'setup', doc='setup action documentation', first_pass=True,
            options=(OptionMetaData(
                'config', 'c', dtype=str, metavar='FILE',
                doc='global configuration'),)))
        return CommandLineParser(
            CommandLineConfig(tuple(actions)),
            application_doc='Application documentation.',
            usage_config=UsageConfig(width=120))

    def _help(self, count: int, args: list[str],
              positional: bool = True) -> str:
        """Capture the actual help exit with a controlled program name."""
        output = StringIO()
        with patch('sys.argv', ['/test/helpapp', 'ambient-invalid']), \
                redirect_stdout(output), self.assertRaises(SystemExit) as ex:
            self._parser(count, positional).parse(args)
        self.assertEqual(0, ex.exception.code)
        return output.getvalue()

    def _assert_hidden(self, output: str) -> None:
        """Neither hidden actions nor first-pass mnemonics are advertised."""
        for text in ('prototype', 'support', 'setup', 'ambient-invalid'):
            self.assertNotIn(text, output)

    def _assert_details(self, output: str, name: str) -> None:
        """Require both flags, positional metadata and all action docs."""
        for text in (f'-{name[0]}, --{name}flag', f'{name}input STRING',
                     f'{name} action documentation',
                     f'{name} flag documentation',
                     f'{name} positional documentation'):
            self.assertIn(text, output)

    def test_general_help(self) -> None:
        """Both help forms count only visible second-pass actions."""
        for count in (1, 2, 3):
            for flag in ('-h', '--help'):
                with self.subTest(count=count, flag=flag):
                    output = self._help(count, [flag])
                    self._assert_hidden(output)
                    self.assertIn('Usage: helpapp ', output)
                    self.assertIn('--version', output)
                    if flag == '-h':
                        self.assertIn('[-h|--help]', output)
                        self.assertIn('[-c FILE]', output)
                        self.assertNotIn('documentation', output)
                        self.assertNotIn('Options:', output)
                        for name in self.NAMES[:count]:
                            self.assertIn(f'<{name}input> [-{name[0]}]',
                                          output)
                    else:
                        self.assertIn('-h, --help [actions]', output)
                        self.assertIn('-c, --config FILE', output)
                        self.assertIn('Application documentation.', output)
                        self.assertIn('global configuration', output)
                        for name in self.NAMES[:count]:
                            self.assertIn(f'--{name}flag', output)
                            self.assertIn(f'{name} positional documentation',
                                          output)
                            if count > 1:
                                self._assert_details(output, name)
                    if count == 1:
                        self.assertNotIn('Actions:', output)
                        self.assertNotIn('<action>', output)
                        self.assertNotIn('[action options]', output)
                        self.assertNotIn('alpha <', output)
                        if flag == '--help':
                            self.assertTrue(output.startswith(
                                'Usage: helpapp <alphainput> [options]:\n'))
                    elif flag == '-h':
                        self.assertIn('<action> [-c FILE] [action options]',
                                      output)
                    else:
                        names = '|'.join(self.NAMES[:count])
                        self.assertTrue(output.startswith(
                            f'Usage: helpapp <{names}> [options]:\n'))
                        self.assertIn('Actions:', output)
                    for name in self.NAMES[count:]:
                        self.assertNotIn(name, output)

    def test_positional_listing(self) -> None:
        """Keep tuple notation and parameter order in all help forms."""
        for inner, label in (((), '[ARG1 [ARG2 ...]]'),
                             ((str, type(...)), 'ARG1 [ARG2 ...]')):
            show = ActionMetaData('show', positional=(
                PositionalMetaData('team', str, doc='team name'),
                PositionalMetaData('names', tuple, inner, doc='employees'),
                PositionalMetaData('year', int, doc='payroll year')))
            actions = (show, ActionMetaData('add'), ActionMetaData('remove'))
            for count in (1, 2, 3):
                parser = CommandLineParser(CommandLineConfig(actions[:count]))
                syntax = ('<team, names, year>' if count == 1
                          else 'show <team names year>')
                for args in (['-h'], ['--help'], ['show', '--help']):
                    with self.subTest(count=count, args=args, label=label):
                        output = StringIO()
                        with patch('sys.argv', ['pay']), \
                                redirect_stdout(output), \
                                self.assertRaises(SystemExit) as ex:
                            parser.parse(args)
                        self.assertEqual(0, ex.exception.code)
                        text = output.getvalue()
                        self.assertIn(syntax, text)
                        if '--help' in args:
                            rows = ('team STRING', f'names {label}', 'year INT')
                            for row in rows:
                                self.assertEqual(1, text.count(row), text)
                            self.assertLess(text.index(rows[0]),
                                            text.index(rows[1]))
                            self.assertLess(text.index(rows[1]),
                                            text.index(rows[2]))

    def test_named_help(self) -> None:
        """Either help flag on either side shows full action details."""
        for count in (1, 2, 3):
            for name in self.NAMES[:count]:
                for flag in ('-h', '--help'):
                    for args in ([flag, name], [name, flag]):
                        with self.subTest(count=count, args=args):
                            output = self._help(count, args)
                            self._assert_details(output, name)
                            self._assert_hidden(output)
                            self.assertNotIn(
                                'Application documentation', output)
                            for sibling in self.NAMES:
                                if sibling != name:
                                    self.assertNotIn(sibling, output)
                            if count == 1:
                                self.assertTrue(output.startswith(
                                    'Usage: helpapp <alphainput> [options]:\n'))
                                self.assertNotIn('alpha <', output)
                            else:
                                self.assertIn(f'{name} <{name}input>', output)
                                self.assertNotIn('Usage:', output)
                                self.assertNotIn('--config', output)

    def test_target_subset(self) -> None:
        """Selecting two actions excludes the third and retains long details."""
        for flag in ('-h', '--help'):
            for args in ([flag, 'alpha', 'gamma'], ['alpha', 'gamma', flag]):
                with self.subTest(args=args):
                    output = self._help(3, args)
                    for name in ('alpha', 'gamma'):
                        self._assert_details(output, name)
                        self.assertIn(f'{name} <{name}input>', output)
                    for text in ('beta', 'Usage:', '--config', 'Actions:',
                                 'Application documentation'):
                        self.assertNotIn(text, output)
                    self._assert_hidden(output)

    def test_hidden_targets(self) -> None:
        """Hidden targets fail like unknown names without partial help."""
        for count in (1, 2, 3):
            for name in ('prototype', 'support', 'setup'):
                for flag in ('-h', '--help'):
                    for targets in ([name], ['alpha', name], [name, 'alpha']):
                        for args in ([flag] + targets, targets + [flag]):
                            with self.subTest(count=count, args=args):
                                output = StringIO()
                                with patch('sys.argv', ['/test/helpapp']), \
                                        redirect_stdout(output), \
                                        self.assertRaisesRegex(
                                            CommandLineError,
                                            f'^No such action: {name}$'):
                                    self._parser(count).parse(args)
                                self.assertEqual('', output.getvalue())

    def test_unknown_target(self) -> None:
        """Unknown targets fail without printing partial selected help."""
        for count in (1, 2, 3):
            for flag in ('-h', '--help'):
                for targets in (['missing'], ['alpha', 'missing']):
                    for args in ([flag] + targets, targets + [flag]):
                        with self.subTest(count=count, args=args):
                            output = StringIO()
                            with patch('sys.argv', ['/test/helpapp']), \
                                    redirect_stdout(output), \
                                    self.assertRaisesRegex(
                                        CommandLineError,
                                        '^No such action: missing$'):
                                self._parser(count).parse(args)
                            self.assertEqual('', output.getvalue())

    def test_singleton_without_positionals(self) -> None:
        """Named singleton help remains useful even without positionals."""
        for flag in ('-h', '--help'):
            for args in ([flag, 'alpha'], ['alpha', flag]):
                with self.subTest(args=args):
                    output = self._help(1, args, positional=False)
                    self.assertTrue(output.startswith(
                        'Usage: helpapp [options]:\n'))
                    self.assertIn('-a, --alphaflag', output)
                    self.assertIn('alpha action documentation', output)
                    self.assertNotIn('alpha <', output)
                    self.assertNotIn('Positional:', output)
                    self._assert_hidden(output)
