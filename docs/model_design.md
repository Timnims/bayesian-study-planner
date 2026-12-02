# Pathfinder - Model Design

## 1. Overview

Pathfinder uses a Bayesian network and expected utility to recommend study
actions based on a student's academic preparation, concept difficulty,
exam urgency, and current stress.

The objective is to balance exam preparation with stress management
while accounting for practical scheduling constraints.

## 2. Bayesian Network Structure

The Bayesian network contains 10 variables and 11 directed edges.

```mermaid
graph TD
    C1[Concept 1 Difficulty] --> R[Readiness]
    C2[Concept 2 Difficulty] --> R
    C3[Concept 3 Difficulty] --> R
    M[Mastery] --> R

    R --> E[Exam Success]
    D[Days Remaining] --> E
    S[Current Stress] --> E
    A[Study Action] --> E

    D --> F[Future Stress]
    S --> F
    A --> F
```

### Network Variables

| Variable | Possible States |
|---|---|
| Concept1Difficulty | Easy, Hard |
| Concept2Difficulty | Easy, Hard |
| Concept3Difficulty | Easy, Hard |
| Mastery | Low, Medium, High |
| DaysRemaining | Urgent, Soon, Far |
| CurrentStress | Low, Medium, High |
| Readiness | Poor, Moderate, Good |
| StudyAction | Intensive, Review, Rest |
| ExamSuccess | Pass, Fail |
| FutureStress | Low, High |

### Design Rationale

Readiness is influenced by concept difficulty and overall mastery.

Exam success depends on readiness, time remaining before the exam,
current stress, and the selected study action.

Future stress depends on current stress, exam urgency, and the
selected study action.

This structure allows Pathfinder to evaluate both the academic
benefits and potential stress consequences of each study action.

## 3. Evidence Representation

Student information is converted into discrete Bayesian states
before inference is performed.

### Mastery Classification

Overall mastery is calculated as the average mastery of the
three exam concepts.

| Mastery | State |
|---|---|
| Below 40% | Low |
| 40% to below 75% | Medium |
| 75% to 100% | High |

### Exam Urgency

| Days Remaining | State |
|---|---|
| 0-2 days | Urgent |
| 3-7 days | Soon |
| More than 7 days | Far |

Concept difficulty and current stress are supplied directly by
the student.

## 4. Conditional Probability Tables

The conditional probability tables are manually defined using
assumptions about student preparation, learning, and stress.

The model assumes that:

- Higher mastery generally increases exam readiness.
- More difficult concepts reduce readiness at equivalent mastery.
- Intensive studying generally increases the probability of passing.
- Intensive studying also increases the probability of high stress.
- High current stress can negatively affect exam performance.
- Approaching deadlines can increase future stress.
- Well-prepared students may benefit more from review or rest than
  additional intensive studying.

The probability tables are defined in `model/bayesian_network.py`.

These probabilities are illustrative assumptions rather than
parameters learned from real student performance data.

## 5. Bayesian Inference

Pathfinder uses the Variable Elimination algorithm provided by pgmpy
to perform inference.

Given student evidence, the inference engine calculates:

- The probability distribution of exam readiness.
- The probability of passing under each study action.
- The probability of failing under each study action.
- The probability of low or high future stress under each study action.

Each study action is evaluated separately by conditioning the
network on that action.

The inference implementation is located in `model/inference.py`.

## 6. Expected Utility

Pathfinder uses expected utility to compare the available study
actions.

The utility function is:

EU(a) = wp * P(Pass | e, a) - ws * P(High Stress | e, a)

Where:

- a is the selected study action.
- e is the observed student evidence.
- wp is the reward associated with passing the exam.
- ws is the penalty associated with experiencing high stress.

The default utility weights are:

| Parameter | Value |
|---|---:|
| Pass reward | 100 |
| High stress penalty | 35 |

The action with the highest expected utility is recommended.
When two actions have equal expected utility, the shorter action
is preferred.

### Study Actions

| Action | Duration |
|---|---:|
| Intensive | 5 hours |
| Review | 1 hour |
| Rest | 0 hours |

### Example

Consider a student with the following evidence:

- Concept 1: Easy
- Concept 2: Hard
- Concept 3: Hard
- Overall mastery: Medium
- Days remaining: Soon
- Current stress: Medium

The Bayesian model produces the following action comparison:

| Action | Pass Probability | High Stress Probability | Expected Utility |
|---|---:|---:|---:|
| Intensive | 79.00% | 75% | 52.75 |
| Review | 66.85% | 35% | 54.60 |
| Rest | 48.50% | 12% | 44.30 |

Review is recommended because it provides the highest expected
utility, despite intensive studying providing a higher probability
of passing.

The utility implementation is located in `model/utility.py`.

## 7. Concept Prioritization

After a study action has been selected, Pathfinder distributes
the available study time across the exam concepts.

Concept priority is calculated using:

Priority = (100 - Mastery) * Difficulty Weight

The difficulty weights are:

| Difficulty | Weight |
|---|---:|
| Easy | 1.0 |
| Hard | 1.5 |

Concepts with lower mastery and higher difficulty receive
greater priority.

Study time is allocated proportionally using 15-minute blocks.
Remaining blocks are distributed using the largest remainder
method to ensure the total allocated time matches the selected
study duration.

