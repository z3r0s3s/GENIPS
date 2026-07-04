import asyncio
import aiohttp
import ipaddress
import os
import sys
import time
from datetime import datetime, timedelta

# ═══════════════════════════════════════════════════
#              KONFIGURASI UTAMA
# ═══════════════════════════════════════════════════
CONCURRENCY   = 2500       # Worker async sekaligus
TIMEOUT       = 2.5        # Timeout per koneksi (detik)
SAVE_EVERY    = 500        # Auto-save per X IP live ditemukan
TARGET_FILE   = "aws_live_ips.txt"
CHECK_PORTS   = [443, 80]
# ═══════════════════════════════════════════════════

# ─── Stats Global ───
stats = {
    "total_checked" : 0,
    "total_live"    : 0,
    "total_dead"    : 0,
    "start_time"    : None,
}

buffer = []
buffer_lock = asyncio.Lock()

# ════════════════════════════════════════════════════════════════
#                      BANNER & UI
# ════════════════════════════════════════════════════════════════

def clear():
    os.system("cls" if os.name == "nt" else "clear")

def banner():
    print("\033[96m")
    print("╔══════════════════════════════════════════════════════════╗")
    print("║        AWS IP GENERATOR + LIVE CHECKER  v2.0            ║")
    print("║           Multithread | Auto-Save | Super Fast          ║")
    print("╠══════════════════════════════════════════════════════════╣")
    print("║  Developer  : Custom Script                             ║")
    print("║  Engine     : AsyncIO + aiohttp                         ║")
    print("║  Check Port : 443, 80                                   ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print("\033[0m")

def print_stats(current_ip="", prefix="", total_prefix=0, current_prefix_idx=0):
    elapsed   = time.time() - stats["start_time"]
    speed     = stats["total_checked"] / elapsed if elapsed > 0 else 0
    eta_secs  = (stats.get("target", 0) - stats["total_live"]) / max(speed * 0.05, 1)
    eta_str   = str(timedelta(seconds=int(eta_secs))) if stats.get("target") else "N/A"

    bar_filled = int((stats["total_live"] / max(stats.get("target", 1), 1)) * 30)
    bar        = "█" * bar_filled + "░" * (30 - bar_filled)

    print("\033[H\033[J", end="")  # clear screen fast
    print("\033[96m╔══════════════════════════════════════════════════════════╗")
    print("║        AWS IP GENERATOR + LIVE CHECKER  v2.0            ║")
    print("╠══════════════════════════════════════════════════════════╣\033[0m")

    print(f"\033[93m  [ PROGRESS ] \033[0m[{bar}] "
          f"\033[92m{stats['total_live']:,}\033[0m / \033[96m{stats.get('target', '∞'):,}\033[0m")

    print(f"\033[93m  [ STATS    ] \033[0m"
          f"Checked: \033[97m{stats['total_checked']:>10,}\033[0m  |  "
          f"Live: \033[92m{stats['total_live']:>8,}\033[0m  |  "
          f"Dead: \033[91m{stats['total_dead']:>8,}\033[0m")

    print(f"\033[93m  [ SPEED    ] \033[0m"
          f"{speed:>8.0f} IP/s  |  "
          f"ETA: \033[96m{eta_str}\033[0m")

    print(f"\033[93m  [ PREFIX   ] \033[0m"
          f"{current_prefix_idx}/{total_prefix}  ►  \033[97m{prefix}\033[0m")

    print(f"\033[93m  [ LAST IP  ] \033[0m\033[97m{current_ip}\033[0m")
    print(f"\033[93m  [ SAVE TO  ] \033[0m\033[92m{TARGET_FILE}\033[0m")
    print(f"\033[93m  [ ELAPSED  ] \033[0m{str(timedelta(seconds=int(elapsed)))}")
    print("\033[96m╚══════════════════════════════════════════════════════════╝\033[0m")


# ════════════════════════════════════════════════════════════════
#                   FUNGSI INTI
# ════════════════════════════════════════════════════════════════

async def save_buffer(force=False):
    global buffer
    async with buffer_lock:
        if len(buffer) >= SAVE_EVERY or (force and buffer):
            with open(TARGET_FILE, "a") as f:
                f.write("\n".join(buffer) + "\n")
            buffer = []


async def check_ip(ip: str, semaphore: asyncio.Semaphore) -> str | None:
    async with semaphore:
        for port in CHECK_PORTS:
            try:
                conn = asyncio.open_connection(ip, port)
                reader, writer = await asyncio.wait_for(conn, timeout=TIMEOUT)
                writer.close()
                await writer.wait_closed()
                return ip
            except:
                continue
    return None


async def fetch_aws_prefixes():
    print("\033[93m  [*] Mengambil data IP Prefix dari AWS...\033[0m")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://ip-ranges.amazonaws.com/ip-ranges.json",
                timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                data = await resp.json(content_type=None)
        prefixes = list({p["ip_prefix"] for p in data["prefixes"] if "ip_prefix" in p})
        print(f"\033[92m  [✓] Berhasil load \033[97m{len(prefixes):,}\033[92m AWS Prefix\033[0m\n")
        return prefixes
    except Exception as e:
        print(f"\033[91m  [✗] Gagal ambil prefix: {e}\033[0m")
        sys.exit(1)


def ask_target() -> int:
    print("\033[96m╔══════════════════════════════════════════════════════════╗")
    print("║                   SETTING SCAN TARGET                   ║")
    print("╚══════════════════════════════════════════════════════════╝\033[0m")
    print()
    print("  Berapa IP Live yang ingin dikumpulkan?")
    print()
    print("  \033[93m[1]\033[0m  50,000   IP")
    print("  \033[93m[2]\033[0m  100,000  IP")
    print("  \033[93m[3]\033[0m  200,000  IP  \033[92m(Recommended)\033[0m")
    print("  \033[93m[4]\033[0m  500,000  IP")
    print("  \033[93m[5]\033[0m  Custom   (Input sendiri)")
    print()

    choice = input("  \033[96mPilih [1-5]: \033[0m").strip()
    mapping = {"1": 50000, "2": 100000, "3": 200000, "4": 500000}

    if choice in mapping:
        return mapping[choice]
    elif choice == "5":
        try:
            val = int(input("  \033[96mMasukkan jumlah IP yang diinginkan: \033[0m").strip().replace(",", ""))
            return val
        except:
            print("\033[91m  Input tidak valid, pakai default 200,000\033[0m")
            return 200000
    else:
        print("\033[91m  Pilihan tidak valid, pakai default 200,000\033[0m")
        return 200000


# ════════════════════════════════════════════════════════════════
#                        MAIN SCANNER
# ════════════════════════════════════════════════════════════════

async def scan(target: int, prefixes: list):
    global buffer
    stats["target"]     = target
    stats["start_time"] = time.time()

    semaphore = asyncio.Semaphore(CONCURRENCY)
    prefix_total = len(prefixes)

    # Hapus file lama kalau ada
    if os.path.exists(TARGET_FILE):
        os.remove(TARGET_FILE)

    for idx, prefix in enumerate(prefixes, 1):
        if stats["total_live"] >= target:
            break

        try:
            network = ipaddress.ip_network(prefix, strict=False)
        except ValueError:
            continue

        ips = [str(ip) for ip in network.hosts()]
        tasks = [check_ip(ip, semaphore) for ip in ips]

        for coro in asyncio.as_completed(tasks):
            if stats["total_live"] >= target:
                break

            result = await coro
            stats["total_checked"] += 1

            if result:
                stats["total_live"] += 1
                async with buffer_lock:
                    buffer.append(result)

                await save_buffer()

                # Update display setiap 25 live IP
                if stats["total_live"] % 25 == 0:
                    print_stats(
                        current_ip=result,
                        prefix=prefix,
                        total_prefix=prefix_total,
                        current_prefix_idx=idx
                    )
            else:
                stats["total_dead"] += 1

        # Update stats setiap ganti prefix
        print_stats(
            current_ip="",
            prefix=prefix,
            total_prefix=prefix_total,
            current_prefix_idx=idx
        )

    # Final save sisa buffer
    await save_buffer(force=True)


# ════════════════════════════════════════════════════════════════
#                          ENTRY POINT
# ════════════════════════════════════════════════════════════════

async def main():
    clear()
    banner()

    target   = ask_target()
    prefixes = await fetch_aws_prefixes()

    print(f"\n\033[92m  [✓] Target    : {target:,} IP Live\033[0m")
    print(f"\033[92m  [✓] Prefixes  : {len(prefixes):,} prefix\033[0m")
    print(f"\033[92m  [✓] Workers   : {CONCURRENCY:,} concurrent\033[0m")
    print(f"\033[92m  [✓] Save File : {TARGET_FILE}\033[0m")
    print()
    input("  \033[96mTekan ENTER untuk mulai scan...\033[0m")

    await scan(target, prefixes)

    # ─── Summary ───
    elapsed = time.time() - stats["start_time"]
    print()
    print("\033[92m╔══════════════════════════════════════════════════════════╗")
    print("║                    SCAN SELESAI ✓                       ║")
    print("╠══════════════════════════════════════════════════════════╣")
    print(f"║  Total IP Dicek   : {stats['total_checked']:>10,}                        ║")
    print(f"║  Total IP Live    : {stats['total_live']:>10,}                        ║")
    print(f"║  Total IP Mati    : {stats['total_dead']:>10,}                        ║")
    print(f"║  Waktu Total      : {str(timedelta(seconds=int(elapsed))):>10}                        ║")
    print(f"║  Hasil Disimpan   : {TARGET_FILE:<38}║")
    print("╚══════════════════════════════════════════════════════════╝\033[0m")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n\033[91m  [!] Dihentikan oleh user. Menyimpan data...\033[0m")
        with open(TARGET_FILE, "a") as f:
            f.write("\n".join(buffer) + "\n")
        print(f"\033[92m  [✓] Data tersimpan di {TARGET_FILE}\033[0m\n")
