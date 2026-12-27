# مدقق النسخ الاحتياطي · Backup checker

You copy a folder to a drive, the copy finishes, and everything looks right. It
looks right even when it is not: a copy that dropped four hundred photos still
opens, still shows the same folders, and still says it finished. Nobody finds out
until the day they need a file that was never there.

**The idea:** a copy is proved by fingerprints, not by looking. Hash every file
once, keep the fingerprints, hash the copy, and compare the numbers. The same
idea is behind git's objects, rsync's checksums and every lockfile a package
manager writes.

Live page: https://hamza44ahmed55.github.io/20-backup-checker/

## What it does

```bash
# 1. fingerprint the folder you care about, and keep the file it writes
python3 run_backup_check.py snapshot ~/photos --out photos.manifest.json

# 2. later, fingerprint the copy and compare it with that file
python3 run_backup_check.py check /media/drive/photos --against photos.manifest.json

# 3. the same, but read every byte again instead of trusting size and time
python3 run_backup_check.py check /media/drive/photos --against photos.manifest.json --deep

# 4. what is in this folder more than once
python3 run_backup_check.py duplicates photos.manifest.json
```

The report answers the question that matters first:

```
1 unchanged · 1 added · 1 missing · 1 changed · 1 moved

The copy holds 0 of the 3 files the earlier fingerprint listed, byte for byte.

Added, and not in the earlier fingerprint:
  invoices-may.pdf

Missing, and was in the earlier fingerprint:
  trip.jpg

Changed content:
  documents/notes.txt  (5 B → 13 B)

Moved: the same bytes, at a different path:
  documents/lease.pdf → documents/lease-final.pdf
```

Exit codes, so a scheduled check can fail loudly: `0` the copy matches, `1` it
does not, `2` something could not be read.

## What it refuses to guess

- **A file that could not be read is named, not skipped.** Permission denied,
  a link that points at itself, a folder that will not open: each appears in the
  report with a plain reason, and the exit code is `2`. A backup tool that
  quietly skips what it cannot open is worse than no tool.
- **A file that changed while it was being read is flagged.** Size and
  modification time are taken before and after the read; a file that will not
  hold still is retried once, then reported as unstable rather than trusted.
- **A move is only called a move when the pairing is certain.** One file gone and
  one file arrived with the same fingerprint is a rename. Two identical files
  gone and one arrived is a removal and an addition, because calling that a move
  would be a guess.
- **The fast check says that it is fast.** Without `--deep`, a file whose size
  and modification time are unchanged keeps the earlier fingerprint and is listed
  under "not read this time". `--deep` reads every byte.
- **Symlinks are recorded, not followed**, unless you ask with
  `--follow-symlinks`, and then a loop cannot send it round for ever. A named
  pipe or a device is recorded as a special file and never opened, because
  opening one is how a backup check hangs for ever.

Two things to know when you use it:

- Use the same `--exclude` patterns on both sides. The manifest does not store
  them, so a file excluded from the snapshot and not from the check is reported
  as added.
- Timestamps are compared to the nanosecond. A copy onto a filesystem with
  coarser timestamps will list files as "only the timestamp changed" and will
  read them again in the fast mode. That costs time, not truth; `--deep` decides
  it either way.

## How the fingerprint is kept

The manifest is one JSON file: the format name, the hash, the folder it came
from, when it was written, and one entry per path with its size, modification
time and SHA-256. Entries are sorted, so two manifests of the same folder are the
same file. It is written to a temporary file and moved into place, so an
interrupted run leaves either the old manifest or the new one, never half of one.

Reading a manifest is not trusted blindly either: a wrong format, an unknown
hash, the same path twice, a path that climbs out of the folder, a digest that is
not hexadecimal, or a negative size all stop the run with a sentence rather than
a traceback.

## Why a hash cannot be turned back into the file

SHA-256 takes any number of bytes and returns 256 bits, and it does that by
mixing and compressing: every input byte changes the whole output, and nothing
about the output says which bytes went in. The only general way back is to guess
the input and hash the guess, which is why a fingerprint can be published, sent
in a message, or written in a ticket without the file leaking with it. What a
fingerprint proves is narrower than people assume: that these bytes were hashed,
and that nothing changed since, not that the file is safe, or good, or the one
somebody meant to send.

## The tests

```bash
python3 -m unittest discover -s tests -t .     # 77 tests
node tests/test_compare_js.js                  # 15 checks on the page's own logic
```

The tests build real folders in a temporary directory and cover the cases that
break backup checks: an empty file, a file that grows while it is being read, a
broken symlink, a symlink loop, a folder that refuses to be listed, a file that
refuses to be read, a rename, two identical files, and a manifest that lies about
itself.

## What this is not

It does not copy anything, and it does not look inside a backup program's own
format. It fingerprints a folder on disk, which is what a copy is once it has
been made.

MIT licensed.
