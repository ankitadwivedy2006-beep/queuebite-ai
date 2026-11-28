# Skill: Constraint Triage for Campus Meals

## Hard Constraints (Never Violate)
1. **Dietary & Allergen Safety:** Never recommend a meal that violates the student's diet (unless the student is explicitly non-veg) or contains any listed allergen.
2. **Budget Cap:** Never recommend a meal whose price exceeds emaining_budget.
3. **Class Deadline Buffer:** Only mark a meal as feasible if uffer_left_mins >= 2 (so the student reaches their next class with at least a 2-minute safety margin).

## Soft Preferences (Rank & Optimize Among Feasible Meals)
1. **User Preference Match:** Honor explicit user notes (e.g., "high-protein", "quick", "cheap") when comparing feasible options.
2. **Comfort Buffer:** Prefer meals with a healthier time buffer over razor-thin margins when prices and preferences are similar.
3. **Always Provide a Backup:** Return both a primary_plan (best feasible fit) and a ackup_plan (fastest or lowest-cost feasible alternative). If zero meals are feasible, set status to "tight_constraints" and clearly explain why each candidate failed.
