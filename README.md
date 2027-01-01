# Software projects

Three projects that put different engineering questions to the test.

| Project | Engineering question | Main tools |
| --- | --- | --- |
| **[FaultLine](faultline/)** | Can derived sensor features cut false alarms without missing more failures? | Python, scikit-learn, JavaScript, Playwright |
| **[SeatLock](seatlock/)** | Can eight buyers race for the same seat without selling it twice? | TypeScript, Node.js, SQLite, Playwright, Docker |
| **[Scheme Atlas](multilingual-scheme-assistant/)** | Can a question in English, Hindi or Telugu retrieve the right government scheme with evidence? | Python, FastAPI, FAISS, Gradio |

## Explore the experiments

- **[FaultLine simulator](faultline/#try-the-demo)** runs offline. Change the alert threshold, then inspect an individual missed failure or false alarm from 2,000 test records.
- **[SeatLock contention test](seatlock/#concurrency-experiment)** runs independent database connections against the same inventory. The test inspects committed rows to verify the winner in each round.
- **[Scheme Atlas evaluation](multilingual-scheme-assistant/evaluation/)** compares retrieval approaches and records errors on a multilingual question set.

Each project has its own README, setup instructions, tests and GitHub Actions workflow.
