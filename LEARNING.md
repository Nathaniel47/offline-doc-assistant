# LEARNING.md

Plain-English notes on what was built and why it matters.

## Step 1: Kickoff & plan

- **What the assistant does.** It cannot memorise a handbook, so it looks things up: it finds the few passages closest to your question and asks a small model to answer from those. This is retrieval-augmented generation (RAG). Reading: Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (2020).
- **What quantization is.** A model is billions of numbers. Storing each in about 4 or 8 bits instead of 16 makes the file much smaller, usually at some cost in quality. Names like Q4_0, Q4_K_M and Q8_0 are different ways of doing this. Measuring the trade-off is the point of the comparison. Reading: the llama.cpp `quantize` README.
- **Why one runtime on both devices.** If the laptop and phone use the same engine and the same model files, a difference in results is mostly about the device.
- **Why score retrieval and answers separately.** A wrong answer can mean the right passage was never found, or the model misread it. The fixes differ.
- **Why check the scorer against real answers.** "£1,000", "1000 pounds" and "one thousand" mean the same thing, and models write all three. A scorer tested only on made-up examples can quietly mark correct answers wrong, and can do so more for one model than another.
