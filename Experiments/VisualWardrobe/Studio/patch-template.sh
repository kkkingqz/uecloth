#!/usr/bin/env bash
# TRP Linux x86-64. Run in Linux/ next to Anny.sh, or supply its path.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
script=$(realpath -e -- "${BASH_SOURCE[0]}")
action=apply
if [[ ${1:-} == --rollback ]]; then action=rollback; shift; fi
if [[ ${1:-} == --help ]]; then
    printf '%s\n' 'Запуск из папки с Anny.sh' 'bash patch.sh [--rollback] [путь/к/Linux]'
    exit 0
fi
(( $# < 2 )) || fail 'Укажите только путь к каталогу Linux.'
cd -- "${1:-.}"
if [[ ! -f Anny.sh && -f Linux/Anny.sh ]]; then cd Linux; fi
bin=TRP/Binaries/Linux/TRP
backup=.trp-@BASE@-before-@NEW@
[[ -f Anny.sh && -f Room/V12.txt && -f "$bin" && -f build-info.txt && -f SHA256SUMS ]] ||
    fail 'Укажите каталог Linux с Anny.sh из распакованной В12.'
for path in TRP TRP/Binaries TRP/Binaries/Linux "$bin" build-info.txt SHA256SUMS "$backup"; do
    [[ ! -L "$path" ]] || fail "Символическая ссылка вместо файла или каталога $path"
done
for cmd in sha256sum mktemp flock; do
    command -v "$cmd" >/dev/null || fail "Не найдена команда $cmd"
done
exec 9<.
flock -n 9 || fail 'Другая установка уже идёт.'
hash() { local h; h=$(sha256sum < "$1") || return 1; printf '%s' "${h%% *}"; }
old=(@OLD_HASHES@)
new=(@NEW_HASHES@)
paths=("$bin" build-info.txt SHA256SUMS)
names=(TRP build-info.txt SHA256SUMS)
before=0
after=0
for i in 0 1 2; do
    value=$(hash "${paths[i]}")
    case "$value" in
        "${old[i]}") before=$((before+1));;
        "${new[i]}") after=$((after+1));;
        *) fail "Неподходящая сборка или изменён файл ${paths[i]}. Нужна В12 @BASE@.";;
    esac
done
if [[ $action == apply && $after == 3 ]]; then echo 'Патч @NEW@ уже установлен.'; exit 0; fi
if [[ $action == rollback && $before == 3 ]]; then echo 'Уже установлена исходная В12 @BASE@.'; exit 0; fi

stage=$(mktemp -d ./.trp-@NEW@.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 130' INT TERM HUP
if [[ ! -e "$backup" ]]; then
    [[ $before == 3 ]] || fail 'Нет резервной копии для отката.'
    mkdir "$stage/backup"
    for i in 0 1 2; do
        cp --reflink=auto -p -- "${paths[i]}" "$stage/backup/${names[i]}"
    done
    mv -T -- "$stage/backup" "$backup"
fi
for i in 0 1 2; do
    save="$backup/${names[i]}"
    [[ -f "$save" && ! -L "$save" && $(hash "$save") == "${old[i]}" ]] ||
        fail "Нарушена целостность резервной копии $save"
done

if [[ $action == rollback ]]; then
    expected=("${old[@]}")
    for name in "${names[@]}"; do cp --reflink=auto -p -- "$backup/$name" "$stage/$name"; done
else
    expected=("${new[@]}")
    for cmd in base64 zstd sed; do command -v "$cmd" >/dev/null || fail "Установите $cmd"; done
    echo 'Применяю исправление покрытия В12…'
    sed '1,/^__TRP_ZSTD_DELTA__$/d' "$script" | base64 -d |
        zstd -dq --long=29 --patch-from="$backup/TRP" -o "$stage/TRP" -
    chmod --reference="$backup/TRP" "$stage/TRP"
    sed '1c\@BUILD_ID@' "$backup/build-info.txt" > "$stage/build-info.txt"
    sed "s/^${old[0]}  /${new[0]}  /; s/^${old[1]}  /${new[1]}  /" "$backup/SHA256SUMS" > "$stage/SHA256SUMS"
fi
for i in 0 1 2; do
    [[ $(hash "$stage/${names[i]}") == "${expected[i]}" ]] ||
        fail "Ошибка SHA-256 для ${names[i]}. Текущие файлы сохранены."
done
# Each rename is local. A second invocation also recovers an interrupted sequence.
for i in 0 1 2; do mv -fT -- "$stage/${names[i]}" "${paths[i]}"; done
if [[ $action == rollback ]]; then
    echo 'Восстановлена В12 @BASE@.'
else
    echo "Установлена В12 @NEW@. Копия исходных файлов в $backup."
fi
exit 0
__TRP_ZSTD_DELTA__
