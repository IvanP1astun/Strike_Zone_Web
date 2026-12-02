"""Backup scripts, run against a fake `docker` command (no real database needed)."""
import gzip
import os
import shutil
import stat
import subprocess
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
DUMP_OK = "-- PostgreSQL database dump\nCREATE TABLE t (id int);\n-- PostgreSQL database dump complete\n"

FAKE_DOCKER = r'''#!/usr/bin/env bash
# args: compose exec -T <service> sh -c "<command>"
cmd="${*: -1}"
echo "$cmd" >> "$FAKE_LOG"
case "$cmd" in
  *pg_dump*)
    [ "$FAKE_MODE" = "fail" ] && exit 1
    printf '%s' "$FAKE_DUMP"
    [ "$FAKE_MODE" = "truncated" ] || printf '%s' "$FAKE_DUMP_END"
    ;;
  *"count(*) from information_schema"*) echo "${FAKE_TABLES:-25}" ;;
  *"count(*) from django_migrations"*) echo "${FAKE_MIGRATIONS:-40}" ;;
  *psql*) cat > "$FAKE_STDIN" ;;
esac
exit 0
'''


@pytest.fixture
def project(tmp_path):
    root = tmp_path / 'proj'
    (root / 'scripts').mkdir(parents=True)
    for name in ('backup.sh', 'restore.sh', 'verify_backup.sh'):
        shutil.copy(SCRIPTS / name, root / 'scripts' / name)
    (root / 'media').mkdir()
    (root / 'media' / 'a.txt').write_text('photo')
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    docker = bin_dir / 'docker'
    docker.write_text(FAKE_DOCKER)
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    return root, bin_dir, tmp_path


def run(project, script, *args, mode='ok', **env):
    root, bin_dir, tmp = project
    environment = dict(os.environ)
    environment.update({
        'PATH': '%s:%s' % (bin_dir, os.environ['PATH']),
        'BACKUP_DIR': str(tmp / 'backups'),
        'FAKE_LOG': str(tmp / 'calls.log'),
        'FAKE_STDIN': str(tmp / 'stdin.sql'),
        'FAKE_MODE': mode,
        'FAKE_DUMP': "-- PostgreSQL database dump\nCREATE TABLE t (id int);\n",
        'FAKE_DUMP_END': "-- PostgreSQL database dump complete\n",
    })
    environment.update(env)
    return subprocess.run(
        ['bash', str(root / 'scripts' / script), *args],
        env=environment, capture_output=True, text=True, input='',
    )


def backups(project, pattern):
    return sorted((project[2] / 'backups').glob(pattern))


def test_backup_creates_database_and_media_copies(project):
    result = run(project, 'backup.sh')
    assert result.returncode == 0, result.stderr
    (dump,) = backups(project, 'db-*.sql.gz')
    assert 'database dump complete' in gzip.open(dump, 'rt').read()
    assert len(backups(project, 'media-*.tar.gz')) == 1
    assert not backups(project, '*.part')
    assert stat.S_IMODE(dump.stat().st_mode) == 0o600  # private: it holds user data


def test_backup_uses_credentials_from_the_container(project):
    run(project, 'backup.sh')
    log = (project[2] / 'calls.log').read_text()
    assert '$POSTGRES_USER' in log and '$POSTGRES_DB' in log


def test_truncated_dump_is_not_kept(project):
    result = run(project, 'backup.sh', mode='truncated')
    assert result.returncode != 0
    assert 'incomplete' in result.stderr
    assert not backups(project, 'db-*')
    assert not backups(project, '*.part')


def test_failed_dump_is_not_kept(project):
    result = run(project, 'backup.sh', mode='fail')
    assert result.returncode != 0
    assert not backups(project, 'db-*')


def test_failed_backup_keeps_the_previous_good_one(project):
    run(project, 'backup.sh')
    (good,) = backups(project, 'db-*.sql.gz')
    run(project, 'backup.sh', mode='fail')
    assert backups(project, 'db-*.sql.gz') == [good]


def test_old_copies_are_deleted_new_ones_kept(project):
    backup_dir = project[2] / 'backups'
    backup_dir.mkdir()
    old, fresh, other = backup_dir / 'db-19990101-000000.sql.gz', backup_dir / 'db-29990101-000000.sql.gz', backup_dir / 'notes.txt'
    for path in (old, fresh, other):
        path.write_text('x')
    month_ago = time.time() - 30 * 86400
    os.utime(old, (month_ago, month_ago))
    os.utime(other, (month_ago, month_ago))
    result = run(project, 'backup.sh', BACKUP_KEEP_DAYS='14')
    assert result.returncode == 0, result.stderr
    assert not old.exists()
    assert fresh.exists() and other.exists()  # only our own file names are pruned


def test_backup_without_media(project):
    shutil.rmtree(project[0] / 'media')
    result = run(project, 'backup.sh')
    assert result.returncode == 0
    assert not backups(project, 'media-*')


# ------------------------------------------------------------------ restore

def make_dump(project, name='db.sql.gz', text=DUMP_OK):
    path = project[2] / name
    with gzip.open(path, 'wt') as handle:
        handle.write(text)
    return path


def test_restore_feeds_the_dump_to_psql(project):
    dump = make_dump(project)
    result = run(project, 'restore.sh', str(dump), '--yes')
    assert result.returncode == 0, result.stderr
    assert (project[2] / 'stdin.sql').read_text() == DUMP_OK
    log = (project[2] / 'calls.log').read_text()
    assert 'ON_ERROR_STOP=1' in log


def test_restore_asks_for_confirmation(project):
    dump = make_dump(project)
    root, bin_dir, tmp = project
    environment = dict(os.environ, PATH='%s:%s' % (bin_dir, os.environ['PATH']),
                       FAKE_LOG=str(tmp / 'calls.log'), FAKE_STDIN=str(tmp / 'stdin.sql'), FAKE_MODE='ok')
    result = subprocess.run(
        ['bash', str(root / 'scripts' / 'restore.sh'), str(dump)],
        env=environment, capture_output=True, text=True, input='n\n',
    )
    assert result.returncode == 1
    assert not (tmp / 'stdin.sql').exists()


def test_restore_rejects_missing_and_corrupt_files(project):
    assert run(project, 'restore.sh').returncode == 2
    assert run(project, 'restore.sh', '/nonexistent.sql.gz', '--yes').returncode == 2
    broken = project[2] / 'broken.sql.gz'
    broken.write_bytes(b'this is not gzip')
    assert run(project, 'restore.sh', str(broken), '--yes').returncode != 0
    assert not (project[2] / 'calls.log').exists()  # the database was not touched


# ------------------------------------------------------------------- verify

def test_verify_good_backup(project):
    dump = make_dump(project)
    result = run(project, 'verify_backup.sh', str(dump))
    assert result.returncode == 0, result.stderr
    assert 'restorable' in result.stdout
    log = (project[2] / 'calls.log').read_text()
    assert 'createdb' in log and 'dropdb' in log  # temporary database created and removed


def test_verify_uses_newest_backup_by_default(project):
    run(project, 'backup.sh')
    result = run(project, 'verify_backup.sh')
    assert result.returncode == 0, result.stderr
    assert 'db-' in result.stdout


def test_verify_detects_empty_restore(project):
    dump = make_dump(project)
    result = run(project, 'verify_backup.sh', str(dump), FAKE_TABLES='2')
    assert result.returncode == 1
    assert 'looks empty' in result.stderr
    assert 'dropdb' in (project[2] / 'calls.log').read_text()  # cleaned up even on failure


def test_verify_without_any_backup(project):
    assert run(project, 'verify_backup.sh').returncode == 2
