# Persistence

This package provides two main APIs:
* A method level [persistence framework].
* A `dict` like data structure that CRUDs data called [stashes].


## Class Method Level

A {py:class}`PersistedWork <zensols.persist.annotation.PersistedWork>` defines a cached location any data returned by a method of a
class.  It always caches data at the instance level.  However, it can also
cache at the global level (across all instances of the class) and also pickle
as binary data files on to the file system.

An instance of a {py:class}`PersistedWork <zensols.persist.annotation.PersistedWork>` for every {py:func}`@persisted <zensols.persist.annotation.persisted>` annotation given on a
method.  When the class is created, the annotation creates a new
{py:class}`PersistedWork <zensols.persist.annotation.PersistedWork>` for the method if it doesn't already exist (i.e. defined in the
class's initializer).  The first time the method is called, the method is run
to get the return value, which is then cached via the {py:class}`PersistedWork <zensols.persist.annotation.PersistedWork>` at
whatever level(s) configured, which without a definition is only class level.

Since the all subsequent calls to the method use the cached value, the method
should take no arguments.  The annotation should be used *right* before the
method definition, so it should be added after any `@property` annotation.

A class can optionally extend {py:class}`PersistableContainer <zensols.persist.annotation.PersistableContainer>` to automate the process of
(de)serializing all {py:class}`PersistedWork <zensols.persist.annotation.PersistedWork>` instances safely.  This class also safely
deallocates all persisted work data that extend {py:class}`Deallocatable <zensols.persist.dealloc.Deallocatable>`.

Example:

```python
from pathlib import Path
from zensols.persist import PersistableContainer, PersistedWork, persisted

class SomeClass(PersistableContainer):
    def __init__(self, n):
        self.n = n
        self._counter = PersistedWork(Path('counter.dat'), self, mkdir=True)

    @property
    @persisted('_counter')
    def count(self):
        print('returning count value')
        return self.n * 2

    @property
    @persisted('_notsaved')
    def notsaved(self):
        print('returning unsaved value')
        return self.n * 3

inst = SomeClass(5)
print(Path('.').iterdir())
```
output:
```console
(PosixPath('example.py'),)
```

Get the count property:
```python
print(inst.count)
```
output:
```console
returning count value
10
```

Show the cached pickle files created with the `@persist` properties:
```python
print(Path('.').iterdir())
```
output:
```console
(PosixPath('example.py'), PosixPath('counter.dat'),)
```

Invoke a property that is persisted in the class instance memory:
```python
print(inst.notsaved)
```
output:
```console
returning unsaved value
15
```

See the test case [test_persist.py] for more examples.


## Stashes

Stashes are dictionary like classes that create, read, update and delete (CRUD)
data.  All stashes inherit from the {py:class}`Stash <zensols.persist.domain.Stash>` abstract base class and implement
four basic operations:
* **load**: creates or retries data by a key,
* **dump**: stores data by key and Python object instance or primitive,
* **delete**: create the data object by key,
* **keys**: returns all keys defined in the stash.

Every data item uses a string key, and therefore, is an associative data
structure.  However, there are iteration methods to get all values, keys (just
like `dict`) and key/value pair if used as an iterator or as items.  All
stashes are index accessible with `[]`, can be used with `len` and can
determine containment with the `in` keyword like `dict` instances.

Note that there are subtle differences a {py:class}`Stash <zensols.persist.domain.Stash>` and a `dict` when generating
or accessing data.  For example, when indexing obtaining the value is sometimes
*forced* by using some mechanism to create the item.  When using `get` it
relaxes this creation mechanism for some implementations.

Stashes are meant be implemented to do a particular task well, and then to be
*stacked* to create more complex useful data structures.  For example, you
might create a factory stash that generates data with a {py:class}`DirectoryStash <zensols.persist.stash.DirectoryStash>`.

All stashes are document in the API reference, but a short list with
descriptions are given below (see the [persist submodule] API docs):
* Framework Stashes:
  * {py:class}`Stash <zensols.persist.domain.Stash>`: The abstract base class for all stash implementations.
  * {py:class}`ReadOnlyStash <zensols.persist.domain.ReadOnlyStash>`: An abstract base class for subclasses that do not support
    write methods.
  * {py:class}`CloseableStash <zensols.persist.domain.CloseableStash>`: Any stash that has a resource that needs to be closed.
  * {py:class}`DelegateStash <zensols.persist.domain.DelegateStash>`: Delegate pattern.  It can also be used as a no-op if no
	delegate is given.
  * {py:class}`KeyLimitStash <zensols.persist.domain.KeyLimitStash>`: A stash that limits the number of generated keys useful
	for debugging.
  * {py:class}`PreemptiveStash <zensols.persist.domain.PreemptiveStash>`: Provide support for preemptively creating data in a
	stash.
  * {py:class}`PrimeableStash <zensols.persist.domain.PrimeableStash>`: Any subclass that has the ability to do processing before
	any CRUD method is invoked.
  * {py:class}`FactoryStash <zensols.persist.domain.FactoryStash>`: A stash that defers to creation of new items to another
    `factory` stash.
* Implementation Stashes:
  * {py:class}`OneShotFactoryStash <zensols.persist.stash.OneShotFactoryStash>`: A stash that is populated by a callable or an
	iterable 'worker'.
  * {py:class}`SortedStash <zensols.persist.stash.SortedStash>`: Specify an sorting to how keys in a stash are returned.
  * {py:class}`DictionaryStash <zensols.persist.stash.DictionaryStash>`: Use a dictionary as a backing store to the stash.
  * {py:class}`CacheStash <zensols.persist.stash.CacheStash>`: Provide a dictionary based caching based stash.
  * {py:class}`DirectoryStash <zensols.persist.stash.DirectoryStash>`: Creates a pickled data file with a file name in a
	directory with a given pattern across all instances.
  * {py:class}`IncrementKeyDirectoryStash <zensols.persist.stash.IncrementKeyDirectoryStash>`: A stash that increments integer value keys in
	a stash and dumps/loads using the last key available in the stash.
  * {py:class}`UnionStash <zensols.persist.stash.UnionStash>`: A stash joins the data of many other stashes.
  * {py:class}`ShelveStash <zensols.persist.shelve.ShelveStash>`: Stash that uses Python's shelve library to store key/value
    pairs in DBM databases.
  * {py:class}`MultiProcessStash <zensols.multi.stash.MultiProcessStash>`: A stash that forks processes to process data in a
	distributed fashion.


## Complete Examples

See the [examples] directory the complete code used to create the examples in
this documentation.


<!-- links -->

[examples]: https://github.com/plandes/util/tree/master/example
[test_persist.py]: https://github.com/plandes/util/tree/master/test/python/test_persist.py
[persistence framework]: project:persist.md#class-method-level
[stashes]: project:persist.md#stashes
[persist submodule]: project:../api/zensols.persist.rst
