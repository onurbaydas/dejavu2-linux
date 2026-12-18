# DejaVu2 on Linux (Bottles, Wine PE-WoW64 & DXVK Direct3D 8 Compatibility Guide)

**[English](#english) | [Türkçe](#türkçe)**

---

<a id="english"></a>

## English

This repository provides a complete technical root-cause analysis and automated setup toolkit for running **DejaVu2** (a 32-bit Direct3D 8 oldschool Metin2 MMORPG client with `TorrentPatch` updater and modern Windows runtime checks) natively on **Linux** via **Flatpak Bottles**, **Wine 11 (`soda-11.0-10`)**, and **DXVK 3.x (`d3d8.dll` -> Vulkan)** — without a Virtual Machine or Windows dual-boot.

### Root Causes & Fixes

Running `DejaVu2` out of the box on a modern Linux Wayland desktop fails across five distinct layers. Below is the diagnosis and fix for each layer:

```mermaid
flowchart TD
    A["1. TorrentPatch Failure (pack/locale_tr.eix.lz / .xdp-* files)"] -->|"Fix: Native Bottle drive_c Path (Bypass Flatpak Doc Portal FUSE)"| B["2. 32-bit PEB & Direct3D 8 Rendering"]
    B -->|"Fix: WINEARCH=wow64 (PE-WoW64) + DXVK d3d8.dll"| C["3. Keyboard Not Typing on Wayland/XWayland"]
    C -->|"Fix: WINDOWED 1 + USE_DEFAULT_IME 1 + take_focus: true"| D["4. Missing Glyphs (□□□□□) & Wine CNG/Thread Stubs"]
    D -->|"Fix: Tahoma TTF + CP1254/CP1252 + Patched bcrypt.dll & kernelbase.dll"| E["Stable Native Gameplay on Linux"]
```

#### 1. `TorrentPatch` Download Failure (`Dosya yaratılamıyor - pack/locale_tr.eix.lz` & `.xdp-*` Temp Files)
* **Symptom:** Launching `Dejavu2.exe` directly from an extracted folder on `~/Desktop/DejaVu2` via Flatpak Bottles leaves `.xdp-ChatTranslator_*.pak-*` and `.xdp-metin2client.bin-*` files behind and aborts with `Dosya açılamadı / Dosya yaratılamıyor` on `pack/locale_tr.eix.lz`.
* **Root Cause:** When Flatpak Bottles opens an executable outside its sandbox via the file chooser, it accesses the directory through the **XDG Document Portal (`xdg-document-portal`)** FUSE mount (`/run/user/$UID/doc/...`), which grants access to the selected binary rather than unrestricted atomic file replacement in subdirectories like `pack/`. Staging writes accumulate as `.xdp-<filename>-XXXXXX` and fail on rename.
* **Fix:** `scripts/setup_bottles.sh` installs the client directly inside the Bottle's native filesystem (`drive_c/Program Files (x86)/DejaVu2`) — and automatically recovers any existing `.xdp-*` downloads so ~630 MB of patch data does not need to be re-downloaded.

#### 2. 64-bit PEB Access (`WINEARCH=wow64`) & Direct3D 8 -> Vulkan (`d3d8.dll`)
* **Symptom:** Legacy 32-bit `WINEARCH=win64` processes run under 32-bit `i386-unix/ntdll.so` where `gs:[0x60]` points to 32-bit `glibc` TLS instead of a 64-bit Windows `PEB64`, and legacy `wined3d` OpenGL D3D8 translation suffers from poor frame pacing.
* **Fix:** Launch with Wine 11's **64-bit PE-WoW64** mode (`arguments: WINEARCH=wow64 %command%` in `bottle.yml`) alongside Bottles' **DXVK 3.x** (`d3d8.dll` -> `d3d9.dll` -> Vulkan), giving native Vulkan swapchain performance and genuine 64-bit `TEB64`/`PEB64` layout.

#### 3. Keyboard Input Not Registering on Wayland / XWayland (`klavye basmıyor`)
* **Symptom:** Mouse clicks work on the login screen, but pressing keys on the keyboard types nothing into the ID/Password fields.
* **Root Cause:**
  1. Without `WINDOWED 1` in `metin2.cfg`, the client starts in exclusive fullscreen (`WINDOWED 0`), creating an undecorated `WS_POPUP` XWayland window. On multi-monitor Wayland compositors (e.g. KDE Plasma `kwin_wayland`), undecorated `WS_POPUP` windows with ICCCM Globally Active focus (`WM_HINTS.input = False`) frequently fail to receive X11 `InputFocus`, causing `DirectInput8` (`DISCL_FOREGROUND`) keyboard acquisition to fail.
  2. The classic `python22.dll` client engine defaults to `USE_DEFAULT_IME 0` (custom internal IME), whereas `USE_DEFAULT_IME 1` routes character input cleanly through standard Win32 `WM_CHAR` / `Imm32`.
* **Fix:** `scripts/setup_bottles.sh` pre-configures `metin2.cfg` with `WINDOWED 1` (default `1600x900`), `USE_DEFAULT_IME 1`, and enables `take_focus: true` on the Bottle.

#### 4. Missing Fonts (`□□□□□`) & Wine `bcrypt.dll` / `kernelbase.dll` Completeness
* **Fix:**
  * Copies `tahoma.ttf` and `tahomabd.ttf` into `drive_c/windows/Fonts/` and configures Turkish (`10012 1254 tr` / `tr_TR.UTF-8`) or English (`10002 1252 en` / `en_US.UTF-8`) locale settings.
  * `scripts/patch_wine_runner.py` hardlink-clones `soda-11.0-10` into `soda-11.0-10-dejavu2` (zero extra disk usage, leaving other bottles untouched) and implements `KDF_SECRET_APPEND` (`BufferType == 2`) in 32-bit `bcrypt.dll` plus `QueryThreadCycleTime` in 32-bit `kernelbase.dll` to prevent ~2m45s silent session timeouts.

---

### Quick Start (English)

#### Prerequisites
* Linux (`x86_64`)
* Flatpak **Bottles** (`com.usebottles.bottles`) with the **`soda-11.0-10`** runner installed inside Bottles
* `python3`, `unzip`, `rsync`, and GNU `binutils` (`as`, `objcopy`, `objdump`)
* Optional (for high-res `.desktop` icon extraction): `icoutils` (`wrestool`, `icotool`)
* Downloaded `DejaVu2.zip` (or extracted `DejaVu2/` directory)

#### Automated Installation

```bash
git clone https://github.com/onurbaydas/dejavu2-linux.git
cd dejavu2-linux
chmod +x scripts/setup_bottles.sh

# Default (Turkish locale, 1600x900 windowed, muted BGM, low SFX):
./scripts/setup_bottles.sh ~/Desktop/DejaVu2.zip

# Custom resolution & English locale:
./scripts/setup_bottles.sh ~/Desktop/DejaVu2.zip --lang en --res 1920x1080 --music 0.000 --sfx 1
```

> **Important:** Always launch the game from the **`DejaVu2` Desktop shortcut** (`~/Desktop/DejaVu2.desktop`) or directly inside **Bottles -> `DejaVu2`**, rather than opening `Dejavu2.exe` from an external folder in your file manager.

#### Audio Tip (Balancing Game Volume Alongside Discord / Voice Chat)
On PipeWire / PulseAudio, you can lower DejaVu2's application stream independently of Discord/TeamSpeak (PipeWire remembers this level across restarts):
```bash
SINK_ID=$(pactl list sink-inputs | awk '/Sink Input #/{id=substr($3,2)} /Metin2 Private server/{print id; exit}')
[[ -n "$SINK_ID" ]] && pactl set-sink-input-volume "$SINK_ID" 15%
```

---
---

<a id="türkçe"></a>

## Türkçe

Bu depo, **DejaVu2** (Direct3D 8 tabanlı klasik oldschool Metin2 PvP istemcisini ve `TorrentPatch` güncelleyicisini) **Linux** üzerinde sanal makineye (VM) veya Windows dual-boot kurulumuna ihtiyaç duymadan; **Flatpak Bottles**, **Wine 11 (`soda-11.0-10`)** ve **DXVK 3.x (`d3d8.dll` -> Vulkan)** kullanarak doğrudan ve stabil şekilde çalıştırmak için hazırlanan teknik analiz rehberini ve otomatik kurulum araçlarını içerir.

### Karşılaşılan Sorunlar, Kök Nedenler ve Çözümler

Modern Linux (özellikle KDE Plasma / GNOME Wayland) masaüstünde oyun varsayılan ayarlarla açıldığında 5 farklı katmanda hata alınmaktadır:

#### 1. `TorrentPatch` Güncelleme Hatası (`Dosya yaratılamıyor - pack/locale_tr.eix.lz` ve `.xdp-*` Dosyaları)
* **Belirti:** Masaüstüne çıkarılmış `~/Desktop/DejaVu2/Dejavu2.exe` dosyası Flatpak Bottles üzerinden çalıştırıldığında klasörde `.xdp-ChatTranslator_*.pak-*` ve `.xdp-metin2client.bin-*` geçici dosyaları birikir ve yama `pack/locale_tr.eix.lz` aşamasında **`Dosya açılamadı / Dosya yaratılamıyor`** hatasıyla durur.
* **Kök Neden:** Flatpak içindeki Bottles, kendi `drive_c` dizini dışındaki bir `.exe` seçildiğinde klasöre **XDG Document Portal (`xdg-document-portal`)** FUSE bağlama noktası (`/run/user/$UID/doc/...`) üzerinden kısıtlı izinle erişir. Portal alt dizinlerdeki (`pack/`) mevcut dosyaların atomik olarak üzerine yazılmasına izin vermediği için indirilen dosyalar `.xdp-*` olarak kalır.
* **Çözüm:** `scripts/setup_bottles.sh`, oyunu doğrudan Bottle'ın kendi yerel dosya sistemine (`drive_c/Program Files (x86)/DejaVu2`) kurar; ayrıca daha önce yarım kalmış `.xdp-*` dosyaları varsa otomatik kurtararak ~630 MB yamanın baştan indirilmesini önler.

#### 2. 64-bit PE-WoW64 (`WINEARCH=wow64`) ve Direct3D 8 -> Vulkan (`d3d8.dll`)
* **Kök Neden:** Varsayılan `WINEARCH=win64` kipinde 32-bit istemciler eski `i386-unix/ntdll.so` üzerinde çalışır (`gs:[0x60]` gerçek 64-bit `PEB64` yerine 32-bit `glibc` TLS yapısını gösterir) ve eski OpenGL `wined3d` çevirisi düşük performans verir.
* **Çözüm:** `bottle.yml` başlatma parametrelerine `WINEARCH=wow64 %command%` eklenerek istemci Wine 11'in yeni nesil 64-bit **PE-WoW64** mimarisinde çalıştırılır; Bottles içindeki **DXVK 3.x (`d3d8.dll`)** ile Direct3D 8 çağrıları doğrudan Vulkan'a çevrilir.

#### 3. Klavyenin Yazmaması (`klavye basmıyor`) ve Pencere Modu Odak Sorunu
* **Belirti:** Giriş ekranında fare tıklamaları çalışır ancak kullanıcı adı / şifre kutularına klavyeden hiçbir harf yazılamaz.
* **Kök Neden:**
  1. `metin2.cfg` içinde `WINDOWED 1` tanımlı olmadığında oyun tam ekran (`WINDOWED 0`, çerçevesiz `WS_POPUP`) açılır. Çoklu monitör Wayland (ör. KDE Plasma `kwin_wayland` + XWayland) ortamlarında çerçevesiz `WS_POPUP` pencereler X11 klavye odağını (`InputFocus`) alamaz ve `DirectInput8` (`DISCL_FOREGROUND`) klavyeyi yakalayamaz.
  2. Klasik `python22.dll` istemci motorunda `USE_DEFAULT_IME 0` (dahili IME) yerine `USE_DEFAULT_IME 1` (standart Win32 `WM_CHAR` / `Imm32` girdisi) kullanılması Wine altında çok daha kararlı çalışır.
* **Çözüm:** Kurulum betiği ilk açılıştan önce `metin2.cfg` dosyasını **`WINDOWED 1`** (varsayılan `1600x900`), **`USE_DEFAULT_IME 1`** ve Bottle **`take_focus: true`** ayarlarıyla oluşturur.

#### 4. Font / Türkçe Karakter Desteği ve Wine `bcrypt.dll` & `kernelbase.dll` Yamaları
* **Çözüm:**
  * `Tahoma` (`tahoma.ttf`, `tahomabd.ttf`) fontları Bottle içine kopyalanır, `locale.cfg` (`10012 1254 tr`) ve `LANG=tr_TR.UTF-8` ayarlanır.
  * `scripts/patch_wine_runner.py`, mevcut `soda-11.0-10` runner'ını diskte ek yer kaplamadan (`cp -al` hardlink ile) `soda-11.0-10-dejavu2` olarak klonlar ve 32-bit `bcrypt.dll` (`KDF_SECRET_APPEND`) ile `kernelbase.dll` (`QueryThreadCycleTime`) eksiklerini tamamlayarak uzun süreli oturumlarda sessiz kapanmaları engeller.

---

### Hızlı Kurulum (Türkçe)

#### Gereksinimler
* Linux (`x86_64`)
* Flatpak **Bottles** (`com.usebottles.bottles`) ve Bottles içinden indirilmiş **`soda-11.0-10`** runner'ı
* `python3`, `unzip`, `rsync` ve GNU `binutils` (`as`, `objcopy`, `objdump`)
* İsteğe bağlı (masaüstü ikonu çıkarmak için): `icoutils` (`wrestool`, `icotool`)
* İndirilmiş `DejaVu2.zip` arşivi (veya klasöre çıkarılmış `DejaVu2/` dizini)

#### Otomatik Kurulum

```bash
git clone https://github.com/onurbaydas/dejavu2-linux.git
cd dejavu2-linux
chmod +x scripts/setup_bottles.sh

# Varsayılan kurulum (Türkçe, 1600x900 pencere modu, müzik 0, kısık efekt sesi):
./scripts/setup_bottles.sh ~/Desktop/DejaVu2.zip

# Özel çözünürlük veya farklı ses seviyesiyle kurulum:
./scripts/setup_bottles.sh ~/Desktop/DejaVu2.zip --res 1920x1080 --music 0.000 --sfx 1
```

> **Önemli:** Kurulum tamamlandıktan sonra oyunu dosya yöneticisindeki eski klasörden değil, doğrudan **masaüstündeki `DejaVu2` kısayolundan** (`~/Desktop/DejaVu2.desktop`) veya **Bottles -> `DejaVu2`** içinden başlatın.

#### İpuçları
* **Discord / Sesli Sohbet Yanında Oyun Sesini Kısma (PipeWire):** Discord sesine dokunmadan yalnızca oyunun ses kanalını kalıcı olarak %15 seviyesine çekmek için:
  ```bash
  SINK_ID=$(pactl list sink-inputs | awk '/Sink Input #/{id=substr($3,2)} /Metin2 Private server/{print id; exit}')
  [[ -n "$SINK_ID" ]] && pactl set-sink-input-volume "$SINK_ID" 15%
  ```
* **Çözünürlük ve Ayarlar:** Masaüstü klasöründeki `config.exe` yerine **Bottles -> `DejaVu2` -> `DejaVu2 Config`** üzerinden veya doğrudan Bottle içindeki `drive_c/Program Files (x86)/DejaVu2/metin2.cfg` dosyasından değiştirebilirsiniz.

---

## Repository Structure / Depo Yapısı

* `README.md` — Bilingual (EN/TR) root-cause analysis & installation guide / İki dilli teknik analiz ve kurulum rehberi
* `scripts/patch_wine_runner.py` — Clones `soda-11.0-10` into `soda-11.0-10-dejavu2` and patches 32-bit `bcrypt.dll` (`KDF_SECRET_APPEND`) & `kernelbase.dll` (`QueryThreadCycleTime`)
* `scripts/setup_bottles.sh` — Automated Bottles environment, `.xdp-*` patch recovery, `WINEARCH=wow64`, `WINDOWED 1` + `USE_DEFAULT_IME 1`, audio/locale setup, and `.desktop` shortcut creator

## License / Lisans

[MIT](LICENSE)
