# Charger Telemetry SQL

A telemetry developer generates PostgreSQL table definitions from a small synthetic proto3 charging schema. Optional voltage, repeated tags, and repeated readings produce a nullable scalar, a scalar array, and a composite array.

[Run and verify the demo](#run-and-verify-the-demo).

## Run and verify the demo

Use CPython 3.12.x and a POSIX shell with `mktemp` and `diff`. Verified on Linux with CPython 3.12.3. In a Bash shell, start in the repository root.
The zipapp is installed as an executable in a temporary directory, and the
demo calls it from that directory.

```bash
set -euo pipefail
project=$(pwd)
demo_dir=$(mktemp -d)
trap 'rm -rf -- "$demo_dir"' EXIT
tool="$demo_dir/charger-telemetry-sql"
python3.12 -B -m zipapp src -p '/usr/bin/env python3.12' -o "$tool"
cd "$demo_dir"
"$tool" "$project/examples/charge.proto" ChargeReading | diff -u "$project/examples/expected.sql" -
if "$tool" "$project/examples/nested.proto" ChargeReading > invalid.sql 2> error.txt; then exit 1; else test "$?" -eq 2; fi
test ! -s invalid.sql
grep -F 'ChargeReading.readings.samples' error.txt
cd "$project"
python3.12 -B -m unittest discover -s tests -v
```

The generated SQL matches the expected file byte for byte. The unsupported nested field receives an error naming `ChargeReading.readings.samples`.

## Why repeated messages use a composite array

Treating every repeated field as a scalar array loses the structure of each reading. The [generator](src/__main__.py) turns supported message members into PostgreSQL composite attributes and emits the table after its types. It accepts a single `syntax = "proto3";` declaration, top-level messages, line comments, scalar fields, and flat repeated messages. It supports `bool`, `int32`, `int64`, `float`, `double`, and `string`. PostgreSQL composite attributes can hold NULL. The [tests](tests/test_cli.py) check output order, deterministic SQL, and rejection before output.
