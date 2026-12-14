# ProfitTrack logical database backup and isolated recovery

Status: proposed operational runbook; founder-approved initial policy dated 2026-12-14. Owner: Technology Function / founder.

## Scope and evidence boundary

Complements [existing recovery procedure](profittrack-nonproduction-restore-test.md); does not replace provider PITR, application recovery or production release gates. Founder-assisted 2026-12-11 backup and 2026-12-12 isolated logical restore passed (PostgreSQL source 17.12, client and recovery server 18.3). Observed 33 public tables, 6,736 rows, 20 RLS-enabled tables, zero invalid indexes, restore exit 0. Restricted evidence is retained privately. No exact source-snapshot row reconciliation, same-version restore, full role/ACL reproduction or application recovery was established. RLS counts are observations, not proof of isolation. Independent physical retention remains blocked after USB checksum instability. No production restore authorized.

## Policy

Daily backup; internal RPO 24 hours and RTO 8 hours, neither demonstrated. Retain seven daily, four weekly and three monthly verified sets. Proposed operating controls pending founder acceptance: monthly isolated restore; quarterly application recovery exercise once established; additional backup before material migrations. Record missed freshness targets and escalate. Never prune the last known-good copy; promote weekly/monthly sets before pruning, and verify independent retention before deletion. Daily execution and secondary synchronization are not yet established.

## Preconditions

Use authorized workstation, compatible PostgreSQL utilities, Git Bash and encrypted vault. Host security limitations remain open; avoid plaintext exports, temporary files and secret-bearing logs. Confirm correct vault identity and writable mount V:, available space, authorized direct production endpoint and database identity against private configuration. No migration or production writes. Stop on unexpected target, TLS or authentication failure. Keep passwords out of shell history; use interactive prompts. Check tool versions. Run in a fresh shell with no inherited PostgreSQL connection overrides (including service, hostaddr, passfile, options and password). The following is a reconstructed template with additional fail-closed checks, not a newly executed test.

## Backup and integrity

Set PGHOST, PGPORT, PGDATABASE, PGUSER and PGSSLROOTCERT from approved private configuration, export them and set PGSSLMODE=verify-full. Do not set PGPASSWORD. Verify target using a read-only connection (current_database(), current_user, server identity and TLS status); compare privately with expected production configuration. Stop if not confirmed. Use the same verified connection parameters for pg_dump.

```bash
(
  set -euo pipefail
  : "${PGHOST:?}" "${PGPORT:?}" "${PGDATABASE:?}" "${PGUSER:?}" "${PGSSLROOTCERT:?}"
  export PGHOST PGPORT PGDATABASE PGUSER PGSSLROOTCERT
  export PGSSLMODE=verify-full
  unset PGPASSWORD PGSERVICE PGSERVICEFILE PGHOSTADDR PGPASSFILE PGOPTIONS
  export PGOPTIONS="-c default_transaction_read_only=on"
  dir=/v/DatabaseBackups/ProfitTrack
  test -d "$dir"
  test -w "$dir"
  cd "$dir"
  archive="profittrack-production-$(date -u +%Y%m%dT%H%M%SZ).dump"
  test ! -e "$archive"
  test ! -e "$archive.sha256"
  pg_dump --format=custom --compress=6 --verbose --file="$(cygpath -w "$PWD/$archive")" -W
  test -s "$archive"
  pg_restore --list "$(cygpath -w "$PWD/$archive")" >/dev/null
  pg_restore --file=NUL "$(cygpath -w "$PWD/$archive")"
  sha256sum "$archive" > "$archive.sha256"
  sha256sum -c "$archive.sha256"
)
```

Require exit 0 for every stage. Reject incomplete or failed archives; retain prior valid copies. Record UTC time, product, archive size, exit codes, integrity results, operator, exceptions and independent-copy status in restricted evidence. Clear all connection variables after execution, including on failure, and close the shell. Do not paste raw logs into GitHub.

## Isolated restoration

Select correct archive and verify sidecar, catalogue and full readability again. Mount vault writable; use existing dedicated local recovery cluster with data and logs inside encrypted storage, loopback only, port 55432, checksums and SCRAM authentication. Confirm cluster identity and data directory before startup and before restore. Exact startup/shutdown commands and initial cluster setup must be reconciled privately before repeat execution; do not improvise against an unknown cluster. Create a fresh empty database from template0 with a unique name; do not drop existing databases without approval. Historical target was profittrack_recovery. Set BACKUP_FILE to the verified archive and RECOVERY_DB to the confirmed fresh database. Clear production connection variables and verify local target with psql before restoring.

```bash
pg_restore -h 127.0.0.1 -p 55432 -U recovery_admin \
  -d "${RECOVERY_DB:?}" -W --no-owner --no-acl --no-tablespaces \
  --single-transaction --exit-on-error "$(cygpath -w "${BACKUP_FILE:?}")"
```

Require exit 0. Record public table inventory, native SQL aggregate counts per table, populated/empty totals, invalid indexes, RLS flags, migration revision and elapsed time; compare against expected schema and available source-snapshot evidence. Do not treat historical counts as thresholds. Record gaps, no row values. No application startup or smoke against production; application recovery requires separately approved isolated testing. Save private verification evidence and SHA-256 sidecar. Stop recovery PostgreSQL, confirm listener stopped, dismount vault. Never dismount while database running.

## Independent retention and failure handling

With server stopped and vault dismounted, hash encrypted container, copy to separate approved reliable storage supporting files over 4 GiB, compare SHA-256, mount secondary read-only and verify archive/evidence checksums, dismount and secure offline. Keep prior valid independent copy until replacement verified. Secure recovery passphrase separately. Clean filesystem scan alone is insufficient; reject unstable media. Do not claim independent retention until completed.

Stop on TLS, target, integrity or restore failure; preserve evidence and last valid backup. Escalate suspected compromise or data loss immediately; investigate backup failures and provider suspension warnings same day. Review backup freshness daily, retention/capacity/provider obligations weekly, restore evidence monthly, recovery objectives quarterly. No credential rotation, provider change, production restore or deployment without authorization.

## Acceptance and outstanding work

Historical logical restore passed within scope. Reconstructed recurring template, exact cluster lifecycle, daily cadence, independent retention, application recovery, historical credential exposure review, workstation remediation and measured RPO/RTO remain outstanding. Repository validation is not operational recovery evidence.
