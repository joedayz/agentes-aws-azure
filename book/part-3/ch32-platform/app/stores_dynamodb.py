"""DynamoDB storage for the platform: the same methods as stores_local, so Platform does not change.

Design rules for a store that several Lambda instances share:
- Every write that must happen once is a conditional put (attribute_not_exists): idempotency keys, journal
  steps, approvals, audit sequence numbers. A lost race is detected, never overwritten.
- Payloads are JSON strings (DynamoDB numbers must be Decimal; JSON keeps floats exact and the item small).
- Scans are used only by the lab's inspection methods (refunds, list); production would add a GSI.
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from agentlab.durable import ApprovalStore, crash_point


def _conditional_failed(exc: ClientError) -> bool:
    return exc.response["Error"]["Code"] == "ConditionalCheckFailedException"


class DynamoJournal:
    """Table: pk run_id (S), sk seq (N). The run record lives at seq = -1."""

    def __init__(self, table):
        self.t = table

    def begin(self, run_id: str, user_id: str, message: str) -> dict:
        try:
            self.t.put_item(Item={"run_id": run_id, "seq": -1, "user_id": user_id, "message": message,
                                  "status": "running", "attempts": 0, "updated": str(time.time())},
                            ConditionExpression="attribute_not_exists(run_id)")
        except ClientError as exc:
            if not _conditional_failed(exc):
                raise
        self.t.update_item(Key={"run_id": run_id, "seq": -1}, UpdateExpression="ADD attempts :one SET updated = :u",
                           ExpressionAttributeValues={":one": 1, ":u": str(time.time())})
        return self.run(run_id)

    def finish(self, run_id: str, status: str, answer: str) -> None:
        self.t.update_item(Key={"run_id": run_id, "seq": -1}, UpdateExpression="SET #s = :s, answer = :a",
                           ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":s": status, ":a": answer})

    def run(self, run_id: str) -> dict | None:
        item = self.t.get_item(Key={"run_id": run_id, "seq": -1}, ConsistentRead=True).get("Item")
        if not item:
            return None
        return {"run_id": run_id, "user_id": item["user_id"], "message": item["message"], "status": item["status"],
                "answer": item.get("answer"), "attempts": int(item["attempts"])}

    def get(self, run_id: str, seq: int):
        item = self.t.get_item(Key={"run_id": run_id, "seq": seq}, ConsistentRead=True).get("Item")
        return (item["kind"], item["fingerprint"], json.loads(item["payload"])) if item else None

    def put(self, run_id: str, seq: int, kind: str, fingerprint: str, payload) -> None:
        self.t.put_item(Item={"run_id": run_id, "seq": seq, "kind": kind, "fingerprint": fingerprint,
                              "payload": json.dumps(payload, default=str)},
                        ConditionExpression="attribute_not_exists(run_id)")

    def steps(self, run_id: str) -> list[tuple[int, str]]:
        items = self.t.query(KeyConditionExpression=Key("run_id").eq(run_id) & Key("seq").gte(0))["Items"]
        return [(int(i["seq"]), i["kind"]) for i in items]


class DynamoApprovals(ApprovalStore):
    """Table: pk id (S). The rules (expiry, separation of duties, single decision, re-check) are inherited."""

    def __init__(self, table, ttl_seconds: float = 24 * 3600):
        self.t, self.ttl, self.clock = table, ttl_seconds, time.time
        self.approver_roles = frozenset({"supervisor"})

    def __setitem__(self, approval_id, a) -> None:
        now = self.clock()
        args = json.dumps(a.arguments, sort_keys=True)
        try:
            self.t.put_item(Item={"id": approval_id, "tool": a.tool, "arguments": args,
                                  "args_sha": hashlib.sha256(args.encode()).hexdigest(), "principal": a.principal,
                                  "roles": json.dumps(list(a.roles)), "reason": a.reason, "session": a.session,
                                  "status": "pending", "created": str(now), "expires": str(now + self.ttl)},
                            ConditionExpression="attribute_not_exists(id)")
        except ClientError as exc:
            if not _conditional_failed(exc):          # same id again: a replayed step, keep the first
                raise

    def get(self, approval_id):
        item = self.t.get_item(Key={"id": approval_id}, ConsistentRead=True).get("Item")
        if not item:
            return None
        return {**item, "arguments": json.loads(item["arguments"]), "roles": json.loads(item["roles"]),
                "created": float(item["created"]), "expires": float(item["expires"]),
                "result": json.loads(item["result"]) if item.get("result") else None}

    def list(self, status=None):
        items = self.t.scan(**({"FilterExpression": Attr("status").eq(status)} if status else {}))["Items"]
        return sorted((self.get(i["id"]) for i in items), key=lambda a: a["created"])

    def _set(self, approval_id, **values) -> None:
        names = {f"#{k}": k for k in values}
        vals = {f":{k}": (str(v) if isinstance(v, float) else v) for k, v in values.items()}
        expr = "SET " + ", ".join(f"#{k} = :{k}" for k in values)
        kw = {}
        if values.get("status") in ("approved", "rejected"):     # a decision happens once, even under a race
            kw = {"ConditionExpression": "#status = :pending"}
            vals[":pending"] = "pending"
        self.t.update_item(Key={"id": approval_id}, UpdateExpression=expr, ExpressionAttributeNames=names,
                           ExpressionAttributeValues=vals, **kw)


class DynamoLedger:
    """Table: pk pk (S). Refunds at 'refund#<idempotency key or random>', credit notes at 'note#<key>'."""

    def __init__(self, table):
        self.t = table

    def refund(self, order_id: str, amount: float, reason: str, key: str | None) -> dict:
        refund_id = "RF-" + uuid.uuid4().hex[:6].upper()
        pk = f"refund#{key or uuid.uuid4().hex}"
        try:
            self.t.put_item(Item={"pk": pk, "kind": "refund", "refund_id": refund_id, "order_id": order_id,
                                  "amount": json.dumps(amount), "reason": reason, "status": "done", "at": str(time.time())},
                            ConditionExpression="attribute_not_exists(pk)")
        except ClientError as exc:
            if not _conditional_failed(exc):
                raise
            item = self.t.get_item(Key={"pk": pk}, ConsistentRead=True)["Item"]
            return {"refund_id": item["refund_id"], "order_id": item["order_id"], "amount": json.loads(item["amount"]),
                    "deduplicated": True}
        crash_point("after_effect:refund_order")
        return {"refund_id": refund_id, "order_id": order_id, "amount": amount}

    def void(self, refund_id: str) -> None:
        for item in self._scan("refund"):
            if item["refund_id"] == refund_id:
                self.t.update_item(Key={"pk": item["pk"]}, UpdateExpression="SET #s = :v",
                                   ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":v": "voided"})

    def refunds(self, order_id: str | None = None, status: str | None = None) -> list[tuple]:
        rows = [(i["refund_id"], i["order_id"], json.loads(i["amount"]), i["status"], float(i["at"]))
                for i in self._scan("refund") if (not order_id or i["order_id"] == order_id)
                and (not status or i["status"] == status)]
        return [r[:4] for r in sorted(rows, key=lambda r: r[4])]

    def credit_note(self, refund_id: str, amount: float, key: str) -> dict:
        note_id = "CN-" + uuid.uuid4().hex[:6].upper()
        try:
            self.t.put_item(Item={"pk": f"note#{key}", "kind": "note", "note_id": note_id, "refund_id": refund_id,
                                  "amount": json.dumps(amount)}, ConditionExpression="attribute_not_exists(pk)")
            return {"note_id": note_id}
        except ClientError as exc:
            if not _conditional_failed(exc):
                raise
            return {"note_id": self.t.get_item(Key={"pk": f"note#{key}"}, ConsistentRead=True)["Item"]["note_id"],
                    "deduplicated": True}

    def credit_notes(self) -> list[tuple]:
        return [(i["note_id"], i["refund_id"], json.loads(i["amount"])) for i in self._scan("note")]

    def _scan(self, kind: str) -> list[dict]:
        items, kw = [], {"FilterExpression": Attr("kind").eq(kind), "ConsistentRead": True}
        while True:
            page = self.t.scan(**kw)
            items += page["Items"]
            if "LastEvaluatedKey" not in page:
                return items
            kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]


class DynamoAuditLog:
    """Table: pk chain (S), sk seq (N). The same hash chain as security.AuditLog; the next sequence number is
    claimed with a conditional put, so concurrent writers cannot fork the chain."""

    def __init__(self, table, chain: str = "platform"):
        self.t, self.chain = table, chain

    def _last(self) -> tuple[int, str]:
        items = self.t.query(KeyConditionExpression=Key("chain").eq(self.chain), ScanIndexForward=False, Limit=1,
                             ConsistentRead=True)["Items"]
        return (int(items[0]["seq"]), items[0]["hash"]) if items else (-1, "0" * 64)

    def append(self, record: dict) -> dict:
        for _ in range(10):
            seq, prev = self._last()
            body = {**record, "ts": time.time(), "prev": prev}
            body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
            try:
                self.t.put_item(Item={"chain": self.chain, "seq": seq + 1, "hash": body["hash"],
                                      "body": json.dumps(body, default=str)},
                                ConditionExpression="attribute_not_exists(seq)")
                return body
            except ClientError as exc:
                if not _conditional_failed(exc):
                    raise
        raise RuntimeError("audit chain contention")

    def records(self) -> list[dict]:
        items, kw = [], {"KeyConditionExpression": Key("chain").eq(self.chain), "ConsistentRead": True}
        while True:
            page = self.t.query(**kw)
            items += page["Items"]
            if "LastEvaluatedKey" not in page:
                return [json.loads(i["body"]) for i in items]
            kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def verify(self) -> tuple[bool, int | None]:
        prev = "0" * 64
        for i, body in enumerate(self.records()):
            stored = body.pop("hash")
            if body["prev"] != prev or hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest() != stored:
                return False, i
            prev = stored
        return True, None


class DynamoSessions:
    """Table: pk session (S), sk seq (N, time in microseconds)."""

    def __init__(self, table, max_turns: int = 3):
        self.t, self.max_turns = table, max_turns

    def append(self, session: str, user_text: str, answer: str) -> None:
        self.t.put_item(Item={"session": session, "seq": time.time_ns() // 1000, "user_text": user_text, "answer": answer})

    def history(self, session: str) -> list[tuple[str, str]]:
        items = self.t.query(KeyConditionExpression=Key("session").eq(session), ScanIndexForward=False,
                             Limit=self.max_turns, ConsistentRead=True)["Items"]
        out = []
        for i in reversed(items):
            out += [("user", i["user_text"]), ("assistant", i["answer"])]
        return out

    def forget(self, session: str) -> int:
        items = self.t.query(KeyConditionExpression=Key("session").eq(session))["Items"]
        for i in items:
            self.t.delete_item(Key={"session": session, "seq": i["seq"]})
        return len(items)


@dataclass
class DynamoStores:
    journal: DynamoJournal
    approvals: DynamoApprovals
    ledger: DynamoLedger
    audit: DynamoAuditLog
    sessions: DynamoSessions

    @classmethod
    def from_names(cls, names: dict[str, str], region: str = "us-east-1") -> "DynamoStores":
        db = boto3.resource("dynamodb", region_name=region)
        return cls(DynamoJournal(db.Table(names["journal"])), DynamoApprovals(db.Table(names["approvals"])),
                   DynamoLedger(db.Table(names["ledger"])), DynamoAuditLog(db.Table(names["audit"])),
                   DynamoSessions(db.Table(names["sessions"])))