The study planner is implemented in `services/study_planner.py`.

## 8. Workload-Aware Decision-Making

The original Bayesian recommendation may not be feasible when
the student has limited time or outstanding assignments.

Available study time is calculated using:

Available Study Time = max(0, Available Time - Homework - Buffer Time)

Pathfinder filters out study actions that exceed the available
time and selects the feasible action with the highest expected
utility.

For example, if a student has:

- 8 hours of available time.
- 4.5 hours of homework.
- 1 hour reserved for breaks.

Only 2.5 hours remain for exam preparation.

An intensive study session requiring 5 hours is therefore
infeasible, while a 1-hour review remains available.

This allows scheduling constraints to influence the final
decision without modifying the underlying Bayesian network.

The workload-aware planner is implemented in `services/scheduler.py`.

## 9. Multi-Day Scheduling

The multi-day scheduling engine combines the Bayesian study
recommendations with assignment deadlines and calendar availability.

The scheduling process is:

1. Determine the available time periods for each day.
2. Remove overlapping availability periods.
3. Reserve daily buffer time.
4. Schedule outstanding assignments in deadline order.
5. Calculate the remaining time available for exam preparation.
6. Select the highest utility feasible study action for each day.
7. Allocate study sessions into the remaining available periods.
8. Validate the generated schedule for conflicts and deadlines.

The scheduler reports assignments that cannot be completed within
the available time or that are missing workload estimates.

Mastery and stress remain fixed during schedule generation until
the student updates their information and generates a new schedule.

The scheduling implementation is located in
`services/multi_day_scheduler.py`.

## 10. Student Simulation

The simulation engine evaluates how Pathfinder adapts its
recommendations as a fictional student progresses toward an exam.

Three predefined student profiles are available:

| Profile | Initial Mastery | Initial Stress | Days Remaining |
|---|---:|---|---:|
| Struggling Student | 28.33% | Low | 2 |
| Average Student | 63.33% | Medium | 4 |
| Advanced Student | 90.00% | High | 3 |

Each simulated day consists of:

1. Generating a Bayesian study recommendation.
2. Allocating study time across concepts.
3. Simulating mastery improvements.
4. Sampling future stress from the predicted probability.
5. Updating the student information.
6. Decreasing the number of days remaining.

### Mastery Improvement

Simulated mastery improvement is calculated using:

Improvement = Learning Rate * Study Hours * (1 - Mastery / 100)

The assumed learning rates are:

| Difficulty | Learning Rate |
|---|---:|
| Easy | 20 |
| Hard | 15 |

Mastery improvements decrease as mastery approaches 100%.
Final mastery is limited to a maximum of 100%.

### Stress Transition

Future stress is sampled using the Bayesian probability of
experiencing high stress.

A configurable random seed allows simulation results to be
reproduced.

The simulation implementation is located in:

- `simulation/profiles.py`
- `simulation/simulator.py`

## 11. External Integrations

### Canvas Calendar

Canvas calendar feeds provide assignment information and academic
deadlines.

Assignment workloads can be entered manually, extracted from
explicit duration hints, or estimated using an optional AI service.

### Google Calendar

Google Calendar provides availability information that allows
Pathfinder to schedule activities around existing commitments.

Generated schedules can be published to a separate Pathfinder
calendar after explicit user approval.

### AI Workload Estimation

The optional AI workload estimator estimates assignment completion
times using assignment titles, categories, and descriptions.

AI estimates are validated before being stored. Manual overrides
are preserved, and external AI requests require user authorization.

These integrations provide additional scheduling information
but are not required for the core Bayesian model to function.

## 12. Testing and Validation

The model and supporting services are evaluated using automated
pytest tests.

Testing covers:

- Bayesian network structure and probability table validity.
- Evidence validation and probabilistic inference.
- Expected utility calculations.
- Study action selection.
- Concept prioritization and time allocation.
- Workload-aware scheduling.
- Multi-day scheduling and conflict detection.
- Student simulation and reproducibility.
- Data persistence and application settings.
- Calendar integration and publishing.
- AI workload estimation using mocked API responses.

The project currently contains 288 passing automated tests.

## 13. Limitations

The current implementation has several limitations:

- Conditional probability tables are manually defined and have
  not been calibrated using real student performance data.
- The Bayesian network supports exactly three concepts per exam.
- Mastery and stress are primarily self-reported.
- Study action durations are fixed.
- Simulated mastery improvements use assumed learning rates.
- The multi-day scheduler uses a greedy scheduling strategy
  rather than global schedule optimization.
- AI-generated assignment durations may be inaccurate.
- Canvas calendar feeds do not reliably provide assignment
  completion status.

Pathfinder is intended to demonstrate probabilistic reasoning
and intelligent decision-making rather than provide guaranteed
predictions of academic performance.

## 14. Future Improvements

Potential improvements include:

- Learning conditional probability tables from student data.
- Supporting a variable number of exam concepts.
- Supporting more flexible study action durations.
- Updating mastery using completed study sessions and feedback.
- Improving workload estimation using historical completion times.
- Optimizing schedules across multiple upcoming exams.
- Evaluating the model using real student performance data.
