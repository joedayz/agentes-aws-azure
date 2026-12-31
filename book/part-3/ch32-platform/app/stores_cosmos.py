"""Azure Cosmos DB (NoSQL, serverless) storage for the platform: the same methods as stores_local and
stores_dynamodb, so Platform does not change. Entra ID only (local auth disabled on the account).

Once-only writes use create_item (409 Conflict if the id exists); single decisions use an ETag precondition.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass

from azure.core import MatchConditions
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosAccessConditionFailedError, CosmosResourceExistsError

from agentlab.durable import ApprovalError, ApprovalStore, crash_point


class CosmosJournal:
    """Container journal, partition /run_id; the run record has id 'run', steps have id '<seq>'."""

    def __init__(self, c):
        self.c = c

    def begin(self, run_id, user_id, message):
        try:
            self.c.create_item({"id": "run", "run_id": run_id, "user_id": user_id, "message": message,
                                "status": "running", "attempts": 0})
        except CosmosResourceExistsError:
            pass
        self.c.patch_item("run", partition_key=run_id, patch_operations=[{"op": "incr", "path": "/attempts", "value": 1}])
        return self.run(run_id)

    def finish(self, run_id, status, answer):
        self.c.patch_item("run", partition_key=run_id, patch_operations=[
            {"op": "set", "path": "/status", "value": status}, {"op": "set", "path": "/answer", "value": answer}])

    def run(self, run_id):
        items = list(self.c.query_items("SELECT * FROM c WHERE c.id = 'run'", partition_key=run_id))
        if not items:
            return None
        i = items[0]
        return {k: i.get(k) for k in ("run_id", "user_id", "message", "status", "answer", "attempts")}

    def get(self, run_id, seq):
        items = list(self.c.query_items("SELECT * FROM c WHERE c.id = @id", parameters=[{"name": "@id", "value": str(seq)}],
                                        partition_key=run_id))
        return (items[0]["kind"], items[0]["fingerprint"], json.loads(items[0]["payload"])) if items else None

    def put(self, run_id, seq, kind, fingerprint, payload):
        self.c.create_item({"id": str(seq), "run_id": run_id, "seq": seq, "kind": kind, "fingerprint": fingerprint,
                            "payload": json.dumps(payload, default=str)})

    def steps(self, run_id):
        return [(i["seq"], i["kind"]) for i in self.c.query_items(
            "SELECT c.seq, c.kind FROM c WHERE c.id != 'run' ORDER BY c.seq", partition_key=run_id)]


class CosmosApprovals(ApprovalStore):
    """Container approvals, partition /id. Rules are inherited from ApprovalStore."""

    def __init__(self, c, ttl_seconds: float = 24 * 3600):
        self.c, self.ttl, self.clock = c, ttl_seconds, time.time
        self.approver_roles = frozenset({"supervisor"})

    def __setitem__(self, approval_id, a):
        now = self.clock()
        args = json.dumps(a.arguments, sort_keys=True)
        try:
            self.c.create_item({"id": approval_id, "tool": a.tool, "arguments": args,
                                "args_sha": hashlib.sha256(args.encode()).hexdigest(), "principal": a.principal,
                                "roles": json.dumps(list(a.roles)), "reason": a.reason, "session": a.session,
                                "status": "pending", "created": now, "expires": now + self.ttl})
        except CosmosResourceExistsError:
            pass                                             # a replayed step: keep the first approval

    def _raw(self, approval_id):
        items = list(self.c.query_items("SELECT * FROM c WHERE c.id = @id", parameters=[{"name": "@id", "value": approval_id}],
                                        partition_key=approval_id))
        return items[0] if items else None

    def get(self, approval_id):
        i = self._raw(approval_id)
        if i is None:
            return None
        return {**{k: v for k, v in i.items() if not k.startswith("_")}, "arguments": json.loads(i["arguments"]),
                "roles": json.loads(i["roles"]), "result": json.loads(i["result"]) if i.get("result") else None}

    def list(self, status=None):
        q, params = "SELECT * FROM c", []
        if status:
            q, params = "SELECT * FROM c WHERE c.status = @s", [{"name": "@s", "value": status}]
        items = self.c.query_items(q, parameters=params, enable_cross_partition_query=True)
        return sorted((self.get(i["id"]) for i in items), key=lambda a: a["created"])

    def _set(self, approval_id, **values):
        item = self._raw(approval_id)
        if values.get("status") in ("approved", "rejected") and item["status"] != "pending":
            raise ApprovalError(f"approval {approval_id} is already {item['status']}")
        item.update(values)
        try:
            self.c.replace_item(item["id"], item, etag=item["_etag"], match_condition=MatchConditions.IfNotModified)
        except CosmosAccessConditionFailedError:
            raise ApprovalError(f"approval {approval_id} changed concurrently; read it again") from None


class CosmosLedger:
    """Container ledger, partition /pk."""

    def __init__(self, c):
        self.c = c

    def _get(self, pk):
        items = list(self.c.query_items("SELECT * FROM c WHERE c.id = @id", parameters=[{"name": "@id", "value": pk}],
                                        partition_key=pk))
        return items[0] if items else None

    def refund(self, order_id, amount, reason, key):
        refund_id = "RF-" + uuid.uuid4().hex[:6].upper()
        pk = f"refund-{(key or uuid.uuid4().hex).replace('/', '_')}"
        try:
            self.c.create_item({"id": pk, "pk": pk, "kind": "refund", "refund_id": refund_id, "order_id": order_id,
                                "amount": amount, "reason": reason, "status": "done", "at": time.time()})
        except CosmosResourceExistsError:
            i = self._get(pk)
            return {"refund_id": i["refund_id"], "order_id": i["order_id"], "amount": i["amount"], "deduplicated": True}
        crash_point("after_effect:refund_order")
        return {"refund_id": refund_id, "order_id": order_id, "amount": amount}

    def void(self, refund_id):
        for i in self._kind("refund"):
            if i["refund_id"] == refund_id:
                self.c.patch_item(i["id"], partition_key=i["pk"], patch_operations=[{"op": "set", "path": "/status", "value": "voided"}])

    def refunds(self, order_id=None, status=None):
        rows = [i for i in self._kind("refund") if (not order_id or i["order_id"] == order_id) and (not status or i["status"] == status)]
        return [(i["refund_id"], i["order_id"], i["amount"], i["status"]) for i in sorted(rows, key=lambda i: i["at"])]

    def credit_note(self, refund_id, amount, key):
        pk = f"note-{key.replace('/', '_')}"
        note_id = "CN-" + uuid.uuid4().hex[:6].upper()
        try:
            self.c.create_item({"id": pk, "pk": pk, "kind": "note", "note_id": note_id, "refund_id": refund_id, "amount": amount})
            return {"note_id": note_id}
        except CosmosResourceExistsError:
            return {"note_id": self._get(pk)["note_id"], "deduplicated": True}

    def credit_notes(self):
        return [(i["note_id"], i["refund_id"], i["amount"]) for i in self._kind("note")]

    def _kind(self, kind):
        return list(self.c.query_items("SELECT * FROM c WHERE c.kind = @k", parameters=[{"name": "@k", "value": kind}],
                                       enable_cross_partition_query=True))


class CosmosAuditLog:
    """Container audit, partition /chain; id = sequence number, so a concurrent writer gets 409 and retries."""

    def __init__(self, c, chain: str = "platform"):
        self.c, self.chain = c, chain

    def _last(self):
        items = list(self.c.query_items("SELECT TOP 1 c.seq, c.hash FROM c ORDER BY c.seq DESC", partition_key=self.chain))
        return (items[0]["seq"], items[0]["hash"]) if items else (-1, "0" * 64)

    def append(self, record):
        for _ in range(10):
            seq, prev = self._last()
            body = {**record, "ts": time.time(), "prev": prev}
            body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
            try:
                self.c.create_item({"id": str(seq + 1), "chain": self.chain, "seq": seq + 1, "hash": body["hash"],
                                    "body": json.dumps(body, default=str)})
                return body
            except CosmosResourceExistsError:
                continue
        raise RuntimeError("audit chain contention")

    def records(self):
        return [json.loads(i["body"]) for i in self.c.query_items("SELECT c.body FROM c ORDER BY c.seq",
                                                                  partition_key=self.chain)]

    def verify(self):
        prev = "0" * 64
        for i, body in enumerate(self.records()):
            stored = body.pop("hash")
            if body["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest() != stored:
                return False, i
            prev = stored
        return True, None


class CosmosSessions:
    """Container sessions, partition /session."""

    def __init__(self, c, max_turns: int = 3):
        self.c, self.max_turns = c, max_turns

    def append(self, session, user_text, answer):
        seq = time.time_ns() // 1000
        self.c.create_item({"id": str(seq), "session": session, "seq": seq, "user_text": user_text, "answer": answer})

    def history(self, session):
        items = list(self.c.query_items(f"SELECT TOP {int(self.max_turns)} * FROM c ORDER BY c.seq DESC", partition_key=session))
        out = []
        for i in reversed(items):
            out += [("user", i["user_text"]), ("assistant", i["answer"])]
        return out

    def forget(self, session):
        items = list(self.c.query_items("SELECT c.id FROM c", partition_key=session))
        for i in items:
            self.c.delete_item(i["id"], partition_key=session)
        return len(items)


@dataclass
class CosmosStores:
    journal: CosmosJournal
    approvals: CosmosApprovals
    ledger: CosmosLedger
    audit: CosmosAuditLog
    sessions: CosmosSessions

    @classmethod
    def connect(cls, endpoint: str, database: str = "platform", credential=None) -> "CosmosStores":
        if credential is None:
            from azure.identity import DefaultAzureCredential
            credential = DefaultAzureCredential()
        db = CosmosClient(endpoint, credential=credential).get_database_client(database)
        c = db.get_container_client
        return cls(CosmosJournal(c("journal")), CosmosApprovals(c("approvals")), CosmosLedger(c("ledger")),
                   CosmosAuditLog(c("audit")), CosmosSessions(c("sessions")))
