---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API answers health and metrics, but it cannot hold a single task yet, so no client of the taskboard can show or record any work. Creating a task with a title and an optional due date, and listing what was created, is the smallest useful slice of the API. Keeping tasks in memory lets clients build against the real request and response shapes now, before persistence is decided.

## Stories

As an API client of the taskboard, I want to create a task with a title and, if I know it, a due date, so that the work is recorded.

As an API client of the taskboard, I want to list all tasks, so that I can show them to the user.

## Acceptance criteria

- **AC-001.1** Given the service is running, when a client sends `POST /tasks` with the JSON body `{"title": "Buy milk"}`, then the response is `201` with a JSON object holding a non-empty string `id`, `"title": "Buy milk"` and `"due_date": null`. (smoke)
- **AC-001.2** Given the service is running, when a client sends `POST /tasks` with `{"title": "File taxes", "due_date": "2026-12-31"}`, then the response is `201` and its body holds `"due_date": "2026-12-31"`; two created tasks never share an `id`. (smoke)
- **AC-001.3** Given the service is running, when a client sends `POST /tasks` with the `title` missing, `null`, not a string, empty, or only whitespace, then the response is `422` with a JSON error body naming the field `title`, and no task is created.
- **AC-001.4** Given the service is running, when a client sends `POST /tasks` with a `title` of 201 characters, then the response is `422` naming the field `title` and no task is created; a `title` of exactly 200 characters is accepted with `201`.
- **AC-001.5** Given the service is running, when a client sends `POST /tasks` with a `due_date` that is not a calendar date in the form `YYYY-MM-DD` (for example `"31.12.2026"`, `"2026-02-30"` or `"tomorrow"`), then the response is `422` with a JSON error body naming the field `due_date`, and no task is created.
- **AC-001.6** Given tasks A and then B were created, when a client sends `GET /tasks`, then the response is `200` with a JSON array that contains A before B, each element having the same `id`, `title` and `due_date` the create response returned. (smoke)
- ~~**AC-001.7**~~ superseded by AC-002.1 on 2026-11-29: Given the service has just started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`; tasks created before a restart are not listed after it.

## Non-goals

- Persistence beyond the life of the process (a database or file store).
- Updating, completing or deleting tasks; fetching a single task by id.
- Filtering, sorting options and pagination of the list.
- Sharing tasks across several replicas: each running instance keeps its own list.
- Users, ownership and authentication: the endpoints are open to anyone who can reach the service. Access control comes in a follow-up spec before any environment beyond dev holds real data.
- A cap on the number of tasks held in memory.

## Assumptions

- **A1** The endpoints are `POST /tasks` and `GET /tasks`, and the fields are `id`, `title` and `due_date` in snake_case (other option: `/api/v1/tasks`, camelCase `dueDate`; affects AC-001.1, AC-001.2, AC-001.6).
- **A2** The `id` is a server-assigned opaque string, unique within the running process (other option: sequential integers; affects AC-001.1, AC-001.2).
- **A3** `title` is required, 1 to 200 characters, whitespace-only rejected; it is stored and returned exactly as sent, not trimmed (other option: trim surrounding whitespace, a different length limit; affects AC-001.3, AC-001.4).
- **A4** `due_date` is a calendar date `YYYY-MM-DD` without time or time zone; it may be omitted or `null`, and dates in the past are accepted (other option: a full timestamp, rejecting past dates; affects AC-001.2, AC-001.5).
- **A5** Invalid input answers `422` with an error body naming the offending field, the service's standard validation response (other option: `400`; affects AC-001.3, AC-001.4, AC-001.5).
- **A6** The list is returned in creation order, oldest first, unpaginated (other option: newest first; affects AC-001.6).
- **A7** Fields in the request other than `title` and `due_date` are ignored (other option: reject them with `422`; affects AC-001.1).

## Open questions

- ~~The new endpoints let anyone who can reach the service create and read every task, with no authentication: is that acceptable for this spec? (suggested: yes, no authentication now; access control in a follow-up spec before any environment beyond dev holds real data; affects new criterion)~~ Answered 2026-11-29: yes, for now; folded into Non-goals.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-11-29 created
- 2026-11-29 priority P1 proposed: P1: normal bug or feature
- 2026-11-29 amended: open question on access answered (no authentication now, access control in a follow-up spec), recorded as a non-goal
- 2026-11-29 approved
- 2026-11-29 building
- 2026-11-29 done
- 2026-11-29 AC-001.7 superseded by AC-002.1
