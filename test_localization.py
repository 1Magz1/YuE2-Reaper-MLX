"""Localization contract tests: English default, Russian tables and Python messages."""
from pathlib import Path
import re
import tempfile
import unittest
import bridge
import localization
import midi_export
import transcription

PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")

class LocalizationTests(unittest.TestCase):
    def tearDown(self):
        localization.set_language("en")

    def test_language_tables_have_same_keys(self):
        en, ru = localization.messages("en"), localization.messages("ru")
        self.assertEqual(set(en), set(ru))
        for table in (en, ru):
            for key, value in table.items():
                self.assertIsInstance(value, str, key)
                self.assertTrue(value.strip(), key)

    def test_placeholders_match_between_languages(self):
        en, ru = localization.messages("en"), localization.messages("ru")
        for key in en:
            self.assertEqual(set(PLACEHOLDER.findall(en[key])),
                             set(PLACEHOLDER.findall(ru[key])), key)

    def test_normalize_language_codes(self):
        for code in ("ru", "RU", " ru-RU ", "ru_RU", "russian", "Русский", "русский"):
            self.assertEqual(localization.normalize(code), "ru", code)
        for code in ("en", "EN", "en-US", "English", "", "de", "rural", "rufoo", None, 42):
            self.assertEqual(localization.normalize(code), "en", repr(code))

    def test_english_default_and_russian_formatting(self):
        self.assertEqual(localization.language(), "en")
        self.assertEqual(localization.t("check_reachable_present"), "Studio API reachable; models present")
        self.assertEqual(localization.t("export_ready"), "Export ready")
        localization.set_language("ru")
        self.assertEqual(localization.t("check_reachable_present"), "API Studio доступно; модели на месте")
        self.assertEqual(localization.t("export_ready"), "Экспорт готов")
        self.assertEqual(localization.t("studio_exited", log="studio.log"),
                         "Studio завершилась; см. studio.log")
        self.assertEqual(localization.t("midi_failed", error="abc2midi.log"),
                         "Ошибка MIDI: abc2midi.log")
        self.assertIn("300", localization.t("source_too_long", name="lead.wav", seconds=300))
        self.assertEqual(localization.t("midi_voice", number=2), "Голос 2")
        self.assertEqual(localization.t("midi_channel", name="Piano", channel=3), "Piano кан.3")
        self.assertEqual(localization.t("missing_key_xyz"), "missing_key_xyz")

    def test_language_paths_in_use_folder(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            self.assertEqual(localization.use_folder(folder), "en")
            self.assertEqual(localization.t("export_ready"), "Export ready")
            (folder / "lang.txt").write_text("ru-RU", encoding="utf-8")
            self.assertEqual(localization.use_folder(folder), "ru")
            self.assertEqual(localization.t("export_ready"), "Экспорт готов")
            (folder / "lang.txt").write_text("de", encoding="utf-8")
            self.assertEqual(localization.use_folder(folder), "en")
            self.assertEqual(localization.t("export_ready"), "Export ready")

    def test_job_state_labels(self):
        self.assertEqual(localization.state_label("queued"), "queued")
        localization.set_language("ru")
        self.assertEqual(localization.state_label("queued"), "в очереди")
        self.assertEqual(localization.state_label("running"), "выполняется")
        self.assertEqual(localization.state_label("failed"), "ошибка генерации")
        self.assertEqual(localization.state_label("cancelled"), "задание отменено")
        self.assertEqual(localization.state_label("odd"), "odd")

    def test_progress_labels_russian_and_passthrough(self):
        localization.set_language("ru")
        cases = {
            "Verifying model files": "Проверка файлов моделей",
            "Resolving model files": "Поиск файлов моделей",
            "Loading BF16 acoustic conditioning": "Загрузка BF16-акустического кондиционирования",
            "Loading acoustic model": "Загрузка акустической модели",
            "Loading model": "Загрузка модели",
            "Loading MLX audio decoder": "Загрузка аудиодекодера MLX",
            "Loading audio decoder": "Загрузка аудиодекодера",
            "Conditioning acoustic model": "Подготовка акустической модели",
            "Planning score": "Планирование партитуры",
            "Generating song": "Генерация песни",
            "Using provided score": "Использование готовой партитуры",
            "Synthesizing audio": "Синтез аудио",
            "Decoding audio": "Декодирование аудио",
            "Cutting clip": "Обрезка фрагмента",
            "Transcribing audio": "Транскрибация аудио",
            "Analysing hum": "Анализ напева",
            "Encoding hum": "Кодирование напева",
            "Saving artifacts": "Сохранение артефактов",
            "Loading 4bit AR model": "Загрузка AR-модели 4bit",
            "Merging LoRA into 4bit AR model": "Объединение LoRA с моделью 4bit AR",
            "Merging LoRA into acoustic model": "Объединение LoRA с моделью акустической",
            "Merging LoRA into BF16 conditioning model": "Объединение LoRA с моделью BF16-кондиционирования",
            "loading models (4bit)…": "загрузка моделей (4bit)…",
            "create job started": "Задача создания запущена",
            "cover job started": "Задача кавера запущена",
            "hum job started": "Задача напева запущена",
        }
        for source, expected in cases.items():
            self.assertEqual(localization.progress_label(source), expected, source)
        self.assertEqual(localization.progress_label("Custom stage"), "Custom stage")
        self.assertEqual(localization.progress_label(None), None)
        localization.set_language("en")
        for source in cases:
            self.assertEqual(localization.progress_label(source), source)

    def test_python_errors_follow_language(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "lang.txt").write_text("ru", encoding="utf-8")
            self.assertEqual(localization.use_folder(folder), "ru")
            bad = folder / "bad.mid"
            bad.write_bytes(b"not a MIDI file")
            with self.assertRaisesRegex(ValueError, "Некорректный заголовок MIDI"):
                midi_export.note_tracks(bad)
            manifest = folder / "manifest.txt"
            manifest.write_text("bad\t/tmp/foo.wav\t0\t0", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Некорректный манифест источников"):
                transcription.sources_from_file(manifest)
            (folder / "output.txt").write_text("bogus", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Некорректный режим вывода"):
                bridge.output_mode(folder)
            with self.assertRaisesRegex(RuntimeError, "Бюджет памяти вне диапазона"):
                bridge.configure({"memory": {"min_memory_budget_gib": 6, "max_memory_budget_gib": 12}}, 16, "on")
            with self.assertRaisesRegex(ValueError, "Некорректный ID задания"):
                midi_export.export("X:1\nK:C\nCDEF|", folder, "not-a-job", folder)

if __name__ == "__main__":
    unittest.main()
