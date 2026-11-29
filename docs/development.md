# Development: the code tour

One scanned document, end to end, through the code — runnable in one
sitting, with every command executed by a test so a pipeline change that
breaks the tour breaks CI. The audience is a contributor meeting the
codebase for the first time: run the beats, watch the observations, and
the package layout introduces itself as each stage appears.

The tour is written with the code it tours: the processor implementation
(plan phase P1) brings the first runnable walk, built on the scan fixture
builder — synthetic scan PDFs and images with known text, rotation, and
skew. Until then, [AGENTS.md](../AGENTS.md) holds the conventions and the
[code map](code-map.md) the reading order.
