# Scheduling the watchlist sweep

`scripts/watchlist_sweep.py` re-screens every name in a watchlist against the news graph (adverse rules, superseded
facts) and the OpenSanctions lists, and reports only findings that are new since the previous run
(`artifacts/sweeps/last.json`). New HIGH/CRITICAL findings open a Decision Inbox ticket; every run appends an audit
record. Exit code: `0` nothing new, `2` new findings, `1` could not run (e.g. HydraDB down).

Nothing below is installed by Provenant. Copy the line you want.

## Linux / macOS / WSL (cron), daily at 06:00

```cron
0 6 * * * cd /path/to/provenant && PYTHONUTF8=1 .venv/bin/python scripts/watchlist_sweep.py --watchlist config/watchlist.example.txt >> artifacts/sweeps/cron.log 2>&1
```

Add it with `crontab -e`. cron mails or logs non-zero exits; exit `2` means "read the newest `artifacts/sweeps/*.md`".

## Windows (Task Scheduler), daily at 06:00

```bat
schtasks /Create /TN "Provenant watchlist sweep" /SC DAILY /ST 06:00 /TR "cmd /c cd /d D:\provenant && set PYTHONUTF8=1 && .venv\Scripts\python.exe scripts\watchlist_sweep.py --watchlist config\watchlist.example.txt >> artifacts\sweeps\task.log 2>&1"
```

Remove it with `schtasks /Delete /TN "Provenant watchlist sweep" /F`.

## Notes

- HydraDB must be up (`make up`) and the sanctions namespace loaded once (`make load-sanctions`).
- The sweep is read-only against HydraDB and makes 0 LLM calls; it needs no API key.
- Use your own list: `--watchlist path/to/names.txt`.
