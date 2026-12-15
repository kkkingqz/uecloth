# Управляемая контактная поверхность Anny A

[Итоги](../../Docs/Reports/LiveCollider/README.md) · [Проверка на втором ПК](REPLAY.txt)

Прогон 15 декабря 2026 года в `Artifacts/GarmentArchitecture/2026-12-15_13-45-53Z_Anny_A_Live_348_Sleeve_Support_and_Torso`. Ниже команды из корня TRP для повторения в новом каталоге. Нужны локальные входы [предыдущей серии](../PrintedSleeve/README.md). UE 5.9.0, Linux x64, без графики. Сохранить логи каждой попытки. В исходной серии сборка модуля и smoke выполнялись также после изменений каждого из трёх стендов. Для повторения достаточно финального модуля.

```bash
set -euo pipefail
source Automation/result-directory.sh
j=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Anny_A_Live_348_Sleeve_Support_and_Torso)
w=$(realpath Artifacts/GarmentArchitecture/2026-12-15_13-30-05Z_*)
o=$(realpath Artifacts/GarmentArchitecture/2026-12-15_13-11-40Z_*)
z=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-43-30Z_*)
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
m="$base/Shirts/A"
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
py=.venv-anny/bin/python
./Automation/build.sh >"$j/build.log" 2>&1
./Automation/smoke.sh >"$j/smoke.log" 2>&1
g++ -O3 -fopenmp -std=c++17 Automation/tube-check.cpp -o "$j/tube-check"
g++ -O3 -fopenmp -std=c++17 -shared -fPIC Automation/neckline-display.cpp -o "$j/neck-display.so"
for run in full reduced repeat;do
    dst="$j/$run/arm"
    mkdir -p "$dst"
    cp "$o"/arm/*.{bin,npz} "$dst/"
    grep -E '^name|-T2,' "$o/arm/trials.csv" >"$dst/trials.csv"
    flag=half
    if [[ $run == full ]]; then flag=full;fi
    ./Automation/elbow-tissue.sh "$j/$run" "$flag"
done
"$py" Automation/live-arm.py "$j" "$o" >"$j/arm.log"
"$py" Automation/elbow-view.py "$j" --live >"$j/preview.log"
/usr/bin/python3 Automation/elbow-view-test.py "$j" >"$j/test-view.log"

mkdir "$j/cut-tools"
cp "$z/grid"/{place.so,inspect} "$j/cut-tools/"
./Automation/live-cuts.sh "$j" "$grid" 100 >"$j/cuts.log" 2>&1
./Automation/live-support.sh "$j" "$z" "$w" "$base" "$cuff" 100 120 Shoulder Torso Sleeve Wrist
./Automation/live-support.sh "$j" "$z" "$w" "$base" "$cuff" 100 120 Control
for run in Short Open;do
    ./Automation/live-support.sh "$j" "$j/$run" "$w" "$base" "$cuff" 100 120 "$run"
done
for width in 100 116;do
    ./Automation/live-support.sh "$j" "$z" "$w" "$base" "$cuff" "$width" 300 Sleeve Both
done
"$py" Automation/live-support-report.py "$j" "$w" >"$j/shirts.log"
"$py" Automation/forearm-input.py "$grid/A/width-100/Anny.zones" "$m" "$j/waist.bin" waist >"$j/input.log"
./Automation/tissue-bench.sh "$m/Anny.trp" -TRPWaistLayer "-TRPWaistData=$j" >"$j/waist.path"
"$py" Automation/live-waist.py "$j" >"$j/waist.log"
g++ -O3 -std=c++17 -shared -fPIC Automation/weighted-plate.cpp -o "$j/plate.so"
"$py" Automation/live-plates.py "$j" "$w" >"$j/plates.log"
cp "$j/Anny-A-Live.html" "$j/Review/"

orig=$(realpath Artifacts/GarmentArchitecture/2026-12-15_13-02-19Z_*/forearm.bin)
echo "$orig" >"$j/forearm-origin.txt"
for run in forearm forearm-repeat;do
    ./Automation/tissue-bench.sh "$m/Anny.trp" -TRPForearmLayer "-TRPForearmData=$orig" >"$j/$run.path"
done
"$py" Automation/live-regression.py "$j" >"$j/regression.log" 2>&1
```

Каждый режим кофты получает свой каталог и запускается параллельно с остальными режимами одного вызова. Файлы *.path указывают на логи и записи отдельных запусков. Варианты параметра TRPReinforce складываются из 1 для корпуса, 2 для рукавов и 4 для края. Расчётные прогоны объединяют одни и те же стандартные выкройки и ткань sport. Отдельные варианты Short и Open изменяют именно выкройку. Ограничители растяжения, функционал карты жёсткости и критерии проекта не изменены.

Архив для второго ПК лежит в основном каталоге серии рядом с файлом .sha256. Проверенная контрольная сумма SHA-256 для TRP_Anny_A_2026-12-15_13-45-53Z_LiveCollider.tar.gz равна `23d53420e950fa022deee469117ba0d50af30120ab26786b42def344d774b3fa`. Для запуска на этом хосте достаточно открыть Review/index.html.
