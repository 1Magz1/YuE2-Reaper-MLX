"""English/Russian messages for the YuE2 REAPER bridge and its helpers."""
from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path
import re

DEFAULT_LANGUAGE = "en"
LANGUAGES = ("en", "ru")

_MESSAGES = {
    "en": {
        # Studio / HTTP bridge
        "ums_unreachable": "Open Ultimate Music Studio (YuE2 Studio 6.x) and retry. Port 8791 is not reachable.",
        "ums_invalid": "Unexpected Ultimate Music Studio MCP response",
        "ums_catalogue_ready": "UMS connected; model catalogue received. Open Logs to see model_catalog.json.",
        "ums_profile_format_failed": "UMS profile details unavailable in MCP and REST. See ums_profile_mcp.json in request logs. {error}",
        "ums_extra_profiles": "Additional profiles found: {count}.",
        "ums_extra_failed": "Some catalogues could not be refreshed: {engines}. See ums_extra_catalogues.json.",
        "ums_profile_missing": "The selected profile is no longer in the UMS catalogue. Refresh it.",
        "ums_profile_unavailable": "UMS reports that this model cannot be installed on this device.",
        "ums_download_already_running": "This profile is already being installed in UMS. Wait there and refresh the catalogue.",
        "ums_download_start": "Starting model download in UMS...",
        "ums_download_running": "UMS is downloading or verifying model files...",
        "ums_download_bytes": "UMS download: {got} / {total} GiB (reported by Studio)",
        "ums_download_done": "UMS confirms the model is installed and ready.",
        "ums_download_cancel_wait": "Requesting cancellation of the selected model download...",
        "ums_download_cancelled": "UMS confirms the selected download has stopped.",
        "ums_download_cancel_unknown": "UMS did not confirm cancellation. Check the download in Studio.",
        "ums_download_not_ready": "Installation did not become ready. Check the model in UMS and refresh.",
        "ums_download_error": "UMS installation error: {error}",
        "ums_download_submit_unknown": "UMS did not confirm the install request. Check Studio before retrying: {error}",
        "ums_download_refresh_failed": "{message} Catalogue refresh failed: {error}. Refresh manually.",
        "api_unexpected": "Port 8765 does not expose the expected YuE2 Studio API",
        "studio_starting": "Starting local YuE2 Studio...",
        "studio_missing": "YuE2 Studio not installed. Run Install.command.",
        "cancelled_before_submit": "Cancelled before job submission",
        "studio_exited": "Studio exited; see {log}",
        "studio_timeout": "Studio startup timed out; see {log}",
        "budget_range": "Memory budget outside server-supported range",
        "queue_busy": "Studio queue is busy. Wait for existing jobs first.",
        "settings_unconfirmed": "Server did not confirm requested memory settings; update Studio.",
        "low_memory_ineffective": "Low Memory not effective; update YuE2 / mlx-Yue.",
        "invalid_job_id": "Invalid job ID",
        "download_type": "Unexpected download content type",
        "invalid_flac": "Invalid FLAC file",
        "abc_too_large": "ABC score too large",
        "invalid_output_mode": "Invalid output mode",
        "check_reachable_present": "Studio API reachable; models present",
        "check_reachable_missing": "Studio API reachable; models missing",
        "recover_id_format": "Job ID must be 32 lowercase hex characters",
        "models_missing": "Models missing. Run installer again.",
        "fake_mode": "Studio is in fake/test mode; start the real engine for generation.",
        "generate_required": "Style and lyrics required; max 2000/20000 characters; title max 200.",
        "invalid_generation_options": "Invalid generation options",
        "midi_needs_cot": "MIDI needs ABC planning: select Full or Melody",
        "seed_range": "Seed must be 0–2147483647",
        "submitting": "Submitting to YuE2 Studio...",
        "cover_unavailable": "Cover unavailable. Run Install_Transcription.command. {reason}",
        "hum_unavailable": "Hum unavailable. Check the transcription models and Studio dependencies. {reason}",
        "hum_options_invalid": "Invalid Hum melody option or source count",
        "cover_options_invalid": "Invalid Cover options or source count",
        "cover_upload_invalid": "Choose a non-empty WAV, MP3, FLAC, M4A, OGG, WEBM or MP4 file up to 200 MiB",
        "cover_upload_response": "Studio returned an invalid upload ID",
        "cover_uploading": "Uploading source audio to local Studio...",
        "unsupported_job_id": "Server returned unsupported job ID",
        "import_cancelled_studio_remains": "Import cancelled; Studio result remains available",
        "downloading_flac": "Downloading lossless FLAC",
        "converting_abc": "Converting final ABC score to MIDI",
        "midi_failed": "MIDI failed: {error}",
        "truncated": "Studio reported a truncated generation",
        "export_ready": "Export ready",
        "midi_ready_early_stop": "MIDI ready; Studio audio job stopped after score",
        "recovered_score": "Recovered previously exported score (no audio)",
        "job_failed": "failed",
        "job_cancelled": "cancelled",
        "unknown_job_status": "Unknown job status: {status}",
        "final_abc_validating": "Final ABC received; validating MIDI",
        "midi_saved_stopping": "MIDI saved; stopping audio job...",
        "cancellation_requested": "Cancellation requested...",
        "early_abc_unavailable": "Early ABC unavailable; waiting for final score: {error}",
        "connection_lost": "Connection lost. Recover job {job_id} via UI: {error}",
        "unsupported_operation": "Unsupported operation",
        "bridge_busy": "Another REAPER bridge operation is active; wait or open Studio.",

        # Progress labels reported by Studio/upstream
        "stage_verifying_models": "Verifying model files",
        "stage_resolving_models": "Resolving model files",
        "stage_loading_bf16_acoustic": "Loading BF16 acoustic conditioning",
        "stage_loading_acoustic_model": "Loading acoustic model",
        "stage_loading_ar": "Loading {precision} AR model",
        "stage_loading_model": "Loading model",
        "stage_loading_mlx_decoder": "Loading MLX audio decoder",
        "stage_loading_decoder": "Loading audio decoder",
        "stage_merging_lora": "Merging LoRA into {model} model",
        "stage_conditioning_audio": "Conditioning acoustic model",
        "stage_planning_score": "Planning score",
        "stage_generating_song": "Generating song",
        "stage_using_score": "Using provided score",
        "stage_synthesizing": "Synthesizing audio",
        "stage_decoding": "Decoding audio",
        "stage_cutting_clip": "Cutting clip",
        "stage_transcribing": "Transcribing audio",
        "stage_analysing_hum": "Analysing hum",
        "stage_encoding_hum": "Encoding hum",
        "stage_saving_artifacts": "Saving artifacts",
        "stage_loading_models": "loading models ({precision})…",
        "stage_job_started": "{kind} job started",
        "stage_model_acoustic": "acoustic",
        "stage_model_bf16": "BF16 conditioning",
        "kind_create": "create",
        "kind_cover": "cover",
        "kind_hum": "hum",

        # Bridge job states
        "status_queued": "queued",
        "status_running": "running",

        # Offline transcription
        "invalid_source_manifest": "Invalid source manifest",
        "invalid_source_time": "Invalid source time",
        "audio_missing": "Audio file missing",
        "source_count": "Select 1–24 audio sources",
        "studio_active_jobs": "Studio has active jobs. Wait for them to finish.",
        "studio_not_ours": "Studio was not launched by this bridge. Stop it manually before transcription.",
        "studio_new_job": "Studio just received another job. Try again later.",
        "idle_studio_stuck": "Idle Studio did not stop; close Studio before transcription.",
        "other_gpu_process": "Another Lyra GPU process is running. Wait for it to finish, then retry transcription.",
        "transcribe_timeout": "Transcription subprocess timed out",
        "process_failed_detail": "Process failed ({code}): {detail}",
        "process_failed_log": "Process failed ({code}); see {log}",
        "tool_missing": "{name} missing; run Update.command",
        "basic_pitch_missing": "Basic Pitch is not installed. Run Install_Basic_Pitch.command.",
        "cli_missing": "mlx-yue CLI missing from Studio environment",
        "cli_lacks_flags": "Installed mlx-yue CLI lacks required offline transcription/memory options. See cli-help.txt.",
        "runner_missing": "{runner} missing from {parent}. Run Update.command.",
        "runner_probe_failed": "Installed Studio/mlx-yue cannot run the 16 GB transcription guard. Update Studio or see runner-check.txt.",
        "duration_failed": "Could not read duration: {name}",
        "invalid_crop": "Invalid crop/looped source: {name}",
        "no_note_tracks": "No recognized note tracks. Original transcription artifacts retained.",
        "too_many_notes": "Too many notes for automatic import",
        "separator_missing": "Install optional stem separator: /bin/bash Install_Separator.command",
        "separating": "Separating mix into stems (CPU)...",
        "invalid_transcription_task": "Invalid transcription task",
        "invalid_transcription_engine": "Invalid transcription engine",
        "transcription_budget": "Memory budget must be 6–12 GiB on M1 16GB",
        "invalid_transcription_mode": "Invalid transcription mode",
        "choose_one_for_split": "Choose exactly one file for mix separation",
        "checking_cli": "Checking transcription CLI and freeing memory...",
        "preparing_audio": "Preparing audio {index}/{total}",
        "missing_stem": "Missing {name} stem",
        "missing_stem_output": "Demucs output folder not found",
        "no_stems_produced": "No stems were produced by the separator",
        "drums_audio_only": "Drums saved as audio only",
        "transcribing_item": "Transcribing {index}/{total}: {name}",
        "no_score_or_midi": "No score.abc or unambiguous native MIDI",
        "no_valid_notes": "No valid recognized notes",
        "no_tracks_summary": "No note tracks recognized. {warnings} | Files: {output}",
        "transcription_ready": "Transcription ready",
        "transcription_cancelled": "Transcription cancelled; partial artifacts retained",
        "split_cancelled": "Stem separation cancelled; partial artifacts retained",

        # Stem separation
        "split_no_source": "No source audio file specified for stem separation",
        "invalid_split_model": "Unsupported separation model",
        "invalid_split_target": "This stem is not available in the selected separation model",
        "split_done": "Mix separated into stems: {stems}",

        # MIDI conversion / import
        "abc2midi_missing": "abc2midi missing: run Update.command or brew install abcmidi",
        "midi_bad_vlq": "Invalid MIDI variable-length integer",
        "midi_bad_header": "Invalid MIDI header",
        "midi_unsupported_format": "Unsupported MIDI format",
        "midi_bad_track": "Invalid track header",
        "midi_truncated_track": "Truncated MIDI track",
        "midi_bad_running": "Invalid MIDI running status",
        "midi_truncated_meta": "Truncated meta event",
        "midi_unsupported_system": "Unsupported system event",
        "midi_bad_event": "Invalid MIDI event",
        "midi_unmatched_off": "Unmatched MIDI note-off; refusing incomplete score",
        "midi_unclosed": "Unclosed MIDI notes; refusing incomplete score",
        "midi_no_notes": "The score contains no explicit MIDI notes",
        "midi_too_large": "Score too large for automatic import",
        "invalid_score": "Missing or invalid ABC score",
        "abc_no_key": "ABC has no key header. Original saved: {abc}",
        "abc_conversion_failed": "ABC conversion failed; original saved: {abc}; see abc2midi.log",
        "midi_voice": "Voice {number}",
        "midi_channel": "{name} ch{channel}",
    },
    "ru": {
        # Studio / HTTP bridge
        "ums_unreachable": "Открой Ultimate Music Studio (YuE2 Studio 6.x) и повтори. Порт 8791 недоступен.",
        "ums_invalid": "Неожиданный ответ MCP Ultimate Music Studio",
        "ums_catalogue_ready": "UMS подключена; каталог моделей получен. Открой «Логи», файл model_catalog.json.",
        "ums_profile_format_failed": "Не удалось прочитать профиль UMS через MCP и REST. См. ums_profile_mcp.json в логах запроса. {error}",
        "ums_extra_profiles": "Дополнительных вариантов найдено: {count}.",
        "ums_extra_failed": "Не удалось обновить некоторые каталоги: {engines}. См. ums_extra_catalogues.json.",
        "ums_profile_missing": "Выбранного варианта больше нет в каталоге UMS. Обнови каталог.",
        "ums_profile_unavailable": "UMS сообщает, что модель нельзя установить на этом устройстве.",
        "ums_download_already_running": "Этот вариант уже устанавливается в UMS. Дождись завершения в Studio и обнови каталог.",
        "ums_download_start": "Запуск скачивания модели в UMS...",
        "ums_download_running": "UMS скачивает или проверяет файлы модели...",
        "ums_download_bytes": "Загрузка UMS: {got} / {total} ГиБ (данные Studio)",
        "ums_download_done": "UMS подтвердила: модель установлена и готова.",
        "ums_download_cancel_wait": "Запрос отмены скачивания выбранной модели...",
        "ums_download_cancelled": "UMS подтвердила остановку выбранной загрузки.",
        "ums_download_cancel_unknown": "UMS не подтвердила отмену. Проверь загрузку в Studio.",
        "ums_download_not_ready": "Установка не завершилась. Проверь модель в UMS и обнови каталог.",
        "ums_download_error": "Ошибка установки UMS: {error}",
        "ums_download_submit_unknown": "UMS не подтвердила запрос установки. Проверь Studio перед повтором: {error}",
        "ums_download_refresh_failed": "{message} Не удалось обновить каталог: {error}. Обнови вручную.",
        "api_unexpected": "Порт 8765 не отвечает ожидаемым API YuE2 Studio",
        "studio_starting": "Запуск локальной YuE2 Studio...",
        "studio_missing": "YuE2 Studio не установлена. Запустите Install.command.",
        "cancelled_before_submit": "Отменено до отправки задания",
        "studio_exited": "Studio завершилась; см. {log}",
        "studio_timeout": "Studio не запустилась вовремя; см. {log}",
        "budget_range": "Бюджет памяти вне диапазона, поддерживаемого сервером",
        "queue_busy": "Очередь Studio занята. Сначала дождитесь завершения текущих заданий.",
        "settings_unconfirmed": "Сервер не подтвердил запрошенные настройки памяти; обновите Studio.",
        "low_memory_ineffective": "Low Memory не действует; обновите YuE2 / mlx-Yue.",
        "invalid_job_id": "Некорректный ID задания",
        "download_type": "Неожиданный тип содержимого при загрузке",
        "invalid_flac": "Некорректный файл FLAC",
        "abc_too_large": "Партитура ABC слишком велика",
        "invalid_output_mode": "Некорректный режим вывода",
        "check_reachable_present": "API Studio доступно; модели на месте",
        "check_reachable_missing": "API Studio доступно; модели отсутствуют",
        "recover_id_format": "ID задания должен состоять из 32 строчных шестнадцатеричных символов",
        "models_missing": "Модели отсутствуют. Запустите установщик ещё раз.",
        "fake_mode": "Studio в тестовом режиме (fake); запустите настоящий движок для генерации.",
        "generate_required": "Нужны стиль и текст; максимум 2000/20000 символов; название — до 200.",
        "invalid_generation_options": "Некорректные параметры генерации",
        "midi_needs_cot": "Для MIDI нужно планирование ABC: выберите «Полная» или «Мелодия»",
        "seed_range": "Seed должен быть от 0 до 2147483647",
        "submitting": "Отправка в YuE2 Studio...",
        "cover_unavailable": "Cover недоступен. Запустите Install_Transcription.command. {reason}",
        "hum_unavailable": "Hum недоступен. Проверьте модели транскрипции и зависимости Studio. {reason}",
        "hum_options_invalid": "Некорректный режим мелодии Hum или количество источников",
        "cover_options_invalid": "Некорректные параметры Cover или количество источников",
        "cover_upload_invalid": "Выберите непустой WAV, MP3, FLAC, M4A, OGG, WEBM или MP4 до 200 МиБ",
        "cover_upload_response": "Studio вернула некорректный ID загрузки",
        "cover_uploading": "Загрузка исходного аудио в локальную Studio...",
        "unsupported_job_id": "Сервер вернул неподдерживаемый ID задания",
        "import_cancelled_studio_remains": "Импорт отменён; результат Studio остаётся доступным",
        "downloading_flac": "Загрузка lossless FLAC",
        "converting_abc": "Преобразование итоговой партитуры ABC в MIDI",
        "midi_failed": "Ошибка MIDI: {error}",
        "truncated": "Studio сообщила об усечённой генерации",
        "export_ready": "Экспорт готов",
        "midi_ready_early_stop": "MIDI готов; аудиозадание Studio остановлено после партитуры",
        "recovered_score": "Восстановлена ранее экспортированная партитура (без аудио)",
        "job_failed": "ошибка генерации",
        "job_cancelled": "задание отменено",
        "unknown_job_status": "Неизвестный статус задания: {status}",
        "final_abc_validating": "Итоговый ABC получен; проверка MIDI",
        "midi_saved_stopping": "MIDI сохранён; остановка аудиозадания...",
        "cancellation_requested": "Запрошена отмена...",
        "early_abc_unavailable": "Ранний ABC недоступен; ожидание итоговой партитуры: {error}",
        "connection_lost": "Соединение потеряно. Восстановите задание {job_id} через интерфейс: {error}",
        "unsupported_operation": "Неподдерживаемая операция",
        "bridge_busy": "Уже выполняется другая операция моста REAPER; подождите или откройте Studio.",

        # Progress labels reported by Studio/upstream
        "stage_verifying_models": "Проверка файлов моделей",
        "stage_resolving_models": "Поиск файлов моделей",
        "stage_loading_bf16_acoustic": "Загрузка BF16-акустического кондиционирования",
        "stage_loading_acoustic_model": "Загрузка акустической модели",
        "stage_loading_ar": "Загрузка AR-модели {precision}",
        "stage_loading_model": "Загрузка модели",
        "stage_loading_mlx_decoder": "Загрузка аудиодекодера MLX",
        "stage_loading_decoder": "Загрузка аудиодекодера",
        "stage_merging_lora": "Объединение LoRA с моделью {model}",
        "stage_conditioning_audio": "Подготовка акустической модели",
        "stage_planning_score": "Планирование партитуры",
        "stage_generating_song": "Генерация песни",
        "stage_using_score": "Использование готовой партитуры",
        "stage_synthesizing": "Синтез аудио",
        "stage_decoding": "Декодирование аудио",
        "stage_cutting_clip": "Обрезка фрагмента",
        "stage_transcribing": "Транскрибация аудио",
        "stage_analysing_hum": "Анализ напева",
        "stage_encoding_hum": "Кодирование напева",
        "stage_saving_artifacts": "Сохранение артефактов",
        "stage_loading_models": "загрузка моделей ({precision})…",
        "stage_job_started": "Задача {kind} запущена",
        "stage_model_acoustic": "акустической",
        "stage_model_bf16": "BF16-кондиционирования",
        "kind_create": "создания",
        "kind_cover": "кавера",
        "kind_hum": "напева",

        # Bridge job states
        "status_queued": "в очереди",
        "status_running": "выполняется",

        # Offline transcription
        "invalid_source_manifest": "Некорректный манифест источников",
        "invalid_source_time": "Некорректные временные параметры источника",
        "audio_missing": "Аудиофайл отсутствует",
        "source_count": "Выберите от 1 до 24 аудиоисточников",
        "studio_active_jobs": "В Studio есть активные задания. Дождитесь их завершения.",
        "studio_not_ours": "Studio запущена не этим мостом. Остановите её вручную перед транскрибацией.",
        "studio_new_job": "Studio только что получила другое задание. Повторите позже.",
        "idle_studio_stuck": "Простаивающая Studio не остановилась; закройте Studio перед транскрибацией.",
        "other_gpu_process": "Запущен другой процесс Lyra на GPU. Дождитесь его завершения и повторите транскрибацию.",
        "transcribe_timeout": "Превышено время ожидания процесса транскрибации",
        "process_failed_detail": "Процесс завершился с ошибкой ({code}): {detail}",
        "process_failed_log": "Процесс завершился с ошибкой ({code}); см. {log}",
        "tool_missing": "Не найден {name}; запустите Update.command",
        "basic_pitch_missing": "Basic Pitch не установлен. Запустите Install_Basic_Pitch.command.",
        "cli_missing": "Исполняемый файл mlx-yue отсутствует в окружении Studio",
        "cli_lacks_flags": "Установленный CLI mlx-yue не поддерживает необходимые офлайн-транскрибацию и параметры памяти. См. cli-help.txt.",
        "runner_missing": "Файл {runner} отсутствует в {parent}. Запустите Update.command.",
        "runner_probe_failed": "Установленная Studio/mlx-yue не может использовать защиту памяти для транскрибации на 16 ГБ. Обновите Studio или см. runner-check.txt.",
        "duration_failed": "Не удалось определить длительность: {name}",
        "invalid_crop": "Некорректный обрезанный/зацикленный источник: {name}",
        "no_note_tracks": "Не распознано ни одной дорожки с нотами. Исходные артефакты транскрибации сохранены.",
        "too_many_notes": "Слишком много нот для автоимпорта",
        "separator_missing": "Установите необязательный разделитель стемов: /bin/bash Install_Separator.command",
        "separating": "Разделение микса на стемы (CPU)...",
        "invalid_transcription_task": "Некорректная задача транскрибации",
        "invalid_transcription_engine": "Некорректный движок транскрибации",
        "transcription_budget": "Бюджет памяти должен быть от 6 до 12 GiB на M1 16 ГБ",
        "invalid_transcription_mode": "Некорректный режим транскрибации",
        "choose_one_for_split": "Выберите ровно один файл для разделения микса",
        "checking_cli": "Проверка CLI транскрибации и освобождение памяти...",
        "preparing_audio": "Подготовка аудио {index}/{total}",
        "missing_stem": "Отсутствует стем {name}",
        "missing_stem_output": "Папка вывода Demucs не найдена",
        "no_stems_produced": "Разделитель не выдал ни одного стерна",
        "drums_audio_only": "Drums сохранён только как аудио",
        "transcribing_item": "Транскрибация {index}/{total}: {name}",
        "no_score_or_midi": "Нет score.abc или однозначного нативного MIDI",
        "no_valid_notes": "Не распознано ни одной корректной ноты",
        "no_tracks_summary": "Не распознано ни одной дорожки с нотами. {warnings} | Файлы: {output}",
        "transcription_ready": "Транскрибация готова",
        "transcription_cancelled": "Транскрибация отменена; частичные артефакты сохранены",
        "split_cancelled": "Разделение на стемы отменено; частичные файлы сохранены",

        # Stem separation
        "split_no_source": "Не указан исходный аудиофайл для разделения на стерны",
        "invalid_split_model": "Неподдерживаемая модель разделения",
        "invalid_split_target": "Этот стем недоступен в выбранной модели разделения",
        "split_done": "Микс разделён на стерны: {stems}",

        # MIDI conversion / import
        "abc2midi_missing": "Не найден abc2midi: запустите Update.command или brew install abcmidi",
        "midi_bad_vlq": "Некорректное MIDI-число переменной длины",
        "midi_bad_header": "Некорректный заголовок MIDI",
        "midi_unsupported_format": "Неподдерживаемый формат MIDI",
        "midi_bad_track": "Некорректный заголовок дорожки",
        "midi_truncated_track": "Обрезанная MIDI-дорожка",
        "midi_bad_running": "Некорректный running status в MIDI",
        "midi_truncated_meta": "Обрезанное метасобытие",
        "midi_unsupported_system": "Неподдерживаемое системное событие",
        "midi_bad_event": "Некорректное MIDI-событие",
        "midi_unmatched_off": "MIDI note-off без пары note-on; неполная партитура отклонена",
        "midi_unclosed": "Незакрытые MIDI-ноты; неполная партитура отклонена",
        "midi_no_notes": "Партитура не содержит явных MIDI-нот",
        "midi_too_large": "Партитура слишком велика для автоимпорта",
        "invalid_score": "Отсутствует или некорректна партитура ABC",
        "abc_no_key": "В ABC нет заголовка тональности (K:). Оригинал сохранён: {abc}",
        "abc_conversion_failed": "Ошибка преобразования ABC; оригинал сохранён: {abc}; см. abc2midi.log",
        "midi_voice": "Голос {number}",
        "midi_channel": "{name} кан.{channel}",
    },
}

