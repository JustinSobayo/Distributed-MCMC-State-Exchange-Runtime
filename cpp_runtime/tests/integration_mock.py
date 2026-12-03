"""Dependency-free wire integration for the C++ coordinator."""

import asyncio
import json
import os
import struct
import subprocess
import tempfile
from pathlib import Path


async def read(reader):
    size = struct.unpack("!I", await reader.readexactly(4))[0]
    return json.loads(await reader.readexactly(size))


async def write(writer, message):
    data = json.dumps(message, separators=(",", ":")).encode()
    writer.write(struct.pack("!I", len(data)) + data)
    await writer.drain()


async def worker(port, replica_id, replicas):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    temperature = float(replica_id + 1)
    batches = 0
    await write(writer, {"type": "REGISTER", "replica_id": replica_id,
                         "temperature": temperature, "problem": "synthetic",
                         "bed_shape": [24, 24], "data_dir": None, "sigma_mc": None})
    assert (await read(reader))["type"] == "REGISTER_ACK"
    while True:
        command = await read(reader)
        if command["type"] == "SET_TEMPERATURE":
            temperature = command["temperature"]
        elif command["type"] == "RUN_BATCH":
            assert command["n_iterations"] == 3
            batches += 1
        elif command["type"] == "SAVE_BED":
            path = Path(command["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"mock-bed")
        elif command["type"] != "SHUTDOWN":
            raise AssertionError(command)
        status = {"type": "STATUS", "ok": True, "replica_id": replica_id,
                  "temperature": temperature, "energy": float(replicas - replica_id),
                  "a_local": 0.5, "a_local_cumulative": 0.5,
                  "accepted_this_batch": 1, "attempted_this_batch": 2}
        if command["type"] == "SAVE_BED":
            status["bed_path"] = str(Path(command["path"]).resolve())
            status["bed_shape"] = [24, 24]
        await write(writer, status)
        if command["type"] == "SHUTDOWN":
            break
    writer.close()
    await writer.wait_closed()
    assert batches == 2


async def main():
    binary = Path(os.environ.get("PT_CPP_BINARY", "cpp_runtime/build/pt_coordinator"))
    replicas = 4
    with tempfile.TemporaryDirectory() as directory:
        proc = await asyncio.create_subprocess_exec(
            str(binary), "--port", "0", "--replicas", str(replicas),
            "--temperatures", "1,2,3,4",
            "--rounds", "2", "--batch-n", "3", "--output-dir", directory,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        line = await asyncio.wait_for(proc.stdout.readline(), 10)
        assert line.startswith(b"PT_COORDINATOR_PORT="), line
        port = int(line.split(b"=")[1])
        await asyncio.wait_for(
            asyncio.gather(*(worker(port, replica_id, replicas) for replica_id in range(replicas))),
            20,
        )
        await asyncio.wait_for(proc.wait(), 10)
        assert proc.returncode == 0, (await proc.stderr.read()).decode()
        summary = json.loads((Path(directory) / "summary.json").read_text())
        rounds = json.loads((Path(directory) / "round_metrics.json").read_text())
        assert summary["rounds"] == len(rounds) == 2
        assert summary["swap_attempts"] == 3
        assert summary["swap_edge_basis"] == "temperature_rank"
        assert all(record["E"] == [4.0, 3.0, 2.0, 1.0] for record in rounds)
        assert [(swap["i"], swap["j"]) for swap in rounds[0]["swaps"]] == [(0, 1), (2, 3)]
        # Round 0 swaps both pairs, producing worker temperatures [2, 1, 4, 3].
        # The next odd edge must therefore pair temperature ranks 1 and 2,
        # held by non-neighboring worker IDs 0 and 3.
        second_swap = rounds[1]["swaps"][0]
        assert (second_swap["i"], second_swap["j"]) == (0, 3)
        assert (second_swap["rank_i"], second_swap["rank_j"]) == (1, 2)
        assert second_swap["edge"] == "1-2"
        assert (second_swap["temperature_i"], second_swap["temperature_j"]) == (2.0, 3.0)
        beds = Path(directory) / "beds"
        assert (beds / "replica_0_bed.npy").is_file()
        assert (beds / "cold_bed.npy").is_file()
        assert (beds / "manifest.json").is_file()
        assert summary["beds"]["cold_worker"] == 1
        assert summary["beds"]["cold_bed"]


if __name__ == "__main__":
    asyncio.run(main())
