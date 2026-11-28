# Автовключение Prestigio Grace 4327 3G (`PMT4327_3G_RU`) при подаче питания по microUSB

> **Отказ от ответственности:** Все действия, модификации прошивки, разблокировка загрузчика и перепрошивка разделов выполняются **исключительно на ваш страх и риск**. Автор не несёт ответственности за возможную потерю данных, потерю гарантии или выход устройства из строя (brick). Перед началом работ обязательно сделайте резервные копии разделов (`boot`, `vendor`, `vbmeta`).

Проект для превращения планшета **Prestigio MultiPad Grace 4327 3G** (`PMT4327_3G_RU`, чипсет **Unisoc / Spreadtrum SC7731E**, Android 8.1.0, AVB 1.0) в киоск: при подаче внешнего питания по microUSB выключенный (или полностью разряженный) планшет автоматически загружается до рабочего стола Android вместо показа анимации зарядки.

---

## Почему не сработали стандартные способы

1. **`fastboot oem off-mode-charge 0`** — не поддерживается загрузчиком `u-boot` (`FAILED (remote: 'unknown cmd.')`).
2. **`fastboot flash`** — встроенный в `u-boot` fastboot зависает при записи разделов (`flash:boot`).
3. **Патчинг `init.rc` в `boot.img`** — ядро `user`-сборки игнорирует `androidboot.selinux=permissive` (`getenforce` остаётся `Enforcing`), поэтому SELinux блокирует вызов `/system/bin/reboot` из `init`, а у `/sbin/charger` в `plat_file_contexts` нет метки `charger_exec`.
4. **Обычный `reboot()` (`LINUX_REBOOT_CMD_RESTART`)** — при подключённом кабеле microUSB загрузчик `u-boot` снова переводит планшет в режим автономной зарядки, вызывая бесконечный цикл перезагрузок.

---

## Как работает решение

1. Загрузчик разблокируется стандартным тестовым ключом Unisoc `rsa4096_vbmeta.pem` через `unisoc-unlock` (производитель использовал этот же ключ для подписи `vbmeta.img`).
2. Из оригинального `/vendor/bin/charge` выяснено, что для выхода из режима зарядки в обычный Android используется системный вызов `reboot(LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "alarm")`.
3. Скрипт [`scripts/build_charger_reboot.py`](scripts/build_charger_reboot.py) собирает минимальный статический ARM32 ELF-бинарник `charger_reboot` (140 байт), выполняющий `reboot("alarm")`.
4. Скрипт [`scripts/patch_vendor.py`](scripts/patch_vendor.py) находит первый блок файла `/bin/charge` внутри `ext4`-образа `dump_vendor.img` (сохраняя размер файла, inode и SELinux-контекст `u:object_r:charge_exec:s0`, у которого есть право `capability sys_boot`), перезаписывает его начало бинарником `charger_reboot`, пересчитывает `dm-verity` и переподписывает `patched_vendor.img` и `vbmeta_custom.img` ключом `rsa4096_vbmeta.pem` с помощью `avbtool.py`.
5. Прошивка выполняется официальным инструментом Spreadtrum **`Tool/WriteFW/UpgradeDownload.exe`** через драйвер `SPRD U2S Diag`.

---

## Содержимое репозитория

| Путь | Назначение |
| --- | --- |
| `scripts/build_charger_reboot.py` | Генератор 140-байтного ARM32 ELF-бинарника `charger_reboot` (`reboot("alarm")`) |
| `scripts/patch_vendor.py` | Патчинг `/vendor/bin/charge` в `dump_vendor.img` и переподпись `patched_vendor.img` + `vbmeta_custom.img` |
| `charger_reboot` | Готовый скомпилированный ARM32 ELF-бинарник (140 байт) |
| `avbtool.py` | Утилита Android Verified Boot для пересчёта `dm-verity` и подписи образов |
| `avb_keys/`, `rsa4096_vbmeta.avbpub` | Публичные ключи разделов для сборки `vbmeta_custom.img` |
| `vbmeta.img`, `vbmeta_custom.img` | Оригинальный (из OTA) и переподписанный `vbmeta` с заголовком `DHTB` |
| `dump_boot.img`, `patched_boot.img`, `dump_vbmeta.img` | Дампы разделов `boot` и `vbmeta` с планшета |
| `orig_charge.bin` | Оригинальный бинарник `/vendor/bin/charge` |
| `pmt4327_pac/` | Извлечённые `fdl1-sign.bin`, `fdl2-sign.bin` и `sp7731e_1h10.xml` от `PMT4327_3G_RU` |
| `pmt4327_partitions.xml` | Таблица разделов `PMT4327_3G_RU` (`system = 1848 МБ`, `vendor = 300 МБ`) |
| `platform-tools/` | Официальные `adb` и `fastboot` для Windows |
| `spd_dump/` | Утилита `spd_dump.exe` и `unpac.exe` для дампа разделов и распаковки `.pac` |
| `unisoc-unlock-main/` | Инструмент `unisoc-unlock` для разблокировки загрузчика Unisoc |
| `Drivers/`, `usb_driver/`, `zadig-2.9.exe` | Драйверы Spreadtrum (`sprdvcom.inf`), Google USB Driver и Zadig (`WinUSB`) |
| `Tool/WriteFW/` | Официальный прошивальщик `UpgradeDownload.exe` (в `UpgradeDownload.ini` включены `CanEdit = 1` и `CanSelect = 1`) |

