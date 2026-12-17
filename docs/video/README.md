# Обучающее видео: Smart-дисплей покупателя

Готовый файл: **`smart-display-tutorial.mp4`**

| Параметр | Значение |
|---|---|
| Длительность | 3 мин 53 с |
| Видео | 1920 × 1080, 30 fps, H.264 |
| Звук | AAC 48 кГц, моно, −16 LUFS |
| Голос | `ru-RU-SvetlanaNeural` (женский, Microsoft Edge TTS), темп −4 % |
| Субтитры | `subtitles-ru.srt` |
| Обложка | `thumbnail.jpg` |
| Озвучка отдельно | `narration.mp3` |

## Главы

| Время | Глава | Что показано |
|---|---|---|
| 0:00 | Введение | Титульный экран, три режима |
| 0:17 | Знакомство | Макет, 128 × 64, STM32 и три COM-порта |
| 0:41 | Три режима | Карточки лампы, чека и рекламы |
| 1:07 | Демонстрация | Сценарий кассы: реклама → чек → вторая позиция → вызов старшего → реклама |
| 1:35 | Сигнальная лампа | S2 / S3 / S0, заливка области X, Y, W, H |
| 2:02 | Дисплей чека | Добавление товаров, JSON, CLR, ESC/POS |
| 2:26 | Реклама | SHOW_SLIDE, START_IDLE, STOP_IDLE, бегущая строка |
| 2:45 | USB CDC-терминал | Команды на трёх виртуальных портах |
| 3:05 | ESPLED Studio Lite | POS-терминал, программа, тест экрана |
| 3:32 | Финал | Переключение RU / EN и ссылка на демо |

## Как пересобрать

```powershell
pip install edge-tts playwright
python -m playwright install ffmpeg
python scripts/build_tutorial_video.py
```

Скрипт сам поднимает локальный статический сервер (или использует `TUTORIAL_BASE_URL`),
записывает главы в headless Chrome, синхронизирует их по цветовой метке, добавляет
титры глав и собирает MP4. Нужен установленный Chrome.

Полезные режимы:

```powershell
python scripts/build_tutorial_video.py --cards-only      # только титры и обложка
python scripts/build_tutorial_video.py --preview lamp    # одна глава
python scripts/build_tutorial_video.py --only ads,studio # перезаписать выбранные главы
python scripts/build_tutorial_video.py --force           # всё заново
```

Промежуточные файлы и кэш озвучки лежат в `.tmp/tutorial/` и в репозиторий не попадают.

> Видео демонстрирует интерактивный макет интерфейса. Это не прошивка контроллера.
