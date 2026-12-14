# Pathfinder | COSC 329 project report

## Research question

When should a student spend five hours studying, review for one hour, or rest? Pathfinder answers that question for one upcoming exam with three concepts. It then places the study time into a calendar around existing commitments. In a controlled comparison, changing the difficulty of one concept increased scheduled study from **60 to 300 minutes**. Both schedules fit the same free time.

## Method

The student enters an exam date, three difficulty ratings, three mastery percentages and current stress. A ten-variable discrete Bayesian network uses the difficulty ratings and mean mastery band to infer readiness. For each candidate action, pgmpy's variable elimination algorithm computes the probabilities of passing and experiencing high future stress. The [model design](model_design.md) gives the graph, states, query variables and probability tables.

The model uses handcrafted conditional probabilities. No training, fitting, student outcome dataset or external AI service was required. Optional Gemini estimates can supply homework durations. They do not set the Bayesian probabilities.

The decision rule awards 100 points for passing and subtracts 35 for high stress. Both can happen together. Linearity of expectation gives

```
EU(action) = 100 × P(Pass | evidence, action)
             − 35 × P(High future stress | evidence, action)
```

The scheduler selects the highest-utility action that fits after reserving breaks and accounting for homework. A tie favours the shorter action. The planner assigns 15-minute units in proportion to each concept's mastery gap, weighted 1.5 for Hard and 1.0 for Easy. Available calendar intervals can split the resulting study blocks. Rest adds no exam study and leaves existing appointments intact.

## Experiment 1 | Isolating concept difficulty

Three fictional concepts each had 60% mastery. The exam was four days away, stress was Medium and the utility weights were unchanged. Loops and Functions stayed Hard. Only Variables changed. A simulated Google Calendar day ran from 09:00 to 17:00 UTC with a 12:00–14:00 commitment, a 60-minute buffer and no homework. This left exactly 300 minutes, so every action was feasible.

| Variables | Action | Pass | High stress | Expected utility |
|---|---|---:|---:|---:|
| Easy | Intensive | 79.00% | 75% | 52.75 |
| Easy | **Review** | 66.85% | 35% | **54.60** |
| Easy | Rest | 48.50% | 12% | 44.30 |
| Hard | **Intensive** | 76.30% | 75% | **50.05** |
| Hard | Review | 60.65% | 35% | 48.40 |
| Hard | Rest | 41.95% | 12% | 37.75 |

For the first Review row, the readiness distribution over Poor, Moderate and Good is (0.20, 0.65, 0.15). Summing the pass probabilities over readiness and applying the Medium stress adjustment gives

```
0.20 × 0.40 + 0.65 × 0.75 + 0.15 × 0.94 − 0.04 = 0.6685
100 × 0.6685 − 35 × 0.35 = 54.60
```

Making Variables Hard raises the probability of Poor readiness from 20% to 35%. Both study options now have lower pass probabilities. The important change is the **extra benefit** of Intensive over Review. It rises from 12.15 to 15.65 percentage points. The extra stress cost stays at 14 utility points, so the preferred action switches. The model assigns 15, 30 and 15 minutes to Variables, Loops and Functions in the first case and 105, 105 and 90 minutes in the second. Equal priorities can receive unequal minutes because the planner allocates whole blocks.

The [calendar integration test](../tests/test_integration.py) checks the timestamps in the outbound Google Calendar requests. They total 60 and 300 minutes respectively and avoid the existing appointment. The test uses a mock Google service and an approved schedule. The separate [publishing tests](../tests/test_calendar_publishing.py) check approval, conflicts, duplicates and protection of modified events.

## Experiment 2 | Student simulations

The [fictional profiles](../simulation/profiles.py) share the same concept difficulties. Each run uses seed 42 and the profile's own exam horizon. After each simulated day, mastery increases according to the time studied, the difficulty and the remaining mastery gap. Future stress is sampled from the inferred distribution and becomes the next day's current stress.

| Profile | Initial mastery | Initial stress | Daily decisions in order | Minutes | Final mastery |
|---|---:|---|---|---:|---:|
| Struggling | 28.33% | Low | Intensive, Intensive | 600 | 62.22% |
| Average | 63.33% | Medium | Review, Intensive, Rest, Rest | 360 | 75.49% |
| Advanced | 90.00% | High | Rest, Review, Rest | 60 | 90.58% |

The struggling student begins with the most study and the advanced student with rest, as expected. The average student illustrates why the simulation reevaluates the decision each day. After the second day, mean mastery crosses the 75% threshold and the next recommendation becomes Rest. The three profiles differ in several inputs and run for different numbers of days. Their totals illustrate model behaviour and cannot isolate the effect of a single input. Experiment 1 provides that control.

## Verification and discussion

The [exhaustive inference test](../tests/test_inference.py) checks all 216 evidence combinations, formed by eight difficulty patterns, three mastery bands, three urgency bands and three current stress states. It compares all 648 action evaluations against direct summation using the same tables. With no availability constraint, Intensive wins 99 combinations, Review 78 and Rest 39. The counts give equal weight to each input combination. They do not estimate how often real students should study.

One limitation emerged from the utility calculation. Moving from Soon to Urgent subtracts 0.08 from each pass probability and adds 0.04 to each high-stress probability. Each action loses exactly 9.4 utility points. Consequently, urgency changes risk estimates and the scheduling horizon, but cannot change the ranking on its own. A follow-up experiment could test action-specific urgency effects against observed outcomes with consent. Changing those parameters would require separate justification.

The result also depends on the chosen stress penalty. For the first scenario, a penalty of 0 selects Intensive, 35 selects Review and 200 selects Rest. These [sensitivity tests](../tests/test_utility.py) illustrate how a preference changes the decision at fixed probabilities. The default values are assumptions. Real predictive performance would require independent outcome data, calibration checks and comparison with a simple baseline, such as always scheduling one hour when feasible.

The [test guide](../test-cases.txt) and [README](../README.md) give the reproduction steps. The tests establish consistency with the specified model and scheduling rules. They do not establish that following a recommendation improves grades. The live planner uses student-entered mastery, while changes in the Simulation Lab stay within each simulation.
