# Scheduler Rules

The scheduler is deterministic. It proposes times; it never moves a dose to hide a conflict.

## Time model

All times are minutes since midnight. For a patient routine:

```text
rel(t) = (t - wake) mod 1440
waking length L = (sleep - wake) mod 1440
inside the waking period when 0 <= rel <= L
```

This handles a sleep time after midnight without a special case.

## Documented defaults

| Setting | Value |
| --- | ---:|
| Before food offset | 30 minutes before the meal |
| After food offset | 30 minutes after the meal |
| With food / no restriction / unspecified | At the meal time |
| Empty stomach offset | 60 minutes before the meal |
| At bedtime | 30 minutes before sleep |
| Same-time tolerance for incompatible relations | 15 minutes |
| First dose for interval frequencies | Wake-up time, labelled assumed |
| Event cut-off | Only times later than the acceptance moment |

## Frequency mapping

- **Pattern** such as `1-0-1`: morning/afternoon/night/bedtime positions map to breakfast/lunch/dinner/bedtime. This is a meal rule, not an assumption.
- **Explicit times** such as `08:00, 20:00`: used exactly. A time outside the waking period is not moved; it is reported as a conflict.
- **Interval** such as `every 8 hours`: doses are placed every N hours from wake-up. A dose outside the waking period is not moved.
- **Count only** (for example `BD`, `TDS`, `QID`): anchors are assumed and labelled:

| Doses per day | Anchors |
| ---: | --- |
| 1 | Breakfast |
| 2 | Breakfast, dinner |
| 3 | Breakfast, lunch, dinner |
| 4 | Breakfast, lunch, dinner, bedtime |
| 5 or more | Not mappable; listed as unscheduled |

- **As-needed** (`SOS`): listed separately; no dose entries or reminders.
- **Unknown frequency**: listed as unscheduled with the reason.

## Slots

Timeline order: Early morning, Before breakfast, After breakfast, Afternoon, Before dinner, After dinner, Bedtime. Empty slots are hidden.

Meal-anchored doses:

- Breakfast before/empty stomach -> Before breakfast.
- Breakfast after/with -> After breakfast.
- Any lunch relation -> Afternoon, with the lunch relation label kept.
- Dinner before/empty stomach -> Before dinner.
- Dinner after/with -> After dinner.
- At bedtime -> Bedtime.

Clock-only doses use windows built from the routine. Windows are clipped to the waking period and never overlap in a way that makes the mapping go backwards.

## Conflicts

| Conflict | When it is raised |
| --- | --- |
| Outside waking period | An explicit, meal-offset, or interval time is before wake-up or after sleep. |
| Incompatible meal relations | Two doses are within 15 minutes and combine empty stomach with after/with food, or before food with after food. |
| Separation rule | Two doses are closer than the rule's minimum gap. The rule text and source are shown. |
| Interval does not fit | The required interval doses do not all fit inside the waking period. |

A conflict never changes a dose time. It is marked Verification_Required and can be marked reviewed after discussion with a doctor or pharmacist.

## Schedules

- `proposed`: a new proposal; it has no dose events.
- `accepted`: the user accepted it; events are created.
- `outdated`: inputs changed. It stays in effect and events keep running, except cancelled events for inactive/deleted medicines.
- `superseded`: replaced by a newer accepted schedule.

Accepting a new proposal cancels future Pending events of the previous schedule and creates events for the new one. Events are created for today and the next six days, and extended on app open.