> **Примечание для GitHub:** файлы размером более 100 МБ (`Prestigio-Grace-PMT4327.zip`, `*.pac`, `dump_vendor.img`, `patched_vendor.img`) исключены из Git через `.gitignore`. Оригинальная заводская прошивка **`Prestigio-Grace-PMT4327.zip`** находится в разделе **Releases** этого проекта на GitHub.

---

## Пошаговая инструкция по воспроизведению

### 1. Разблокировка загрузчика (сотрёт данные на планшете)
1. На планшете включите *Отладку по USB* и *Заводскую разблокировку (OEM Unlock)*.
2. Установите драйвер `Android Bootloader Interface` из `usb_driver/android_winusb.inf` для устройства `fastboot Gadget` (`VID_18D1&PID_0FFF`).
3. Переведите планшет в `fastboot` и разблокируйте загрузчик:
   ```powershell
   .\platform-tools\adb.exe reboot bootloader
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -e .\unisoc-unlock-main
   .\.venv\Scripts\unisoc_unlock.exe unlock
   ```
4. Подтвердите разблокировку кнопкой громкости на экране планшета и дождитесь перезагрузки.

### 2. Дамп оригинального `vendor` (через `spd_dump`)
1. Переведите планшет в режим загрузки: `.\platform-tools\adb.exe reboot autodloader`.
2. Через `zadig-2.9.exe` (*Options → List All Devices*) установите драйвер **WinUSB** на `VID_1782&PID_4D00`.
3. Считайте раздел `vendor`:
   ```powershell
   .\spd_dump\spd_dump.exe --verbose 0 --wait 10 keep_charge 1 `
     fdl pmt4327_pac\fdl1-sign.bin 0x50002e00 `
     fdl pmt4327_pac\fdl2-sign.bin 0x9efffe00 `
     disable_transcode blk_size 0x3000 `
     read_part vendor 0 300M dump_vendor.img reset
   ```

### 3. Патчинг `vendor` и сборка `vbmeta_custom.img`
Убедитесь, что `openssl.exe` доступен в `PATH` (например, из `Git\usr\bin`), и запустите:
```powershell
python scripts/build_charger_reboot.py
python scripts/patch_vendor.py
```

### 4. Прошивка через `UpgradeDownload.exe`
1. В Диспетчере устройств переключите драйвер устройства `VID_1782&PID_4D00` обратно на **SPRD U2S Diag** из `Drivers/drivers/sprdvcom.inf`.
2. Откройте `Tool/WriteFW/UpgradeDownload.exe` и загрузите заводской `.pac` из `Prestigio-Grace-PMT4327.zip`.
3. В **Settings → Main Page** оставьте галочки только на `FDL1`, `FDL2`, `VBMETA` и `Vendor`:
   - `VBMETA` → `vbmeta_custom.img`
   - `Vendor` → `patched_vendor.img`
4. Нажмите **▶ (Start Downloading)**, выключите планшет, зажмите **Громкость вниз** и подключите кабель microUSB. Дождитесь зелёного статуса **Passed**.

---

## Восстановление в исходное состояние

Для возврата к стоковой прошивке прошейте через `UpgradeDownload.exe` оригинальный `.pac` из `Prestigio-Grace-PMT4327.zip` (либо `vbmeta.img`, `dump_boot.img` и `dump_vendor.img`).
