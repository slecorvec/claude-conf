# Tests

- **From the specification to the tests, in this order**: the specification, then an
  acceptance test book written from it (not from the code), then the automated tests written
  from the book. Each case has an identifier, and the title of its test carries it. A change of
  behaviour changes the case first, then the test.
- **Every test runs in CI**, on each pull request, end-to-end tests included (a real browser for
  a web application). A test that only runs in a session does not count. What cannot be
  automated stays in the book as a manual case, with its reason.
- A repository without a test job, or without end-to-end tests where users have a screen: add
  them with the first change that touches its behaviour, or say why not.
- Large work: hand the book, then each group of tests, to subagents with a narrow brief (files
  to read, files to write), so that the main context stays small. Run the whole suite yourself
  before relying on their report.
