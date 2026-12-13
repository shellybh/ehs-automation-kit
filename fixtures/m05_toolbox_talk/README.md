# m05 demo fixtures

- `2026-11.json` is **hand-written** by the author, not model output. It is the demo talk for November 2026, the month with the most seeded incidents. It has not been reviewed by a native Hebrew speaker or a safety professional.
- It is read only in demo mode (`EHS_MODE=demo`). Other months have no fixture: in demo mode they raise a clear "fixture not found" error, and the month with no incidents writes a note without any fixture.
- The fixture follows the seeded incidents of 2026-11 (`data/incidents.json`). If those incidents change, rewrite the fixture by hand.
- Demo data only: fictional plant, no names, no real incidents.
