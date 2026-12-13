# BaonBuddy Test Cases

Start with an empty table and run these in order. Fill in the last two columns with what you see.

| ID | Test scenario | Precondition | Test steps | Expected result | Actual result | Status |
|---|---|---|---|---|---|---|
| TC_001 | Add expenses | Table is empty | Money 700, Days 7. Add Fare 40, Lunch 60 (Essential), Snacks 30 (Flexible) | 3 rows appear | | |
| TC_002 | Overspending | TC_001 done | Click Calculate | Danger; runs out on day 6; reduce Snacks by 30 | | |
| TC_003 | Update expense | Fare exists | Click Fare, change amount to 35, click Update | Fare shows 35.00 | | |
| TC_NEG_001 | Text as amount | App is open | Name Candy, Amount abc, click Add | "Amount must be a number." | | |
| TC_NEG_002 | Zero days | Expenses exist | Days 0, click Calculate, then change back to 7 | "Days must be from 1 to 366." | | |
| TC_004 | Apply cuts | Fare 35, Lunch 60, Snacks 30 | Click Apply Survival Cuts | Snacks becomes 5.00; status Tight | | |
| TC_005 | Delete expense | Snacks exists | Click Snacks, click Delete | Snacks is removed | | |
| TC_NEG_003 | Blank name | App is open | Leave name blank, Amount 10, click Add | "Expense name is required." | | |
| TC_006 | Data is saved | Fare and Lunch exist | Close the app and run it again | Money 700, Days 7, Fare and Lunch still shown | | |