_current = ContextVar("yue2_reaper_language", default=DEFAULT_LANGUAGE)
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_PROGRESS_KEYS = {
    "Verifying model files": "stage_verifying_models",
    "Resolving model files": "stage_resolving_models",
    "Loading BF16 acoustic conditioning": "stage_loading_bf16_acoustic",
    "Loading acoustic model": "stage_loading_acoustic_model",
    "Loading model": "stage_loading_model",
    "Loading MLX audio decoder": "stage_loading_mlx_decoder",
    "Loading audio decoder": "stage_loading_decoder",
    "Conditioning acoustic model": "stage_conditioning_audio",
    "Planning score": "stage_planning_score",
    "Generating song": "stage_generating_song",
    "Using provided score": "stage_using_score",
    "Synthesizing audio": "stage_synthesizing",
    "Decoding audio": "stage_decoding",
    "Cutting clip": "stage_cutting_clip",
    "Transcribing audio": "stage_transcribing",
    "Analysing hum": "stage_analysing_hum",
    "Encoding hum": "stage_encoding_hum",
    "Saving artifacts": "stage_saving_artifacts",
}
_LOADING_AR = re.compile(r"^Loading (\S+) AR model$")
_MERGING_LORA = re.compile(r"^Merging LoRA into (.+) model$")
_LOADING_MODELS = re.compile(r"^loading models \((.+)\)…$")
_JOB_STARTED = re.compile(r"^(\w+) job started$")
_JOB_KINDS = {"create": "kind_create", "cover": "kind_cover", "hum": "kind_hum"}
_MODEL_LABELS = {
    "acoustic": "stage_model_acoustic",
    "BF16 conditioning": "stage_model_bf16",
}
_STATE_KEYS = {
    "queued": "status_queued",
    "running": "status_running",
    "failed": "job_failed",
    "cancelled": "job_cancelled",
}


