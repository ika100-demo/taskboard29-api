# ADR-001: Postgres task store

**Status:** Proposed (2026-11-29)

## Context

<!-- why a decision is needed: the forces and constraints -->

## Decision

Tasks are stored in Postgres through psycopg 3 with one short-lived connection per request

## Consequences

<!-- what becomes easier or harder, what a later change must keep -->
