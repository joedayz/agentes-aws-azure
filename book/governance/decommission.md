# Decommissioning joedayz-support

AI RMF 1.0, Govern 1.7: processes for decommissioning and phasing out AI systems safely.

1. **Engage the kill switch** (`agentlab.governance.KillSwitch`): writes are denied and audited; reads keep working while users are redirected.
2. **Drain durable work** (chapter 28): list `waiting_approval` runs and pending approvals; reject or execute each one explicitly. No approval is left to expire silently.
3. **Revoke identities**: remove the agent's grants in the authorization server and the audiences it can receive; delete its MCP and A2A client credentials (chapter 29).
4. **Export and seal the audit**: verify the hash chain (`AuditLog.verify`) and archive it with the retention the data protection officer sets.
5. **Delete memory and caches**: `FactStore.forget` per subject, embedding caches, and checkpoints; keep only what the retention policy requires.
6. **Remove cloud resources** with the same IaC that created them (Part II), and confirm with the providers' inventories that nothing remains.
7. **Update the inventory and the register**: remove the system from `inventory.json`, close its risks with a final note.
