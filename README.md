# Pathfinder

### Intelligent Academic Planning Using Bayesian Networks

Pathfinder is an intelligent academic planning application developed for the COSC 329 course project at the University of British Columbia Okanagan.

The application uses Bayesian inference and expected utility to recommend personalized study strategies based on a student's mastery of course material, concept difficulty, exam proximity, and current stress level.

Pathfinder also integrates with Canvas and Google Calendar to account for academic workloads and existing commitments when generating realistic study schedules.

## Project Motivation

Students often struggle to determine how much time they should spend studying, particularly when balancing multiple assignments, upcoming examinations, and personal commitments.

Traditional study planners rely on fixed schedules and do not necessarily account for uncertainty, student preparedness, or stress.

Pathfinder addresses this problem by combining probabilistic reasoning with decision theory and scheduling constraints to recommend study strategies that balance academic success with student well-being.

## Features

### Intelligent Study Planning

- Personalized study recommendations based on student circumstances.
- Bayesian inference for predicting exam success and future stress.
- Expected utility calculations for selecting study strategies.
- Concept prioritization based on difficulty and current mastery.
- Automatic allocation of study time.
- Single-day and multi-day study planning.

### Student Dashboard

- View upcoming examinations.
- Track course mastery.
- Update individual concept mastery using interactive sliders.
- Automatically save changes.
- View academic workload information.

### Decision Analysis

- Compare alternative study actions.
- Visualize student readiness probabilities.
- Compare predicted exam success and future stress.
- Experiment with different utility rewards and penalties.
- Examine the reasoning behind recommended actions.

### Simulation Lab

- Simulate student progress over multiple days.
- Compare struggling, average, and advanced student profiles.
- Visualize changes in mastery and stress.
- Examine daily study recommendations.
- Generate reproducible simulations using configurable random seeds.

### Canvas Integration

- Import assignments, laboratories, quizzes, and project deadlines.
- Enter manual workload estimates.
- Track time spent completing assignments.
- Mark assignments as completed or exclude them from planning.
- Automatically account for remaining assignment workloads.
- Extract explicit workload estimates from assignment titles.

### Google Calendar Integration

- Authenticate using Google OAuth 2.0.
- Retrieve calendar availability.
- Generate schedules around existing commitments.
- Publish approved schedules to a dedicated Pathfinder calendar.
- Detect scheduling conflicts before publishing.
- Prevent duplicate events when publishing the same schedule.

Canvas and Google Calendar integrations are optional. The core application can operate independently using manually entered information.

## Artificial Intelligence Approach

### Bayesian Network

Pathfinder uses a discrete Bayesian network implemented with pgmpy.

The network contains 10 variables and 11 directed dependencies.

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

The network models relationships between student preparedness, study decisions, exam success, and future stress.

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

Conditional probability distributions define the relationships between variables.

Pathfinder uses variable elimination to calculate probability distributions for student readiness, exam success, and future stress given observed student information and a selected study action.

### Expected Utility

Pathfinder evaluates three possible study actions:

| Action | Study Duration |
|---|---:|
| Intensive | 5 hours |
| Review | 1 hour |
| Rest | 0 hours |

Each action is evaluated using the following expected utility function:

$$
EU(a \mid e) =
R_{pass}P(Pass \mid a,e)
-
C_{stress}P(HighStress \mid a,e)
$$

Where:

- `a` represents the study action.
- `e` represents the observed student evidence.
- `R_pass` represents the reward associated with passing an examination.
- `C_stress` represents the penalty associated with high future stress.

The default utility values are:

| Parameter | Value |
|---|---:|
| Exam Success Reward | 100 |
| High Stress Penalty | 35 |

Pathfinder selects the action with the highest expected utility that satisfies the available scheduling constraints.

For example, intensive studying may produce a higher probability of passing an examination, but a shorter review session may provide greater overall utility because it produces less predicted stress.

### Concept Prioritization

Study time is distributed between course concepts using the following priority calculation:

$$
Priority = (100 - Mastery) \times DifficultyWeight
$$

| Concept Difficulty | Weight |
|---|---:|
| Easy | 1.0 |
| Hard | 1.5 |

Concepts with lower mastery and greater difficulty receive higher priority.

Study time is allocated in 15-minute blocks.

### Workload-Aware Scheduling

Pathfinder combines Bayesian recommendations with practical scheduling constraints.

Available study time is calculated using:

$$
StudyTime = \max(0, AvailableTime - Homework - Breaks)
$$

If the preferred study action cannot fit within the available time, Pathfinder selects the feasible action with the highest expected utility.

