# -*- coding: utf-8 -*-
"""验证 whisper.cpp 引擎打包脚本的两个分支（模拟下载与本地包），不访问网络。"""
import os
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import fetch_whisper_engine as fwe  # noqa: E402


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def _block(*a, **kw):
        raise OSError("offline test: network disabled")
    monkeypatch.setattr(fwe.urllib.request, "urlopen", _block)


@pytest.fixture()
def fake_official_zip(tmp_path, monkeypatch):
    """用测试数据伪造大小与 SHA256，避开下载 9MB 原包与真值硬编码限制。"""
    import hashlib
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("whisper-bin-x64/whisper-cli.exe", b"fake-exe")
        zf.writestr("whisper-bin-x64/whisper.dll", b"fake-dll")
        zf.writestr("whisper-bin-x64/ggml.dll", b"fake-ggml")
        zf.writestr("whisper-bin-x64/ggml-cpu-x64.dll", b"fake-cpu")
        zf.writestr("whisper-bin-x64/should-ignore.txt", b"drop me")
    data = buf.getvalue()
    sha = hashlib.sha256(data).hexdigest().upper()
    monkeypatch.setattr(fwe, "ORIG_ZIP_SIZE", len(data))
    monkeypatch.setattr(fwe, "ORIG_ZIP_SHA256", sha)
    return data


def test_download_branch_produces_engine_zip(tmp_path, monkeypatch, fake_official_zip):
    def fake_download(url, dest):
        with open(dest, "wb") as f:
            f.write(fake_official_zip)

    monkeypatch.setattr(fwe, "_download", fake_download)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(fwe, "WHISPER_CPP_LICENSE_FALLBACK", "MIT License\n")

    out = fwe.ensure_engine_assets(str(tmp_path), force=True, local_zip="")
    assert os.path.isfile(out)
    import zipfile
    with zipfile.ZipFile(out, "r") as zf:
        names = zf.namelist()
    assert "whisper-cli.exe" in names
    assert "whisper.dll" in names
    assert "should-ignore.txt" not in names


def test_tampered_zip_is_rejected(tmp_path, monkeypatch):
    def bad_download(url, dest):
        with open(dest, "wb") as f:
            f.write(b"tampered content")

    monkeypatch.setattr(fwe, "_download", bad_download)
    with pytest.raises(RuntimeError):
        fwe.ensure_engine_assets(str(tmp_path), force=True, local_zip="")
