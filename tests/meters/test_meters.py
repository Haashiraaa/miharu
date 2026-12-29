from __future__ import annotations

from pathlib import Path

import pytest
import requests

from miharu.meters import command, cpu, disk, http, memory
from miharu.schemas import State

MOUNTS = """\
proc /proc proc rw,relatime 0 0
/dev/vda1 / ext4 rw,relatime 0 0
/dev/vda1 /srv/bound ext4 rw,relatime 0 0
/dev/sdb /mnt/my\\040disk ext4 rw 0 0
/dev/loop3 /snap/core squashfs ro 0 0
/dev/sr0 /media/cd iso9660 ro 0 0
tmpfs /run tmpfs rw 0 0
"""


def test_only_real_disks_and_each_once() -> None:
    assert disk.places(MOUNTS) == ["/", "/mnt/my disk"]


def test_a_disk_that_can_not_be_read_is_left_out(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "mounts").write_text(f"/dev/a {tmp_path} ext4 rw 0 0\n/dev/b /not/there ext4 rw 0 0\n")
    monkeypatch.setattr(disk, "MOUNTS", tmp_path / "mounts")
    found = disk.Disk().measure({})
    assert [m.label for m in found] == [f"Disk {tmp_path}"] and 0 <= found[0].value <= 100


def test_memory_that_is_only_borrowed_is_free(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "m").write_text("MemTotal: 1000 kB\nMemFree: 50 kB\nMemAvailable: 600 kB\nHugePages_Total: 0\n")
    monkeypatch.setattr(memory, "MEMINFO", tmp_path / "m")
    assert memory.Memory().measure({})[0].value == pytest.approx(40)


def test_cpu_is_measured_between_two_looks(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cpu, "STAT", stat := tmp_path / "stat")
    state: State = {}
    stat.write_text("cpu  100 0 100 700 100 0 0 0 50 0\ncpu0 1\n")
    assert cpu.Cpu().measure(state) == []
    stat.write_text("cpu  130 0 100 760 110 0 0 0 80 0\ncpu0 1\n")
    assert cpu.Cpu().measure(state)[0].value == pytest.approx(30)
    stat.write_text("cpu  1 0 1 7 1 0 0 0 0 0\n")  # the server was restarted
    assert cpu.Cpu().measure(state) == []


def test_answer_time(monkeypatch: pytest.MonkeyPatch) -> None:
    meter = http.AnswerTime({"url": "http://me:hunter2@127.0.0.1:8000/health?key=k"})
    monkeypatch.setattr(http, "get", lambda _url, _timeout: 200)
    assert meter.measure({})[0].label == "Answer time of 127.0.0.1:8000/health"

    def fail(_url: str, _timeout: float) -> int:
        raise requests.ConnectionError

    monkeypatch.setattr(http, "get", fail)
    assert meter.measure({}) == []


def test_a_number_of_your_own() -> None:
    settings = {"label": "Orders waiting", "command": ["echo", " 12.5 "], "tell": "high", "least": 5}
    found = command.Command(settings).measure({})[0]
    assert (found.label, found.value, found.tell, found.least) == ("Orders waiting", 12.5, "high", 5)


@pytest.mark.parametrize("cmd", [["echo", "many"], ["echo", "nan"], ["false"]])
def test_no_number_is_a_failure(cmd: list[str]) -> None:
    with pytest.raises(ValueError, match="'Orders' printed no number"):
        command.Command({"label": "Orders", "command": cmd}).measure({})
