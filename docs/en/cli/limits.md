# agf limits

[Back to the 8 commands](../cli.md) · Chinese original: [limits.md](../../cli/limits.md)

What this computer can take; run heavy work; follow a README in a clean container.

<!-- agf commands: start (written by `python -m agf.commands`; do not edit) -->

## Commands and options

### `agf limits`

Memory, disk and power left now

`agf limits`

### `agf limits run`

Start only when there is room, and stop it before the computer runs out

`agf limits run --need SIZE -- COMMAND`

| Option | What it does |
|---|---|
| `--need SIZE` | Memory the command is expected to use, such as 1500m or 4g |
| `--keep SIZE` | Memory that must stay free (default: 15 percent of the total, at most 4g) |
| `--log FILE` | Append the command's output to this file instead of showing it |
| `--timeout SECONDS` | End the command after this time |
| `--battery PERCENT` | Without a charger, start only when the battery holds this much (default: 25); it always stops at 10 |
| `-- COMMAND` | The command, after -- |

### `agf limits give-back`

WSL: return memory used as file cache to Windows

`agf limits give-back`

### `agf limits fresh`

Follow a README or a CI workflow in a clean container

`agf limits fresh`

| Option | What it does |
|---|---|
| `--root ROOT` | The Git project (default: this folder) |
| `--readme README` | The file with the steps, relative to --root |
| `--workflow FILE` | Run the steps of this GitHub workflow instead, before you push; what a plain container cannot do is refused or listed |
| `--job JOB` | With --workflow: which job, when it has several |
| `--section SECTION` | Only the section whose heading holds these words (default: the whole file) |
| `--until UNTIL` | Stop before the first line that holds these words, for example the part that needs special hardware |
| `--image IMAGE` | A Debian or Ubuntu image |
| `--packages PACKAGES` | Packages that the text tells the reader to install in words, not in a block |
| `--setup SETUP` | A command to run first, for a step described in another file (repeatable) |
| `--list` | Show the commands that would run, and run nothing |
| `--pull` | Download the image when it is not on this computer |
| `--cpus CPUS` | Processors for the container |
| `--memory MEMORY` | Memory for the container |
| `--timeout TIMEOUT` | Seconds for all blocks together |

<!-- agf commands: end -->

## Details and known pitfalls

### Follow a README from zero

```console
python scripts/agf.py limits fresh --root ../my-project --section "Run it" --list
python scripts/agf.py limits fresh --root ../my-project --section "Run it" --pull
```

Your own computer has everything installed, so you cannot see where a newcomer stops. This command takes the `bash`, `sh`, `shell` and `console` blocks of one section of the README, runs them in order in a new Ubuntu container, stops after the first block that failed, and names the line and the command. `--list` only shows what would run.

- The whole section uses one shell, like a reader who stays in one terminal window: `cd` and variables carry over to the next block.
- The `git clone` line copies the last commit on your computer instead. Uncommitted changes do not count; a reader does not get them either. Without a `git clone`, the project is copied first and the shell starts inside it.
- `--until TEXT` stops before that line, to leave out a part that needs special hardware.
- Packages that the text names in words go into `--packages "cmake ninja-build"`, steps from another file into `--setup COMMAND` (repeatable). Both are listed under `done_before`, so that you check that the text really says them.
- The container sees no files of this computer and is removed at the end. It has network access, because packages must be installed. The reader inside can use `sudo` without a password. It needs Docker and an image with `apt-get`.

A line counts as failed when it reports failure itself. What fails inside a function or script that then reports success is not seen, and a block that handles errors itself (`trap ... ERR`) is refused, because it cannot be judged.

`PASS` means only that these commands did not fail in that image. Whether the text is easy to understand, or works on another system, it cannot know.

### What this computer can take

```console
python scripts/agf.py limits
python scripts/agf.py limits run --need 4g -- cmake --build build -j2
python scripts/agf.py limits give-back
```

`agf limits` only reads, takes about 4 seconds, and lists:

| Item | Where it comes from |
|---|---|
| Memory and swap | `/proc/meminfo` on Linux; inside a container the container's own limit; the system on Windows |
| On WSL, what Windows itself has left | `powershell.exe`. Linux takes its memory from Windows, so both sides need enough |
| Folders kept in memory | `tmpfs` in the mount table, usually `/tmp`: a large file there takes memory |
| Plugged in or not, battery left | `/sys/class/power_supply` on Linux and WSL; the system on Windows; `pmset` on macOS |
| Processors, graphics card, disks | The system and `nvidia-smi` |
| Containers without a limit, very large programs, forgotten browsers | `docker inspect` and `/proc`; names only, no arguments |
| When memory last ran out | The kernel log of this start and the one before |

`advice` holds the numbers worked out for you: how much to leave to the system (15%, at most 4 GB), how much one job may use, how many compiler processes to start (1.5 GB counted for each), and the arguments for a container.

`agf limits run` runs one heavy command:

- It does not start when `--need` does not fit, and lists the large programs that already held memory (names only); the same when it stops something halfway, because the reason is often there. Only one at a time. On WSL, when only Windows is short, it first waits up to 30 seconds: Windows needs a moment to take back what the last job used.
- It looks four times a second. When less memory is left than should be kept, or the whole system spends a quarter of its time waiting for memory, it ends the command and every program it started and reports `STOPPED`.
- Programs that are still there after the command ends are ended too, and listed.
- `docker run` without `--memory` is refused: a container is not a child of this command and only its own limit holds it. `docker build` stops along with the command. A `docker run` inside a script needs `--memory` and `--init` too (without `--init` a container often ignores the request to stop); containers that still run after a stop are listed.
- On WSL it also looks at Windows every 20 seconds: below 2 GB it gives the Linux file cache back first; twice in a row below 600 MB, it ends the command.
- For a shell script with several steps and no `set -e`, exit code 0 only says that the last step worked; the result points this out.
- Without mains power and below 25% battery it does not start (`--battery 15` loosens this for very short work); at 10% it stops. On one laptop on 2026-12-24, a model used 4% in about two minutes.
- `--log FILE` writes the output to a file; `--timeout SECONDS` limits the time. No root needed. macOS does not tell how much memory is available, so there it says so and does not start.

`agf limits give-back` only helps on WSL: Linux keeps the files it has read in memory, all of it counts against Windows, and WSL returns it only when idle. The command borrows memory for a moment to push the cache out and lets go, and Windows gets it back. The cache is a copy of files, so nothing is lost. On a 15.5 GB computer on 2026-12-24 Windows went from 1.5 GB to 4.6 GB available in about 20 seconds.

It watches only the work it started. To protect the whole computer, install [earlyoom](https://github.com/rfjakob/earlyoom) (MIT, in Ubuntu's packages): it ends the largest program when memory is nearly gone.
