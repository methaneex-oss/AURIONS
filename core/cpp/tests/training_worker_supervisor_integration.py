from __future__ import annotations

import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def make_worker(root: Path, mode: str) -> Path:
    package = root / "aurions_ml"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "mode").write_text(mode, encoding="utf-8")
    (package / "training_worker.py").write_text(
        """
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

mode = Path(__file__).with_name('mode').read_text(encoding='utf-8')
if mode == 'exit_before_gate':
    Path(__file__).with_name('worker.pid').write_text(str(os.getpid()), encoding='utf-8')
    raise SystemExit(0)

gate_fd = os.environ.get('AURIONS_WORKER_START_GATE_FD')
if gate_fd is not None:
    gate_token = os.read(int(gate_fd), 1)
    os.close(int(gate_fd))
    if gate_token != b'\x01':
        raise SystemExit('start gate closed before process identity registration')

parser = argparse.ArgumentParser()
parser.add_argument('--worker-job-ref', required=True)
args, _ = parser.parse_known_args()
if mode in ('success', 'heartbeat'):
    if mode == 'heartbeat':
        time.sleep(3.5)
    if 'AURIONS_SUPERVISOR_TEST_SECRET' in os.environ:
        raise SystemExit('secret environment variable leaked into worker')
    print(json.dumps({
        'schema_version': 'aurions.training-worker-result.v1',
        'worker_job_ref': args.worker_job_ref,
        'status': 'completed',
        'admission_id': 'admission:test',
        'training_result': {
            'candidate_status': 'quarantined',
            'activation_eligible': False,
            'checkpoint': {
                'uri': 'artifact://sha256/' + ('b' * 64),
                'sha256': 'b' * 64,
                'size_bytes': 123
            }
        }
    }, sort_keys=True))
elif mode == 'invalid':
    print(json.dumps({
        'schema_version': 'aurions.training-worker-result.v1',
        'worker_job_ref': args.worker_job_ref,
        'status': 'completed',
        'admission_id': 'admission:test',
        'training_result': {
            'candidate_status': 'active',
            'activation_eligible': True,
            'checkpoint': {
                'uri': 'artifact://sha256/' + ('b' * 64),
                'sha256': 'b' * 64,
                'size_bytes': 123
            }
        }
    }, sort_keys=True))
elif mode in ('missing_admission', 'digest_mismatch', 'wrong_worker_ref'):
    payload = {
        'schema_version': 'aurions.training-worker-result.v1',
        'worker_job_ref': 'wrong-worker' if mode == 'wrong_worker_ref' else args.worker_job_ref,
        'status': 'completed',
        'training_result': {
            'candidate_status': 'quarantined',
            'activation_eligible': False,
            'checkpoint': {
                'uri': 'artifact://sha256/' + ('b' * 64),
                'sha256': ('c' if mode == 'digest_mismatch' else 'b') * 64,
                'size_bytes': 123
            }
        }
    }
    if mode != 'missing_admission':
        payload['admission_id'] = 'admission:test'
    print(json.dumps(payload, sort_keys=True))
elif mode == 'malformed_json':
    print('{"schema_version":"aurions.training-worker-result.v1",')
elif mode == 'duplicate_keys':
    print('{"schema_version":"aurions.training-worker-result.v1","schema_version":"wrong","worker_job_ref":"' + args.worker_job_ref + '","status":"completed","admission_id":"admission:test","training_result":{"candidate_status":"quarantined","activation_eligible":false,"checkpoint":{"uri":"artifact://sha256/' + ('b' * 64) + '","sha256":"' + ('b' * 64) + '"}}}')
elif mode == 'nested_decoys':
    print(json.dumps({
        'schema_version': 'aurions.training-worker-result.v1',
        'worker_job_ref': args.worker_job_ref,
        'status': 'completed',
        'admission_id': 'admission:test',
        'candidate_status': 'quarantined',
        'activation_eligible': False,
        'checkpoint': {'uri': 'artifact://sha256/' + ('b' * 64), 'sha256': 'b' * 64},
        'training_result': {
            'candidate_status': 'active',
            'activation_eligible': True,
            'checkpoint': {'uri': 'artifact://sha256/' + ('c' * 64), 'sha256': 'c' * 64}
        }
    }))
elif mode == 'overflow':
    print('x' * (1024 * 1024 + 128))
elif mode == 'failure':
    print('synthetic worker failure', file=sys.stderr)
    raise SystemExit(7)
elif mode == 'descendant_cancel':
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    Path(__file__).with_name('child.pid').write_text(str(child.pid), encoding='utf-8')
    time.sleep(60)
elif mode == 'leader_exit_descendant':
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    Path(__file__).with_name('child.pid').write_text(str(child.pid), encoding='utf-8')
    # Exit successfully while the descendant keeps inherited output pipes open.
    raise SystemExit(0)
elif mode == 'crash_parent':
    Path(__file__).with_name('worker.pid').write_text(str(os.getpid()), encoding='utf-8')
    time.sleep(60)
elif mode in ('timeout', 'cancel'):
    time.sleep(60)
else:
    raise SystemExit('unknown fake worker mode')
""",
        encoding="utf-8",
    )
    return root


