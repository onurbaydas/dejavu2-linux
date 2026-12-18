#!/usr/bin/env bash
set -euo pipefail

# End-to-end DejaVu2 installer & configurator for Linux (Flatpak Bottles)
# Supports both DejaVu2.zip archive and extracted DejaVu2/ folder.
# Usage: ./scripts/setup_bottles.sh [/path/to/DejaVu2.zip_or_dir] [--lang tr|en] [--res 1600x900] [--music 0.000] [--sfx 1]

SOURCE_PATH=""
GAME_LANG="tr"
GAME_RES="1600x900"
MUSIC_VOL="0.000"
SFX_VOL="1"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --lang)
            GAME_LANG="${2:-tr}"
            shift 2
            ;;
        --res|--resolution)
            GAME_RES="${2:-1600x900}"
            shift 2
            ;;
        --music)
            MUSIC_VOL="${2:-0.000}"
            shift 2
            ;;
        --sfx)
            SFX_VOL="${2:-1}"
            shift 2
            ;;
        -h|--help)
            echo "Usage / Kullanım: $0 [/path/to/DejaVu2.zip | /path/to/DejaVu2] [--lang tr|en] [--res 1600x900] [--music 0.000] [--sfx 1]"
            exit 0
            ;;
        *)
            SOURCE_PATH="$1"
            shift
            ;;
    esac
done

if [[ -z "$SOURCE_PATH" ]]; then
    if [[ -d "$HOME/Desktop/DejaVu2" ]]; then
        SOURCE_PATH="$HOME/Desktop/DejaVu2"
    elif [[ -f "$HOME/Desktop/DejaVu2.zip" ]]; then
        SOURCE_PATH="$HOME/Desktop/DejaVu2.zip"
    elif [[ -f "$HOME/Downloads/DejaVu2.zip" ]]; then
        SOURCE_PATH="$HOME/Downloads/DejaVu2.zip"
    else
        SOURCE_PATH="$HOME/Desktop/DejaVu2.zip"
    fi
fi

if [[ ! -e "$SOURCE_PATH" ]]; then
    echo "[ERROR / HATA] Archive or folder not found / Arşiv veya klasör bulunamadı: $SOURCE_PATH"
    echo "Usage / Kullanım: $0 /path/to/DejaVu2.zip [--lang tr|en] [--res 1600x900]"
    exit 1
fi

WIDTH="${GAME_RES%x*}"
HEIGHT="${GAME_RES#*x}"

BOTTLE_NAME="DejaVu2"
BASE_RUNNER="soda-11.0-10"
CUSTOM_RUNNER="soda-11.0-10-dejavu2"
BOTTLES_REF="com.usebottles.bottles/x86_64/stable"
BOTTLES_DATA="$HOME/.var/app/com.usebottles.bottles/data/bottles"
BOTTLE_DIR="$BOTTLES_DATA/bottles/$BOTTLE_NAME"
GAME_DIR="$BOTTLE_DIR/drive_c/Program Files (x86)/DejaVu2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> [1/6] Preparing custom Wine runner / Özel Wine runner hazırlanıyor ($CUSTOM_RUNNER)..."
python3 "$SCRIPT_DIR/patch_wine_runner.py" \
    --runners-dir "$BOTTLES_DATA/runners" \
    --source-runner "$BASE_RUNNER" \
    --target-runner "$CUSTOM_RUNNER" \
    --bottle-dir "$BOTTLE_DIR"

if [[ ! -d "$BOTTLE_DIR" ]]; then
    echo "==> [2/6] Creating '$BOTTLE_NAME' gaming bottle / '$BOTTLE_NAME' oyun ortamı oluşturuluyor..."
    flatpak run --command=bottles-cli "$BOTTLES_REF" new \
        --bottle-name "$BOTTLE_NAME" \
        --environment gaming \
        --arch win64 \
        --runner "$CUSTOM_RUNNER"
else
    echo "==> [2/6] Bottle '$BOTTLE_NAME' already exists, updating / mevcut ortam güncelleniyor..."
fi

cp "$BOTTLES_DATA/runners/$CUSTOM_RUNNER/lib/wine/i386-windows/bcrypt.dll" "$BOTTLE_DIR/drive_c/windows/syswow64/bcrypt.dll"
cp "$BOTTLES_DATA/runners/$CUSTOM_RUNNER/lib/wine/i386-windows/kernelbase.dll" "$BOTTLE_DIR/drive_c/windows/syswow64/kernelbase.dll"

