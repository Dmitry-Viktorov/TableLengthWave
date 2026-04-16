# TableLengthWave Updater

Этот проект обновляет блок `<TableLengthWave>` в XML-файлах `.rsp`, используя данные из CSV.

## Что делает

Скрипт `update_table_length_wave.py`:

- читает CSV с данными каналов;
- парсит XML `.rsp` файл;
- находит секцию `<TableLengthWave>`;
- полностью заменяет её на новую из CSV;
- сохраняет XML в кодировке `cp1251`.

## Формат CSV

Пример `table_length_wave_template.csv`:

```csv
ChannelNumber,WaveLen,WaveDelta
1,406.880,3.150
2,410.450,4.150
3,414.440,3.920
```

Также поддерживается вариант с заголовками `A`, `B`, `C` и произвольным порядком столбцов.

```csv
A,B,C
1,406.880,3.150
2,410.450,4.150
3,414.440,3.920
```

Скрипт автоматически попытается определить роли столбцов по содержимому:

- числа 300–1200 обычно интерпретируются как `WaveLen`;
- целые последовательности `1,2,3...` — как `ChannelNumber`;
- небольшие числа до ~100 — как `WaveDelta`.
- разделители `,`, `;`, `\t` поддерживаются автоматически.

Если в CSV нет `ChannelNumber`, скрипт сам создаст номера каналов.

## Запуск

Сделайте резервную копию файла и выполните:

```powershell
python update_table_length_wave.py --xml 0041_0306_34728_1_04894_06_gsa.rsp --csv table_length_wave_template.csv --backup
```

Чтобы сохранить результат в новый файл:

```powershell
python update_table_length_wave.py --xml 0041_0306_34728_1_04894_06_gsa.rsp --csv table_length_wave_template.csv --output updated.rsp --backup
```

## Примечания

- При `--backup` создаётся файл `*.rsp.bak`.
- Скрипт работает с XML, где блок находится под `<TableLengthWave>`.
- Если тег `<TableLengthWave>` отсутствует, он будет создан в первом найденном разделе `<Data_Strip>` или в корне документа.