def prepare(root: Path, mode: str):
    task_db = root / "tasks.sqlite"
    governance_db = root / "governance.sqlite"
    memory_db = root / "memory.sqlite"
    artifact_store = root / "artifacts"
    artifact_store.mkdir(parents=True)
    governance_db.touch()
    memory_db.touch()
    module_root = make_worker(root / f"worker-{mode}", mode)
    return task_db, governance_db, memory_db, artifact_store, module_root


def command(binary: str, paths, timeout: int):
    task_db, governance_db, memory_db, artifact_store, module_root = paths
    return [
        binary, "model", "train",
        str(task_db), sys.executable, str(module_root),
        str(governance_db), str(memory_db), str(artifact_store),
        "manifest:test", "owner:test", "model:aurions-v1",
        "project:aurions", "scope:foundation-v1", "policy:v1",
        "rights-snapshot:v1", "a" * 64, "1", "0", str(timeout),
    ]


def rows(task_db: Path):
    with sqlite3.connect(task_db) as connection:
        return list(connection.execute(
            "SELECT state, checkpoint_refs_json FROM task_runs"
        ))


def build_gate_write_interposer(root: Path) -> Path:
    """Build a supervisor-only hook that pauses the one-byte gate release."""
    source = root / "hold_worker_gate.c"
    library = root / "hold_worker_gate.so"
    source.write_text(
        r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

typedef ssize_t (*write_function)(int, const void *, size_t);

ssize_t write(int fd, const void *buffer, size_t count) {
    static write_function real_write = NULL;
    if (real_write == NULL) {
        real_write = (write_function)dlsym(RTLD_NEXT, "write");
        if (real_write == NULL) _exit(119);
    }
    const char *mode = getenv("AURIONS_TEST_GATE_MODE");
    struct stat status;
    if (mode != NULL && buffer != NULL && count == 1 &&
        *(const unsigned char *)buffer == 1 &&
        fstat(fd, &status) == 0 && S_ISFIFO(status.st_mode)) {
        if (strcmp(mode, "invalid") == 0) {
            const unsigned char invalid_token = 2;
            return real_write(fd, &invalid_token, 1);
        }
        if (strcmp(mode, "fail") == 0) {
            errno = EIO;
            return -1;
        }
        if (strcmp(mode, "wait-worker-exit") == 0) {
            const char *pid_file = getenv("AURIONS_TEST_WORKER_PID_FILE");
            if (pid_file != NULL) {
                for (int attempt = 0; attempt < 500; ++attempt) {
                    int marker_fd = open(pid_file, O_RDONLY);
                    if (marker_fd >= 0) {
                        char pid_text[64] = {0};
                        const ssize_t pid_size = read(marker_fd, pid_text, sizeof(pid_text) - 1);
                        close(marker_fd);
                        if (pid_size > 0) {
                            char proc_path[96];
                            (void)snprintf(proc_path, sizeof(proc_path), "/proc/%ld/stat",
                                strtol(pid_text, NULL, 10));
                            int proc_fd = open(proc_path, O_RDONLY);
                            if (proc_fd < 0) break;
                            char proc_stat[4096] = {0};
                            const ssize_t stat_size = read(proc_fd, proc_stat, sizeof(proc_stat) - 1);
                            close(proc_fd);
                            if (stat_size > 0) {
                                char *close_paren = strrchr(proc_stat, ')');
                                if (close_paren != NULL && close_paren[1] == ' ' &&
                                    close_paren[2] == 'Z')
                                    break;
                            }
                        }
                    }
                    usleep(10000);
                }
            }
        }
        if (strcmp(mode, "hold") == 0) {
            // At the instant the supervisor attempts gate release, both
            // captured output pipes must already be nonblocking. This proves
            // setup completed while the worker was still held behind FD 3.
            int read_pipe_count = 0;
            int all_read_pipes_nonblocking = 1;
            for (int candidate = 3; candidate < 256; ++candidate) {
                struct stat pipe_status;
                if (fstat(candidate, &pipe_status) != 0 || !S_ISFIFO(pipe_status.st_mode))
                    continue;
                const int flags = fcntl(candidate, F_GETFL);
                if (flags < 0 || (flags & O_ACCMODE) != O_RDONLY) continue;
                ++read_pipe_count;
                if ((flags & O_NONBLOCK) == 0) all_read_pipes_nonblocking = 0;
            }
            const char *nonblocking_marker = getenv("AURIONS_TEST_NONBLOCKING_MARKER");
            if (nonblocking_marker != NULL && read_pipe_count == 2 &&
                all_read_pipes_nonblocking) {
                int ready_fd = open(nonblocking_marker, O_WRONLY | O_CREAT | O_TRUNC, 0600);
                if (ready_fd >= 0) {
                    (void)real_write(ready_fd, "ready", 5);
                    close(ready_fd);
                }
            }
            const char *marker = getenv("AURIONS_TEST_GATE_MARKER");
            if (marker != NULL) {
                int marker_fd = open(marker, O_WRONLY | O_CREAT | O_TRUNC, 0600);
                if (marker_fd >= 0) {
                    (void)real_write(marker_fd, "blocked", 7);
                    close(marker_fd);
                }
            }
            for (;;) pause();
        }
    }
    return real_write(fd, buffer, count);
}
""",
        encoding="utf-8",
    )
    built = subprocess.run(
        ["cc", "-shared", "-fPIC", "-o", str(library), str(source), "-ldl"],
        text=True, capture_output=True, check=False, timeout=20,
    )
    assert built.returncode == 0, built.stderr
    return library


def gate_environment(interposer: Path, mode: str):
    env = dict(os.environ)
    env["LD_PRELOAD"] = str(interposer)
    # GCC's ASan runtime is linked into the supervisor binary. Permit the
    # test-only interposer to precede that runtime so it can observe the
    # gate write; dlsym(RTLD_NEXT) then delegates to ASan's write interceptor.
    if "ASAN_OPTIONS" in env:
        env["ASAN_OPTIONS"] += ":verify_asan_link_order=0"
    env["AURIONS_TEST_GATE_MODE"] = mode
    return env


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: training_worker_supervisor_integration.py <aurions-binary>")
    binary = sys.argv[1]
    with tempfile.TemporaryDirectory(prefix="aurions-training-supervisor-") as directory:
        root = Path(directory)

        relative_paths = prepare(root / "relative-python", "success")
        relative_command = command(binary, relative_paths, 10)
        relative_command[4] = "python"
        relative = subprocess.run(
            relative_command,
            text=True, capture_output=True, timeout=20, check=False,
        )
        assert relative.returncode != 0
        assert "absolute executable Python path" in relative.stderr
        assert not relative_paths[0].exists(), "invalid executable path must fail before task creation"

        success_paths = prepare(root / "success", "success")
        env = dict(os.environ)
        env["AURIONS_SUPERVISOR_TEST_SECRET"] = "must-not-cross-worker-boundary"
        success = subprocess.run(
            command(binary, success_paths, 10),
            text=True, capture_output=True, timeout=20, env=env, check=False,
        )
        assert success.returncode == 0, success.stderr
        result = json.loads(success.stdout)
        assert result["state"] == "completed"
        assert result["worker_result"]["schema_version"] == "aurions.training-worker-result.v1"
        assert result["worker_result"]["worker_job_ref"] == result["task_run_id"]
        assert rows(success_paths[0])[0][0] == "completed"
        assert "artifact://sha256/" + ("b" * 64) in rows(success_paths[0])[0][1]

        heartbeat_paths = prepare(root / "heartbeat", "heartbeat")
        heartbeat = subprocess.run(
            command(binary, heartbeat_paths, 10),
            text=True, capture_output=True, timeout=20, check=False,
        )
        assert heartbeat.returncode == 0, heartbeat.stderr
        with sqlite3.connect(heartbeat_paths[0]) as connection:
            registered, updated = connection.execute(
                "SELECT registered_at_ms,updated_at_ms FROM task_run_execution"
            ).fetchone()
        assert updated - registered >= 1500, (
            f"supervisor heartbeat did not advance during worker execution: {registered}, {updated}"
        )

        # Deterministically kill the supervisor after the worker is spawned and
        # its process identity is durable, but before the start-gate token is
        # written. The worker must observe EOF and exit without entering its
        # argument/admission/training path (the fixture's worker.pid is written
        # only after the gate opens).
        pre_release_paths = prepare(root / "pre-release-gate", "crash_parent")
        gate_marker = root / "gate-release-blocked"
        gate_interposer = build_gate_write_interposer(root)
        gate_env = gate_environment(gate_interposer, "hold")
        gate_env["AURIONS_TEST_GATE_MARKER"] = str(gate_marker)
        nonblocking_marker = root / "nonblocking-ready-before-gate"
        gate_env["AURIONS_TEST_NONBLOCKING_MARKER"] = str(nonblocking_marker)
        pre_release = subprocess.Popen(
            command(binary, pre_release_paths, 30),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=gate_env,
        )
        try:
            gate_deadline = time.monotonic() + 10
            while not gate_marker.exists() and pre_release.poll() is None and time.monotonic() < gate_deadline:
                time.sleep(0.01)
            assert gate_marker.exists(), "supervisor never reached the start-gate release write"
            assert nonblocking_marker.exists(), (
                "supervisor attempted gate release before configuring both output pipes as nonblocking"
            )
            with sqlite3.connect(pre_release_paths[0]) as connection:
                registered_task = connection.execute(
                    "SELECT task_run_id,state FROM task_runs ORDER BY created_at_ms DESC LIMIT 1"
                ).fetchone()
                assert registered_task and registered_task[1] == "running", registered_task
                registered_worker = connection.execute(
                    "SELECT worker_pid,worker_start_ticks,worker_process_group "
                    "FROM task_run_execution WHERE task_run_id=?",
                    (registered_task[0],),
                ).fetchone()
            assert registered_worker and all(value is not None for value in registered_worker), (
                f"worker identity was not durable before gate release: {registered_worker}"
            )
            gated_worker_pid = registered_worker[0]
            gated_worker_pid_file = pre_release_paths[4] / "aurions_ml" / "worker.pid"
            assert not gated_worker_pid_file.exists(), "worker performed a post-gate side effect before release"
        finally:
            # Even a failed assertion must not strand the supervisor or its gated child.
            if pre_release.poll() is None:
                pre_release.kill()
                pre_release.wait(timeout=5)
            pre_release.communicate(timeout=5)

        gated_worker_terminated = False
        for _ in range(100):
            try:
                worker_stat = Path(f"/proc/{gated_worker_pid}/stat").read_text(encoding="utf-8")
                worker_state = worker_stat.rsplit(")", 1)[1].strip().split()[0]
                if worker_state == "Z":
                    gated_worker_terminated = True
                    break
            except FileNotFoundError:
                gated_worker_terminated = True
                break
            time.sleep(0.05)
        assert gated_worker_terminated, (
            f"worker {gated_worker_pid} did not exit after supervisor death closed the start gate"
        )
        assert not gated_worker_pid_file.exists(), (
            "worker crossed the start gate and performed a side effect after supervisor death"
        )
        pre_release_recovery = subprocess.run(
            [binary, "task", "recover", str(pre_release_paths[0])],
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert pre_release_recovery.returncode == 0, pre_release_recovery.stderr
        pre_release_payload = json.loads(pre_release_recovery.stdout)
        assert len(pre_release_payload["recovered"]) == 1, pre_release_payload
        assert pre_release_payload["recovered"][0]["state"] == "lost", pre_release_payload
        assert rows(pre_release_paths[0])[0][0] == "lost"

        # Invalid token: the supervisor's write succeeds, but the worker must
        # reject any byte other than 0x01 before its first post-gate side effect.
        invalid_gate_paths = prepare(root / "invalid-gate-token", "crash_parent")
        invalid_gate = subprocess.run(
            command(binary, invalid_gate_paths, 10),
            text=True, capture_output=True, timeout=20,
            env=gate_environment(gate_interposer, "invalid"), check=False,
        )
        assert invalid_gate.returncode != 0, invalid_gate.stdout
        assert rows(invalid_gate_paths[0])[0][0] == "failed"
        invalid_worker_pid_file = invalid_gate_paths[4] / "aurions_ml" / "worker.pid"
        assert not invalid_worker_pid_file.exists(), "worker accepted an invalid start-gate token"
        with sqlite3.connect(invalid_gate_paths[0]) as connection:
            invalid_worker_pid = connection.execute(
                "SELECT worker_pid FROM task_run_execution"
            ).fetchone()[0]
        invalid_worker_terminated = False
        for _ in range(100):
            try:
                worker_stat = Path(f"/proc/{invalid_worker_pid}/stat").read_text(encoding="utf-8")
                worker_state = worker_stat.rsplit(")", 1)[1].strip().split()[0]
                if worker_state == "Z":
                    invalid_worker_terminated = True
                    break
            except FileNotFoundError:
                invalid_worker_terminated = True
                break
            time.sleep(0.05)
        assert invalid_worker_terminated, "worker remained alive after rejecting an invalid gate token"

        # Failed write: force EIO on the real gate pipe. The supervisor must
        # kill/reap the still-blocked worker and persist a failed task run.
        failed_gate_paths = prepare(root / "failed-gate-write", "crash_parent")
        failed_gate = subprocess.run(
            command(binary, failed_gate_paths, 10),
            text=True, capture_output=True, timeout=20,
            env=gate_environment(gate_interposer, "fail"), check=False,
        )
        assert failed_gate.returncode != 0, failed_gate.stdout
        assert "could not release the registered AURIONS training worker" in failed_gate.stderr
        assert rows(failed_gate_paths[0])[0][0] == "failed"
        failed_worker_pid_file = failed_gate_paths[4] / "aurions_ml" / "worker.pid"
        assert not failed_worker_pid_file.exists(), "worker ran despite failed gate release"
        with sqlite3.connect(failed_gate_paths[0]) as connection:
            failed_worker_pid = connection.execute(
                "SELECT worker_pid FROM task_run_execution"
            ).fetchone()[0]
        failed_worker_terminated = False
        for _ in range(100):
            try:
                worker_stat = Path(f"/proc/{failed_worker_pid}/stat").read_text(encoding="utf-8")
                worker_state = worker_stat.rsplit(")", 1)[1].strip().split()[0]
                if worker_state == "Z":
                    failed_worker_terminated = True
                    break
            except FileNotFoundError:
                failed_worker_terminated = True
                break
            time.sleep(0.05)
        assert failed_worker_terminated, "worker process survived a failed start-gate write"

        # The child can exit before it reads FD 3. The parent write then
        # receives EPIPE; SIGPIPE must not terminate the supervisor before
        # it records the failed run and reaps the already-exited worker.
        early_exit_paths = prepare(root / "worker-exits-before-gate", "exit_before_gate")
        early_exit_pid_file = early_exit_paths[4] / "aurions_ml" / "worker.pid"
        early_exit_env = gate_environment(gate_interposer, "wait-worker-exit")
        early_exit_env["AURIONS_TEST_WORKER_PID_FILE"] = str(early_exit_pid_file)
        early_exit = subprocess.run(
            command(binary, early_exit_paths, 10),
            text=True, capture_output=True, timeout=20,
            env=early_exit_env, check=False,
        )
        assert early_exit.returncode != 0, early_exit.stdout
        assert "could not release the registered AURIONS training worker" in early_exit.stderr
        assert rows(early_exit_paths[0])[0][0] == "failed"
        assert early_exit_pid_file.exists(), "early-exit worker did not reach its deterministic fixture"
        early_exit_pid = int(early_exit_pid_file.read_text(encoding="utf-8"))
        assert not Path(f"/proc/{early_exit_pid}").exists(), (
            "supervisor failed to reap the worker that exited before gate release"
        )

        invalid_paths = prepare(root / "invalid", "invalid")
        invalid = subprocess.run(
            command(binary, invalid_paths, 10),
            text=True, capture_output=True, timeout=20, check=False,
        )
        assert invalid.returncode != 0
        assert "invalid result contract" in invalid.stderr
        assert rows(invalid_paths[0])[0][0] == "failed"

        for mode in ("missing_admission", "digest_mismatch", "wrong_worker_ref", "duplicate_keys", "nested_decoys", "malformed_json"):
            invalid_contract_paths = prepare(root / mode, mode)
            invalid_contract = subprocess.run(
                command(binary, invalid_contract_paths, 10),
                text=True, capture_output=True, timeout=20, check=False,
            )
            assert invalid_contract.returncode != 0, mode
            assert "invalid result contract" in invalid_contract.stderr, mode
            assert rows(invalid_contract_paths[0])[0][0] == "failed", mode

        overflow_paths = prepare(root / "overflow", "overflow")
        overflow = subprocess.run(
            command(binary, overflow_paths, 10),
            text=True, capture_output=True, timeout=20, check=False,
        )
        assert overflow.returncode != 0
        assert "output limit" in overflow.stderr.lower() or "timeout" in overflow.stderr.lower()
        assert rows(overflow_paths[0])[0][0] == "failed"

        failure_paths = prepare(root / "failure", "failure")
        failure = subprocess.run(
            command(binary, failure_paths, 10),
            text=True, capture_output=True, timeout=20, check=False,
        )
        assert failure.returncode != 0
        assert "synthetic worker failure" in failure.stderr
        assert rows(failure_paths[0])[0][0] == "failed"

        timeout_paths = prepare(root / "timeout", "timeout")
        timeout = subprocess.run(
            command(binary, timeout_paths, 1),
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert timeout.returncode != 0
        assert "timeout" in timeout.stderr.lower()
        assert rows(timeout_paths[0])[0][0] == "failed"

        leader_exit_paths = prepare(root / "leader-exit-descendant", "leader_exit_descendant")
        leader_exit_process = subprocess.Popen(
            command(binary, leader_exit_paths, 1),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        leader_pid_file = leader_exit_paths[4] / "aurions_ml" / "child.pid"
        leader_deadline = time.monotonic() + 5
        while not leader_pid_file.exists() and time.monotonic() < leader_deadline:
            time.sleep(0.02)
        assert leader_pid_file.exists(), "worker did not start the pipe-holding descendant"
        leader_child_pid = int(leader_pid_file.read_text(encoding="utf-8"))
        leader_stdout, leader_stderr = leader_exit_process.communicate(timeout=10)
        assert leader_exit_process.returncode != 0, leader_stdout
        assert "timeout" in leader_stderr.lower(), leader_stderr
        assert rows(leader_exit_paths[0])[0][0] == "failed"
        leader_child_terminated = False
        for _ in range(100):
            try:
                stat = Path(f"/proc/{leader_child_pid}/stat").read_text(encoding="utf-8")
                state = stat.rsplit(")", 1)[1].strip().split()[0]
                if state == "Z":
                    leader_child_terminated = True
                    break
            except FileNotFoundError:
                leader_child_terminated = True
                break
            time.sleep(0.05)
        assert leader_child_terminated, (
            f"worker descendant {leader_child_pid} survived after worker leader exited"
        )

        cancel_paths = prepare(root / "cancel", "cancel")
        process = subprocess.Popen(
            command(binary, cancel_paths, 30),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        cancel_deadline = time.monotonic() + 5
        cancel_worker_registered = False
        while time.monotonic() < cancel_deadline:
            try:
                with sqlite3.connect(cancel_paths[0]) as connection:
                    task = connection.execute(
                        "SELECT r.state,e.worker_pid FROM task_runs r "
                        "JOIN task_run_execution e USING(task_run_id) "
                        "ORDER BY r.created_at_ms DESC LIMIT 1"
                    ).fetchone()
                if task and task[0] == "running" and task[1] is not None:
                    cancel_worker_registered = True
                    break
            except sqlite3.OperationalError as error:
                if "no such table" not in str(error).lower():
                    raise
            time.sleep(0.02)
        assert cancel_worker_registered, "cancel worker was not durably registered before SIGINT"
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=10)
        assert process.returncode != 0, stdout
        assert "cancel" in stderr.lower(), stderr
        assert rows(cancel_paths[0])[0][0] == "cancelled"

        descendant_paths = prepare(root / "descendant-cancel", "descendant_cancel")
        process = subprocess.Popen(
            command(binary, descendant_paths, 30),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        pid_file = descendant_paths[4] / "aurions_ml" / "child.pid"
        deadline = time.monotonic() + 5
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert pid_file.exists(), "worker did not start its descendant process"
        child_pid = int(pid_file.read_text(encoding="utf-8"))
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=10)
        assert process.returncode != 0, stdout
        assert "cancel" in stderr.lower(), stderr
        assert rows(descendant_paths[0])[0][0] == "cancelled"

        # The process-group cancellation must terminate descendants too. A
        # short-lived zombie is considered terminated; a running/sleeping
        # descendant after the supervisor exits is a leak.
        child_terminated = False
        for _ in range(100):
            try:
                stat = Path(f"/proc/{child_pid}/stat").read_text(encoding="utf-8")
                state = stat.rsplit(")", 1)[1].strip().split()[0]
                if state == "Z":
                    child_terminated = True
                    break
            except FileNotFoundError:
                child_terminated = True
                break
            time.sleep(0.05)
        assert child_terminated, f"worker descendant {child_pid} survived process-group cancellation"


        crash_paths = prepare(root / "crash-parent", "crash_parent")
        crash_process = subprocess.Popen(
            command(binary, crash_paths, 30),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        crash_worker_pid_file = crash_paths[4] / "aurions_ml" / "worker.pid"
        crash_deadline = time.monotonic() + 5
        while not crash_worker_pid_file.exists() and time.monotonic() < crash_deadline:
            time.sleep(0.02)
        assert crash_worker_pid_file.exists(), "crash-recovery worker did not start"
        crash_worker_pid = int(crash_worker_pid_file.read_text(encoding="utf-8"))
        task_run_id = None
        supervisor_identity = None
        identity_deadline = time.monotonic() + 5
        while time.monotonic() < identity_deadline:
            with sqlite3.connect(crash_paths[0]) as connection:
                task = connection.execute(
                    "SELECT task_run_id,state FROM task_runs ORDER BY created_at_ms DESC LIMIT 1"
                ).fetchone()
                if task and task[1] == "running":
                    identity = connection.execute(
                        "SELECT supervisor_pid,worker_pid,worker_process_group "
                        "FROM task_run_execution WHERE task_run_id=?",
                        (task[0],),
                    ).fetchone()
                    if identity and identity[1] == crash_worker_pid and identity[2] == crash_worker_pid:
                        task_run_id = task[0]
                        supervisor_identity = identity
                        break
            time.sleep(0.02)
        assert task_run_id is not None and supervisor_identity is not None, (
            "supervisor/worker process identities were not durably registered"
        )

        # Simulate an uncatchable supervisor crash. The worker remains in its
        # own process group until the next process performs explicit recovery.
        crash_process.kill()
        crash_process.wait(timeout=5)
        recovered = subprocess.run(
            [binary, "task", "recover", str(crash_paths[0])],
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert recovered.returncode == 0, recovered.stderr
        recovery_payload = json.loads(recovered.stdout)
        assert len(recovery_payload["recovered"]) == 1, recovery_payload
        recovered_run = recovery_payload["recovered"][0]
        assert recovered_run["state"] == "lost"
        assert recovered_run["worker_group_terminated"] is True, recovery_payload
        assert rows(crash_paths[0])[0][0] == "lost"

        crash_worker_terminated = False
        for _ in range(100):
            try:
                stat = Path(f"/proc/{crash_worker_pid}/stat").read_text(encoding="utf-8")
                state = stat.rsplit(")", 1)[1].strip().split()[0]
                if state == "Z":
                    crash_worker_terminated = True
                    break
            except FileNotFoundError:
                crash_worker_terminated = True
                break
            time.sleep(0.05)
        assert crash_worker_terminated, (
            f"orphaned training worker {crash_worker_pid} survived crash recovery"
        )
        crash_stdout, crash_stderr = crash_process.communicate(timeout=5)
        second_recovery = subprocess.run(
            [binary, "task", "recover", str(crash_paths[0])],
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert second_recovery.returncode == 0, second_recovery.stderr
        assert json.loads(second_recovery.stdout)["recovered"] == []
        assert rows(crash_paths[0])[0][0] == "lost"


        # Missing worker identity is not proof of cleanup. Simulate the narrow
        # spawn-to-registration crash window by removing the persisted identity,
        # then ensure recovery reports the worker group as unverified rather than
        # claiming it was terminated. Clean up the fixture explicitly afterward.
        incomplete_paths = prepare(root / "incomplete-worker-identity", "crash_parent")
        incomplete_process = subprocess.Popen(
            command(binary, incomplete_paths, 30),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        incomplete_worker_file = incomplete_paths[4] / "aurions_ml" / "worker.pid"
        incomplete_deadline = time.monotonic() + 5
        while not incomplete_worker_file.exists() and time.monotonic() < incomplete_deadline:
            time.sleep(0.02)
        assert incomplete_worker_file.exists(), "incomplete-identity worker did not start"
        incomplete_worker_pid = int(incomplete_worker_file.read_text(encoding="utf-8"))
        incomplete_task_id = None
        identity_deadline = time.monotonic() + 5
        while time.monotonic() < identity_deadline:
            with sqlite3.connect(incomplete_paths[0]) as connection:
                task = connection.execute(
                    "SELECT task_run_id,state FROM task_runs ORDER BY created_at_ms DESC LIMIT 1"
                ).fetchone()
                if task and task[1] == "running":
                    identity = connection.execute(
                        "SELECT worker_pid FROM task_run_execution WHERE task_run_id=?",
                        (task[0],),
                    ).fetchone()
                    if identity and identity[0] == incomplete_worker_pid:
                        incomplete_task_id = task[0]
                        break
            time.sleep(0.02)
        assert incomplete_task_id is not None, "worker identity was not initially persisted"
        with sqlite3.connect(incomplete_paths[0]) as connection:
            connection.execute(
                "UPDATE task_run_execution SET worker_pid=NULL,worker_start_ticks=NULL,"
                "worker_process_group=NULL WHERE task_run_id=?",
                (incomplete_task_id,),
            )
            connection.commit()
        incomplete_process.kill()
        incomplete_process.wait(timeout=5)
        incomplete_recovery = subprocess.run(
            [binary, "task", "recover", str(incomplete_paths[0])],
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert incomplete_recovery.returncode == 0, incomplete_recovery.stderr
        incomplete_payload = json.loads(incomplete_recovery.stdout)
        assert len(incomplete_payload["recovered"]) == 1, incomplete_payload
        assert incomplete_payload["recovered"][0]["state"] == "lost"
        assert incomplete_payload["recovered"][0]["worker_group_terminated"] is False, incomplete_payload
        try:
            worker_stat = Path(f"/proc/{incomplete_worker_pid}/stat").read_text(encoding="utf-8")
            worker_state = worker_stat.rsplit(")", 1)[1].strip().split()[0]
            assert worker_state not in ("Z", "X"), "fixture worker exited before the assertion"
        except FileNotFoundError:
            raise AssertionError("fixture worker disappeared before recovery could report uncertainty")
        os.killpg(incomplete_worker_pid, signal.SIGKILL)
        incomplete_process.communicate(timeout=5)

        # A live but stalled supervisor must lose its lease, be terminated using
        # the recorded PID/start-time identity, and have its worker group reaped.
        stalled_paths = prepare(root / "stalled-supervisor", "crash_parent")
        stalled_process = subprocess.Popen(
            command(binary, stalled_paths, 30),
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        stalled_worker_file = stalled_paths[4] / "aurions_ml" / "worker.pid"
        stalled_deadline = time.monotonic() + 5
        while not stalled_worker_file.exists() and time.monotonic() < stalled_deadline:
            time.sleep(0.02)
        assert stalled_worker_file.exists(), "stalled-supervisor worker did not start"
        stalled_worker_pid = int(stalled_worker_file.read_text(encoding="utf-8"))
        stalled_task_id = None
        identity_deadline = time.monotonic() + 5
        while time.monotonic() < identity_deadline:
            with sqlite3.connect(stalled_paths[0]) as connection:
                stalled_task = connection.execute(
                    "SELECT task_run_id,state FROM task_runs ORDER BY created_at_ms DESC LIMIT 1"
                ).fetchone()
                if stalled_task and stalled_task[1] == "running":
                    identity = connection.execute(
                        "SELECT worker_pid FROM task_run_execution WHERE task_run_id=?",
                        (stalled_task[0],),
                    ).fetchone()
                    if identity and identity[0] == stalled_worker_pid:
                        stalled_task_id = stalled_task[0]
                        break
            time.sleep(0.02)
        assert stalled_task_id is not None, "stalled worker identity was not persisted"
        # Freeze first; otherwise a heartbeat can race between writing the
        # stale lease and SIGSTOP, making the intended stale-lease fixture flaky.
        os.kill(stalled_process.pid, signal.SIGSTOP)
        with sqlite3.connect(stalled_paths[0]) as connection:
            connection.execute(
                "UPDATE task_run_execution SET updated_at_ms=? WHERE task_run_id=?",
                (int(time.time() * 1000) - 60000, stalled_task_id),
            )
        try:
            stalled_recovery = subprocess.run(
                [binary, "task", "recover", str(stalled_paths[0])],
                text=True, capture_output=True, timeout=15, check=False,
            )
            assert stalled_recovery.returncode == 0, stalled_recovery.stderr
            stalled_payload = json.loads(stalled_recovery.stdout)
            assert len(stalled_payload["recovered"]) == 1, stalled_payload
            assert stalled_payload["recovered"][0]["worker_group_terminated"] is True
            assert rows(stalled_paths[0])[0][0] == "lost"
            stalled_process.wait(timeout=5)
            assert stalled_process.returncode != 0
            stalled_worker_terminated = False
            for _ in range(100):
                try:
                    stat = Path(f"/proc/{stalled_worker_pid}/stat").read_text(encoding="utf-8")
                    state = stat.rsplit(")", 1)[1].strip().split()[0]
                    if state == "Z":
                        stalled_worker_terminated = True
                        break
                except FileNotFoundError:
                    stalled_worker_terminated = True
                    break
                time.sleep(0.05)
            assert stalled_worker_terminated, (
                f"worker {stalled_worker_pid} survived stale-supervisor lease recovery"
            )
        finally:
            if stalled_process.poll() is None:
                stalled_process.kill()
                stalled_process.wait(timeout=5)


        # A task identity from a different boot must never signal a process
        # that happens to reuse its PID/process-group number on this boot.
        previous_boot_db = root / "previous-boot.sqlite"
        created = subprocess.run(
            [binary, "task", "create", str(previous_boot_db), "task:previous-boot",
             "0.5", "{}", "cause:fixture", "actor:fixture"],
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert created.returncode == 0, created.stderr
        previous_boot_run = json.loads(created.stdout)
        started = subprocess.run(
            [binary, "task", "transition", str(previous_boot_db), previous_boot_run["task_run_id"],
             "1", "running", "test", "cause:start", "actor:test", "-", "-", "-"],
            text=True, capture_output=True, timeout=10, check=False,
        )
        assert started.returncode == 0, started.stderr

        unrelated_worker = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            start_new_session=True,
        )
        try:
            def process_start_ticks(pid: int) -> int:
                stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
                fields = stat.rsplit(")", 1)[1].strip().split()
                return int(fields[19])  # Linux /proc stat field 22 (starttime).

            current_boot = Path("/proc/sys/kernel/random/boot_id").read_text(
                encoding="utf-8"
            ).strip()
            other_boot = (
                "ffffffff-ffff-ffff-ffff-ffffffffffff"
                if current_boot != "ffffffff-ffff-ffff-ffff-ffffffffffff"
                else "00000000-0000-0000-0000-000000000001"
            )
            with sqlite3.connect(previous_boot_db) as connection:
                task_id_blob = connection.execute(
                    "SELECT task_run_id FROM task_runs WHERE task_definition_ref='task:previous-boot'"
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO task_run_execution("
                    "task_run_id,supervisor_pid,supervisor_start_ticks,boot_id,"
                    "worker_pid,worker_start_ticks,worker_process_group,registered_at_ms,updated_at_ms"
                    ") VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        task_id_blob, os.getpid(), process_start_ticks(os.getpid()),
                        other_boot, unrelated_worker.pid, process_start_ticks(unrelated_worker.pid),
                        unrelated_worker.pid, int(time.time() * 1000), int(time.time() * 1000),
                    ),
                )
            reboot_recovery = subprocess.run(
                [binary, "task", "recover", str(previous_boot_db)],
                text=True, capture_output=True, timeout=10, check=False,
            )
            assert reboot_recovery.returncode == 0, reboot_recovery.stderr
            reboot_payload = json.loads(reboot_recovery.stdout)
            assert len(reboot_payload["recovered"]) == 1, reboot_payload
            assert reboot_payload["recovered"][0]["task_run_id"] == previous_boot_run["task_run_id"]
            assert reboot_payload["recovered"][0]["worker_group_terminated"] is True
            assert rows(previous_boot_db)[0][0] == "lost"
            assert unrelated_worker.poll() is None, (
                "recovery signalled a process whose PID was reused on a different boot"
            )
        finally:
            if unrelated_worker.poll() is None:
                unrelated_worker.terminate()
                unrelated_worker.wait(timeout=5)


if __name__ == "__main__":
    main()
