"""The soil sensor: decoding the Flower Care's bytes, saving them, and the plant feeling them."""
import json
import struct
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sensors"))

import flowercare  # noqa: E402  (bleak is only imported when actually talking to a sensor)
from plantagent import senses  # noqa: E402
from tests.test_web import build  # noqa: E402

from plantagent.agent import PlantAgent  # noqa: E402
from plantagent.brains import BrainRouter, MockBrain, Usage  # noqa: E402
from plantagent.memory import Memory  # noqa: E402


def raw_reading(temp_c=21.4, lux=2400, moisture=38, conductivity=520):
    raw = bytearray(16)
    struct.pack_into("<h", raw, 0, int(round(temp_c * 10)))
    struct.pack_into("<I", raw, 3, lux)
    raw[7] = moisture
    struct.pack_into("<H", raw, 8, conductivity)
    return bytes(raw)


def write_reading(data_dir, ts, moisture=38, battery=90, **extra):
    record = {"t": "2026-11-04 10:00", "ts": ts, "source": "Flower Care", "temperature_c": 19.5,
              "light_lux": 2400, "moisture": moisture, "conductivity": 520, "battery": battery, **extra}
    (Path(data_dir) / "sensors.json").write_text(json.dumps(record), encoding="utf-8")


class FlowerCareTests(unittest.TestCase):
    def test_parse_data(self):
        r = flowercare.parse_data(raw_reading())
        self.assertEqual(r, {"temperature_c": 21.4, "light_lux": 2400, "moisture": 38, "conductivity": 520})

    def test_negative_temperature(self):
        self.assertEqual(flowercare.parse_data(raw_reading(temp_c=-3.5))["temperature_c"], -3.5)

    def test_placeholder_and_short_replies_are_rejected(self):
        with self.assertRaises(ValueError):
            flowercare.parse_data(b"\xaa\xbb\xcc\xdd" + bytes(12))
        with self.assertRaises(ValueError):
            flowercare.parse_data(b"\x01\x02")

    def test_nonsense_values_are_rejected(self):
        with self.assertRaises(ValueError):
            flowercare.parse_data(raw_reading(moisture=200))
        with self.assertRaises(ValueError):
            flowercare.parse_data(raw_reading(temp_c=90))

    def test_parse_firmware(self):
        self.assertEqual(flowercare.parse_firmware(b"\x63\x27" + b"3.2.2\x00\x00"), (99, "3.2.2"))
        self.assertEqual(flowercare.parse_firmware(b""), (None, ""))

    def test_save_is_whole_and_timestamped(self):
        tmp = Path(tempfile.mkdtemp())
        path = flowercare.save({"moisture": 40, "light_lux": 10}, tmp / "data")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["moisture"], 40)
        self.assertAlmostEqual(data["ts"], time.time(), delta=5)
        self.assertFalse(list((tmp / "data").glob("*.tmp")))

    def test_pretend_reading_is_valid(self):
        r = flowercare.pretend()
        self.assertTrue(0 <= r["moisture"] <= 100)


class SensesTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.now = time.time()

    def test_words(self):
        self.assertEqual([senses.soil_word(m) for m in (70, 60, 40, 25, 20, 15, 5)],
                         ["just watered", "just watered", "comfortable", "comfortable", "drying", "drying", "dry"])
        self.assertEqual(senses.light_word(50), "dark")
        self.assertEqual(senses.light_word(5000), "bright, indirect")
        self.assertEqual(senses.temperature_word(19), "comfortable")
        self.assertEqual([senses.salts_word(n) for n in (100, 800, 3000)], ["low", "moderate", "high"])

    def test_thresholds_come_from_env(self):
        with mock.patch.dict("os.environ", {"SOIL_DRYING": "45", "SOIL_DRY": "nonsense"}):
            self.assertEqual(senses.soil_word(40), "drying")
            self.assertEqual(senses.soil_word(14), "dry")  # a bad setting falls back to the default

    def test_no_sensor(self):
        text = senses.describe_senses(self.dir)
        self.assertIn("no soil sensor", text)
        self.assertIn("It is", text)
        self.assertIn("no soil sensor", senses.describe_senses(None))

    def test_fresh_reading(self):
        write_reading(self.dir, self.now - 300, moisture=38)
        text = senses.describe_senses(self.dir, self.now)
        self.assertIn("soil comfortable (38% moisture)", text)
        self.assertIn("2,400 lux", text)
        self.assertNotIn("battery", text)

    def test_low_battery_mentioned(self):
        write_reading(self.dir, self.now, battery=6)
        self.assertIn("battery is low (6%)", senses.describe_senses(self.dir, self.now))

    def test_stale_reading(self):
        write_reading(self.dir, self.now - 5 * 3600, moisture=38)
        text = senses.describe_senses(self.dir, self.now)
        self.assertRegex(text, r"Your soil sensor last reported at \d\d:\d\d (today|yesterday) \(soil comfortable, 38%")
        self.assertIn("can't feel your soil right now", text)
        self.assertFalse(senses.soil_summary(self.dir, self.now)["fresh"])

    def test_quiet_after_three_missed_readings(self):
        write_reading(self.dir, self.now - 150 * 60)
        self.assertTrue(senses.soil_summary(self.dir, self.now)["fresh"])  # hourly: 2.5 hours is still fine
        with mock.patch.dict("os.environ", {"SENSOR_EVERY_MINUTES": "240"}):
            write_reading(self.dir, self.now - 10 * 3600)
            self.assertTrue(senses.soil_summary(self.dir, self.now)["fresh"])
            write_reading(self.dir, self.now - 13 * 3600)
            self.assertFalse(senses.soil_summary(self.dir, self.now)["fresh"])
        with mock.patch.dict("os.environ", {"SENSOR_MAX_AGE_MINUTES": "30"}):
            write_reading(self.dir, self.now - 45 * 60)
            self.assertFalse(senses.soil_summary(self.dir, self.now)["fresh"])

    def test_broken_file_is_ignored(self):
        (self.dir / "sensors.json").write_text("{half a fil", encoding="utf-8")
        self.assertIsNone(senses.read_sensors(self.dir))
        self.assertIn("no soil sensor", senses.describe_senses(self.dir))
        (self.dir / "sensors.json").write_text('{"ts": "x", "moisture": 3}', encoding="utf-8")
        self.assertIsNone(senses.read_sensors(self.dir))


class NoticeTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.logged = []
        # Midday, so a few minutes later is never the next day ("once a day" tests failed near midnight).
        noon = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        if noon > datetime.now():
            noon -= timedelta(days=1)
        self.t = noon.timestamp()

    def log(self, kind, text):
        self.logged.append((kind, text))

    def notice(self, ts=None):
        return senses.notice(self.dir, self.log, ts or self.t)

    def test_nothing_without_a_sensor(self):
        self.assertEqual(self.notice(), [])
        self.assertFalse((self.dir / "senses_state.json").exists())

    def test_first_reading_then_changes(self):
        write_reading(self.dir, self.t, moisture=30)
        self.assertEqual(self.notice(), ["Started feeling the soil: comfortable, 30%."])
        self.assertEqual(self.notice(), [])  # same reading: nothing new
        write_reading(self.dir, self.t + 900, moisture=29)
        self.assertEqual(self.notice(self.t + 900), [])  # same word: not worth a line
        write_reading(self.dir, self.t + 1800, moisture=22)
        self.assertEqual(self.notice(self.t + 1800), ["Soil is now drying (22%)."])
        write_reading(self.dir, self.t + 2700, moisture=55)
        self.assertEqual(self.notice(self.t + 2700), ["Soil got wetter, maybe watered (22% to 55%)."])
        self.assertTrue(all(kind == "senses" for kind, _ in self.logged))

    def test_goes_quiet_once_and_comes_back(self):
        write_reading(self.dir, self.t, moisture=30)
        self.notice()
        later = self.t + 4 * 3600
        said = self.notice(later)
        self.assertEqual(len(said), 1)
        self.assertIn("Stopped feeling the soil", said[0])
        self.assertEqual(self.notice(later + 60), [])  # said once, not every tick
        write_reading(self.dir, later + 120, moisture=31)
        self.assertEqual(self.notice(later + 120), ["Can feel the soil again: comfortable, 31%."])

    def test_low_battery_once_a_day(self):
        write_reading(self.dir, self.t, moisture=30, battery=5)
        self.assertEqual(len(self.notice()), 2)
        write_reading(self.dir, self.t + 900, moisture=30, battery=5)
        self.assertEqual(self.notice(self.t + 900), [])

    def test_stale_first_reading_says_nothing(self):
        write_reading(self.dir, self.t - 10 * 3600)
        self.assertEqual(self.notice(), [])


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.t = time.time()

    def test_two_points_make_her_own_words(self):
        self.assertIn("Next, record the wet point", senses.save_calibration(self.dir, "dry", 18, "2026-11-05 09:00"))
        self.assertFalse(senses.is_calibrated(senses.load_calibration(self.dir)))
        msg = senses.save_calibration(self.dir, "wet", 48, "2026-11-05 10:00")
        self.assertIn("Calibrated: dry is 18%", msg)
        cal = senses.load_calibration(self.dir)
        # span 30: just watered from 43.5, comfortable from 28.5, drying above 18, dry at 18 or below
        self.assertEqual([senses.soil_word(m, cal) for m in (50, 44, 40, 29, 25, 19, 18, 10)],
                         ["just watered", "just watered", "comfortable", "comfortable", "drying", "drying",
                          "dry", "dry"])
        self.assertEqual(senses.soil_word(25), "comfortable")  # typical settings would have said comfortable

    def test_wet_must_be_wetter_than_dry(self):
        senses.save_calibration(self.dir, "dry", 30)
        with self.assertRaises(ValueError):
            senses.save_calibration(self.dir, "wet", 35)
        self.assertNotIn("wet", senses.load_calibration(self.dir))
        with self.assertRaises(ValueError):
            senses.save_calibration(self.dir, "soggy", 35)

    def test_broken_or_silly_file_is_ignored(self):
        (self.dir / "sensor_calibration.json").write_text("not json", encoding="utf-8")
        self.assertEqual(senses.load_calibration(self.dir), {})
        (self.dir / "sensor_calibration.json").write_text('{"dry": 400, "wet": "x"}', encoding="utf-8")
        self.assertEqual(senses.load_calibration(self.dir), {})
        (self.dir / "sensor_calibration.json").write_text('{"dry": 40, "wet": 30}', encoding="utf-8")
        self.assertFalse(senses.is_calibrated(senses.load_calibration(self.dir)))
        self.assertEqual(senses.soil_word(25, senses.load_calibration(self.dir)), "comfortable")

    def test_the_plant_is_told_honestly(self):
        write_reading(self.dir, self.t, moisture=25)
        self.assertIn("haven't been calibrated", senses.describe_senses(self.dir, self.t))
        senses.save_calibration(self.dir, "dry", 18, "2026-11-05 09:00")
        self.assertIn("half done (dry reads 18%)", senses.describe_senses(self.dir, self.t))
        senses.save_calibration(self.dir, "wet", 48, "2026-11-05 10:00")
        text = senses.describe_senses(self.dir, self.t)
        self.assertIn("soil drying (25% moisture)", text)
        self.assertIn("calibrated in your own pot: 18% was dry enough to water on 5 Nov", text)
        self.assertEqual(senses.soil_summary(self.dir, self.t)["word"], "drying")
        senses.reset_calibration(self.dir)
        senses.reset_calibration(self.dir)  # twice is fine
        self.assertIn("haven't been calibrated", senses.describe_senses(self.dir, self.t))

    def test_activity_says_calibrated_once_without_a_false_change(self):
        logged = []
        log = lambda kind, text: logged.append(text)
        write_reading(self.dir, self.t, moisture=25)
        senses.notice(self.dir, log, self.t)
        senses.save_calibration(self.dir, "dry", 18)
        senses.save_calibration(self.dir, "wet", 48)
        said = senses.notice(self.dir, log, self.t + 30)
        self.assertEqual(said, ["Soil sensor calibrated in their pot: dry is 18%, just watered is 48%."])
        self.assertEqual(senses.notice(self.dir, log, self.t + 60), [])
        write_reading(self.dir, self.t + 900, moisture=17)
        self.assertEqual(senses.notice(self.dir, log, self.t + 900), ["Soil is now dry (17%)."])

    def test_calibrate_command_with_pretend(self):
        data = self.dir / "data"
        with mock.patch.dict("os.environ", {"DATA_DIR": str(data)}), \
                mock.patch.object(flowercare, "pretend", return_value={**flowercare.pretend(), "moisture": 16}), \
                mock.patch.object(sys, "argv", ["flowercare.py", "--calibrate", "dry", "--pretend"]), \
                mock.patch("builtins.print"):
            self.assertEqual(flowercare.main(), 0)
        self.assertEqual(senses.load_calibration(data)["dry"], 16)
        self.assertEqual(senses.read_sensors(data)["moisture"], 16)
        with mock.patch.dict("os.environ", {"DATA_DIR": str(data)}), \
                mock.patch.object(flowercare, "pretend", return_value={**flowercare.pretend(), "moisture": 20}), \
                mock.patch.object(sys, "argv", ["flowercare.py", "--calibrate", "wet", "--pretend"]), \
                mock.patch("builtins.print"):
            self.assertEqual(flowercare.main(), 1)  # not wet enough: refused
        with mock.patch.dict("os.environ", {"DATA_DIR": str(data)}), \
                mock.patch.object(sys, "argv", ["flowercare.py", "--calibrate", "reset"]), \
                mock.patch("builtins.print"):
            self.assertEqual(flowercare.main(), 0)
        self.assertEqual(senses.load_calibration(data), {})


class PlantFeelsItTests(unittest.TestCase):
    def test_reading_goes_in_newest_message_only(self):
        tmp = Path(tempfile.mkdtemp())
        mem = Memory(tmp)
        brain = MockBrain()
        agent = PlantAgent(BrainRouter(brain, None, Usage(tmp / "usage.json"), 0, 0), mem)
        agent.birth()
        write_reading(tmp, time.time(), moisture=12)
        system = agent._system_layers()
        messages = agent._messages("How are you?")
        self.assertIn("soil dry (12% moisture)", json.dumps(messages[-1]["content"]))
        self.assertNotIn("12% moisture", json.dumps(system))  # keeps their cached instructions unchanged

    def test_state_and_scheduler(self):
        app = build()
        write_reading(app.mem.dir, time.time(), moisture=65)
        self.assertEqual(app.state()["soil"]["word"], "just watered")
        app.scheduler.tick(datetime(2026, 11, 4, 3, 0), time.time())
        kinds = [e["kind"] for e in app.mem.activity(0, 200)]
        self.assertIn("senses", kinds)

    def test_state_without_sensor(self):
        self.assertIsNone(build().state()["soil"])


if __name__ == "__main__":
    unittest.main()
