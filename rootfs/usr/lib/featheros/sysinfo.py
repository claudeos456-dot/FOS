"""Hardware and per-app usage from /proc and /sys.

Every reader returns only what the machine really exposes: a part that is missing or unreadable is left out,
never shown as zero.
"""
import glob
import os
import re
import shutil
import subprocess
import time

ROOT = os.environ.get("FEATHER_SYSROOT", "")       # tests point this at a fake tree
HZ = os.sysconf("SC_CLK_TCK")
PAGE = os.sysconf("SC_PAGE_SIZE")
VENDORS = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA", "0x15ad": "VMware",
           "0x1af4": "Virtio", "0x1234": "QEMU", "0x80ee": "VirtualBox"}


def path(p):
    return ROOT + p


def read(p, default=None):
    try:
        with open(path(p)) as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):
        return default


def read_int(p):
    try:
        return int(read(p))
    except (TypeError, ValueError):
        return None


def find(pattern):
    """Glob under ROOT, returning paths without the ROOT prefix."""
    return sorted(p[len(ROOT):] for p in glob.glob(path(pattern)))


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


class Rate:
    """Turns ever-growing counters into per-second values."""

    def __init__(self):
        self.last = {}

    def __call__(self, key, value, now):
        old = self.last.get(key)
        self.last[key] = (value, now)
        if old is None or now <= old[1] or value < old[0]:
            return 0.0
        return (value - old[0]) / (now - old[1])


