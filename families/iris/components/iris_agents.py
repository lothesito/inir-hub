"""Read only Claude Desktop's agent trees and T3's provider scopes, on demand."""
import json
import os
from pathlib import Path
import sys
import time

UID = os.getuid()
APP = Path(f"/sys/fs/cgroup/user.slice/user-{UID}.slice/user@{UID}.service/app.slice")
PROC = Path("/proc")
HZ = os.sysconf("SC_CLK_TCK")
INTERVAL = 2
MEMORY_INTERVAL = 20


def process(pid):
    # The command name can contain spaces and right parentheses.
    name, rest = (PROC / str(pid) / "stat").read_bytes().rsplit(b") ", 1)
    fields = rest.split()
    return (name.partition(b"(")[2], int(fields[1]), int(fields[19]),
            int(fields[11]) + int(fields[12]))


def members(scope):
    result = {}
    for pid in set(map(int, (scope / "cgroup.procs").read_bytes().split())):
        try:
            result[pid] = process(pid)
        except (OSError, ValueError, IndexError):
            continue  # The process may have gone away since cgroup.procs.
    return result


def sessions(procs):
    """Partition at the nearest Claude ancestor. Never charge the Electron UI."""
    owners = {}
    for pid in procs:
        trail = set()
        cur = pid
        while cur in procs and cur not in trail:
            name, parent, _, _ = procs[cur]
            if name == b"claude":
                owners.setdefault(cur, {})[pid] = procs[pid]
                break
            if name == b"claude-desktop":
                break
            trail.add(cur)
            cur = parent
    return owners


def pss(procs):
    total = 0
    for pid, (_, _, birth, _) in procs.items():
        try:
            with (PROC / str(pid) / "smaps_rollup").open("rb") as stats:
                value = next(int(s.split()[1]) for s in stats if s.startswith(b"Pss:"))
            if process(pid)[2] != birth:
                return None
            total += value
        except (OSError, StopIteration, ValueError, IndexError):
            return None  # Never present a partial total as complete.
    return total


def discover():
    partial = False
    groups = []
    desktop = {}
    agents = APP / "app-t3code.slice/app-t3code-agents.slice"
    for scope in APP.iterdir():
        if scope.name.startswith(("app-com.anthropic.Claude-", r"app-niri-claude\x2ddesktop-")):
            try:
                desktop.update(members(scope))
            except (OSError, ValueError):
                partial = True
    for pid, tree in sessions(desktop).items():
        groups.append(("Claude", pid, tree, None, ""))
    for scope in sorted(agents.glob("*/t3code-*.scope")):
        try:
            tree = members(scope)
            if not tree:
                continue
            pid = min(tree, key=lambda k: (tree[k][2], k))
            user = scope.name.split("-")[1]
            provider = {"codex": "Codex", "opencode": "OpenCode", "claude": "Claude Code"}.get(user, "T3")
            usec = int(next(l.split()[1] for l in (scope / "cpu.stat").read_bytes().splitlines()
                            if l.startswith(b"usage_usec ")))
            groups.append((provider, pid, tree, usec, str(scope.stat().st_ino)))
        except (OSError, IndexError, ValueError, StopIteration):
            partial = True
    return sorted(groups, key=lambda g: (g[2][g[1]][2], g[1])), partial


class Reader:
    def __init__(self):
        self.previous = {}
        self.labels = {}

    def read(self):
        groups, partial = discover()
        now = time.monotonic()
        uptime = float((PROC / "uptime").read_bytes().split()[0])
        rows, current = [], {}
        used = set(self.labels.values())
        for provider, pid, tree, usec, inode in groups:
            birth = tree[pid][2]
            key = f"{pid}-{birth}-{inode}"
            if key not in self.labels:
                idx = 1
                while (provider, idx) in used:
                    idx += 1
                self.labels[key] = (provider, idx)
                used.add((provider, idx))
            idx = self.labels[key][1]
            ticks = {(p, rec[2]): rec[3] for p, rec in tree.items()}
            prior = self.previous.get(key)
            cpu = None
            if prior and now > prior["time"]:
                if usec is None:
                    delta = sum(v - prior["ticks"].get(k, v) for k, v in ticks.items()) / HZ
                else:
                    delta = (usec - prior["usec"]) / 1e6
                if delta >= 0:
                    cpu = round(100 * delta / (now - prior["time"]), 1)
            if prior is None:
                mem, stamp = None, now - MEMORY_INTERVAL
            elif now - prior["memTime"] < MEMORY_INTERVAL:
                mem, stamp = prior["ram"], prior["memTime"]
            else:
                mem, stamp = pss(tree), now
            current[key] = dict(ticks=ticks, usec=usec, time=now, memTime=stamp, ram=mem)
            name = f"{provider} {idx:02}" if usec is None or idx > 1 else provider
            rows.append(dict(key=key, name=name, provider=provider, pid=pid, group=usec is not None,
                             age=max(0, int(uptime - birth/HZ)), count=len(tree), cpu=cpu,
                             ram=mem, ramAge=int(now-stamp)))
        self.previous = current
        self.labels = {k: self.labels[k] for k in current}
        return dict(rows=rows, partial=partial)


def main():
    reader = Reader()
    while True:
        start = time.monotonic()
        try:
            result = reader.read()
        except (ValueError, OSError, IndexError):
            result = dict(rows=[], error=True)
            reader = Reader()
        print(json.dumps(result, separators=(",", ":")), flush=True)
        time.sleep(max(.25, INTERVAL - (time.monotonic()-start)))


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        sys.exit(0)
