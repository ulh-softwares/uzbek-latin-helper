"""Minimal RU / EN string table."""
_LANG = "ru"

S = {
 "ready": ("Готово. Программа работает в фоне.", "Ready. The program works in the background."),
 "paused": ("Пауза. Замена букв отключена.", "Paused. Letter replacement is off."),
 "upload": ("Загрузить файл", "Upload file"),
 "converter": ("Конвертер: Word, Excel, PowerPoint, TXT", "Converter: Word, Excel, PowerPoint, TXT"),
 "out_original": ("Файл в исходном формате", "File in original format"),
 "out_pdf": ("Также PDF", "Also PDF"),
 "drop_hint": ("или перетащите файл в окно", "or drop a file into the window"),
 "developer": ("Разработчик", "Developer"),
 "website": ("Сайт", "Website"), "telegram": ("Telegram", "Telegram"), "instagram": ("Instagram", "Instagram"),
 "nav_home": ("Главная", "Home"), "nav_text": ("Текст", "Text"), "nav_history": ("Буфер", "Clipboard"),
 "nav_settings": ("Настройки", "Settings"),
 "pick_files": ("Выберите файлы", "Choose files"),
 "files_filter": ("Документы (*.docx *.xlsx *.pptx *.doc *.xls *.ppt *.txt *.csv *.md *.srt);;Все файлы (*.*)",
                  "Documents (*.docx *.xlsx *.pptx *.doc *.xls *.ppt *.txt *.csv *.md *.srt);;All files (*.*)"),
 "job_wait": ("в очереди…", "queued…"), "job_run": ("конвертация…", "converting…"),
 "job_done": ("готово", "done"), "job_fail": ("ошибка", "error"),
 "job_changes": ("замен: {n}", "replacements: {n}"),
 "open_folder": ("Показать в папке", "Show in folder"),
 "not_uz_title": ("Похоже, это не узбекский текст", "This does not look like Uzbek text"),
 "not_uz_text": ("В файле «{f}» определён язык: {l}.\nВсё равно конвертировать? Иностранные слова, ссылки и русские фразы останутся как есть.",
                 "File \"{f}\" looks like: {l}.\nConvert anyway? Foreign words, links and Russian phrases will be kept."),
 "pdf_failed": ("PDF создать не удалось (нужен Microsoft Office или LibreOffice).", "Could not create the PDF (Microsoft Office or LibreOffice required)."),
 # paste dialog
 "pd_title": ("Paste preview — Uzbek Latin Helper", "Paste preview — Uzbek Latin Helper"),
 "pd_intro": ("Исходный текст и результат транслитерации:", "Original text and the transliteration result:"),
 "pd_src": ("Исходный текст", "Original text"),
 "pd_res": ("Результат (можно отредактировать)", "Result (editable)"),
 "pd_detected": ("Распознано: {l}", "Detected: {l}"),
 "pd_unsure": ("Распознано: {l} (не уверен)", "Detected: {l} (not sure)"),
 "pd_paste": ("Вставить результат", "Paste result"),
 "pd_plain": ("Вставить без изменений", "Paste unchanged"),
 "pd_auto": ("Больше не спрашивать — вставлять сразу", "Don't ask again — convert automatically"),
 # text page
 "tx_in": ("Исходный текст", "Source text"), "tx_out": ("Результат", "Result"),
 "tx_copy": ("Копировать результат", "Copy result"), "tx_paste": ("Вставить из буфера", "Paste from clipboard"),
 "tx_force": ("Конвертировать, даже если язык не узбекский", "Convert even if the language is not Uzbek"),
 "tx_lang": ("Язык: {l}", "Language: {l}"),
 # history
 "hs_info": ("Сохранено {n} из {m}", "Stored {n} of {m}"),
 "hs_copy": ("Копировать", "Copy"), "hs_del": ("Удалить", "Delete"), "hs_clear": ("Очистить всё", "Clear all"),
 "hs_empty": ("Здесь появятся тексты, сконвертированные в новый алфавит.", "Texts converted to the new alphabet will appear here."),
 "copied": ("Скопировано", "Copied"),
 # settings
 "st_general": ("Общие", "General"), "st_paste": ("Вставка текста", "Pasting"), "st_typing": ("Набор текста", "Typing"),
 "st_history": ("Буфер обмена", "Clipboard history"), "st_files": ("Файлы", "Files"),
 "st_theme": ("Тема", "Theme"), "th_system": ("Как в системе", "System"), "th_light": ("Светлая", "Light"), "th_dark": ("Тёмная", "Dark"),
 "st_lang": ("Язык интерфейса (после перезапуска)", "Interface language (after restart)"),
 "st_autostart": ("Запускать вместе с Windows", "Start with Windows"),
 "st_tray": ("Закрытие окна сворачивает в трей", "Closing the window minimizes to tray"),
 "st_anim": ("Анимация маскота", "Animate the mascot"),
 "st_pmode": ("При вставке текста", "When pasting text"),
 "pm_ask": ("Всегда показывать окно с результатом", "Always show the preview window"),
 "pm_auto": ("Заменять автоматически, без окна", "Convert automatically, no window"),
 "pm_off": ("Не перехватывать вставку", "Do not intercept pasting"),
 "st_playout": ("Работать при раскладке", "Work on layouts"),
 "pl_latin": ("только латинской (на кириллице «спит»)", "Latin only (sleeps on Cyrillic)"),
 "pl_any": ("любой", "any"),
 "st_typing_on": ("Заменять буквы при наборе (Sh → Ş, Ch → Ç, G' → Ğ, O' → Ö)", "Replace letters while typing (Sh → Ş, Ch → Ç, G' → Ğ, O' → Ö)"),
 "st_tip": ("Показывать подсказку с кнопкой «вернуть старую букву»", "Show a tooltip with an 'undo' button"),
 "st_tip_sec": ("Подсказка видна, сек.", "Tooltip visible, sec."),
 "st_restore": ("Возвращать как было: ссылки, английские и др. иностранные слова", "Restore links, English and other foreign words"),
 "st_pairs": ("Какие буквы заменять", "Letters to replace"),
 "st_hlimit": ("Размер буфера (25–100 текстов)", "History size (25–100 texts)"),
 "st_hpersist": ("Хранить буфер между запусками", "Keep history between launches"),
 "st_outmode": ("Куда сохранять результат", "Save results to"),
 "om_same": ("Рядом с исходным файлом", "Next to the source file"), "om_custom": ("В выбранную папку", "A chosen folder"),
 "st_suffix": ("Суффикс имени файла", "File name suffix"), "st_choose": ("Выбрать…", "Choose…"),
 "tray_show": ("Открыть окно", "Open window"), "tray_enabled": ("Замена букв включена", "Replacement enabled"),
 "tray_typing": ("Замена при наборе", "Replace while typing"), "tray_quit": ("Выход", "Quit"),
 "tray_msg": ("Программа продолжает работать в трее.", "The program keeps running in the tray."),
}


def set_language(lang: str) -> None:
    global _LANG
    _LANG = lang if lang in ("ru", "en") else "en"


def tr(key: str, **kw) -> str:
    pair = S.get(key)
    s = (pair[0] if _LANG == "ru" else pair[1]) if pair else key
    return s.format(**kw) if kw else s


def lang() -> str:
    return _LANG
