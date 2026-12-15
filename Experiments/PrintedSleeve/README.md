# Рисунок на рукаве и удержание кофты

[Отчёт](../../Docs/Reports/PrintedSleeve/README.md) · [Просмотр](REPLAY.txt)

Серия на хосте — `Artifacts/GarmentArchitecture/2026-12-15_13-30-05Z_Anny_A_Printed_Sleeve_and_Weighted_Shirt_Hold`. Нужны локальные данные предшествующих серий и [окружение просмотра рукава](../ElbowMotion/README.md). Из корня проекта создать новый каталог. Расчёт ресурсоёмкий, в исходной серии одновременно запускалось несколько редакторов.

```bash
set -euo pipefail
source Automation/result-directory.sh
w=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Anny_A_Printed_Sleeve_and_Weighted_Shirt_Hold)
o=$(realpath Artifacts/GarmentArchitecture/2026-12-15_13-11-40Z_*)
z=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-43-30Z_*)
b=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-55-12Z_*)
py=.venv-anny/bin/python
export OMP_NUM_THREADS=6 OPENBLAS_NUM_THREADS=1
./Automation/build.sh >"$w/build.log" 2>&1
./Automation/smoke.sh >"$w/smoke.log" 2>&1
g++ -O3 -std=c++17 -fopenmp Automation/tube-check.cpp -o "$w/tube-check"
g++ -O3 -std=c++17 -fopenmp -shared -fPIC Automation/neckline-display.cpp -o "$w/neck-display.so"
g++ -O3 -std=c++17 -shared -fPIC Automation/weighted-plate.cpp -o "$w/plate.so"
"$py" Automation/printed-sleeve.py "$w" "$o" >"$w/print.log" 2>&1
"$py" Automation/arm-reduction.py "$w" "$o" >"$w/proxy.log" 2>&1
"$py" Automation/elbow-view.py "$w" "$o" >"$w/preview.log" 2>&1
python3 Automation/elbow-view-test.py "$w" >"$w/js.log" 2>&1
"$py" Automation/printed-plate.py "$w"
for modes in "Reference Position Quarter" "Bounded Contact Accepted" "AcceptedExtra ContactExtra Firm" "Repeat Stiff100 Stiff116"; do
    ./Automation/weighted-hold.sh "$w" "$z" "$b" $modes || echo "Проверить TRP_STOP и failed.txt"
done
"$py" Automation/weighted-report.py "$w" Reference Quarter Position Bounded Contact Accepted Stiff100 Stiff116 AcceptedExtra Firm ContactExtra Repeat >"$w/checked.log" 2>&1
"$py" Automation/weighted-zones.py "$w"
for width in 100 116; do "$py" Automation/weighted-plate.py "$w" "$width"; done
cp Experiments/PrintedSleeve/REPLAY.txt "$w/README.txt"
(cd "$w"; sha256sum README.txt Anny-A-Print.{html,png} Shirt-{100,116}.png >SHA256SUMS; tar -czf "TRP-$(basename "$w").tar.gz" README.txt SHA256SUMS Anny-A-Print.{html,png} Shirt-{100,116}.png)
```

Отрицательный результат UE с TRP_SHIRT_LIMIT unresolved ожидаем в части опытов. В таком случае проверять только принятые кадры partial.raw, начиная с нулевого, незавершённый подшаг в статистику не входит. В завершённом опыте ожидается 391 кадр belt.raw с удержанием позы 90 до шага 390, все 1 560 подшагов проверяются на пределы решателем. Офлайн-проверка работает по целым кадрам. Не сравнивать абсолютные числа проблемных кадров между обрывком и полной записью без поправки на длину.

В ранней таблице анализатор открыл hits.csv до окончания записи. В итоговом варианте запись публикуется атомарно, а weighted-report.py повторно вычисляет пары по файлу геометрии, сверяет с завершённым CSV и проверяет наличие последнего кадра. Каталог checked хранит проверку с ключом по контрольной сумме записи в пределах данной серии. Таблица early-incomplete.csv исключена. На исходном хосте эти проверки для отдельных результатов выполнялись сразу по завершении соответствующих процессов.

В таблице зон width — условный индекс ширины (100 для 80 см, 116 для 92,8 см). Для пар складок столбцы панелей относятся ко второму треугольнику, either_distal проверяет оба. Для повторов время окончания и сходимость могут различаться. Изображения требуют полных записей тех режимов, которые на них сравниваются.
