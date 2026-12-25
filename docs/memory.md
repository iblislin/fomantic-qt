# Memory checks

fomantic-qt has no native code. Its memory faults are in the lifetime of Qt objects: an object that nothing deletes,
or a deleted object that Qt uses. This page describes the tools that find them (issue #69).

## The test

`tests/test_memory.py` makes each of 48 components, shows it, starts its animations and destroys it. It does this
12 times for each component, in three ways:

| Way | What destroys the component |
|---|---|
| `delete` | `deleteLater()` on the window, its parent |
| `drop` | The program drops the last reference to the window. |
| `collect` | The garbage collector deletes the window during a frame of another animation. |

After each round the test counts all living QObjects and all container objects of Python. The two numbers must
not increase. A widget that leaks on purpose is the control, and the test must find it.

Two things increase up to a limit, and the clock controls how fast: the caches of images, and the threads that Qt
uses to paint. They are not a leak. The test empties the caches and ends the threads before it counts. Two more
actions of the test make new images and new threads in each round, and the counts must stay the same.
If you add a cache with a limit, add it to `empty_caches` in `tools/soak/measure.py`. A `Memo` and an `lru_cache`
are already there.

The test needs Linux and a C compiler. Without a compiler it fails and gives the reason. It takes less than one minute.

## The tool

`tools/soak` repeats one action many times and measures the growth. Use it to find the cause of a leak.

1. List the actions: `python tools/soak --list`
2. Run one action: `python tools/soak --action 'button: delete'`
3. Find the line that allocates the memory: `python tools/soak --action 'button: delete' --where`
4. Run many actions and make a table: `python tools/soak --all --match ': use' --out DIR`

`tools/soak/measure.py` explains each number. `measure.py` and `live_qobjects.c` are copies of the files with the same names in
[whisper-nib](https://github.com/iblislin/whisper-nib) (`tools/soak`). Make each change in both places.

## Results (2026-12-23, PySide 6.12.1, Linux)

- No component leaves a QObject or a Python object, in any of the three ways.
- 15 components stay in use and change their state again and again. None of them leaks an object.
- **PySide keeps one block of about 52 bytes for each connection of a signal to a slot of Qt.** An example is
  `destroyed.connect(other.deleteLater)`. fomantic-qt makes one such connection for each widget that has an
  animation. A list of 1000 buttons that a program makes again 100 times keeps about 5 MB.

## Valgrind

Valgrind finds the use of deleted memory in Qt, also when the process does not crash. It is slow, so use it
for a small script only:

```
PYTHONMALLOC=malloc valgrind --undef-value-errors=no --num-callers=20 python script.py
```

The control is the fault of #60: a window is deleted during a frame of its own animation. With 0.16.0
Valgrind reports 6 errors, although the process ends normally. With 0.17.0 it reports none.

## heaptrack

heaptrack shows which function allocated native memory that is still in use. Run an action two times, with a
different number of repeats, and compare the two files:

```
heaptrack -o few python tools/soak --action 'button: delete' --rounds 3 --repeats 10
heaptrack -o many python tools/soak --action 'button: delete' --rounds 3 --repeats 50
heaptrack_print many.gz -d few.gz -l 1
```

## Windows

The tool counts GDI objects, USER objects and handles on Windows. This is not tested yet.
