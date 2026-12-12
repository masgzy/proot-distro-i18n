#
# Proot-Distro - manage proot containers.
#
# Created by Sylirre <sylirre@termux.dev> for Termux project.
# Development assisted by Claude Code (https://claude.ai/code).
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
#

# Tests for the `pd web` panel: the in-process server, its auth gate,
# and the job runner (serialization, SystemExit codes, ANSI stripping).
# Network-free by design: install/update/mirror-test are NOT driven
# here (the live/ suite owns that); only local, deterministic behavior.

import json
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from proot_distro.commands import web as web_mod


TOKEN = "unit-test-token-0123456789"


@pytest.fixture
def panel():
    srv = web_mod.make_server("127.0.0.1", 0, TOKEN)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _req(srv, path, method="GET", token=TOKEN, body=None):
    url = f"http://127.0.0.1:{srv.server_address[1]}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        payload = e.read().decode() or "{}"
        return e.code, json.loads(payload)


def test_login_page_served_without_token(panel):
    with urllib.request.urlopen(
            f"http://127.0.0.1:{panel.server_address[1]}/", timeout=10) as r:
        page = r.read().decode()
    assert r.status == 200
    assert "pd web" in page
    # 页面本身绝不嵌入 token；它只作为登录后的 Authorization 头出现。
    assert TOKEN not in page


def test_api_requires_bearer_token(panel):
    assert _req(panel, "/api/overview", token=None)[0] == 401
    assert _req(panel, "/api/overview", token="wrong-token")[0] == 401
    assert _req(panel, "/api/overview")[0] == 200


def test_overview_shape(panel):
    status, data = _req(panel, "/api/overview")
    assert status == 200
    # containers/settings 走的是进程内数据层，无网络。
    assert isinstance(data["containers"], list)
    names = [s["name"] for s in data["settings"]]
    assert {"passthrough", "distro_mirror", "dns"} <= set(names)
    assert isinstance(data["mirror"]["url"], str) and data["mirror"]["url"]
    assert data["loopback"] is True
    assert {l["code"] for l in data["languages"]} == {"en", "zh_CN"}


def test_setting_put_and_reset_roundtrip(panel):
    status, data = _req(panel, "/api/setting/put", method="POST",
                       body={"item": "passthrough", "value": "true"})
    assert status == 200 and data["ok"] is True and data["value"] is True

    from proot_distro.settings import list_settings
    stored = {row[0]: row[1] for row in list_settings()}
    assert stored["passthrough"] is True

    status, data = _req(panel, "/api/setting/reset", method="POST",
                       body={"item": "passthrough"})
    assert status == 200 and "passthrough" in data["removed"]


def test_setting_put_rejects_bad_value(panel):
    status, data = _req(panel, "/api/setting/put", method="POST",
                       body={"item": "dns", "value": "999.1.1.1"})
    assert status == 400 and data["ok"] is False
    assert "not a valid IP" in data["error"]


def test_remove_needs_confirmation_and_existing_name(panel):
    status, data = _req(panel, "/api/remove", method="POST",
                       body={"name": "no-such", "confirm": "no-such"})
    assert status == 404 and data["ok"] is False
    status, data = _req(panel, "/api/remove", method="POST",
                       body={"name": "no-such", "confirm": "mismatch"})
    assert status == 400 and data["ok"] is False


def _wait_job(job, timeout=10.0):
    deadline = time.monotonic() + timeout
    while job.exit_code is None:
        if time.monotonic() > deadline:
            pytest.fail("job did not finish in time")
        time.sleep(0.02)


def test_job_runner_records_exit_code_and_strips_ansi():
    def fake_command():
        print("plain line")
        print("\x1b[31mcolored line\x1b[0m", file=sys.stderr)
        sys.exit(3)

    job = web_mod._start_job("fake", fake_command)
    assert job is not None
    _wait_job(job)
    assert job.exit_code == 3
    text = job.text()
    assert "plain line" in text
    assert "colored line" in text
    assert "\x1b[" not in text


def test_second_job_rejected_while_one_runs():
    started = threading.Event()

    def slow_command():
        print("working")
        started.set()
        time.sleep(1.0)

    job = web_mod._start_job("slow", slow_command)
    try:
        assert job is not None
        assert started.wait(timeout=5)
        busy = web_mod._start_job("busy", lambda: None)
        assert busy is None, "a second job must be rejected while one runs"
    finally:
        _wait_job(job, timeout=10)
