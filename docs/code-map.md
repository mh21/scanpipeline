# Code map

The reviewer's and agent's path through the package. This is **not the
way in**: a first encounter should take the [code tour](development.md);
this map is for reviewing a change, auditing a diff, or dispatching fresh
eyes at a specific module. For reading order, tour first, stage pages
second, this map last.

The scaffold holds two cross-cutting modules and three stage packages:

1. `scanpipeline/cli.py` — the four subcommands, the global flags, the
   exit-code mapping (`ValueError` → 2, `OSError` → 1). All subcommands
   are stubs that exit with code 2.
2. `scanpipeline/config.py` — XDG defaults, TOML loading, absolute-path
   validation, the POP3 settings (config file only), the language set,
   and the thresholds.
3. `scanpipeline/fetch/`, `scanpipeline/process/`, `scanpipeline/file/` —
   the stage packages, one per pipeline stage; their modules land with
   the stage implementations (plan phases P1 and P2).

The per-module map with the hard-bug history grows as the implementation
does.