The multi-day scheduler also accounts for:

- Assignment deadlines.
- Existing calendar commitments.
- Daily availability.
- Reserved break time.
- Upcoming examination dates.
- Missing workload estimates.

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Core application development |
| pgmpy | Bayesian network construction and inference |
| NumPy | Numerical calculations |
| Pandas | Data processing and tabular displays |
| Streamlit | Interactive application interface |
| Plotly | Data visualization |
| iCalendar | Canvas calendar parsing |
| Requests | Calendar feed retrieval |
| Google Calendar API | Calendar availability and event publishing |
| Google OAuth 2.0 | Google account authentication |
| OpenAI API | Optional AI-assisted workload estimation |
| pytest | Automated software testing |
| JSON | Local data persistence |

## Project Structure

```text
Pathfinder/
├── app.py
│
├── model/
│   ├── __init__.py
│   ├── bayesian_network.py
│   ├── inference.py
│   └── utility.py
│
├── services/
│   ├── __init__.py
│   ├── assignment_service.py
│   ├── calendar_service.py
│   ├── canvas_service.py
│   ├── data_service.py
│   ├── multi_day_scheduler.py
│   ├── scheduler.py
│   ├── settings_service.py
│   ├── study_planner.py
│   └── workload_estimator.py
│
├── simulation/
│   ├── __init__.py
│   ├── profiles.py
│   └── simulator.py
│
├── data/
├── docs/
├── tests/
├── .streamlit/
│   └── config.toml
│
├── requirements.txt
├── README.md
├── AI-usage.txt
├── code-org.txt
├── test-cases.txt
└── .gitignore
```

The application separates probabilistic reasoning, scheduling, external integrations, simulation, data persistence, and user interface functionality into independent modules.

## Installation

### Requirements

- Python 3.13 (development and testing version)
- Git
- pip

### Clone the Repository

```bash
git clone https://github.com/Timnims/bayesian-study-planner.git
cd bayesian-study-planner
```

### Create a Virtual Environment

```bash
python3 -m venv venv
```

Activate the virtual environment.

macOS and Linux:

```bash
source venv/bin/activate
```

Windows:

```bash
venv\Scripts\activate
```

### Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### Run Pathfinder

```bash
python -m streamlit run app.py
```

The application can then be accessed through a web browser, typically at:

```text
http://localhost:8501
```

External accounts and API credentials are not required to use the core application.

## Using Pathfinder

### 1. Configure a Course

Open the Courses & Exams page and enter:

- Course code.
- Course name.
- Examination name.
- Examination date.
- Three course concepts.
- Concept difficulty.
- Current mastery of each concept.

### 2. Generate a Study Plan

Open the Study Planner and select a course.

Choose between:

- Plan Today
- Plan Until Exam

Enter your current stress level, availability, and time reserved for breaks.

Pathfinder will generate a personalized recommendation and allocate study time between course concepts.

### 3. Examine the Recommendation

The Decision Analysis page provides additional information about:

- Student readiness.
- Predicted examination success.
- Predicted future stress.
- Expected utility.
- Alternative study actions.

### 4. Run a Student Simulation

The Simulation Lab provides three predefined student profiles:

| Profile | Initial Mastery | Initial Stress | Initial Recommendation |
|---|---:|---|---|
| Struggling Student | 28.33% | Low | Intensive |
| Average Student | 63.33% | Medium | Review |
| Advanced Student | 90.00% | High | Rest |

Students can observe how repeated study decisions affect simulated mastery and stress over time.

## Optional Integrations

### Canvas

To connect Canvas:

1. Sign in to Canvas.
2. Navigate to Calendar.
3. Select Calendar Feed.
4. Copy the private calendar subscription URL.
5. Open Pathfinder's Settings page.
6. Enable Canvas Sync.
7. Enter the calendar feed URL.
8. Select an estimation method.
9. Click Save & Sync Canvas.

Imported assignments can be managed through the Assignments page.

Manual workload estimates are currently the recommended estimation method.

Canvas calendar feeds do not reliably provide assignment completion information. Previously completed assignments may therefore need to be manually marked as completed or excluded.

### Google Calendar

To enable Google Calendar integration:

1. Create a project in Google Cloud Console.
2. Enable the Google Calendar API.
3. Configure the Google Auth Platform.
4. Add your Google account as an authorized test user if the application is in testing mode.
5. Create an OAuth client using the Desktop application type.
6. Download the OAuth credentials.
7. Rename the credentials file to `credentials.json`.
8. Place the file in the Pathfinder project directory.

Pathfinder requests the following OAuth scopes:

