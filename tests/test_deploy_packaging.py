import shutil,subprocess,sys
from pathlib import Path
import pytest
from scripts.archive_payload import archive_bytes

ROOT=Path(__file__).resolve().parents[1]

def test_linux_deploy_payload_normalizes_crlf_and_bom(tmp_path):
    deploy=tmp_path/'deploy';deploy.mkdir()
    path=deploy/'update.sh';path.write_bytes(b'\xef\xbb\xbf#!/bin/bash\r\nset -Eeuo pipefail\r\n')
    assert archive_bytes(path,tmp_path)==b'#!/bin/bash\nset -Eeuo pipefail\n'
    other=deploy/'asset.bin';other.write_bytes(b'\xef\xbb\xbf\x00\r\n')
    assert archive_bytes(other,tmp_path)==other.read_bytes()

def test_packaged_update_script_executes_bash_options_before_help(tmp_path):
    # bash -n alone accepts `pipefail\r`; execute --help to catch that regression.
    bash=Path('C:/Program Files/Git/bin/bash.exe') if sys.platform=='win32' else Path(shutil.which('bash') or '/missing')
    if not bash.exists():pytest.skip('Bash is unavailable')
    path=tmp_path/'update-existing.sh'
    path.write_bytes(archive_bytes(ROOT/'deploy/update-existing.sh',ROOT))
    result=subprocess.run([str(bash),path.as_posix(),'--help'],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    assert 'Usage:' in result.stdout
