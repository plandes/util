from __future__ import annotations
from dataclasses import dataclass, field
import unittest
from pathlib import Path
from zensols.config import (
    ConfigFactory, Configurable, Dictable, YamlConfig, DictionaryConfig
)
from zensols.config.nestedfac import NestedImportConfigFactory


@dataclass
class Job(Dictable):
    config_factory: ConfigFactory = field()
    name: str = field()
    address: str = field()


@dataclass
class Person(Dictable):
    config_factory: ConfigFactory = field()
    config: Configurable = field()
    name: str = field()
    age: int = field()
    children: tuple[Person, ...] = field()
    record: Path = field(default=None)
    job: Job = field(default=None)


class TestNestedFactory(unittest.TestCase):
    def _create_factory(self) -> ConfigFactory:
        config = YamlConfig(Path('test-resources/nestedfac.yml'))
        dict_config = config.asflatdict()
        dconfig = DictionaryConfig(dict_config)
        return NestedImportConfigFactory(dconfig)

    def _get_person(self, fac: ConfigFactory, name: str) -> Person:
        per: Person = fac(name)
        self.assertEqual(Person, type(per))
        self.assertEqual(name, per.name)
        self.assertEqual(int, type(per.age))
        self.assertTrue(per.age > 0)
        return per

    def test_no_children(self):
        fac = self._create_factory()
        per: Person = self._get_person(fac, 'judy')
        self.assertEqual(Person, type(per))
        self.assertEqual(0, len(per.children))

    def test_children(self):
        fac = self._create_factory()
        per: Person = self._get_person(fac, 'brad')
        self.assertEqual(2, len(per.children))
        self.assertEqual(Person, type(per.children[0]))
        self.assertEqual('frank', per.children[0].name)
        self.assertEqual(None, per.children[1].name)

    def test_super_class_behavior(self):
        fac = self._create_factory()
        per: Person = self._get_person(fac, 'bob')
        self.assertTrue(isinstance(per.record, Path))
        self.assertEqual('afile.txt', per.record.name)

        self.assertTrue(per.config_factory is not None)
        self.assertTrue(per.config is not None)
        self.assertTrue(per.children[0].config_factory is not None)
        self.assertEqual(id(per.config_factory), id(per.children[0].config_factory))
        self.assertTrue(per.children[0].config is not None)

        job = per.job
        self.assertTrue(job is not None)
        self.assertEqual('123 clown st', job.address)
        self.assertEqual('todco', job.name)
        cf = job.config_factory
        self.assertTrue(cf is not None)

        child: Person = per.children[0]
        self.assertEqual(Person, type(child))
        self.assertEqual(Job, type(child.job))

    def test_multi_create(self):
        fac = self._create_factory()
        name = 'judy'
        per: Person = fac(name)
        per2: Person = fac(name)
        self.assertTrue(per2 is not None)
        self.assertEqual(id(per), id(per2))
