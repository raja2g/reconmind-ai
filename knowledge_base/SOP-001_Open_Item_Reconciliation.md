# SOP-001: Open-item reconciliation (synthetic demonstration policy)

Only transactions whose Reason Code is blank are OPEN and eligible for reconciliation.
Reason Code CLR means CLEARED. A cleared transaction must remain in the transaction
history but cannot enter current matching, automated AI exception investigation or
new approval processing. Unknown reason codes are held for manual data review.

The reconciliation engine may match one AB document against one or more KR/KG
counterparts within the same company code, allowed account pair, same selected
currency and matching Assignment. Signed monetary amounts must offset exactly.
Matching multiple AB entries against one KR is forbidden. An ambiguous candidate
set must not be auto-matched. AI output cannot override these hard constraints.
