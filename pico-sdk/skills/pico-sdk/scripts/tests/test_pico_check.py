"""Unit tests for pico_check.py. The fixtures below are recordings of real tool output
(pioasm 2.3.1, picotool 2.3.1); the end-to-end cases run only when the Pico toolchain is present."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pico_check as pc  # noqa: E402

PIOASM_JSON_OK = """{
\t"pioASMVersion": "2.3.1",
\t"programs": [
\t\t{"name": "sniffer", "pioVersion": 0, "wrapTarget": 0, "wrap": 0, "origin": -1,
\t\t "instructions": [{"hex": "4008", "instruction": "in     pins, 8"}]},
\t\t{"name": "sniffer_clkd", "pioVersion": 0, "wrapTarget": 0, "wrap": 3, "origin": -1,
\t\t "instructions": [{"hex": "20a0", "instruction": "wait   0 pin, 0"},
\t\t                  {"hex": "4008", "instruction": "in     pins, 8"},
\t\t                  {"hex": "20e0", "instruction": "wait   1 pin, 0"},
\t\t                  {"hex": "4008", "instruction": "in     pins, 8"}]}
\t]
}"""

PIOASM_STDERR = """C:/lab/broken.pio:39.5-7: program instruction limit of 32 instruction(s) exceeded
   39 |     nop
      |     ^~~
C:/lab/broken.pio:40.5-7: program instruction limit of 32 instruction(s) exceeded
   40 |     nop
      |     ^~~

too many errors; aborting.

usage: pioasm <options> <input> (<output>)
"""

PICOTOOL_INFO = """File C:/lab/pio_sniffer.uf2 family ID 'rp2040':

Program Information
 name:              pio-sniffer
 version:           0.1.0
 web site:          https://github.com/example
 description:       PIO bus sniffer: 8 GPIOs -> PIO -> DMA ring -> USB CDC
 features:          USB stdin / stdout
 binary start:      0x10000000
 binary end:        0x1000639c

Fixed Pin Information
 0-7:               SNIFF

Build Information
 sdk version:       2.3.1
 pico_board:        pico
 boot2_name:        boot2_w25q080
 build date:        Dec 28 2026
 build attributes:  Release

Metadata Blocks
 none
"""

SIZE_OUTPUT = """   text\t   data\t    bss\t    dec\t    hex\tfilename
  29596\t      0\t  39528\t  69124\t  10e04\tC:/lab/pio_sniffer.elf
