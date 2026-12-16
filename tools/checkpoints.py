"""LangGraph checkpoint persistence as facts in a MeTTa AtomSpace graph."""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    SerializerProtocol,
)
from langgraph.checkpoint.memory import InMemorySaver


_EVENT_RE = re.compile(
    r"^!\(add-atom &self \(workflow-event ([a-f0-9]{32}) "
    r"(put|put_writes) ([a-f0-9]{64}) ([a-f0-9]+) "
    r"(\d+) ([a-f0-9]{64})\)\)$"
)
_PAYLOAD_RE = re.compile(
    r"^!\(add-atom &self \(workflow-payload ([a-f0-9]{32}) "
    r"(\d+) ([a-f0-9]+)\)\)$"
)
_HEX_CHUNK_SIZE = 2048


class CheckpointStoreCorruptionError(RuntimeError):
    """Raised when persisted AtomSpace checkpoint facts cannot be recovered."""


class AtomSpaceCheckpointSaver(BaseCheckpointSaver[str]):
    """Persist LangGraph checkpoints as durable, queryable MeTTa graph facts."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        serde: SerializerProtocol | None = None,
    ) -> None:
        super().__init__(serde=serde)
        project_root = Path(__file__).resolve().parents[1]
        self.path = path or project_root / "kb" / "checkpoints.metta"
        self.lock_path = self.path.with_name(f"{self.path.name}.lock")

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        with self._locked(exclusive=False):
            return self._load_saver_unlocked().get_tuple(config)

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        with self._locked(exclusive=False):
            return iter(
                list(
                    self._load_saver_unlocked().list(
                        config, filter=filter, before=before, limit=limit
                    )
                )
            )

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        payload = {
            "config": self._stored_config(config),
            "checkpoint": {
                **checkpoint,
                "channel_values": dict(checkpoint.get("channel_values", {})),
            },
            "metadata": dict(metadata),
            "new_versions": dict(new_versions),
        }
        with self._locked(exclusive=True):
            saver = self._load_saver_unlocked()
            updated_config = saver.put(config, checkpoint, metadata, new_versions)
            self._write_event_unlocked("put", payload)
            return updated_config

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        payload = {
            "config": self._stored_config(config),
            "writes": list(writes),
            "task_id": task_id,
            "task_path": task_path,
        }
        with self._locked(exclusive=True):
            saver = self._load_saver_unlocked()
            saver.put_writes(config, writes, task_id, task_path)
            self._write_event_unlocked("put_writes", payload)

    def delete_thread(self, thread_id: str) -> None:
        with self._locked(exclusive=True):
            events = self._read_events_unlocked()
            remaining = [
                event
                for event in events
                if self._event_thread_id(event) != thread_id
            ]
            self._write_events_unlocked(remaining)

    @contextmanager
    def _locked(self, *, exclusive: bool) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+b") as lock_file:
            operation = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(lock_file.fileno(), operation)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _load_saver_unlocked(self) -> InMemorySaver:
        saver = InMemorySaver(serde=self.serde)
        for event in self._read_events_unlocked():
            payload = event["payload"]
            if event["operation"] == "put":
                saver.put(
                    payload["config"],
                    payload["checkpoint"],
                    payload["metadata"],
                    payload["new_versions"],
                )
            else:
                saver.put_writes(
                    payload["config"],
                    payload["writes"],
                    payload["task_id"],
                    payload["task_path"],
                )
        return saver

    def _read_events_unlocked(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        payloads: dict[str, dict[int, str]] = {}
        events: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for line_number, raw_line in enumerate(
            self.path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            line = raw_line.strip()
            if not line or line.startswith(";"):
                continue
            event_match = _EVENT_RE.fullmatch(line)
            if event_match:
                event_id, operation, thread_hash, type_hex, count, digest = (
                    event_match.groups()
                )
                if event_id in seen_ids:
                    raise CheckpointStoreCorruptionError(
                        f"Duplicate checkpoint event {event_id!r}"
                    )
                seen_ids.add(event_id)
                parts = payloads.pop(event_id, {})
                expected_count = int(count)
                if set(parts) != set(range(expected_count)):
                    raise CheckpointStoreCorruptionError(
                        f"Checkpoint event {event_id!r} has incomplete payload chunks"
                    )
                payload_hex = "".join(parts[index] for index in range(expected_count))
                try:
                    payload_bytes = bytes.fromhex(payload_hex)
                    type_name = bytes.fromhex(type_hex).decode("utf-8")
                except (ValueError, UnicodeDecodeError) as exc:
                    raise CheckpointStoreCorruptionError(
                        f"Checkpoint event {event_id!r} has invalid encoded data"
                    ) from exc
                actual_digest = self._event_digest(
                    event_id,
                    operation,
                    thread_hash,
                    type_name,
                    payload_bytes,
                )
                if actual_digest != digest:
                    raise CheckpointStoreCorruptionError(
                        f"Checkpoint event {event_id!r} failed its integrity check"
                    )
                payload = self.serde.loads_typed((type_name, payload_bytes))
                event = {
                    "id": event_id,
                    "operation": operation,
                    "thread_hash": thread_hash,
                    "payload": payload,
                }
                if self._thread_hash(self._event_thread_id(event)) != thread_hash:
                    raise CheckpointStoreCorruptionError(
                        f"Checkpoint event {event_id!r} has a mismatched thread link"
                    )
                events.append(event)
                continue

            payload_match = _PAYLOAD_RE.fullmatch(line)
            if payload_match:
                event_id, index_text, chunk = payload_match.groups()
                parts = payloads.setdefault(event_id, {})
                index = int(index_text)
                if index in parts:
                    raise CheckpointStoreCorruptionError(
                        f"Duplicate payload chunk {index} for event {event_id!r}"
                    )
                parts[index] = chunk
                continue

            raise CheckpointStoreCorruptionError(
                f"Unrecognized checkpoint graph fact at line {line_number}"
            )

        if payloads:
            event_id = next(iter(payloads))
            raise CheckpointStoreCorruptionError(
                f"Checkpoint payload {event_id!r} has no committed event fact"
            )
        return events

    def _write_event_unlocked(self, operation: str, payload: dict[str, Any]) -> None:
        event = {
            "id": uuid4().hex,
            "operation": operation,
            "thread_hash": self._thread_hash(
                self._event_thread_id({"operation": operation, "payload": payload})
            ),
            "payload": payload,
        }
        events = self._read_events_unlocked()
        events.append(event)
        self._write_events_unlocked(events)

    def _write_events_unlocked(self, events: list[dict[str, Any]]) -> None:
        facts: list[str] = []
        for event in events:
            type_name, payload_bytes = self.serde.dumps_typed(event["payload"])
            payload_hex = payload_bytes.hex()
            chunks = [
                payload_hex[index : index + _HEX_CHUNK_SIZE]
                for index in range(0, len(payload_hex), _HEX_CHUNK_SIZE)
            ]
            digest = self._event_digest(
                event["id"],
                event["operation"],
                event["thread_hash"],
                type_name,
                payload_bytes,
            )
            for index, chunk in enumerate(chunks):
                facts.append(
                    "!(add-atom &self "
                    f"(workflow-payload {event['id']} {index} {chunk}))"
                )
            facts.append(
                "!(add-atom &self "
                f"(workflow-event {event['id']} {event['operation']} "
                f"{event['thread_hash']} {type_name.encode('utf-8').hex()} "
                f"{len(chunks)} {digest}))"
            )

        self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = "\n".join(facts)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = temporary.name
                temporary.write(existing)
                if existing:
                    temporary.write("\n")
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, self.path)
            temporary_path = None
            directory_fd = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if temporary_path is not None:
                os.unlink(temporary_path)

    @staticmethod
    def _event_thread_id(event: dict[str, Any]) -> str:
        payload = event["payload"]
        thread_id = payload["config"]["configurable"]["thread_id"]
        if not isinstance(thread_id, str) or not thread_id:
            raise ValueError("Checkpoint events require a non-empty thread_id")
        return thread_id

    @staticmethod
    def _thread_hash(thread_id: str) -> str:
        return hashlib.sha256(thread_id.encode("utf-8")).hexdigest()

    @staticmethod
    def _event_digest(
        event_id: str,
        operation: str,
        thread_hash: str,
        type_name: str,
        payload_bytes: bytes,
    ) -> str:
        header = "\0".join((event_id, operation, thread_hash, type_name))
        digest_input = header.encode("utf-8") + b"\0" + payload_bytes
        return hashlib.sha256(digest_input).hexdigest()

    @staticmethod
    def _stored_config(config: RunnableConfig) -> RunnableConfig:
        configurable = config["configurable"]
        keys = ("thread_id", "checkpoint_ns", "checkpoint_id")
        return {
            "configurable": {
                key: configurable[key] for key in keys if key in configurable
            }
        }
