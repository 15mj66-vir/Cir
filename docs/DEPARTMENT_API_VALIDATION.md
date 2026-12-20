# Department API validation follow-up

The initial API-router CI run exposed import ordering and test fixture lint issues. Those findings were corrected in the branch before this validation follow-up. The department router remains opt-in and must be configured with host-injected worker credentials. Its endpoints enforce per-action authorization, department-scoped queue operations, and lease-token fencing. It does not start workers or invoke trading execution.
