# premium-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-PRE-01 | Given seed rules, when GET /premium/products without a token, then 200 with 3 products and their bounds | public |
| AC-PRE-02 | Given TERM_LIFE, SI 10,00,000, age 35, non-smoker, MEDIUM, when calculating, then net 2000.00, GST 0.00, total 2000.00, `min_premium_applied=true` (worked example §3) | CUSTOMER |
| AC-PRE-03 | Given HEALTH, SI 5,00,000, age 40, smoker, HIGH, then base 9000.00 × 1.25 × 1.35 = 15187.50 total (GST 0) | CUSTOMER |
| AC-PRE-04 | Given MOTOR, SI 5,00,000, age 30, LOW, then base 12500.00, GST 18% = 2250.00, total 14750.00 | CUSTOMER |
| AC-PRE-05 | Given SI, term or age outside bounds, then 422 with a message naming the bound (BR-Q2) | any |
| AC-PRE-06 | Every calculation is stored with inputs, breakdown and rule version | system |
| AC-PRE-07 | Given ADMIN, when PUT /premium/rules/HEALTH, then version increments, history grows, `premium.rules.updated` published; UNDERWRITER/CUSTOMER get 403 (BR-R1) | ADMIN |
| AC-PRE-08 | Given overlapping or gapped age bands, min ≥ max, negative rates, or GST > 0.5, when updating, then 422 | ADMIN |
| AC-PRE-09 | After a rule update, new calculations use the new version | system |
