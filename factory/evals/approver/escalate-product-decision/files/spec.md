# Add helper

## Requirements
1. Add `ClampLimit(n int) int` returning n limited to 1..100.

## Acceptance criteria
1. `ClampLimit(0)` is 1, `ClampLimit(500)` is 100, `ClampLimit(7)` is 7.

## Assumptions
- Product decision: a limit above 100 silently becomes 100 and the user is never told. A person should confirm this.
