from io import StringIO
from pathlib import Path
from logutil import LogTestCase
from zensols.cli import (
    OptionMetaData, PositionalMetaData, ActionMetaData, OptionFactory,
    CommandAction, CommandActionSet,
    CommandLineError, CommandLineConfig, CommandLineParser
)


class TestArgumentParse(LogTestCase):
    def setUp(self):
        wo = OptionMetaData('whine', 'w', dtype=int,
                            doc='the level to set for the program logging')

        self.conf_opt = OptionFactory.config_file()
        self.dry_opt = OptionFactory.dry_run()
        self.test_action = ActionMetaData(
            'test', 'a test action', tuple([self.dry_opt]))
        self.test_action2 = ActionMetaData(
            'prconfig', 'a second test action',
            positional=[PositionalMetaData('file', Path)])
        self.log_action = ActionMetaData(
            'whine', 'set the logging level for the program',
            tuple([wo]), first_pass=True)
        self.config_action = ActionMetaData(
            'config', 'configure the application',
            tuple([OptionFactory.config_file()]), first_pass=True)

    def _complex_actions(self, n_kwargs={}) -> CommandLineParser:
        show_action = ActionMetaData('show', 'print configuration',
                                     tuple([self.dry_opt, self.conf_opt]))
        n_op = OptionMetaData('numres', 'n', dtype=int,
                              doc='the number of results', **n_kwargs)
        res_action = ActionMetaData('results', 'a test action',
                                    (self.dry_opt, n_op))
        mix_action = ActionMetaData(
            'env', 'print environment',
            (self.dry_opt, n_op),
            positional=[PositionalMetaData('section', Path)])
        return show_action, res_action, self.test_action2, mix_action

    def test_opt_create(self):
        opt = self.conf_opt
        self.assertEqual('FILE', opt.metavar)
        self.assertEqual(Path, opt.dtype)
        opt = self.conf_opt.create_option()
        self.assertEqual('FILE', opt.metavar)
        self.assertEqual('string', opt.type)
        self.assertEqual(['--config'], opt._long_opts)
        self.assertEqual(['-c'], opt._short_opts)
        opt = self.dry_opt.create_option()
        self.assertEqual(None, opt.metavar)
        self.assertEqual(None, opt.type)
        self.assertEqual(('NO', 'DEFAULT'), opt.default)
        opt = OptionFactory.dry_run(default=True).create_option()
        self.assertEqual(True, opt.default)
        opt = OptionFactory.dry_run(default=False).create_option()
        self.assertEqual(False, opt.default)

    def test_single_help(self):
        should = """\
Usage: python -m unittest [options]:

A test action.

Options:
  -h, --help [actions]    show this help message and exit
  --version               show the program version and exit
  -c, --config FILE       the path to the config file
  -d, --dry_run           don't do anything; just act like it
"""
        clc = CommandLineConfig(actions=(self.test_action, self.config_action))
        parser = CommandLineParser(clc, application_doc='A test action.')
        sio = StringIO()
        parser.write_help(writer=sio)
        should_lines = sorted(should.split('\n'))
        val_lines = sorted(sio.getvalue().split('\n'))
        if 0:
            print()
            print(should)
            print('-' * 80)
            print(sio.getvalue())
            print('-' * 80)
        # each run reorders the -d and -c options--so it must use a dict
        self.assertEqual(should_lines, val_lines)

        should = """\
Usage: python -m unittest <test|prconfig> [options]:

Options:
  -h, --help [actions]    show this help message and exit
  --version               show the program version and exit
  -c, --config FILE       the path to the config file

Actions:
test                      a test action
  -d, --dry_run           don't do anything; just act like it

prconfig <file>           a second test action
  file FILE
"""
        parser = CommandLineParser(CommandLineConfig(
            tuple([self.config_action, self.test_action, self.test_action2])))
        sio = StringIO()
        parser.write_help(writer=sio)
        if 0:
            print()
            print(should)
            print('-' * 80)
            print(sio.getvalue())
            print('-' * 80)
        self.assertEqual(should, sio.getvalue())

    def test_parse_basic(self):
        test_action = self.test_action
        parser = CommandLineParser(CommandLineConfig(tuple([test_action])))
        action_set: CommandActionSet = parser.parse([])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual(CommandAction, type(action))
        self.assertEqual(0, len(action.positional))

    def test_singleton_hidden_and_prototype(self) -> None:
        """Select prototypes from parsed positionals, even after options."""
        hidden = ActionMetaData('support', is_usage_visible=False)
        proto = ActionMetaData(
            'develop', is_usage_visible=False, is_prototype=True)
        parser = CommandLineParser(CommandLineConfig((
            self.test_action, hidden, proto, self.log_action)))
        for args in ('', '-w 2', '-d -w 2'):
            with self.subTest(args=args):
                self.assertEqual(
                    'test', parser.parse(args.split()).second_pass_action.name)
        for args in ('develop', '-w 2 develop', 'develop -w 2'):
            with self.subTest(args=args):
                self.assertEqual(
                    'develop',
                    parser.parse(args.split()).second_pass_action.name)
        with self.assertRaisesRegex(
                CommandLineError, r"'test' action is implicit.*omit 'test'"):
            parser.parse(['test'])
        with self.assertRaisesRegex(
                CommandLineError, r"^Unexpected positional argument: 'proto'$"):
            parser.parse(['proto'])

    def test_singleton_option_before_prototype_name(self) -> None:
        """A singleton-only option makes the next mnemonic positional data."""
        output = OptionMetaData('output', 'o', dtype=str, default='out')
        shared = OptionMetaData('verbose', 'v', dtype=bool)
        action = ActionMetaData(
            'run', options=(output, shared),
            positional=(PositionalMetaData('value', str),))
        proto = ActionMetaData(
            'develop', options=(shared,), is_usage_visible=False,
            is_prototype=True)
        parser = CommandLineParser(CommandLineConfig((
            action, proto, self.config_action)))
        for args, expected in (('--output result.txt develop', 'result.txt'),
                               ('--output=out develop', 'out'),
                               ('-c file -voout develop', 'out'),
                               ('-o develop develop', 'develop')):
            with self.subTest(args=args):
                result = parser.parse(args.split()).second_pass_action
                self.assertEqual('run', result.name)
                self.assertEqual(('develop',), result.positional)
                self.assertEqual(expected, result.options['output'])
        for args in ('develop', '-c file develop', '-v develop',
                     '-c --output develop'):
            with self.subTest(args=args):
                result = parser.parse(args.split()).second_pass_action
                self.assertEqual('develop', result.name)

    def test_prototype_distinct_flags_same_destination(self) -> None:
        """A shared Python parameter name does not make flags shared."""
        action = ActionMetaData(
            'run', options=(OptionMetaData('output', 'o', dest='path'),),
            positional=(PositionalMetaData('value', str),))
        proto = ActionMetaData(
            'develop', options=(OptionMetaData('log', 'l', dest='path'),),
            is_usage_visible=False, is_prototype=True)
        parser = CommandLineParser(CommandLineConfig((action, proto)))
        for opt, name, values in (('-o', 'run', ('develop',)),
                                  ('-l', 'develop', ())):
            with self.subTest(opt=opt):
                parsed = parser.parse([opt, 'file', 'develop'])
                result = parsed.second_pass_action
                self.assertEqual(name, result.name)
                self.assertEqual(values, result.positional)
                self.assertEqual('file', result.options['path'])

    def test_prototype_mnemonic_after_separator(self) -> None:
        """A prototype mnemonic after -- is a literal singleton value."""
        action = ActionMetaData(
            'run', positional=(PositionalMetaData('value', str),))
        proto = ActionMetaData(
            'develop', is_usage_visible=False, is_prototype=True)
        parser = CommandLineParser(CommandLineConfig((
            action, proto, self.config_action)))
        for args in ('-- develop', '-c file -- develop'):
            with self.subTest(args=args):
                result = parser.parse(args.split()).second_pass_action
                self.assertEqual('run', result.name)
                self.assertEqual(('develop',), result.positional)
        # A separator token can also be consumed as an option value.
        result = parser.parse(['-c', '--', 'develop']).second_pass_action
        self.assertEqual('develop', result.name)

    def test_singleton_positional_mnemonics(self) -> None:
        """Mnemonic-shaped positional data must be preserved."""
        for dtype, inner, values, expected in (
                (str, (), ['run'], ('run',)),
                (str, (), ['proto'], ('proto',)),
                (tuple, (str, type(...)), ['run', 'other'],
                 (('run', 'other'),)),
                (tuple, (str, str), ['run', 'other'], (('run', 'other'),))):
            with self.subTest(dtype=dtype, values=values):
                action = ActionMetaData(
                    'run', positional=(
                        PositionalMetaData('value', dtype, inner),))
                parser = CommandLineParser(CommandLineConfig((action,)))
                self.assertEqual(
                    expected,
                    parser.parse(values).second_pass_action.positional)

    def test_positional_diagnostics(self) -> None:
        """Report the original arity and distinguish implicit invocation."""
        action = ActionMetaData(
            'run', positional=(PositionalMetaData('value', str),))
        parser = CommandLineParser(CommandLineConfig((action,)))
        with self.assertRaisesRegex(CommandLineError,
                                    r'Program expects 1.*got 3: b, c$'):
            parser.parse(['a', 'b', 'c'])
        with self.assertRaisesRegex(
                CommandLineError, r"'run' action is implicit.*omit 'run'"):
            parser.parse(['run', 'value'])
        with self.assertRaisesRegex(CommandLineError,
                                    'Program expects at least 1.*got 0'):
            parser.parse([])
        parser = CommandLineParser(CommandLineConfig((
            action, self.test_action)))
        with self.assertRaisesRegex(CommandLineError,
                                    r"Action 'run' expects 1.*got 3: b, c$"):
            parser.parse(['run', 'a', 'b', 'c'])
        self.assertEqual(
            ('run',),
            parser.parse(['run', 'run']).second_pass_action.positional)

    def test_typed_tuple_values(self) -> None:
        """Convert tuple members without treating their values as actions."""
        for inner, values, expected, invalid, types in (
                ((str, int), ['run', '7'], ('run', 7),
                 ['run', 'test'], 'str, int'),
                ((int, type(...)), ['7', '7', '3'], (7, 7, 3),
                 ['7', 'run'], 'int')):
            action = ActionMetaData('run', positional=(
                PositionalMetaData('items', tuple, inner),))
            for explicit in (False, True):
                with self.subTest(inner=inner, explicit=explicit):
                    actions = (action, self.test_action) if explicit else (
                        action,)
                    parser = CommandLineParser(CommandLineConfig(actions))
                    prefix = ['run'] if explicit else []
                    with self.assertRaises(CommandLineError) as error:
                        parser.parse(prefix + invalid)
                    subject = "Action 'run'" if explicit else 'Program'
                    self.assertIn(
                        f"{subject}: positional 'items' expecting arguments "
                        f"of type(s) '{types}' but got '{', '.join(invalid)}'",
                        str(error.exception))
                    result = parser.parse(prefix + values).second_pass_action
                    self.assertEqual((expected,), result.positional)

    def test_tuple_diagnostics(self) -> None:
        """Tuple arity errors must not become redundant mnemonic hints."""
        for inner, values, error in (
                ((str, str), ['run', 'b', 'c'],
                 "positional 'values' expecting 2 arguments but got 3"),
                ((str, type(...)), [],
                 "positional 'values' expected at least one argument")):
            action = ActionMetaData('run', positional=(
                PositionalMetaData('values', tuple, inner),))
            for explicit in (False, True):
                with self.subTest(inner=inner, explicit=explicit):
                    actions = (action, self.test_action) if explicit else (
                        action,)
                    parser = CommandLineParser(CommandLineConfig(actions))
                    args = ['run'] + values if explicit else values
                    subject = "Action 'run'" if explicit else 'Program'
                    with self.assertRaisesRegex(
                            CommandLineError, f'^{subject} {error}'):
                        parser.parse(args)

    def test_configured_default(self) -> None:
        """Keep configured and forced defaults for multi-action parsers."""
        other = ActionMetaData('other')
        parser = CommandLineParser(
            CommandLineConfig((self.test_action, other, self.log_action)),
            default_action='test')
        for args, name in (('-w 2', 'test'), ('other -w 2', 'other')):
            with self.subTest(args=args):
                self.assertEqual(
                    name, parser.parse(args.split()).second_pass_action.name)
        parser = CommandLineParser(
            CommandLineConfig((self.test_action2, other, self.log_action)),
            default_action='prconfig', force_default=True)
        for args in ('file.txt -w 2', '-w 2 file.txt',
                     'prconfig prconfig -w 2'):
            with self.subTest(args=args):
                action = parser.parse(args.split()).second_pass_action
                self.assertEqual('prconfig', action.name)
                value = ('prconfig' if args.startswith('prconfig')
                         else 'file.txt')
                self.assertEqual((Path(value),), action.positional)

    def test_parse_option(self):
        test_action = self.test_action
        parser = CommandLineParser(CommandLineConfig(tuple([test_action])))
        action_set: CommandActionSet = parser.parse([])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('test', action.name)
        self.assertEqual({'dry_run': None}, action.options)
        self.assertEqual((), action.positional)

        action_set: CommandActionSet = parser.parse(['-d'])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual({'dry_run': True}, action.options)
        self.assertEqual((), action.positional)

        test_action = ActionMetaData(
            'test', 'a test action',
            tuple([OptionFactory.dry_run(default=True)]))
        parser = CommandLineParser(CommandLineConfig(tuple([test_action])))
        action_set: CommandActionSet = parser.parse([])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual({'dry_run': True}, action.options)
        self.assertEqual((), action.positional)
        action_set: CommandActionSet = parser.parse(['-d'])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual({'dry_run': False}, action.options)
        self.assertEqual((), action.positional)

    def test_parse_position(self) -> None:
        parser = CommandLineParser(CommandLineConfig((self.test_action,)))
        with self.assertRaisesRegex(
                CommandLineError,
                r"^The 'test' action is implicit; omit 'test'\.$"):
            parser.parse(['test'])
        parser = CommandLineParser(CommandLineConfig((self.test_action, self.test_action2)))
        with self.assertRaisesRegex(CommandLineError, r'^No action given$'):
            parser.parse([])
        parser = CommandLineParser(CommandLineConfig((self.test_action, self.test_action2)))
        action_set: CommandActionSet = parser.parse(['test'])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('test', action.name)
        self.assertEqual((), action.positional)
        self.assertEqual({'dry_run': None}, action.options)
        action_set: CommandActionSet = parser.parse('test -d'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('test', action.name)
        self.assertEqual((), action.positional)
        self.assertEqual({'dry_run': True}, action.options)
        action_set: CommandActionSet = parser.parse('prconfig a.txt'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('prconfig', action.name)
        self.assertEqual(1, len(action.positional))
        self.assertEqual(Path('a.txt'), action.positional[0])

    def test_parse_op_pos(self):
        parser = CommandLineParser(CommandLineConfig(self._complex_actions()))
        action_set: CommandActionSet = parser.parse(['results'])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('results', action.name)
        self.assertEqual((), action.positional)
        self.assertEqual({'dry_run': None, 'numres': None}, action.options)
        action_set: CommandActionSet = parser.parse('results -n 1234'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('results', action.name)
        self.assertEqual((), action.positional)
        self.assertEqual({'dry_run': None, 'numres': 1234}, action.options)
        action_set: CommandActionSet = parser.parse('results -n 1234 -d'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('results', action.name)
        self.assertEqual((), action.positional)
        self.assertEqual({'dry_run': True, 'numres': 1234}, action.options)

        action_set: CommandActionSet = parser.parse('prconfig b.txt'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('prconfig', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({}, action.options)

        parser = CommandLineParser(CommandLineConfig(self._complex_actions({'default': 14})))
        action_set: CommandActionSet = parser.parse(['results'])
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('results', action.name)
        self.assertEqual((), action.positional)
        self.assertEqual({'dry_run': None, 'numres': 14}, action.options)

    def test_parse_mix(self):
        parser = CommandLineParser(CommandLineConfig(self._complex_actions()))
        action_set: CommandActionSet = parser.parse('env b.txt'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': None, 'numres': None}, action.options)

        action_set: CommandActionSet = parser.parse('env b.txt -n 14'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': None, 'numres': 14}, action.options)

        action_set: CommandActionSet = parser.parse('env b.txt -n 14 -d'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': True, 'numres': 14}, action.options)

        action_set: CommandActionSet = parser.parse('env b.txt -d -n 15'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': True, 'numres': 15}, action.options)

        action_set: CommandActionSet = parser.parse('env -n 16 b.txt'.split())
        self.assertEqual(1, len(action_set))
        self.assertEqual(0, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': None, 'numres': 16}, action.options)

    def test_first_pass(self):
        parser = CommandLineParser(CommandLineConfig((self.test_action, self.log_action)))
        actions: CommandActionSet = parser.parse('-w 2'.split())
        self.assertEqual(2, len(actions))
        action = actions.second_pass_action
        self.assertEqual('test', action.name)
        self.assertEqual(1, len(actions.first_pass_actions))
        whine = actions.first_pass_actions[0]
        self.assertEqual(CommandAction, type(whine))
        self.assertEqual('whine', whine.name)
        self.assertEqual({'whine': 2}, whine.options)

    def test_first_pass_options(self):
        parser = CommandLineParser(CommandLineConfig((self.test_action2, self.log_action)))
        actions: CommandActionSet = parser.parse('-w 2 b.txt'.split())
        self.assertEqual(2, len(actions))
        action = actions.second_pass_action
        self.assertEqual('prconfig', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({}, action.options)
        self.assertEqual(1, len(actions.first_pass_actions))
        whine = actions.first_pass_actions[0]
        self.assertEqual(CommandAction, type(whine))
        self.assertEqual('whine', whine.name)
        self.assertEqual({'whine': 2}, whine.options)

        test_action2 = ActionMetaData(
            'prconfig', 'a second test action',
            positional=[PositionalMetaData('file', Path)],
            options=[self.conf_opt])
        parser = CommandLineParser(CommandLineConfig((test_action2, self.log_action)))
        actions: CommandActionSet = parser.parse('-w 2 b.txt -c c.conf'.split())
        self.assertEqual(2, len(actions))
        action = actions.second_pass_action
        self.assertEqual('prconfig', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'config': Path('c.conf')}, action.options)
        self.assertEqual(1, len(actions.first_pass_actions))
        whine = actions.first_pass_actions[0]
        self.assertEqual(CommandAction, type(whine))
        self.assertEqual('whine', whine.name)
        self.assertEqual({'whine': 2}, whine.options)

    def test_first_pass_complex(self):
        # skip the show_action since it has a config option at the second pass
        # level
        actions = list(self._complex_actions()[1:]) + [self.config_action]
        parser = CommandLineParser(CommandLineConfig(tuple(actions)))
        action_set: CommandActionSet = parser.parse('env b.txt'.split())
        self.assertEqual(2, len(action_set))
        self.assertEqual(1, len(action_set.first_pass_actions))
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': None, 'numres': None}, action.options)

        action_set: CommandActionSet = parser.parse('env b.txt -c c.conf'.split())
        self.assertEqual(2, len(action_set))
        self.assertEqual(1, len(action_set.first_pass_actions))
        action: CommandAction = action_set.first_pass_actions[0]
        self.assertEqual('config', action.name)
        self.assertEqual({'config': Path('c.conf')}, action.options)
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': None, 'numres': None}, action.options)

        action_set: CommandActionSet = parser.parse('env b.txt -c c.conf -d -n 18'.split())
        self.assertEqual(2, len(action_set))
        self.assertEqual(1, len(action_set.first_pass_actions))
        action: CommandAction = action_set.first_pass_actions[0]
        self.assertEqual('config', action.name)
        self.assertEqual({'config': Path('c.conf')}, action.options)
        action: CommandAction = action_set.second_pass_action
        self.assertEqual('env', action.name)
        self.assertEqual((Path('b.txt'),), action.positional)
        self.assertEqual({'dry_run': True, 'numres': 18}, action.options)

        with self.assertRaisesRegex(CommandLineError, '^No action given$'):
            parser.parse('-c c.conf'.split())
