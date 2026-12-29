# LLM RAG pipeline with evaluation harness

## Description
This directory contains scripts and data to build and evaluate the performance of a RAG (Retrieval-Augmented Generation) pipeline applied to an LLM.


## RAG basics
RAG (Retrieval-Augmented Generation) is the process of feeding an LLM additional context to make its answers more accurate and/or up-to-date if the information needed to answer the question was not part of the dataset the model was trained on. The extra context can be fed as plain text, web pages, PDF documents, images, videos, etc. depending on the question and the model's capabilities.

The RAG process/pipeline consists of a few steps:

1. **Corpus setup:** Prepare the documents you want to feed the model before answering.

2. **Corpus chunking:** Split the documents into smaller pieces (chunks), usually allowing for some overlap between them.

3. **Corpus embedding:"** Turn each chunk into a numerical vector (called *embedding vector*) and store it in memory or in a database.

4. **Chunk retrieval:** When a user asks the LLM a question, pull the most relevant chunks and pass them to the model as additional text/image/video/whatever data to the user's prompt.

5. **Response generation:** Have the model answer the question given the additional context.


### Corpus embedding and chunk retrieval details
It's worth expanding a bit more on how the corpus chunks are turned into numerical vectors and the how they are retrieved once the user asks a question.

1. Each corpus chunk is tokenized and turned into a numerical vector using a small/simple embedding model, typically *different* from the LLM the RAG will be applied to.

2. When a user asks the LLM a question, the latter is encoded using the *SAME* model that was used to produce the corpus embedding. This ensures that:
   1. A question that is *close in meaning* to a given corpus chunk is turned into a vector that is similar to the embedding vector associated to that chunk, and
   2. The question vector has the *same length* as each of the embedding vectors.

3. We calculate the *dot product* between each corpus chunk (embedding vector) and the question vector: this is called the **score**. The higher the score, the closest in meaning (i.e., the more *relevant*) the chunk is to the question.



## RAG performance evaluation
Evaluating the RAG performance consists of three separate layers: 

1. **Retrieval metrics:** How accurately does the RAG pipeline pull the right chunks?

2. **Generation metrics:** Does the model produce faithful and accurate answers given the additional context?

3. **Cost/runtime metrics:** How does RAG impact the model's use of resources (e.g., RAM) and speed?



### Retrieval metrics
Measuring the chunk retrieval performance of a RAG pipeline needs a set of pre-built **questions** along with their **reference answers** and a **"gold standard"** consisting of one or multiple **quotes** from the corpus and information on **where** each quote can be found in the corpus. Given a question and all the information along with it, and having set a number **k** of top-scoring corpus chunks to feed the LLM, we can extract a number of quantities associated to the given question:

- **Top-scoring chunk:** The corpus chunk that's closest in meaning (thus, most relevant to) the question at hand.

- **Rank:** We look for the *first* chunk among the top-scoring ones that contains the gold quote for that question and we assign the question a *rank*: `rank == k` means that the `k`-th top scoring chunk is the first one that contains the gold quote associated with the current question.

- **ngold@k:** Number of gold quotes associated to the current question that are found within the *k* top-scoring chunks (those we intend to feed the LLM).

- **ngold_frac@k = ngold/#(gold quotes)**: Fraction of gold quotes associated to the current question that are found within the *k* top-scoring chunks


Given the above quantities for each question, and calling *N* the number of questions, we can define several metrics:

- **hit@1** $= (1/N)\sum_{i=1}^N \delta_{rank_{i}==1}$
  On average over all evaluation questions, how often does the top-scoring chunk contain the quote associated with the question?

- **hit@k** $= (1/N)\sum_{i=1}^N \delta_{rank_{i}<=k}$
  On average over all evaluation questions, how often do the *k* top-scoring chunks contain the quote associated with the question?

- **MRR** $= (1/n)\sum_{i=1}^N \frac{1}{rank_{i}}$ **(Mean Reciprocal Rank)**
  On average over all evaluation questions, how high does the corpus chunk that contains the first gold quote sit in the ranking? *1/rank* close to 1 (0) is good (bad).