def normalize(value):
    if not isinstance(value, str):
        return DEFAULT_LANGUAGE
    text = value.strip().lower().replace("_", "-")
    if text == "ru" or text.startswith("ru-") or text in ("russian", "русский"):
        return "ru"
    return DEFAULT_LANGUAGE


def language():
    return _current.get()


def set_language(value):
    code = normalize(value)
    _current.set(code)
    return code


def use_folder(folder):
    try:
        text = (Path(folder) / "lang.txt").read_text(encoding="utf-8")
    except OSError:
        text = ""
    return set_language(text)


def _format(template, values):
    if not values:
        return template
    return _PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), template)


def t(key, **values):
    lang = _current.get()
    table = _MESSAGES.get(lang, _MESSAGES[DEFAULT_LANGUAGE])
    template = table.get(key)
    if template is None:
        template = _MESSAGES[DEFAULT_LANGUAGE].get(key)
    if template is None:
        template = str(key)
    return _format(template, values)


def progress_label(label):
    """Translate known Studio/upstream stage labels; unknown labels pass through."""
    if not isinstance(label, str) or _current.get() == DEFAULT_LANGUAGE:
        return label
    key = _PROGRESS_KEYS.get(label)
    if key:
        return t(key)
    match = _LOADING_AR.match(label)
    if match:
        return t("stage_loading_ar", precision=match.group(1))
    match = _MERGING_LORA.match(label)
    if match:
        model = match.group(1)
        model_key = _MODEL_LABELS.get(model)
        if model_key:
            model = t(model_key)
        return t("stage_merging_lora", model=model)
    match = _LOADING_MODELS.match(label)
    if match:
        return t("stage_loading_models", precision=match.group(1))
    match = _JOB_STARTED.match(label)
    if match:
        kind_key = _JOB_KINDS.get(match.group(1))
        kind = t(kind_key) if kind_key else match.group(1)
        return t("stage_job_started", kind=kind)
    return label


def state_label(state):
    key = _STATE_KEYS.get(state)
    return t(key) if key else str(state)


def messages(code=DEFAULT_LANGUAGE):
    """Expose a copy of a language table for validation/tests."""
    return dict(_MESSAGES[normalize(code)])
