# Smart-дисплей покупателя — демо

Интерактивный лендинг по презентации `smart_display_presentation_v7.pptx`:
прозрачная матрица **128×64**, три независимых порта, редактор **ESPLED Studio**.

## Онлайн

- Репозиторий: https://github.com/Yadolov25/smart-customer-display-demo
- Страница: https://yadolov25.github.io/smart-customer-display-demo/

## Запуск локально

```bash
python -m http.server 5173
```

Откройте http://127.0.0.1:5173

Файл `index.html` лучше открывать через сервер: картинка бананов рисуется на канвасе.

## Что внутри

- Прозрачное стекло: горят только пиксели, прикассовая зона видна насквозь
- COM1 лампа: `S2 RED_ON`, `S3 RED_BLINK`, `S0 OFF`, жёлтый/зелёный как в тесте экрана
- COM2 чек: JSON и ESC/POS `CLR`, макет «Хлеб / Молоко / ИТОГ 436,80»
- COM3 реклама: `SHOW_SLIDE:bananas`, `START_IDLE` / `STOP_IDLE`, бегущая строка
- ESPLED Studio: POS-терминал, программа рекламы, тест области X/Y/W/H