- **recall@k** $= (1/n)\sum_{i=1}^N \left(ngold\_frac@k\right)_{i} = (1/n)\sum_{i=1}^N \frac{ngold@k_{i}}{\#(gold\_quotes)_{i}}$:


### Generation metrics
Generation metrics measure how well the LLM answers the user's questions with and without RAG. In this work, this is done in a few ways:

- Visual inspection of the answer.

- Having a script parse the answer and
  1. Classifying the latter as answered, empty, or whether the model abstained.
  2. Checking the answer against tpre-determined **key facts / keywords** the answer should contain.

- **TODO:** Have a separate LLM judge the quality of the answers.



## Steps to execute and evaluate the RAG pipeline
In short:

1. Build vLLM locally

2. Launch and test a model through vLLM

3. Run `python3 rag_evaluation.py3`

4. Run `python3 score_anwers.py3`

The following sections detail each of the steps above.



### 1. Build vLLM on your local laptop (CPU only)
See the [official vLLM web page](https://docs.vllm.ai/en/latest/getting_started/installation/cpu/) for the latest instructions on how to build vLLM on a Unix x86 CPU machine. As of 12-21-2026, the following steps work:

1. Install the uv package manager. See the [official uv webpage](https://docs.astral.sh/uv/getting-started/installation/) for the latest instructions. As of 12-21-2026, this works:
   ```
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Create and activate a Python virtual environment:
   ```
   uv venv vllm_rag_eval_venv --python 3.12 --seed --managed-python
   . vllm_rag_eval_venv/bin/activate
   ```

3. Install the vLLM pre-built wheels:
   ```
   export VLLM_WHEEL=$(curl -s https://api.github.com/repos/vllm-project/vllm/releases/latest | jq -r '.assets[] | select(.name | contains("+cpu-") and endswith("_x86_64.whl")) | .browser_download_url')
   uv pip install "${VLLM_WHEEL}" --torch-backend cpu
   ```

4. Add the path to the OpenMP library to the `LD_PRELOAD` environment variable:
   ```
   export LD_PRELOAD="/path/to/libiomp5.so:$LD_PRELOAD"
   ```
   **NOTE:** On Ubuntu systems, the OpenMP library is typically found at `/usr/lib/x86_64-linux-gnu/libiomp5.so`.

5. Install the wheel:
   ```
   uv pip install vllm --extra-index-url https://wheels.vllm.ai/nightly/cpu --index-strategy first-index --torch-backend cpu
   ```


### 2. Serve and test a model
1. Download a model from the [Hugging Face Hub](https://huggingface.co/). In this example, [Qwen/Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) will be downloaded:
   ```
   pip install --upgrade huggingface_hub
   hf download Qwen/Qwen3-0.6B
   ```
   **NOTE:** By default, models will be downloaded under `~/.cache/huggingface`. If you want to choose a different location, run
   ```
   export HF_HOME=/path/to/hf_cache_dir
   ```
   before downloading the model.

2. Edit the vLLM server launching script `vllm_run.sh` with the actual path to the model and the options suggested in the model's card (e.g., [Qwen/Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B)) on the Hugging Face hub, then launch the server:
   ```
   ./vllm_run.sh
   ```

3. Once the server is up and running, you can test it **in a separate shell** using the prompting script:
   ```
   ./vllm_prompt.sh
   ```
   Feel free to edit the script according to your needs.


### 3. Evaluate the RAG chunk retrieval performance
Once the vLLM model is up and running, **in a separate shell** you can execute
```
. vllm_rag_eval_venv/bin/activate
python3 -m pip install sentence_transformers
python3 rag_evaluation.py3
```
This script retrieves the most relevant text chunks from the corpus, asks the vLLM model all of the questions listed in `questions.json`, and outputs the model's answers to `answers.json` and the RAG retrieval evaluation metrics to `evaluations.json`. In this example, the RAG corpus is a portion of the official CINECA HPC documentation, which is publicly available at [https://docs.hpc.cineca.it](https://docs.hpc.cineca.it) ; therefore, the all questions in `questions.json` are related to this topic.


### 4. Evaluate the LLM generation performance
Once you ran the retrieval evaluation, you can execute (make sure you `. vllm_rag_eval_venv/bin/activate` if you do this from another shell)
```
python3 score_answers.py3
```
to evaluate the model's performance with and without RAG. This script reads `questions.json`, `answers.json`, and `evaluations.json`.
