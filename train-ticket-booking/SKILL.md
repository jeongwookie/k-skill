---
name: train-ticket-booking
description: Coordinate Korean train ticket search, reservation, cancellation, payment-deadline reminders, and Codex Desktop heartbeat monitoring across KTX/Korail and SRT. Use when the user loosely asks to find, book, watch, retry, or cancel train tickets such as "KTX랑 SRT 둘 다 봐서 하나만 잡아줘", "내일 저녁 목포에서 용산 아무거나", "매진이면 계속 감시해줘", or "예약 잡히면 알려줘".
---

# Train Ticket Booking

## Overview

Use this orchestration skill when the user wants a Korean train trip handled from rough natural language rather than separate low-level KTX or SRT commands. Load and follow `ktx-booking` for Korail/KTX operations and `srt-booking` for SRT operations.

Reserve only when the user has clearly authorized booking. Payment is outside the automation scope; after a reservation, report the purchase deadline and create a short payment reminder heartbeat when useful.

## Normalize The Request

Extract a trip spec before touching live booking APIs:

- Origin and destination station names
- Travel date as `YYYYMMDD`
- Earliest departure time as `HHMMSS`; treat "after 6:30 PM" as `183000`
- Passenger count and type; default to adult 1 only if the user says singular or "아무거나" without passenger detail
- Seat preference; default to `general-first` when the user says 일반실 우선 or gives no premium preference
- Scope: KTX/Korail, SRT, or both
- Booking authority: shortlist only, reserve immediately if available, or monitor and reserve later
- One-only rule: default to one reservation total across services unless the user explicitly allows backups

If the user gives a weekday that conflicts with the exact date, use the exact date and state the mismatch with concrete dates before booking.

## Credential Handling

Use existing environment variables first. Otherwise load `~/.config/k-skill/secrets.env` into the current process and trim whitespace and matching quotes from values. Never print credential values.

Required variables:

- KTX/Korail: `KSKILL_KTX_ID`, `KSKILL_KTX_PASSWORD`
- SRT: `KSKILL_SRT_ID`, `KSKILL_SRT_PASSWORD`

If a login fails, report which service failed and the carrier error. Do not look for unofficial bypasses.

## Search Workflow

Search both services only where the route is valid.

For KTX/Korail, use the repo helper:

```powershell
python C:\dev\k-skill\scripts\ktx_booking.py search <dep> <arr> <YYYYMMDD> <HHMMSS> --limit 10
```

Add `--include-no-seats` only when the user wants a broader schedule view. Add `--include-waiting-list` when the user wants waiting-list candidates.

For SRT, use `SRTrain.search_train`. If the requested origin or destination is not an SRT station, mark SRT as ineligible for the exact route instead of silently changing the endpoint. Example: `용산` is not an SRT destination; do not substitute `수서` unless the user approves.

Compare eligible results by actual departure datetime. Prefer the earliest train that satisfies:

1. It departs at or after the requested start time.
2. It has the requested seat class, or the next acceptable class based on the user's stated preference.
3. It does not violate the one-only rule.

## Reservation Workflow

When the user authorized immediate booking and a single best candidate is clear, reserve it without another confirmation. Otherwise show a concise shortlist and ask the user to choose.

For KTX:

```powershell
python C:\dev\k-skill\scripts\ktx_booking.py reserve <dep> <arr> <YYYYMMDD> <HHMMSS> --train-id <train_id> --seat-option general-first --adults 1
```

For SRT, reserve the selected `SRTrain` train with `Adult(1)` and `SeatType.GENERAL_FIRST` unless the trip spec says otherwise.

After reservation:

- Run the carrier's reservation-list command to verify the reservation exists.
- Report reservation id, carrier, train number/type, departure/arrival, seat count, price, and purchase deadline.
- Do not reserve the other carrier.
- If a monitoring heartbeat was created for this trip, delete it.
- If the purchase deadline is soon, create a Codex Desktop thread heartbeat reminder until the deadline or until the reservation disappears.

## Monitoring Workflow

Use a Codex Desktop thread heartbeat when the user asks to keep watching sold-out seats or to alert them later. Prefer thread heartbeats over cron jobs so the future wake-up has the conversation context.

The heartbeat prompt must include:

- Exact normalized trip spec
- Carrier scope
- Whether future wake-ups may reserve automatically or only notify
- One-only rule
- Stop condition: reservation created, deadline passed, user cancels, or trip date no longer relevant
- Instruction to delete the heartbeat after the stop condition

Use a conservative interval such as 5-15 minutes for urgent same-day tickets. Avoid aggressive polling.

## Safety Rules

- Never book two tickets unless the user explicitly allows it.
- Never complete payment automatically.
- Never change destination station to make SRT work without approval.
- Before canceling, re-list reservations and identify the exact reservation.
- If both services fail because credentials are missing or invalid, stop and ask for credential repair.
- If no seats are available and no monitoring was requested, report the clean result and suggested next query window.

## Done When

- For search: the user has a ranked shortlist or a clear no-seat result.
- For reservation: exactly one requested reservation is verified in the account, with payment deadline reported.
- For monitoring: a heartbeat exists with exact trip conditions and stop rules, or it has been deleted because the reservation succeeded.