echo "==> [3/6] Installing DejaVu2 client into Bottle drive_c / Oyun dosyaları drive_c içine kopyalanıyor..."
mkdir -p "$GAME_DIR"
if [[ -d "$SOURCE_PATH" ]]; then
    rsync -a --exclude='.xdp-*' "$SOURCE_PATH/" "$GAME_DIR/"
    # Recover any interrupted Flatpak XDG Document Portal (.xdp-*) patch files
    shopt -s nullglob dotglob
    for xdp in "$SOURCE_PATH"/.xdp-*; do
        base="$(basename "$xdp")"
        real="${base#.xdp-}"
        real="${real%-??????}"
        if [[ -n "$real" && "$real" != "$base" ]]; then
            cp -f "$xdp" "$GAME_DIR/$real"
        fi
    done
    shopt -u nullglob dotglob
elif [[ -f "$SOURCE_PATH" ]]; then
    TMP_EXTRACT="$(mktemp -d)"
    unzip -q "$SOURCE_PATH" -d "$TMP_EXTRACT"
    if [[ -d "$TMP_EXTRACT/DejaVu2" ]]; then
        rsync -a "$TMP_EXTRACT/DejaVu2/" "$GAME_DIR/"
    else
        rsync -a "$TMP_EXTRACT/" "$GAME_DIR/"
    fi
    rm -rf "$TMP_EXTRACT"
fi

chmod +x "$GAME_DIR/Dejavu2.exe" "$GAME_DIR/config.exe" "$GAME_DIR/metin2client.bin" 2>/dev/null || true

echo "==> [4/6] Configuring Tahoma fonts, locale ($GAME_LANG), windowed mode ($GAME_RES), IME & audio..."
SFONTS="$BOTTLES_DATA/runners/$CUSTOM_RUNNER/share/wine/fonts"
cp "$SFONTS/tahoma.ttf" "$SFONTS/tahomabd.ttf" "$BOTTLE_DIR/drive_c/windows/Fonts/"
chmod 644 "$BOTTLE_DIR/drive_c/windows/Fonts/"*.ttf "$BOTTLE_DIR/drive_c/windows/Fonts/"*.TTF 2>/dev/null || true

if [[ "$GAME_LANG" == "en" ]]; then
    printf '10002 1252 en\r\n' > "$GAME_DIR/locale.cfg"
    SYS_LOCALE="en_US.UTF-8"
else
    printf '10012 1254 tr\r\n' > "$GAME_DIR/locale.cfg"
    SYS_LOCALE="tr_TR.UTF-8"
fi

# Configure Windowed Mode, Default Win32 IME (fixes Wayland/XWayland keyboard focus & input), and muted BGM
printf "WIDTH\t\t\t\t\t\t%s\r\nHEIGHT\t\t\t\t\t\t%s\r\nBPP\t\t\t\t\t\t32\r\nFREQUENCY\t\t\t\t\t60\r\nSOFTWARE_CURSOR\t\t\t0\r\nOBJECT_CULLING\t\t\t\t1\r\nVISIBILITY\t\t\t\t\t3\r\nMUSIC_VOLUME\t\t\t\t%s\r\nVOICE_VOLUME\t\t\t\t%s\r\nGAMMA\t\t\t\t\t\t3\r\nIS_SAVE_ID\t\t\t\t\t0\r\nSAVE_ID\t\t\t\t\t0\r\nPRE_LOADING_DELAY_TIME\t\t20\r\nDECOMPRESSED_TEXTURE\t\t0\r\nWINDOWED\t\t\t\t1\r\nSNOW_MODE\t\t\t\t0\r\nNIGHT_MODE\t\t\t0\r\nUSE_DEFAULT_IME\t\t1\r\nSOFTWARE_TILING\t\t0\r\nSHADOW_LEVEL\t\t\t3\r\n\r\n" \
    "$WIDTH" "$HEIGHT" "$MUSIC_VOL" "$SFX_VOL" > "$GAME_DIR/metin2.cfg"

