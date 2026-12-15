"""Check the process boundary and percentages without touching a live session."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"families/iris/components"))
import iris_agents as agents


class AgentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.app = self.base/"app.slice"
        self.app.mkdir()
        self.proc = self.base/"proc"
        self.proc.mkdir()
        (self.proc/"uptime").write_text("3000 100")
        self.claude = self.app/"app-com.anthropic.Claude-1.scope"
        self.claude.mkdir()
        self.t3 = self.app/"app-t3code.slice/app-t3code-agents.slice/provider/t3code-codex-abcd.scope"
        self.t3.mkdir(parents=True)
        self.clock = 10
        self.reader = agents.Reader()
        for p in [patch.object(agents, "APP", self.app), patch.object(agents, "PROC", self.proc),
                  patch.object(agents, "HZ", 100), patch.object(agents.time, "monotonic", lambda: self.clock)]:
            p.start()
            self.addCleanup(p.stop)

    def procfile(self, pid, name, parent, ticks=0, birth=200):
        p = self.proc / str(pid)
        p.mkdir(exist_ok=True)
        (p/"stat").write_text(f"{pid} ({name}) S {parent} " + "0 "*9 + f"{ticks} 0 " + "0 "*6 + f"{birth}\n")
        (p/"smaps_rollup").write_text("Pss: 500 kB\n")

    def sample(self):
        self.clock += 2
        return self.reader.read()["rows"]

    def test_partition(self):
        self.procfile(1, "claude-desktop", 0)
        self.procfile(2, "claude", 1)
        self.procfile(3, "a ) child", 2)
        self.procfile(4, "claude", 3)
        self.procfile(5, "browser", 1)
        self.procfile(6, "codex", 0)
        self.procfile(7, "tool", 6)
        (self.claude/"cgroup.procs").write_text("1\n2\n3\n3\n4\n5\n99\n")
        (self.t3/"cgroup.procs").write_text("6\n7\n")
        (self.t3/"cpu.stat").write_text("usage_usec 0\n")
        rows = self.sample()
        self.assertEqual([v["count"] for v in rows], [2, 1, 2])
        self.assertTrue(all(v["cpu"] is None and v["ram"] is None for v in rows))
        self.procfile(3, "a ) child", 2, ticks=100)
        (self.t3/"cpu.stat").write_text("usage_usec 4000000\n")
        rows = self.sample()
        self.assertEqual([v["cpu"] for v in rows], [50, 0, 200])
        self.assertEqual([v["ram"] for v in rows], [1000, 500, 1000])
        self.assertEqual([v["age"] for v in rows], [2998]*3)
        self.assertEqual([v["group"] for v in rows], [False, False, True])
        self.assertNotIn("child", str(rows))
        self.assertEqual([v["provider"] for v in rows], ["Claude", "Claude", "Codex"])

    def test_provider_independent_of_label_and_unknown_scope(self):
        for i, provider in enumerate(("opencode", "opencode", "claude", "unknown"), 1):
            self.procfile(i, "agent", 0, birth=200+i)
            scope = self.t3.parent/f"t3code-{provider}-{i}.scope"
            scope.mkdir()
            (scope/"cgroup.procs").write_text(str(i))
            (scope/"cpu.stat").write_text("usage_usec 0\n")
        rows = self.sample()
        self.assertEqual([r["provider"] for r in rows], ["OpenCode", "OpenCode", "Claude Code", "T3"])
        self.assertEqual(rows[1]["name"], "OpenCode 02")

    def test_reuse_and_missing(self):
        self.procfile(2, "claude", 0)
        (self.claude/"cgroup.procs").write_text("2\n")
        original = self.sample()[0]
        self.assertEqual(self.sample()[0]["ram"], 500)
        (self.proc/"2/smaps_rollup").unlink()
        self.assertEqual(self.sample()[0]["ram"], 500)
        self.clock += 20
        self.assertIsNone(self.sample()[0]["ram"])
        self.procfile(2, "claude", 0, ticks=100, birth=400)
        new = self.sample()[0]
        self.assertNotEqual(original["key"], new["key"])
        self.assertIsNone(new["cpu"])
        (self.claude/"cgroup.procs").write_text("")
        self.assertEqual(self.sample(), [])
        self.assertEqual(self.reader.previous, {})


if __name__ == "__main__":
    unittest.main()
