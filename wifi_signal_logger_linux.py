"""
wifi_signal_logger_linux.py

Versi Linux (dites-target-kan untuk Jetson Nano, tapi jalan di distro Linux
mana pun yang pakai NetworkManager) dari wifi_signal_logger.py.

Bedanya dengan versi Windows:
- Tidak pakai `netsh` (khusus Windows), tapi `nmcli` (NetworkManager CLI),
  yang sudah terpasang default di JetPack/Ubuntu.
- WiFi scanning di Linux relatif "berat" (butuh waktu & ada rate limit dari
  driver/regulatory), jadi interval default dibuat lebih realistis
  (5 detik), bukan 0.5 detik seperti versi VBA/Windows asli.

Requirement:
    - NetworkManager & nmcli harus terpasang (biasanya sudah ada di JetPack).
      Cek dengan: `nmcli --version`
    - User perlu izin untuk trigger scan wifi. Biasanya user desktop/login
      sudah punya izin ini secara default (lewat polkit). Kalau muncul error
      permission, coba jalankan dengan `sudo`.

Cara pakai cepat (pakai default, SSID sama seperti versi asli):
    python3 wifi_signal_logger_linux.py

Custom:
    python3 wifi_signal_logger_linux.py \
        --ssid "TIP" "UMJAkses" "Arumsari 2" \
        --interface wlan0 \
        --duration 172800 \
        --interval 5 \
        --output SignalLevels.csv
"""

import argparse
import csv
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def check_nmcli_available() -> bool:
    try:
        subprocess.run(
            ["nmcli", "--version"],
            capture_output=True,
            check=True,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def detect_wifi_interface() -> str | None:
    """Coba deteksi otomatis interface WiFi pertama yang ditemukan
    (misal wlan0), lewat `nmcli device status`."""
    try:
        result = subprocess.run(
            ["nmcli", "-t", "-f", "DEVICE,TYPE", "device", "status"],
            capture_output=True,
            text=True,
            check=True,
        )
        for line in result.stdout.splitlines():
            parts = line.split(":")
            if len(parts) == 2 and parts[1] == "wifi":
                return parts[0]
    except subprocess.CalledProcessError:
        pass
    return None


def unescape_nmcli_field(value: str) -> str:
    """nmcli -t --escape yes (default) meng-escape ':' dan '\\' dengan
    backslash di dalam field. Fungsi ini membalikkannya."""
    return value.replace("\\:", ":").replace("\\\\", "\\")


def rescan(interface: str) -> None:
    """Memicu scan WiFi baru. Diabaikan kalau gagal (misal karena scan
    terlalu sering / rate-limited oleh driver), scan lama tetap dipakai."""
    subprocess.run(
        ["nmcli", "device", "wifi", "rescan", "ifname", interface],
        capture_output=True,
    )


def get_signal_levels(interface: str, target_ssids: list[str]) -> dict[str, str]:
    """Mengambil daftar SSID + signal (%) dari hasil scan terakhir yang
    tersimpan di NetworkManager, lalu memfilter SSID yang diminta."""
    signals = {ssid: "#N/A" for ssid in target_ssids}

    result = subprocess.run(
        ["nmcli", "-t", "--escape", "yes", "-f", "SSID,SIGNAL",
         "device", "wifi", "list", "ifname", interface],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        return signals

    for line in result.stdout.splitlines():
        # Format per baris: SSID:SIGNAL  (SIGNAL selalu berupa angka di ujung)
        match = re.match(r"^(.*):(\d+)$", line)
        if not match:
            continue

        raw_ssid, signal = match.group(1), match.group(2)
        ssid = unescape_nmcli_field(raw_ssid)

        if ssid in target_ssids and signals[ssid] == "#N/A":
            signals[ssid] = f"{signal}%"

    return signals


def main():
    parser = argparse.ArgumentParser(
        description="WiFi signal level logger untuk Linux/Jetson Nano (nmcli)"
    )
    parser.add_argument(
        "--ssid",
        nargs="+",
        default=["TIP", "UMJAkses", "Arumsari 2"],
        help="Daftar SSID yang ingin dipantau",
    )
    parser.add_argument(
        "--interface",
        type=str,
        default=None,
        help="Nama interface WiFi (mis. wlan0). Jika tidak diisi, dideteksi otomatis.",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=172800,
        help="Total durasi monitoring dalam detik (default: 172800 = 2 hari)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=5,
        help="Jeda antar pengukuran dalam detik (default: 5, scan WiFi butuh waktu, jangan terlalu kecil)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="SignalLevels.csv",
        help="Path file CSV output",
    )
    parser.add_argument(
        "--no-rescan",
        action="store_true",
        help="Jangan trigger scan baru tiap iterasi, cuma baca cache NetworkManager (lebih ringan, tapi data bisa basi)",
    )
    args = parser.parse_args()

    if not check_nmcli_available():
        print("ERROR: 'nmcli' tidak ditemukan. Pastikan NetworkManager terpasang.")
        print("Cek dengan: nmcli --version")
        sys.exit(1)

    interface = args.interface or detect_wifi_interface()
    if interface is None:
        print("ERROR: Tidak bisa mendeteksi interface WiFi secara otomatis.")
        print("Cek interface yang tersedia dengan: nmcli device status")
        print("Lalu jalankan lagi dengan --interface <nama_interface>, misal wlan0")
        sys.exit(1)

    csv_path = Path(args.output)
    header = ["Timestamp"] + args.ssid

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)

    print(f"Interface WiFi: {interface}")
    print(f"Mulai monitoring SSID: {args.ssid}")
    print(f"Durasi: {args.duration} detik | Interval: {args.interval} detik")
    print(f"Output: {csv_path.resolve()}")
    print("Tekan Ctrl+C untuk berhenti lebih awal.\n")

    start_time = time.monotonic()

    try:
        while (time.monotonic() - start_time) <= args.duration:
            if not args.no_rescan:
                rescan(interface)
                # beri waktu sebentar supaya hasil scan sempat masuk
                time.sleep(1.5)

            signals = get_signal_levels(interface, args.ssid)

            row = [datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + [
                signals[ssid] for ssid in args.ssid
            ]

            with csv_path.open("a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(row)

            print(row)

            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\nMonitoring dihentikan oleh pengguna.")

    print("Selesai.")


if __name__ == "__main__":
    main()