echo "==> [5/6] Configuring Bottles programs, take_focus & WINEARCH=wow64 (PE-WoW64)..."
flatpak run --command=bottles-cli "$BOTTLES_REF" edit -b "$BOTTLE_NAME" --params take_focus:true >/dev/null 2>&1 || true
flatpak run --command=bottles-cli "$BOTTLES_REF" add \
    -b "$BOTTLE_NAME" -n "DejaVu2" -p 'C:\Program Files (x86)\DejaVu2\Dejavu2.exe' || true
flatpak run --command=bottles-cli "$BOTTLES_REF" add \
    -b "$BOTTLE_NAME" -n "DejaVu2 Config" -p 'C:\Program Files (x86)\DejaVu2\config.exe' || true

python3 - "$BOTTLE_DIR/bottle.yml" "$CUSTOM_RUNNER" "$SYS_LOCALE" << 'PYEOF'
import sys, re

yml_path, runner, sys_locale = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(yml_path, "r", encoding="utf-8").read()

text = re.sub(r"^Runner:.*$", f"Runner: {runner}", text, flags=re.M)
text = re.sub(r"^(\s+take_focus:\s*)false\s*$", r"\1true", text, flags=re.M)
if "Environment_Variables: {}" in text:
    text = text.replace(
        "Environment_Variables: {}",
        f"Environment_Variables:\n    LANG: {sys_locale}\n    LC_ALL: {sys_locale}",
    )
text = re.sub(
    r"^(\s+arguments:\s*)''\s*$",
    r"\1WINEARCH=wow64 %command%",
    text,
    flags=re.M,
)
open(yml_path, "w", encoding="utf-8").write(text)
PYEOF

echo "==> [6/6] Extracting game icon & creating Desktop shortcut / Masaüstü kısayolu oluşturuluyor..."
ICON_DIR="$BOTTLE_DIR/icons"
mkdir -p "$ICON_DIR"

if command -v wrestool >/dev/null 2>&1 && command -v icotool >/dev/null 2>&1; then
    wrestool -x -t 14 "$GAME_DIR/Dejavu2.exe" > "$ICON_DIR/launcher.ico" 2>/dev/null || true
    icotool -x -o "$ICON_DIR" "$ICON_DIR/launcher.ico" 2>/dev/null || true
fi
if [[ -z "$(ls "$ICON_DIR"/*.png 2>/dev/null || true)" ]]; then
    unzip -p "$GAME_DIR/Dejavu2.exe" TorrentPatch.ico > "$ICON_DIR/patch.ico" 2>/dev/null || true
    if command -v icotool >/dev/null 2>&1; then
        icotool -x -o "$ICON_DIR" "$ICON_DIR/patch.ico" 2>/dev/null || true
    fi
fi

BEST_PNG="$(ls -S "$ICON_DIR"/*.png 2>/dev/null | head -n 1 || true)"
if [[ -n "$BEST_PNG" ]]; then
    mv "$BEST_PNG" "$ICON_DIR/dejavu2.png"
    find "$ICON_DIR" -maxdepth 1 -type f ! -name "dejavu2.png" -delete
fi

DESKTOP_FILE="$HOME/Desktop/DejaVu2.desktop"
APP_DESKTOP_FILE="$HOME/.local/share/applications/DejaVu2.desktop"
mkdir -p "$HOME/.local/share/applications"

cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Name=DejaVu2
Comment=DejaVu2 MMORPG
Exec=flatpak run --command=bottles-cli $BOTTLES_REF run -b $BOTTLE_NAME -p "DejaVu2"
Icon=$ICON_DIR/dejavu2.png
Terminal=false
Type=Application
Categories=Game;
StartupNotify=true
EOF
chmod +x "$DESKTOP_FILE"
cp -f "$DESKTOP_FILE" "$APP_DESKTOP_FILE"
chmod +x "$APP_DESKTOP_FILE"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

# If installed from an extracted folder outside Bottles, replace external copy with shortcut
# so clicking inside that folder never triggers Flatpak XDG Document Portal (.xdp-*) errors
if [[ -d "$SOURCE_PATH" && "$(realpath "$SOURCE_PATH")" != "$(realpath "$GAME_DIR")" ]]; then
    find "$SOURCE_PATH" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
    cp -f "$DESKTOP_FILE" "$SOURCE_PATH/DejaVu2.desktop"
    chmod +x "$SOURCE_PATH/DejaVu2.desktop"
fi

echo ""
echo "[DONE / TAMAMLANDI] DejaVu2 is ready! Launch it from the Desktop shortcut (DejaVu2) or Bottles."

