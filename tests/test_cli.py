"""Verify installed telemetry SQL generation with independent schemas."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipapp

ROOT = Path(__file__).resolve().parents[1]


class GeneratorTest(unittest.TestCase):
    """Compare generated statements and diagnostics from the real command."""

    def generate(self, source, message="Telemetry"):
        """Install the generator and run it outside the checkout."""
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            app, contract = home / "charge-sql", home / "telemetry.proto"
            zipapp.create_archive(ROOT / "src", app, interpreter=sys.executable)
            contract.write_text(source)
            return subprocess.run([app, contract, message], cwd=home, capture_output=True,
                                  text=True, timeout=5)

    def test_orders_fields_and_defines_shared_type_once(self):
        """Generate deterministic SQL with nullable, scalar-array, and composite-array types."""
        header = 'syntax = "proto3"; message Point { int32 x = 1; }'
        fields = ["optional bool idle = 1;", "repeated double samples = 2;",
                  "repeated Point first = 3;", "repeated Point last = 4;"]
        first = self.generate(header + "message Telemetry {" + " ".join(fields) + "}")
        second = self.generate(header + "message Telemetry {" + " ".join(reversed(fields)) + "}")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(first.stdout.count('CREATE TYPE "Point_row"'), 1)
        for column in ('"idle" boolean NULL', '"samples" double precision[] NOT NULL',
                       '"first" "Point_row"[] NOT NULL', '"last" "Point_row"[] NOT NULL'):
            self.assertIn(column, first.stdout)

    def test_rejects_nested_field_without_emitting_partial_ddl(self):
        """Identify the full field path if a composite contains another array."""
        result = self.generate('syntax = "proto3"; message Nested { repeated string value = 1; }'
                               "message Telemetry { repeated Nested position = 1; }")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("Telemetry.position.value", result.stderr)