class Sampler:
    def __init__(self):
        self.rate = Rate()
        self.cpu_last = {}
        self.cpu_name = self._cpu_name()
        self.cpus = os.cpu_count() or 1
        self._nvidia = shutil.which("nvidia-smi")

    # ------------------------------------------------------------ CPU and memory
    def _cpu_name(self):
        for line in (read("/proc/cpuinfo") or "").splitlines():
            if line.startswith(("model name", "Hardware")):
                return line.split(":", 1)[1].strip()
        return "Processor"

    def cpu(self):
        busy = {}
        for line in (read("/proc/stat") or "").splitlines():
            if not line.startswith("cpu"):
                continue
            name, *nums = line.split()
            nums = [int(x) for x in nums[:8]]
            total, idle = sum(nums), nums[3] + (nums[4] if len(nums) > 4 else 0)
            old = self.cpu_last.get(name, (total, idle))
            self.cpu_last[name] = (total, idle)
            dt = total - old[0]
            busy[name] = max(0.0, min(100.0, 100.0 * (dt - (idle - old[1])) / dt)) if dt > 0 else 0.0
        if "cpu" not in busy:
            return None
        freqs = [read_int(p) for p in find("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
        freqs = [f for f in freqs if f]
        details = [f"{self.cpus} threads"]
        if freqs:
            details.append(f"{sum(freqs) / len(freqs) / 1e6:.2f} GHz")
        return {"id": "cpu", "title": "CPU", "subtitle": self.cpu_name, "percent": busy.pop("cpu"),
                "details": details, "cores": [busy[k] for k in sorted(busy, key=lambda k: int(k[3:]))]}

    def memory(self):
        m = {}
        for line in (read("/proc/meminfo") or "").splitlines():
            key, _, value = line.partition(":")
            m[key] = int(value.split()[0]) * 1024
        out = []
        if "MemTotal" in m:
            used = m["MemTotal"] - m.get("MemAvailable", m.get("MemFree", 0))
            out.append({"id": "ram", "title": "Memory", "subtitle": f"{human(used)} of {human(m['MemTotal'])}",
                        "percent": 100 * used / m["MemTotal"], "details": [f"Cache {human(m.get('Cached', 0))}"]})
        if m.get("SwapTotal"):
            used = m["SwapTotal"] - m.get("SwapFree", 0)
            out.append({"id": "swap", "title": "Swap (zram)" if "zram" in (read("/proc/swaps") or "") else "Swap",
                        "subtitle": f"{human(used)} of {human(m['SwapTotal'])}",
                        "percent": 100 * used / m["SwapTotal"], "details": []})
        return out

    # ------------------------------------------------------------ GPU and NPU
    def gpus(self):
        out = []
        for card in find("/sys/class/drm/card[0-9]*"):
            if not re.fullmatch(r".*/card\d+", card):
                continue
            dev = card + "/device"
            vendor = read(dev + "/vendor")
            driver = os.path.basename(os.path.realpath(path(dev + "/driver"))) if os.path.exists(path(dev + "/driver")) else ""
            gpu = {"id": "gpu" + card.rsplit("card", 1)[1], "title": "GPU", "percent": None, "details": [],
                   "subtitle": " ".join(x for x in (VENDORS.get(vendor, ""), f"({driver})" if driver else "") if x),
                   "driver": driver, "pci": os.path.basename(os.path.realpath(path(dev)))}
            busy = read_int(dev + "/gpu_busy_percent")                     # amdgpu
            if busy is not None:
                gpu["percent"] = float(busy)
            used, total = read_int(dev + "/mem_info_vram_used"), read_int(dev + "/mem_info_vram_total")
            if used is not None and total:
                gpu["details"].append(f"Video memory {human(used)} of {human(total)}")
            for freq in (card + "/gt_act_freq_mhz", dev + "/tile0/gt0/freq0/act_freq"):   # i915, xe
                mhz = read_int(freq)
                if mhz is not None:
                    gpu["details"].append(f"{mhz} MHz")
                    break
            gpu["details"] += self._temps(dev + "/hwmon/hwmon*")
            if vendor == "0x10de" and self._nvidia:
                self._nvidia_fill(gpu)
            out.append(gpu)
        return out

    def _nvidia_fill(self, gpu):
        try:
            r = subprocess.run([self._nvidia, f"--id={gpu['pci']}",
                                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                                "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
            name, util, used, total, temp = [x.strip() for x in r.stdout.splitlines()[0].split(",")]
        except (OSError, subprocess.SubprocessError, IndexError, ValueError):
            return
        gpu["subtitle"] = name
        if util.isdigit():
            gpu["percent"] = float(util)
        if used.isdigit() and total.isdigit():
            gpu["details"].append(f"Video memory {used} of {total} MB")
        if temp.isdigit():
            gpu["details"].append(f"{temp} °C")

    def npus(self, now):
        out = []
        for accel in find("/sys/class/accel/accel*"):
            busy = read_int(accel + "/device/npu_busy_time_us")            # Intel NPU
            if busy is None:
                continue
            pct = min(100.0, self.rate(accel, busy, now) / 1e4)
            out.append({"id": os.path.basename(accel), "title": "NPU", "subtitle": "Neural processor",
                        "percent": pct, "details": []})
        return out

    # ------------------------------------------------------------ disks, network, sensors
    def disks(self, now):
        out = []
        stats = {}
        for line in (read("/proc/diskstats") or "").splitlines():
            f = line.split()
            stats[f[2]] = (int(f[5]) * 512, int(f[9]) * 512)
        for blk in find("/sys/block/*"):
            name = os.path.basename(blk)
            if name.startswith(("loop", "ram", "zram", "dm-", "sr", "fd", "nbd")) or name not in stats:
                continue
            size = (read_int(blk + "/size") or 0) * 512
            if not size:
                continue
            rd = self.rate(name + "r", stats[name][0], now)
            wr = self.rate(name + "w", stats[name][1], now)
            out.append({"id": "disk-" + name, "title": f"Disk ({name})",
                        "subtitle": read(blk + "/device/model") or human(size), "percent": None,
                        "value": rd + wr, "details": [f"Read {human(rd)}/s", f"Write {human(wr)}/s",
                                                      f"Size {human(size)}"]})
        try:
            u = shutil.disk_usage(path("/") or "/")
            out.append({"id": "rootfs", "title": "Storage", "subtitle": f"{human(u.used)} of {human(u.total)} used",
                        "percent": 100 * u.used / u.total, "details": [f"Free {human(u.free)}"]})
        except (OSError, ZeroDivisionError):
            pass
        return out

    def networks(self, now):
        out = []
        for line in (read("/proc/net/dev") or "").splitlines()[2:]:
            name, _, rest = line.partition(":")
            name, f = name.strip(), rest.split()
            # only real hardware has a "device" link; loopback, bridges and tunnels do not
            if not os.path.exists(path(f"/sys/class/net/{name}/device")):
                continue
            down, up = self.rate(name + "d", int(f[0]), now), self.rate(name + "u", int(f[8]), now)
            wifi = os.path.exists(path(f"/sys/class/net/{name}/wireless"))
            out.append({"id": "net-" + name, "title": "Wi-Fi" if wifi else "Ethernet", "subtitle": name,
                        "percent": None, "value": down + up,
                        "details": [f"Down {human(down)}/s", f"Up {human(up)}/s"]})
        return out

    def _temps(self, pattern):
        out = []
        for hw in find(pattern):
            for t in find(hw + "/temp1_input"):
                value = read_int(t)
                if value:
                    out.append(f"{value / 1000:.0f} °C")
        return out

    def sensors(self):
        rows = []
        for hw in find("/sys/class/hwmon/hwmon*"):
            chip = read(hw + "/name") or os.path.basename(hw)
            for t in find(hw + "/temp*_input"):
                value = read_int(t)
                if value is not None and -40000 < value < 150000:
                    label = read(t.replace("_input", "_label")) or "temperature"
                    rows.append(f"{chip} {label}: {value / 1000:.0f} °C")
            for f in find(hw + "/fan*_input"):
                value = read_int(f)
                if value is not None:
                    label = read(f.replace("_input", "_label")) or "fan"
                    rows.append(f"{chip} {label}: {value} rpm")
        if not rows:
            return []
        return [{"id": "sensors", "title": "Temperatures and fans", "subtitle": "", "percent": None, "details": rows}]

    def batteries(self):
        out = []
        for bat in find("/sys/class/power_supply/*"):
            if read(bat + "/type") != "Battery" or read(bat + "/scope") == "Device":
                continue
            capacity = read_int(bat + "/capacity")
            if capacity is None:
                continue
            details = []
            power = read_int(bat + "/power_now")
            if power:
                details.append(f"{power / 1e6:.1f} W")
            out.append({"id": os.path.basename(bat), "title": "Battery", "subtitle": read(bat + "/status") or "",
                        "percent": float(capacity), "details": details})
        return out

    def hardware(self):
        now = time.monotonic()
        parts = [self.cpu()] + self.memory() + self.gpus() + self.npus(now) + self.disks(now) + \
            self.networks(now) + self.batteries() + self.sensors()
        return [p for p in parts if p]

    # ------------------------------------------------------------ apps
    @staticmethod
    def app_id(pid):
        """The desktop app a process belongs to, from the systemd scope GNOME puts each launched app in."""
        cgroup = read(f"/proc/{pid}/cgroup") or ""
        unit = cgroup.rsplit("/", 1)[-1]
        m = re.match(r"app-(?:gnome|flatpak)-(.+?)-\d+\.scope$", unit) or \
            re.match(r"app-(?:gnome-)?(.+?)(?:@[^/]*)?\.service$", unit) or \
            re.match(r"dbus-[^-]+-(.+?)@\d+\.service$", unit)
        if not m:
            return None
        return re.sub(r"\\x([0-9a-fA-F]{2})", lambda x: chr(int(x.group(1), 16)), m.group(1))

    def gpu_time(self, pid, seen):
        """Nanoseconds of GPU engine time used by a process (amdgpu, i915 and other fdinfo drivers)."""
        total, found = 0, False
        for info in find(f"/proc/{pid}/fdinfo/*"):
            text = read(info)
            if not text or "drm-engine-" not in text:
                continue
            client = re.search(r"^drm-client-id:\s*(\d+)", text, re.M)
            pdev = re.search(r"^drm-pdev:\s*(\S+)", text, re.M)
            key = (pdev and pdev.group(1), client and client.group(1))
            if key in seen:                       # the same GPU client through a duplicated file descriptor
                continue
            seen.add(key)
            for ns in re.findall(r"^drm-engine-(?!capacity)[\w-]+:\s*(\d+) ns", text, re.M):
                total += int(ns)
                found = True
        return total if found else None

    def processes(self):
        """One entry per app (processes grouped), or per process for things that are not apps."""
        now = time.monotonic()
        groups, seen_clients = {}, set()
        for d in find("/proc/[0-9]*"):
            pid = int(os.path.basename(d))
            stat = read(f"/proc/{pid}/stat")
            if not stat:
                continue
            name = stat[stat.find("(") + 1:stat.rfind(")")]
            f = stat[stat.rfind(")") + 2:].split()
            ticks, rss = int(f[11]) + int(f[12]), int(f[21]) * PAGE
            if rss <= 0:                           # kernel threads
                continue
            # proportional memory counts shared pages once; readable for our own processes only
            pss = re.search(r"^Pss:\s*(\d+)", read(f"/proc/{pid}/smaps_rollup") or "", re.M)
            if pss:
                rss = int(pss.group(1)) * 1024
            app = self.app_id(pid)
            key = app or f"proc:{name}"
            g = groups.setdefault(key, {"key": key, "app": app, "name": name, "pids": [], "cpu": 0.0,
                                        "memory": 0, "disk": None, "gpu": None})
            g["pids"].append(pid)
            g["memory"] += rss
            g["cpu"] += self.rate(f"cpu{pid}", ticks, now) / HZ * 100 / self.cpus
            io = read(f"/proc/{pid}/io")
            if io:
                done = sum(int(x) for x in re.findall(r"^(?:read|write)_bytes:\s*(\d+)", io, re.M))
                g["disk"] = (g["disk"] or 0) + self.rate(f"io{pid}", done, now)
            ns = self.gpu_time(pid, seen_clients)
            if ns is not None:
                g["gpu"] = min(100.0, (g["gpu"] or 0) + self.rate(f"gpu{pid}", ns, now) / 1e7)
        alive = {str(p) for g in groups.values() for p in g["pids"]}
        for key in [k for k in self.rate.last if re.match(r"(cpu|io|gpu)\d+$", k)]:
            if re.sub(r"\D", "", key) not in alive:
                del self.rate.last[key]
        return list(groups.values())