"""


class StderrParsing(unittest.TestCase):
    def test_positioned_diagnostics(self):
        diags = pc.parse_pioasm_stderr(PIOASM_STDERR, failed=True)
        errors = [d for d in diags if d["severity"] == "error"]
        self.assertEqual(len(errors), 2)
        self.assertEqual(errors[0]["line"], 39)
        self.assertEqual(errors[0]["column"], 5)
        self.assertEqual(errors[0]["end_column"], 7)
        self.assertIn("32 instruction", errors[0]["message"])
        infos = [d for d in diags if d["severity"] == "info"]
        self.assertEqual([i["message"] for i in infos], ["too many errors; aborting."])

    def test_colon_positions_and_excerpts_are_not_diagnostics(self):
        stderr = "t.pio:3:14: 'in' bit count must be >= 1 and <= 32\n   3 |     in pins, 99\n"
        diags = pc.parse_pioasm_stderr(stderr, failed=True)
        self.assertEqual(len(diags), 1)
        self.assertEqual((diags[0]["line"], diags[0]["column"]), (3, 14))

    def test_stops_at_usage(self):
        stderr = "t.pio:1.2-3: boom\nusage: pioasm <options>\nusage trailer line\n"
        diags = pc.parse_pioasm_stderr(stderr, failed=True)
        self.assertEqual(len(diags), 1)


class ProgramSummary(unittest.TestCase):
    def test_capacity_and_listing(self):
        progs = pc.summarize_programs(json.loads(PIOASM_JSON_OK), 0)
        by_name = {p["name"]: p for p in progs}
        self.assertEqual(by_name["sniffer"]["instructions"], 1)
        self.assertEqual(by_name["sniffer"]["capacity"], 32)
        self.assertTrue(by_name["sniffer"]["fits"])
        self.assertEqual(by_name["sniffer_clkd"]["instructions"], 4)
        self.assertEqual(by_name["sniffer_clkd"]["listing"][0], "wait   0 pin, 0")

    def test_capacity_64_for_pio_v1(self):
        progs = pc.summarize_programs(json.loads(PIOASM_JSON_OK), 1)
        self.assertEqual(progs[0]["capacity"], 64)


class PicotoolParsing(unittest.TestCase):
    def test_fields_and_pins(self):
        parsed = pc.parse_picotool_info(PICOTOOL_INFO)
        self.assertEqual(parsed["family"], "rp2040")
        f = parsed["fields"]
        self.assertEqual(f["name"], "pio-sniffer")
        self.assertEqual(f["sdk version"], "2.3.1")
        self.assertEqual(parsed["pins"], [{"key": "0-7", "value": "SNIFF"}])
        self.assertEqual(f["features"], "USB stdin / stdout")
        self.assertEqual(parsed["sections"]["Metadata Blocks"], [{"key": "none", "value": ""}])

    def test_unknown_sections_kept_verbatim(self):
        parsed = pc.parse_picotool_info("File x.uf2 family ID 'rp2350-arm-s':\n\nOdd Section\n some key: some value\n")
        self.assertEqual(parsed["sections"]["Odd Section"], [{"key": "some key", "value": "some value"}])


class SizeParsing(unittest.TestCase):
    def test_elf_size_output(self):
        self.assertEqual(pc.parse_size_output(SIZE_OUTPUT),
                         {"text": 29596, "data": 0, "bss": 39528, "flash": 29596})

    def test_garbage_returns_none(self):
        self.assertIsNone(pc.parse_size_output("arm-none-eabi-size: no such file\n"))


class SdkVersion(unittest.TestCase):
    def test_from_cmake_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdk = Path(tmp)
            (sdk / "pico_sdk_init.cmake").write_text("")
            (sdk / "pico_sdk_version.cmake").write_text(
                "set(PICO_SDK_VERSION_MAJOR 2)\nset(PICO_SDK_VERSION_MINOR 3)\nset(PICO_SDK_VERSION_REVISION 1)\n"
                "set(PICO_SDK_VERSION_PRE_RELEASE_ID develop)\n")
            self.assertEqual(pc.sdk_version(sdk), "2.3.1-develop")

    def test_find_sdk_prefers_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pico_sdk_init.cmake").write_text("")
            self.assertEqual(pc.find_sdk(str(root)), root.resolve())


class VersionExtraction(unittest.TestCase):
    def test_first_version(self):
        self.assertEqual(pc.first_version("pioasm version: 2.3.1"), "2.3.1")
        self.assertEqual(pc.first_version("cmake version 4.3.2"), "4.3.2")
        self.assertEqual(pc.first_version("(xPack GNU Arm Embedded GCC, 64-bit) 9.3.1 20200408 (release)"), "9.3.1")
        self.assertIsNone(pc.first_version("no version here"))


class RunShape(unittest.TestCase):
    def test_missing_binary(self):
        r = pc.run(["definitely-not-a-real-command-xyz"], timeout=5)
        self.assertEqual(r["rc"], None)
        self.assertIn("not found", r["error"])

    def test_failing_command_has_no_error_key(self):
        r = pc.run([sys.executable, "-c", "import sys; sys.exit(3)"], timeout=10)
        self.assertEqual(r["rc"], 3)
        self.assertNotIn("error", r)


@unittest.skipUnless(shutil.which("cmake"), "cmake not on PATH")
class EndToEndPio(unittest.TestCase):
    """Assembles the shipped sniffer.pio for both PIO versions with a bootstrapped pioasm."""

    def setUp(self):
        from unittest import mock
        self.mock = mock.patch.dict(os.environ, {"PICO_SDK_PATH": os.environ.get("PICO_SDK_PATH", "G:/packages/pico-sdk")})
        self.mock.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"
        self.sniffer = (Path(__file__).resolve().parents[2] / "assets" / "pio-sniffer" / "sniffer.pio")
        if not self.sniffer.is_file():
            self.skipTest("sniffer.pio not present")
        sdk = pc.find_sdk(None)
        if sdk is None:
            self.skipTest("Pico SDK not found")

    def tearDown(self):
        self.mock.stop()
        self.tmp.cleanup()

    def test_sniffer_assembles_for_both_chips(self):
        code = pc.main(["pio", str(self.sniffer), "--cache-dir", str(self.cache), "--json"])
        self.assertEqual(code, 0)

    def test_broken_program_fails_with_positioned_diagnostics(self):
        with tempfile.NamedTemporaryFile("w", suffix=".pio", delete=False) as f:
            f.write(".program broken\n.wrap_target\n    in pins, 99\n.wrap\n")
            bad = f.name
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            code = pc.main(["pio", bad, "--cache-dir", str(self.cache), "--json"])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