```text
https://www.googleapis.com/auth/calendar.calendarlist.readonly
https://www.googleapis.com/auth/calendar.events.freebusy
https://www.googleapis.com/auth/calendar.app.created
```

The connection can be tested using:

```bash
python -m services.calendar_service --live
```

Alternatively, connect Google Calendar through Pathfinder's Settings page.

After authentication, Pathfinder can retrieve availability from the primary Google Calendar.

Approved multi-day schedules can be published to a separate calendar named Pathfinder.

### AI-Assisted Workload Estimation

Pathfinder includes an optional workload estimation service designed to estimate assignment completion times from assignment information.

The service supports:

- Extraction of explicit duration hints.
- Structured AI-generated workload estimates.
- Minimum and maximum estimated completion times.
- Confidence ratings.
- Manual estimation fallbacks.
- Explicit consent before sending assignment content externally.

An OpenAI API key is required for external AI-generated estimates.

The estimation service has been tested using mocked API responses. Live AI integration and estimation accuracy have not yet been fully verified.

## Testing

Pathfinder uses pytest to verify individual modules and interactions between components.

Run the complete automated test suite using:

```bash
python -m pytest tests/ -v
```

For a more concise result:

```bash
python -m pytest tests/ -q
```

### Test Results

The current development version successfully passed all 288 automated tests.

| Test Suite | Passed Tests |
|---|---:|
| Bayesian Network | 13 |
| Bayesian Inference | 18 |
| Expected Utility | 24 |
| Study Planner | 23 |
| Data Service | 18 |
| Student Simulation | 24 |
| Canvas Service | 19 |
| Settings Service | 22 |
| Assignment Service | 26 |
| Workload-Aware Scheduler | 14 |
| Multi-Day Scheduler | 24 |
| Google Calendar Service | 26 |
| Calendar Publishing | 18 |
| End-to-End Integration | 7 |
| Workload Estimator | 12 |
| **Total** | **288** |

The automated tests cover:

- Bayesian network structure and probability distributions.
- Inference accuracy relative to the defined model.
- Expected utility calculations.
- Study action selection.
- Concept prioritization and time allocation.
- Data persistence and input validation.
- Student simulation consistency.
- Calendar parsing and timezone conversion.
- Assignment workload calculations.
- Scheduling conflicts and deadline constraints.
- Calendar publishing and duplicate prevention.
- Integration between application components.

External API responses are mocked during automated testing. Temporary directories are used when testing persistent data to avoid modifying actual student information.

Additional manual testing has been performed using real Canvas and Google Calendar connections.

## Privacy and Security

Pathfinder stores application information locally using JSON files.

Google Calendar authorization tokens, Canvas calendar feed URLs, and API credentials should remain private.

Sensitive configuration files are excluded from version control through `.gitignore`.

The following files must not be committed:

```text
credentials.json
token.json
data/settings.json
data/assignments.json
data/assignment_history.json
.env
.streamlit/secrets.toml
```

Personal course information and study history should also be reviewed before committing data files.

Pathfinder does not require external AI services for its core Bayesian reasoning and scheduling functionality.

Assignment information is only sent to an external AI provider when the user explicitly authorizes external workload estimation.

Existing personal calendar events are not automatically modified or deleted.

## Current Limitations

- Each course currently supports three modeled concepts.
- Bayesian probability distributions are manually defined rather than learned from empirical student data.
- Exam success and stress predictions have not been validated against real academic outcomes.
- Study actions use predefined durations of zero, one, or five hours.
- Multi-day schedules use the currently selected mastery and stress levels.
- Canvas assignment completion information requires manual management.
- Google Calendar availability currently focuses on the primary calendar.
- Previously published schedules are not automatically replaced.
- Live AI workload estimation has not been fully tested.

## Future Improvements

Potential improvements include:

- Dynamic Bayesian networks for modeling student progress over time.
- Empirical calibration of probability distributions.
- Support for courses containing more than three concepts.
- Simultaneous planning for multiple examinations.
- Focus Mode with interactive study timers.
- Study session tracking and mastery updates.
- Bulk assignment management.
- Provisional schedule publishing.
- Multi-calendar availability selection.
- Improved AI-assisted workload estimation.
- More advanced scheduling and optimization algorithms.

## Course Project

**Course:** COSC 329

**Institution:** University of British Columbia Okanagan

Pathfinder was developed as a course project to demonstrate the practical application of Bayesian networks, probabilistic inference, decision theory, expected utility, and intelligent planning.

## Author

Timo Clement

GitHub: [Timnims](https://github.com/Timnims)
